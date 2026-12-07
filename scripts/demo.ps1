# Persistent Demo launcher; personal start/stop/status.ps1 remain outside Git.
param(
    [ValidateSet('start','stop','status','init','bootstrap','seed')][string]$Action = 'status',
    [Parameter(Mandatory)][string]$Root,
    [Parameter(Mandatory)][string]$Revision,
    [switch]$NoBrowser
)
$ErrorActionPreference = 'Stop'
$tree = Split-Path $PSScriptRoot -Parent
$Root = (Resolve-Path -LiteralPath $Root).Path
$headCommit = git -C $tree rev-parse HEAD
$expectedCommit = git -C $tree rev-parse --verify "$Revision^{commit}"
if ($LASTEXITCODE -ne 0 -or $headCommit -ne $expectedCommit) { throw 'Demo HEAD không khớp Revision đã chọn.' }
$expectedRef = git -C $tree rev-parse --symbolic-full-name $Revision
$actualRef = git -C $tree symbolic-ref --quiet HEAD
if ($expectedRef -like 'refs/heads/*' -and $expectedRef -ne $actualRef) { throw 'Nhánh Demo không đúng lựa chọn.' }
if ($Revision.StartsWith('-') -or -not $Revision) { throw 'Revision không hợp lệ.' }
$python = Join-Path $Root '.venv/Scripts/python.exe'
$node = (Get-Command node.exe -ErrorAction Stop).Source
$vite = Join-Path $tree 'frontend/node_modules/vite/bin/vite.js'
$statePath = Join-Path $Root '.env.demo-runtime'
function Get-DemoSourceHash {
    $files = @(git -C $tree ls-files --cached --others --exclude-standard -- retailops sql scripts frontend/src frontend/vite.config.ts frontend/package.json requirements.txt | Sort-Object -Unique)
    $lines = foreach ($file in $files) { "${file}:$((Get-FileHash -LiteralPath (Join-Path $tree $file) -Algorithm SHA256).Hash)" }
    $sha = [Security.Cryptography.SHA256]::Create()
    try { [Convert]::ToHexString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes(($lines -join "`n")))) }
    finally { $sha.Dispose() }
}
$sourceHash = Get-DemoSourceHash
function Ensure-DemoDatabaseService {
    $endpoint = docker context inspect --format '{{.Endpoints.docker.Host}}' 2>$null
    if ($LASTEXITCODE -ne 0 -or $endpoint -notlike 'npipe:////./pipe/docker*' -or $env:DOCKER_HOST) {
        throw 'Demo cần Docker Desktop local; không kết nối Docker remote.'
    }
    $raw = docker inspect --type container --format '{{json .Config.Labels}}|{{json .State}}|{{json .Mounts}}|{{json .HostConfig.PortBindings}}|{{json .Config.Image}}' retailops_ai-db-1 2>$null
    if ($LASTEXITCODE -ne 0) { throw 'Mở Docker Desktop; cần container PostgreSQL retailops_ai-db-1 hiện có. Không tự tạo volume mới.' }
    $parts = $raw -split '\|'
    $labels = $parts[0] | ConvertFrom-Json
    $dbState = $parts[1] | ConvertFrom-Json
    $mounts = @($parts[2] | ConvertFrom-Json)
    $ports = $parts[3] | ConvertFrom-Json
    $image = $parts[4] | ConvertFrom-Json
    $dataMount = @($mounts | Where-Object Destination -eq '/var/lib/postgresql/data')
    $bindings = @($ports.'5432/tcp')
    if ($labels.'com.docker.compose.project' -ne 'retailops_ai' -or $labels.'com.docker.compose.service' -ne 'db' -or
        $image -notmatch '^postgres:16\.16@sha256:' -or $dataMount.Count -ne 1 -or
        $dataMount[0].Type -ne 'volume' -or $dataMount[0].Name -ne 'retailops_ai_postgres_data' -or
        $bindings.Count -ne 1 -or $bindings[0].HostIp -ne '127.0.0.1' -or $bindings[0].HostPort -ne '55432') {
        throw 'PostgreSQL không khớp image/volume/label/cổng local đã xác minh; không khởi động nhầm.'
    }
    if (-not $dbState.Running) {
        docker start retailops_ai-db-1 | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'Không khởi động được PostgreSQL hiện có.' }
    }
    foreach ($attempt in 1..40) {
        $health = docker inspect --format '{{.State.Health.Status}}' retailops_ai-db-1 2>$null
        if ($LASTEXITCODE -eq 0 -and $health -eq 'healthy') { return }
        Start-Sleep -Milliseconds 500
    }
    throw 'PostgreSQL chưa healthy; không khởi động Demo.'
}
function Get-DemoListener([int]$Port) {
    $connections = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
    if ($connections.Count -gt 1) { throw "Nhiều listener tại cổng $Port." }
    if ($connections.Count -eq 0) { return $null }
    if ($connections[0].LocalAddress -ne '127.0.0.1') { throw "Cổng $Port không riêng tư." }
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $($connections[0].OwningProcess)"
    $needle = if ($Port -eq 8016) { 'retailops.demo_runtime' } else { [regex]::Escape($vite) }
    if ($proc.CommandLine -notmatch $needle) { throw "Cổng $Port thuộc chương trình khác; không dừng/ghi đè." }
    return $proc
}
function Read-DemoStatus {
    $api = Get-DemoListener 8016
    $front = Get-DemoListener 4180
    if ($api) {
        $runtime = Invoke-RestMethod 'http://127.0.0.1:8016/api/v1/store/status' -TimeoutSec 3
        if (-not $runtime.demo -or $runtime.database -ne 'retailops_demo') { throw 'API không phải Demo riêng.' }
        if (-not (Test-Path -LiteralPath $statePath)) { throw 'Thiếu Demo runtime manifest.' }
        $manifest = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
        if ($manifest.commit -ne $headCommit -or $manifest.sourceHash -ne $sourceHash) { throw 'Demo đang chạy source/commit cũ. Stop và start lại.' }
    }
    [pscustomobject]@{ Environment='DEMO'; Database='retailops_demo'; API=[bool]$api; Frontend=[bool]$front; Revision=$headCommit; Storefront='http://127.0.0.1:4180/#/store'; Admin='http://127.0.0.1:4180/#/admin' } | Format-List
}
Push-Location -LiteralPath $tree
try {
    if ($Action -in @('start','init','bootstrap','seed')) { Ensure-DemoDatabaseService }
    if ($Action -in @('init','bootstrap','seed')) {
        & $python -m retailops.demo_runtime $Action --root $Root
        if ($LASTEXITCODE -ne 0) { throw "Demo $Action thất bại." }
        return
    }
    if ($Action -eq 'status') { Read-DemoStatus; return }
    if ($Action -eq 'stop') {
        foreach ($port in @(4180,8016)) {
            $proc = Get-DemoListener $port
            if ($proc) { Stop-Process -Id $proc.ProcessId -ErrorAction Stop }
        }
        Write-Output 'Đã dừng Demo API/frontend. PostgreSQL, LIVE, n8n và volume giữ nguyên.'
        return
    }
    & $python -m retailops.demo_runtime verify --root $Root
    if ($LASTEXITCODE -ne 0) { throw 'DB Demo chưa sẵn sàng; chạy -Action init trước.' }
    $api = Get-DemoListener 8016
    $front = Get-DemoListener 4180
    if ($api -or $front) {
        if (-not (Test-Path -LiteralPath $statePath)) { throw 'Demo đang chạy nhưng thiếu thông tin phiên bản; kiểm tra trước.' }
        $state = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
        if ($state.commit -ne $headCommit -or $state.worktree -ne $tree -or $state.sourceHash -ne $sourceHash) { throw 'Demo đang chạy phiên bản khác. Dừng trước khi đổi phiên bản.' }
    }
    if (-not $front) {
        Push-Location (Join-Path $tree 'frontend')
        try {
            npm.cmd run build -- --outDir dist-demo
            if ($LASTEXITCODE -ne 0) { throw 'Build Demo thất bại.' }
        } finally { Pop-Location }
    }
    $logDir = Join-Path $tree 'output/playwright/demo-runtime'
    New-Item -ItemType Directory -Path $logDir -Force | Out-Null
    if (-not $api) {
        Start-Process -FilePath $python -ArgumentList @('-m','retailops.demo_runtime','serve','--root',"`"$Root`"") -WorkingDirectory $tree -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logDir 'api.log') -RedirectStandardError (Join-Path $logDir 'api-error.log')
    }
    if (-not $front) {
        $oldTarget = $env:RETAILOPS_API_TARGET
        try {
            $env:RETAILOPS_API_TARGET = 'http://127.0.0.1:8016'
            Start-Process -FilePath $node -ArgumentList @("`"$vite`"",'preview','--outDir','dist-demo','--host','127.0.0.1','--port','4180','--strictPort','--bypass-lock') -WorkingDirectory (Join-Path $tree 'frontend') -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logDir 'frontend.log') -RedirectStandardError (Join-Path $logDir 'frontend-error.log')
        } finally { $env:RETAILOPS_API_TARGET = $oldTarget }
    }
    @{ commit=$headCommit; sourceHash=$sourceHash; worktree=$tree; database='retailops_demo'; apiPort=8016; frontendPort=4180 } | ConvertTo-Json | Set-Content -LiteralPath $statePath
    $ready = $false
    foreach ($attempt in 1..40) {
        try {
            $status = Invoke-RestMethod 'http://127.0.0.1:4180/api/v1/store/status' -TimeoutSec 3
            if ($status.demo -and $status.database -eq 'retailops_demo') { $ready=$true; break }
        } catch { }
        Start-Sleep -Milliseconds 500
    }
    if (-not $ready) { throw 'Demo không healthy; xem log local output/playwright/demo-runtime.' }
    Read-DemoStatus
    if (-not $NoBrowser) { Start-Process 'http://127.0.0.1:4180/#/store' }
} finally { Pop-Location }

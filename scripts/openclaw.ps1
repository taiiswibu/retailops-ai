param([ValidateSet('install','prepare','start','stop','status')][string]$Action='status',
      [Parameter(Mandatory)][string]$Root,
      [ValidateRange(5,300)][int]$StartupTimeoutSeconds=180)
$ErrorActionPreference='Stop'
$tree=Split-Path $PSScriptRoot -Parent
$Root=(Resolve-Path -LiteralPath $Root).Path
$folder=Join-Path $tree 'output/playwright/openclaw'
$state=Join-Path $folder 'state'
$cli=Join-Path $folder 'runtime/node_modules/openclaw/openclaw.mjs'
function Get-GatewayProcess {
  $listeners=@(Get-NetTCPConnection -LocalPort 18789 -State Listen -ErrorAction SilentlyContinue)
  if(-not $listeners.Count){return $null}
  if(@($listeners | Where-Object LocalAddress -notin @('127.0.0.1','::1')).Count -or
      @($listeners.OwningProcess | Sort-Object -Unique).Count -ne 1){throw 'Gateway binding is not private or has ambiguous owners'}
  $process=Get-CimInstance Win32_Process -Filter "ProcessId = $($listeners[0].OwningProcess)"
  if($process.Name -ne 'node.exe' -or $process.CommandLine -notmatch [regex]::Escape($cli) -or
      $process.CommandLine -notmatch 'gateway.*run'){throw 'Gateway port belongs to a different process; preserve it'}
  return $process
}
function Get-GatewayReadiness {
  try {return (Invoke-WebRequest 'http://127.0.0.1:18789/readyz' -TimeoutSec 3).StatusCode -eq 200}
  catch {return $false}
}
if($Action -eq 'install') {
  $oldCache=$env:npm_config_cache
  try {
    $env:npm_config_cache=Join-Path $tree 'output/playwright/npm-cache'
    npm.cmd install --prefix (Join-Path $folder 'runtime') openclaw@2026.12.5 --omit=optional --ignore-scripts --no-audit --no-fund
    if($LASTEXITCODE -ne 0){throw 'OpenClaw install failed'}
  } finally {$env:npm_config_cache=$oldCache}
}
if($Action -in @('install','prepare')) {
  & (Join-Path $Root '.venv/Scripts/python.exe') -m retailops.openclaw_setup --root $Root
  if($LASTEXITCODE -ne 0){throw 'OpenClaw prepare failed'}
  return
}
if(-not(Test-Path -LiteralPath $cli)){throw 'Run install first'}
if($Action -in @('status','stop')) {
  $process=Get-GatewayProcess
  if($Action -eq 'stop') {
    if($process){Stop-Process -Id $process.ProcessId -ErrorAction Stop}
    Write-Output 'Stopped the verified loopback Gateway only; sessions/config/credentials are retained.'
    return
  }
  $package=Get-Content -LiteralPath (Join-Path (Split-Path $cli) 'package.json') -Raw | ConvertFrom-Json
  $ready=[bool]$process -and (Get-GatewayReadiness)
  [pscustomobject]@{Version=$package.version;Running=[bool]$process;Ready=$ready;URL='http://127.0.0.1:18789';Probe='HTTP readiness; no model/tool execution'} | Format-List
  if(-not $ready){throw 'OpenClaw is not ready; inspect the existing process/logs before retrying start'}
  return
}
$env:OPENCLAW_STATE_DIR=$state
$env:OPENCLAW_CONFIG_PATH=Join-Path $state 'openclaw.json'
$env:OPENCLAW_LOAD_SHELL_ENV='0'
$env:OPENCLAW_DISABLE_BONJOUR='1'
foreach($file in @((Join-Path $state '.env.gateway'),(Join-Path $Root '.env.demo-operations'))) {
  foreach($line in Get-Content -LiteralPath $file) {
    $pair=$line -split '=',2
    if($pair.Count -eq 2 -and $pair[0] -in @('OPENCLAW_GATEWAY_TOKEN','RETAILOPS_OPERATIONS_TOKEN')) {
      [Environment]::SetEnvironmentVariable($pair[0],$pair[1],'Process')
    }
  }
}
if($Action -eq 'start') {
  $listener=Get-NetTCPConnection -LocalPort 18789 -State Listen -ErrorAction SilentlyContinue
  if($listener){throw '18789 already occupied; inspect status before starting'}
  $removed=@{}
  try {
    foreach($item in Get-ChildItem Env:) {
      if($item.Name -match '^(PG|GEMINI_|GROQ_|N8N_|TELEGRAM_|ANTHROPIC_|OPENAI_|AWS_|AZURE_)' -or
         ($item.Name -like 'RETAILOPS_*' -and $item.Name -ne 'RETAILOPS_OPERATIONS_TOKEN')) {
        $removed[$item.Name]=$item.Value
        [Environment]::SetEnvironmentVariable($item.Name,$null,'Process')
      }
    }
    Start-Process -FilePath (Get-Command node.exe).Source -ArgumentList @("`"$cli`"",'gateway','run','--bind','loopback','--port','18789','--compact') -WorkingDirectory $tree -WindowStyle Hidden -RedirectStandardOutput (Join-Path $folder 'gateway.log') -RedirectStandardError (Join-Path $folder 'gateway-error.log') | Out-Null
  } finally {foreach($key in $removed.Keys){[Environment]::SetEnvironmentVariable($key,$removed[$key],'Process')}}
  $deadline=[DateTime]::UtcNow.AddSeconds($StartupTimeoutSeconds)
  do {
    if(Get-GatewayReadiness){
      $null=Get-GatewayProcess
      Write-Output 'OpenClaw ready at http://127.0.0.1:18789; no model or tool was executed.'
      return
    }
    Start-Sleep -Milliseconds 500
  } while([DateTime]::UtcNow -lt $deadline)
  throw 'Gateway readiness deadline reached; existing process/config retained. Inspect status/logs, do not duplicate start.'
}

param([ValidateSet('start','seed','inject','repair','status')][string]$Action='status',
      [Parameter(Mandatory)][string]$Root)
$ErrorActionPreference='Stop'
$tree=Split-Path $PSScriptRoot -Parent
$python=Join-Path $Root '.venv/Scripts/python.exe'
$folder=Join-Path $tree 'output/playwright/quality-fixture'
New-Item -ItemType Directory -Path $folder -Force | Out-Null
if($Action -eq 'start') {
  & $python -m retailops.quality_fixture init --root $Root
  if($LASTEXITCODE -ne 0){throw 'TEST fixture initialization failed'}
  foreach($port in @(8017,4181)) {
    $listener=Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if($listener){throw "TEST port $port occupied; inspect before starting"}
  }
  Start-Process -FilePath $python -ArgumentList @('-m','retailops.quality_fixture','serve','--root',"`"$Root`"") -WorkingDirectory $tree -WindowStyle Hidden -RedirectStandardOutput (Join-Path $folder 'api.log') -RedirectStandardError (Join-Path $folder 'api-error.log') | Out-Null
  $oldTarget=$env:RETAILOPS_API_TARGET
  try {
    $env:RETAILOPS_API_TARGET='http://127.0.0.1:8017'
    $vite=Join-Path $tree 'frontend/node_modules/vite/bin/vite.js'
    Start-Process -FilePath (Get-Command node.exe).Source -ArgumentList @("`"$vite`"",'preview','--outDir','dist-demo','--host','127.0.0.1','--port','4181','--strictPort','--bypass-lock') -WorkingDirectory (Join-Path $tree 'frontend') -WindowStyle Hidden -RedirectStandardOutput (Join-Path $folder 'frontend.log') -RedirectStandardError (Join-Path $folder 'frontend-error.log') | Out-Null
  } finally {$env:RETAILOPS_API_TARGET=$oldTarget}
  Write-Output 'TEST fixture requested on 4181/8017; verify status then seed. No DEMO/LIVE records changed.'
} elseif($Action -in @('seed','inject','repair')) {
  & $python -m retailops.quality_fixture $Action --root $Root
  if($LASTEXITCODE -ne 0){throw 'TEST fixture action failed'}
} else {
  $mode=Invoke-RestMethod 'http://127.0.0.1:4181/api/v1/store/status' -TimeoutSec 5
  if(-not $mode.test_environment -or $mode.environment -ne 'TEST'){throw 'Wrong TEST environment'}
  $mode | Select-Object environment,test_environment,database,revision | Format-List
}

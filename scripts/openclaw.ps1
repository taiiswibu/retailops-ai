param([ValidateSet('install','prepare','start','status')][string]$Action='status',
      [Parameter(Mandatory)][string]$Root)
$ErrorActionPreference='Stop'
$tree=Split-Path $PSScriptRoot -Parent
$Root=(Resolve-Path -LiteralPath $Root).Path
$folder=Join-Path $tree 'output/playwright/openclaw'
$state=Join-Path $folder 'state'
$cli=Join-Path $folder 'runtime/node_modules/openclaw/openclaw.mjs'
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
  Write-Output 'OpenClaw requested at http://127.0.0.1:18789; inspect status before use.'
} else {
  & node.exe $cli --version
  & node.exe $cli gateway health
  if($LASTEXITCODE -ne 0){throw 'OpenClaw health failed'}
}

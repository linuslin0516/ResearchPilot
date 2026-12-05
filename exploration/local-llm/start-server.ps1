param([ValidateSet('qwen', 'llama', 'deepseek')][string]$ModelName = 'qwen')
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
New-Item -ItemType Directory -Force -Path (Join-Path $root 'logs') | Out-Null
$profiles = Get-Content -LiteralPath (Join-Path $root 'models.json') -Raw | ConvertFrom-Json
$profile = $profiles.$ModelName
$exe = Join-Path $root 'bin/llama-server.exe'
$model = Join-Path (Join-Path $root 'models') $profile.file
if (-not (Test-Path -LiteralPath $exe)) { throw 'llama-server.exe not found' }
if (-not (Test-Path -LiteralPath $model)) { throw 'Model not found' }
if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
    throw 'Port 8000 is already occupied. Check the existing service before starting another.'
}
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$outLog = Join-Path $root "logs/server-$ModelName-$stamp.stdout.log"
$errLog = Join-Path $root "logs/server-$ModelName-$stamp.stderr.log"
    $serverArgs = @('-m', ('"' + $model + '"'), '--alias', $profile.alias,
        '--host', '127.0.0.1', '--port', '8000', '-c', '8192', '-np', '1',
        '-ngl', '99', '-fa', 'on', '-b', '512', '-ub', '128',
        '--cache-type-k', 'f16', '--cache-type-v', 'f16', '--jinja',
        '--reasoning', $profile.reasoning, '-n', [string]$profile.max_tokens, '-lv', '4')
    if ($ModelName -eq 'deepseek') { $serverArgs += @('--reasoning-format', 'deepseek') }
    $proc = Start-Process -FilePath $exe -ArgumentList $serverArgs -WorkingDirectory $root `
        -WindowStyle Hidden -RedirectStandardOutput $outLog -RedirectStandardError $errLog -PassThru
@{ pid = $proc.Id; executable = $exe; model = $ModelName; alias = $profile.alias; stdout = $outLog; stderr = $errLog } |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $root 'server-process.json') -Encoding UTF8
Write-Output "Started $ModelName PID $($proc.Id); loading model. Check /health before sending requests."
Write-Output "Log: $errLog"

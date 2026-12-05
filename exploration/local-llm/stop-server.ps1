$ErrorActionPreference = 'Stop'
$record = Join-Path $PSScriptRoot 'server-process.json'
if (-not (Test-Path -LiteralPath $record)) { Write-Output 'No recorded server.'; exit 0 }
$info = Get-Content -LiteralPath $record -Raw | ConvertFrom-Json
$proc = Get-Process -Id $info.pid -ErrorAction SilentlyContinue
if (-not $proc) { Write-Output 'Server is already stopped.'; exit 0 }
if ($proc.Path -ne $info.executable) { throw 'PID belongs to a different executable; refusing to stop it.' }
Stop-Process -Id $proc.Id
Wait-Process -Id $proc.Id -Timeout 20 -ErrorAction SilentlyContinue
Write-Output "Stopped llama-server PID $($proc.Id)"

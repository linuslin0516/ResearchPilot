param([Parameter(Mandatory=$true)][ValidateSet('qwen','llama','deepseek')][string]$ModelName)
$ErrorActionPreference = 'Stop'
$profiles = Get-Content (Join-Path $PSScriptRoot 'models.json') -Raw | ConvertFrom-Json
$profile = $profiles.$ModelName
$file = Join-Path (Join-Path $PSScriptRoot 'models') $profile.file
if (-not (Test-Path -LiteralPath $file)) { throw "Model file missing: $file" }
# Verify the target before stopping a working server.
$sourceFile = if ($ModelName -eq 'qwen') { 'model-source.json' } else { "$ModelName-source.json" }
$source = Get-Content (Join-Path $PSScriptRoot $sourceFile) -Raw | ConvertFrom-Json
if ((Get-Item -LiteralPath $file).Length -ne $source.file.size) { throw 'Model download is incomplete' }
if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLower() -ne $source.file.lfs.sha256) {
    throw 'Model checksum mismatch'
}
& (Join-Path $PSScriptRoot 'stop-server.ps1')
& (Join-Path $PSScriptRoot 'start-server.ps1') -ModelName $ModelName
$deadline = (Get-Date).AddSeconds(90)
do {
    try {
        $health = Invoke-RestMethod 'http://127.0.0.1:8000/health' -TimeoutSec 2
        $models = Invoke-RestMethod 'http://127.0.0.1:8000/v1/models' -TimeoutSec 2
        if ($health.status -eq 'ok' -and $models.data.id -contains $profile.alias) {
            Write-Output "READY: $($profile.alias) at http://127.0.0.1:8000/v1"
            return
        }
    } catch { }
    $info = Get-Content (Join-Path $PSScriptRoot 'server-process.json') -Raw | ConvertFrom-Json
    if (-not (Get-Process -Id $info.pid -ErrorAction SilentlyContinue)) {
        throw "Server exited. Inspect $($info.stderr)"
    }
    Start-Sleep -Milliseconds 500
} while ((Get-Date) -lt $deadline)
throw 'Server did not become ready in 90 seconds. Inspect the recorded server logs.'

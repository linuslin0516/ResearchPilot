param(
    [ValidateSet('qwen', 'llama', 'deepseek')][string[]]$Models = @('qwen'),
    [switch]$Plan
)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot

function Get-VerifiedArtifact {
    param([string]$Url, [string]$Destination, [string]$Sha256)
    if ($Sha256 -notmatch '^[a-fA-F0-9]{64}$') { throw 'Invalid SHA256 in manifest' }
    if (Test-Path -LiteralPath $Destination) {
        if ((Get-FileHash -LiteralPath $Destination -Algorithm SHA256).Hash -ieq $Sha256) {
            Write-Output "Already verified: $Destination"
            return
        }
        throw "Existing file checksum mismatch: $Destination. Inspect or move it aside before retrying."
    }
    $partial = "$Destination.part"
    & curl.exe -L --fail --retry 3 -C - -o $partial $Url
    if ($LASTEXITCODE -ne 0) { throw "Download failed; partial file retained: $partial" }
    if ((Get-FileHash -LiteralPath $partial -Algorithm SHA256).Hash -ine $Sha256) {
        throw "SHA256 mismatch; file not installed: $partial"
    }
    Move-Item -LiteralPath $partial -Destination $Destination
    Write-Output "SHA256 OK: $Destination"
}

$runtime = Get-Content (Join-Path $root 'runtime-source.json') -Raw | ConvertFrom-Json
$targets = foreach ($key in ($Models | Select-Object -Unique)) {
    $manifest = if ($key -eq 'qwen') { 'model-source.json' } else { "$key-source.json" }
    $source = Get-Content (Join-Path $root $manifest) -Raw | ConvertFrom-Json
    $repo = if ($key -eq 'qwen') { 'Qwen/Qwen3-8B-GGUF' } else { $source.repo }
    [pscustomobject]@{
        key = $key
        filename = $source.file.rfilename
        url = "https://huggingface.co/$repo/resolve/$($source.revision)/$($source.file.rfilename)"
        sha256 = $source.file.lfs.sha256
        bytes = $source.file.size
    }
}

if ($Plan) {
    # No directories, network requests, downloads or service changes in plan mode.
    @{ runtime = $runtime; models = @($targets) } | ConvertTo-Json -Depth 8
    return
}

if (-not [Environment]::Is64BitOperatingSystem) { throw 'Windows x64 is required' }
Get-Command curl.exe -ErrorAction Stop | Out-Null
if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
    throw 'Stop the local model service before installing/extracting runtime files.'
}
foreach ($folder in @('bin', 'downloads', 'models', 'logs')) {
    New-Item -ItemType Directory -Force -Path (Join-Path $root $folder) | Out-Null
}
foreach ($asset in $runtime) {
    $archive = Join-Path (Join-Path $root 'downloads') $asset.name
    Get-VerifiedArtifact -Url $asset.browser_download_url -Destination $archive -Sha256 ($asset.digest -replace '^sha256:', '')
    Expand-Archive -LiteralPath $archive -DestinationPath (Join-Path $root 'bin') -Force
}
foreach ($target in $targets) {
    $destination = Join-Path (Join-Path $root 'models') $target.filename
    Get-VerifiedArtifact -Url $target.url -Destination $destination -Sha256 $target.sha256
}
& (Join-Path $root 'bin/llama-server.exe') --version
if ($LASTEXITCODE -ne 0) { throw 'Installed runtime could not execute' }
Write-Output 'Installation complete. No service was started. Use start-server.ps1 or switch-model.ps1.'

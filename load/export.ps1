$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$source = Join-Path $PSScriptRoot 'results'
$destination = Join-Path $root 'dz2_results.zip'
Compress-Archive -Path (Join-Path $source '*') -DestinationPath $destination -Force
Write-Host "Send this archive: $destination"

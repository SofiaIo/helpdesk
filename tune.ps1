param(
    [ValidateSet('mixed','heavy')][string]$Mode='mixed',
    [Parameter(Mandatory=$true)][int]$Rate
)
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
try {
    docker compose -f docker-compose.yml -f load/compose.workers.yml up -d --no-deps --force-recreate app
    if ($LASTEXITCODE -ne 0) { throw 'Could not start two workers' }
    Start-Sleep -Seconds 5
    & (Join-Path $PSScriptRoot 'run.ps1') -Mode $Mode -Rate $Rate -Label "workers2_${Mode}_r${Rate}"
} finally {
    docker compose -f docker-compose.yml up -d --no-deps --force-recreate app
    if ($LASTEXITCODE -ne 0) { Write-Warning 'Restore failed; run docker compose up -d --no-deps --force-recreate app manually.' }
    else { Write-Host 'Original single-worker service restored.' }
}

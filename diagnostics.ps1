$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
$results = Join-Path $PSScriptRoot 'results'
New-Item -ItemType Directory -Force $results | Out-Null
docker compose exec -T app python -m app.seed work
if ($LASTEXITCODE -ne 0) { throw 'Seeding failed' }
Get-Content (Join-Path $PSScriptRoot 'diagnostics.sql') -Raw |
    docker compose exec -T db psql -v ON_ERROR_STOP=1 |
    Tee-Object (Join-Path $results 'diagnostics.txt')
if ($LASTEXITCODE -ne 0) { throw 'SQL diagnostic failed' }

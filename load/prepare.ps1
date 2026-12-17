$ErrorActionPreference = 'Continue'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
$results = Join-Path $PSScriptRoot 'results'
New-Item -ItemType Directory -Force $results | Out-Null

docker compose up -d
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose failed' }
docker compose exec -T app python -m app.init_db
if ($LASTEXITCODE -ne 0) { throw 'Database initialization failed' }
docker compose exec -T app pytest 2>&1 | Tee-Object (Join-Path $results 'pytest.txt')
if ($LASTEXITCODE -ne 0) { throw 'Tests failed' }
docker pull grafana/k6:0.57.0
if ($LASTEXITCODE -ne 0) { throw 'Could not pull k6' }
docker build -f load/Profiler.Dockerfile -t helpdesk-dz2-profiler:0.4.1 .
if ($LASTEXITCODE -ne 0) { throw 'Could not build profiler' }
docker run --rm grafana/k6:0.57.0 version | Tee-Object (Join-Path $results 'k6-version.txt')
docker run --rm helpdesk-dz2-profiler:0.4.1 --version | Tee-Object (Join-Path $results 'profiler-version.txt')
docker info --format 'CPU: {{.NCPU}}, RAM: {{.MemTotal}}, OS: {{.OperatingSystem}}, Docker: {{.ServerVersion}}' | Tee-Object (Join-Path $results 'docker-info.txt')
docker compose ps | Tee-Object (Join-Path $results 'compose-ps.txt')
Write-Host 'Preparation finished. Put the commit hash in load/results/commit.txt before starting measurements.'

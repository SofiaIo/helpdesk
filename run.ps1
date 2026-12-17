param(
    [ValidateSet('mixed','heavy')][string]$Mode = 'mixed',
    [ValidateRange(1,256)][int]$Rate = 1,
    [ValidateRange(10,300)][int]$Seconds = 30,
    [string]$Label = '',
    [Alias("Profile")][switch]$CaptureProfile,
    [ValidateRange(0,1024)][int]$MaxVUs = 0,
    [string]$Commit = ''
)
$ErrorActionPreference = 'Continue'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
$results = Join-Path $PSScriptRoot 'results'
New-Item -ItemType Directory -Force $results | Out-Null
if ($CaptureProfile -and ($Mode -ne 'heavy' -or $Seconds -lt 30)) { throw 'Profile requires heavy mode and >=30 seconds' }
if (-not $Label) { $Label = "${Mode}_r${Rate}" }
if ($Label -notmatch '^[A-Za-z0-9_-]+$') { throw 'Invalid label' }
$folder = Join-Path $results $Label
if (Test-Path $folder) { throw "Results already exist: $folder. Use a new -Label." }
if (-not $Commit) {
    $commitFile = Join-Path $results 'commit.txt'
    if (Test-Path $commitFile) { $Commit = (Get-Content $commitFile -Raw).Trim() }
    elseif (Get-Command git -ErrorAction SilentlyContinue) { $Commit = (git rev-parse HEAD 2>$null | Out-String).Trim() }
}
if ($Commit -notmatch '^[0-9a-fA-F]{7,40}$') { throw 'Specify the Git commit in load/results/commit.txt or -Commit.' }

$app = (docker compose ps -q app | Select-Object -First 1)
$db = (docker compose ps -q db | Select-Object -First 1)
if (-not $app -or -not $db) { throw 'Start the service with load/prepare.ps1 first.' }
$app = $app.Trim()
$db = $db.Trim()
$inspect = (docker inspect $app | ConvertFrom-Json)[0]
if (-not $inspect.State.Running) { throw 'Application is not running.' }
$network = ($inspect.NetworkSettings.Networks.PSObject.Properties | Select-Object -First 1).Name
if (-not $network) { throw 'Docker network not found' }
if ($CaptureProfile -and (($inspect.Config.Cmd -join ' ') -match '--workers')) { throw 'Profile the original single-process configuration.' }
New-Item -ItemType Directory $folder | Out-Null

docker compose exec -T app python -m app.seed work 2>&1 | Tee-Object (Join-Path $folder 'seed.txt')
if ($LASTEXITCODE -ne 0) { throw 'Seeding failed' }
docker compose exec -T db psql -f /scripts/counts.sql | Tee-Object (Join-Path $folder 'counts.txt')
if ($LASTEXITCODE -ne 0) { throw 'Count query failed' }

$sql = "SELECT json_build_object('comments', (SELECT json_agg(id ORDER BY id) FROM sofia_iovashvili.tickets WHERE status='in_progress' AND id % 2=0), 'status', (SELECT json_agg(id ORDER BY id) FROM sofia_iovashvili.tickets WHERE status='in_progress' AND id % 2=1));"
$targetJson = docker exec $db psql -At -c $sql
if ($LASTEXITCODE -ne 0) { throw 'Write targets query failed; check prefix/schema.' }
$targetJson | Set-Content -Encoding ASCII (Join-Path $folder 'targets.json')
$targetData = ($targetJson | ConvertFrom-Json)
if (($targetData.comments.Count -lt 1) -or ($targetData.status.Count -lt 1)) { throw 'Write targets were not generated.' }

Write-Host 'Waiting for CPU idle after seeding...'
$idle = 0
for ($check = 0; $check -lt 30; $check++) {
    $cpuLines = @(docker stats --no-stream --format '{{.CPUPerc}}' $app $db)
    $max = 0.0
    foreach ($value in $cpuLines) {
        $number = 0.0
        if ([double]::TryParse(($value -replace '%',''), [Globalization.NumberStyles]::Float, [Globalization.CultureInfo]::InvariantCulture, [ref]$number)) {
            $max = [Math]::Max($max, $number)
        }
    }
    Write-Host "CPU: $($cpuLines -join ', ')"
    if (($cpuLines.Count -ge 2) -and ($max -lt 10)) { $idle++ } else { $idle = 0 }
    if ($idle -ge 2) { break }
    Start-Sleep -Milliseconds 350
}
if ($idle -lt 2) { throw 'CPU did not return to idle. Wait, then rerun with a different -Label.' }

$meta = [ordered]@{
    mode=$Mode; rate=$Rate; seconds=$Seconds; label=$Label; commit=$Commit;
    prefix='sofia_iovashvili'; account='demo'; k6_image='grafana/k6:0.57.0';
    container_start_utc=(Get-Date).ToUniversalTime().ToString('o'); profile=[bool]$CaptureProfile;
    app_command=($inspect.Config.Cmd -join ' '); max_vus=$(if ($MaxVUs -gt 0) { $MaxVUs } else { [Math]::Max(40,[Math]::Min(256,$Rate*8)) });
    host=$env:COMPUTERNAME
}
$meta | ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 (Join-Path $folder 'meta.json')
$begin = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
$statsJob = Start-Job -ArgumentList $app,$db,$folder -ScriptBlock {
    param($app,$db,$folder)
    while ($true) {
        $sample = (Get-Date).ToUniversalTime().ToString('o')
        $lines = docker stats --no-stream --format '{{json .}}' $app $db
        foreach ($line in $lines) {
            try {
                $x = $line | ConvertFrom-Json
                [ordered]@{time_utc=$sample; name=$x.Name; cpu=$x.CPUPerc; memory=$x.MemUsage; memory_pct=$x.MemPerc} |
                    ConvertTo-Json -Compress | Add-Content -Encoding UTF8 (Join-Path $folder 'resources.jsonl')
            } catch {}
        }
        Start-Sleep -Milliseconds 100
    }
}
$dbJob = Start-Job -ArgumentList $db,$folder -ScriptBlock {
    param($db,$folder)
    $query = "SELECT count(*), count(*) FILTER (WHERE state='active') FROM pg_stat_activity WHERE datname=current_database() AND backend_type='client backend' AND pid<>pg_backend_pid();"
    while ($true) {
        $sample = (Get-Date).ToUniversalTime().ToString('o')
        $row = docker exec $db psql -At -F '|' -c $query
        if ($LASTEXITCODE -eq 0 -and $row -match '^(\d+)\|(\d+)$') {
            [ordered]@{time_utc=$sample; connections=[int]$Matches[1]; active=[int]$Matches[2]} |
                ConvertTo-Json -Compress | Add-Content -Encoding UTF8 (Join-Path $folder 'connections.jsonl')
        }
        Start-Sleep -Milliseconds 900
    }
}

$container = "sofia-iovashvili-k6-$Label"
$profileJob = $null
$k6Exit = -1
$mount = "${root}:/project"
$rel = "/project/load/results/$Label"
$runArgs = @('run','-d','--name',$container,'--network',$network,'--user','0:0','-v',$mount,
    '-e',"MODE=$Mode",'-e',"RATE=$Rate",'-e',"SECONDS=$Seconds",'-e',"TARGETS=$rel/targets.json")
if ($MaxVUs -gt 0) { $runArgs += @('-e',"MAX_VUS=$MaxVUs") }
$runArgs += @('grafana/k6:0.57.0','run','--out',"json=$rel/raw.jsonl",'--summary-export',"$rel/k6-summary.json",'/project/load/test.js')
try {
    Write-Host "Starting $Mode at $Rate req/s for $Seconds seconds"
    docker @runArgs
    if ($LASTEXITCODE -ne 0) { throw 'Could not start k6' }
    if ($CaptureProfile) {
        $profileJob = Start-Job -ArgumentList $app,$folder -ScriptBlock {
            param($app,$folder)
            Start-Sleep -Seconds 6
            "start=$((Get-Date).ToUniversalTime().ToString('o'))" | Set-Content (Join-Path $folder 'profile-log.txt')
            docker run --rm --pid "container:$app" --cap-add SYS_PTRACE --security-opt seccomp=unconfined --user 0:0 -v "${folder}:/out" helpdesk-dz2-profiler:0.4.1 record --pid 1 --duration 20 --rate 49 --format speedscope --output /out/profile.speedscope.json 2>&1 |
                Out-File -Append (Join-Path $folder 'profile-log.txt')
            "exit=$LASTEXITCODE end=$((Get-Date).ToUniversalTime().ToString('o'))" | Add-Content (Join-Path $folder 'profile-log.txt')
            if ($LASTEXITCODE -ne 0) { throw 'py-spy failed' }
        }
    }
    $waitResult = docker wait $container
    if ($LASTEXITCODE -ne 0) { throw 'Could not wait for k6' }
    $k6Exit = [int]($waitResult | Select-Object -Last 1)
    docker logs $container 2>&1 | Tee-Object (Join-Path $folder 'k6-log.txt')
    if ($profileJob) { Wait-Job $profileJob | Out-Null; Receive-Job $profileJob -ErrorAction Continue }
} finally {
    Stop-Job $statsJob,$dbJob -ErrorAction SilentlyContinue
    Remove-Job $statsJob,$dbJob -Force -ErrorAction SilentlyContinue
    if ($profileJob) { Remove-Job $profileJob -Force -ErrorAction SilentlyContinue }
    docker logs --since $begin $app 2>&1 | Out-File (Join-Path $folder 'app-log.txt')
    docker logs --since $begin $db 2>&1 | Out-File (Join-Path $folder 'db-log.txt')
    docker inspect --format '{{json .State}}' $app | Set-Content -Encoding UTF8 (Join-Path $folder 'app-state.json')
    docker rm -f $container 2>$null | Out-Null
}
$meta['k6_exit_code'] = $k6Exit
$meta | ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 (Join-Path $folder 'meta.json')
if (-not (Test-Path (Join-Path $folder 'raw.jsonl'))) { throw "No raw k6 results. Check $folder/k6-log.txt" }
docker run --rm --network none -v $mount python:3.12-slim python /project/load/analyze.py $rel
if ($LASTEXITCODE -ne 0) { throw 'Result analysis failed.' }
if ($k6Exit -ne 0 -and $k6Exit -ne 99) { Write-Warning "k6 exit code $k6Exit; inspect the logs. Do not treat this as a normal threshold failure." }
if ($CaptureProfile -and -not (Test-Path (Join-Path $folder 'profile.speedscope.json'))) { Write-Warning 'Profile file missing; inspect profile-log.txt.' }

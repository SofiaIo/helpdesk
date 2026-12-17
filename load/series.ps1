param(
    [ValidateSet('mixed','heavy')][string]$Mode='mixed',
    [ValidateRange(1,256)][int]$MaxRate=16
)
$ErrorActionPreference='Stop'
$old = $null
for ($rate=1; $rate -le $MaxRate; $rate*=2) {
    & (Join-Path $PSScriptRoot 'run.ps1') -Mode $Mode -Rate $rate
    $file = Join-Path $PSScriptRoot "results/${Mode}_r${rate}/step.json"
    if (-not (Test-Path $file)) { throw "No result for rate $rate" }
    $r = Get-Content $file -Raw | ConvertFrom-Json
    if (-not $r.complete_measurement -or ($r.k6_exit_code -notin @(0,99))) {
        Write-Warning 'Incomplete measurement; send the results and logs for review.'
        break
    }
    if ($Mode -eq 'mixed' -and -not $r.threshold_pass) {
        Write-Host "Mixed threshold first failed at $rate req/s."
        break
    }
    if ($Mode -eq 'heavy' -and $old -and $r.actual_rps -le $old.actual_rps * 1.15 -and
        ($r.dropped_iterations -gt 0 -or $r.p95_ms -gt $old.p95_ms * 1.1 -or $r.error_pct -gt $old.error_pct)) {
        Write-Host 'Possible throughput plateau. Review results before deciding the profile rate.'
        break
    }
    $old = $r
}
Write-Host 'See load/results/steps.csv and per-step directories.'

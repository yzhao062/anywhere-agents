# monitor.ps1 -- prun active stall/fail/done monitor for dispatched units (PowerShell variant).
# See monitor.sh for the full contract. Wakes the turn-based coordinator by COMPLETING on the
# first actionable event (all units done / any stall / any fail), printing a per-unit digest.
# Reuses the tail size+mtime liveness logic from implement-review's stall-watch. Never kills
# any process.

$ErrorActionPreference = 'Continue'

if ($args.Count -lt 1) {
    [Console]::Error.WriteLine("monitor: need at least one <state-dir>")
    [Console]::Error.WriteLine("Usage: monitor.ps1 <state-dir> [<state-dir> ...]")
    [Console]::Out.WriteLine("MONITOR-EVENT usage-error")
    exit 2
}

function Get-IntEnv([string]$name, [int]$default) {
    $v = [Environment]::GetEnvironmentVariable($name)
    if ($v -and ($v -match '^\d+$')) { return [int]$v }
    return $default
}
$threshold    = Get-IntEnv 'PRUN_STALL_THRESHOLD' 600
$poll         = Get-IntEnv 'PRUN_MONITOR_POLL' 15
$timeout      = Get-IntEnv 'PRUN_MONITOR_TIMEOUT' 3600
$stableWindow = Get-IntEnv 'PRUN_MONITOR_STABLE_WINDOW' 10

function Get-Now() { [int][DateTimeOffset]::UtcNow.ToUnixTimeSeconds() }
function Get-FileSize([string]$p) {
    if (Test-Path -LiteralPath $p -PathType Leaf) { return [int](Get-Item -LiteralPath $p).Length }
    return 0
}
function Get-FileMtime([string]$p) {
    if (Test-Path -LiteralPath $p -PathType Leaf) {
        $utc = (Get-Item -LiteralPath $p).LastWriteTimeUtc
        return [int]([DateTimeOffset]$utc).ToUnixTimeSeconds()
    }
    return 0
}

$stateDirs  = @($args)
$n          = $stateDirs.Count
$lastSize   = New-Object 'int[]' $n
$lastMtime  = New-Object 'int[]' $n
$lastGrowth = New-Object 'int[]' $n
$status     = New-Object 'string[]' $n
for ($i = 0; $i -lt $n; $i++) {
    $lastSize[$i]   = -1
    $lastMtime[$i]  = 0
    $lastGrowth[$i] = Get-Now
    $status[$i]     = 'pending'
}

[Console]::Out.WriteLine("MONITOR-START units=$n stall-threshold=$($threshold)s timeout=$($timeout)s")

function Emit-AndExit([string]$reason, [int]$code) {
    [Console]::Out.WriteLine("MONITOR-EVENT $reason")
    for ($j = 0; $j -lt $n; $j++) {
        $name = Split-Path -Leaf $stateDirs[$j]
        [Console]::Out.WriteLine("UNIT $name $($status[$j])")
    }
    exit $code
}

$start = Get-Now
while ($true) {
    $allDone  = $true
    $hasFail  = $false
    $hasStall = $false
    for ($i = 0; $i -lt $n; $i++) {
        $sd  = $stateDirs[$i]
        $now = Get-Now
        $dpid = Get-Content -LiteralPath (Join-Path $sd 'dispatch-pid') -TotalCount 1 -ErrorAction SilentlyContinue
        if ($dpid -notmatch '^\d+$') { $dpid = '' }
        $dead = $dpid -and (-not (Get-Process -Id ([int]$dpid) -ErrorAction SilentlyContinue))
        $rf = Get-Content -LiteralPath (Join-Path $sd 'result-file') -Encoding UTF8 -TotalCount 1 -ErrorAction SilentlyContinue
        $exitPath = Join-Path $sd 'dispatch-exit'
        $exited = Test-Path -LiteralPath $exitPath -PathType Leaf
        $present = $rf -and (Test-Path -LiteralPath $rf -PathType Leaf) -and ((Get-Item -LiteralPath $rf).Length -gt 0)
        $firstLine = if ($present -and ($exited -or $dead -or -not $dpid)) {
            Get-Content -LiteralPath $rf -TotalCount 1 -ErrorAction SilentlyContinue
        }

        if ($firstLine -cmatch '^# [A-Za-z0-9_-]+ result \(FALLBACK, ') {
            $status[$i] = 'failed(fallback)'; $hasFail = $true
        } elseif ($exited) {
            if ((Get-Content -LiteralPath $exitPath -Raw -ErrorAction SilentlyContinue) -cne "0`n") {
                $status[$i] = 'failed(dispatch-exit)'; $hasFail = $true
            } elseif (-not $present) {
                $status[$i] = 'failed(missing-result)'; $hasFail = $true
            } elseif (($now - (Get-FileMtime $rf)) -lt $stableWindow) {
                $status[$i] = 'finishing'; $allDone = $false
            } else {
                $status[$i] = 'done'
            }
        } elseif ($present -and ($dead -or -not $dpid)) {
            $status[$i] = 'unverified(no-exit)'; $hasFail = $true
        } elseif ($dead) {
            $status[$i] = 'failed(dispatch-dead)'; $hasFail = $true
        } else {
            $allDone = $false
            $tailF = Join-Path $sd 'tail'
            $csize = Get-FileSize $tailF
            $cmt = Get-FileMtime $tailF
            if (($csize -gt $lastSize[$i]) -or ($cmt -gt $lastMtime[$i])) {
                $lastSize[$i] = $csize; $lastMtime[$i] = $cmt; $lastGrowth[$i] = $now
            }
            $elapsed = $now - $lastGrowth[$i]
            if ($elapsed -ge $threshold) {
                $status[$i] = "stalled($($elapsed)s)"; $hasStall = $true
            } else {
                $status[$i] = 'growing'
            }
        }
    }

    if ($hasFail)  { Emit-AndExit 'fail' 3 }
    if ($hasStall) { Emit-AndExit 'stall' 3 }
    if ($allDone)  { Emit-AndExit 'all-done' 0 }

    if (((Get-Now) - $start) -ge $timeout) { Emit-AndExit 'timeout' 2 }
    Start-Sleep -Seconds $poll
}

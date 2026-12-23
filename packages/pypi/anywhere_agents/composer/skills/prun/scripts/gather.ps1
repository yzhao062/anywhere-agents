# gather.ps1 -- wait for all supplied state directories or bare result files.
# A stable, non-empty result with dispatcher exit 0 emits DONE. A bare file
# emits LANDED (file delivery only). Failure, FALLBACK or unverified state
# exits 3. Timeout and usage errors exit 2. See references/state-recovery.md.
# AGENT_CONFIG_GATHER_TIMEOUT, PRUN_GATHER_POLL and PRUN_GATHER_STABLE_WINDOW
# are seconds. Each argument is tracked by index, including duplicates.

[CmdletBinding()]
param(
    # NOT Mandatory: a mandatory param with zero args makes PowerShell prompt
    # interactively and hang in a non-interactive run. Validate explicitly.
    [Parameter(Mandatory = $false, ValueFromRemainingArguments = $true)]
    [string[]]$Files
)

$ErrorActionPreference = 'Stop'

if (-not $Files -or $Files.Count -lt 1) {
    [Console]::Error.WriteLine("usage: gather.ps1 <state-dir|result-file> ...")
    exit 2
}

$timeout = if ($env:AGENT_CONFIG_GATHER_TIMEOUT) { [int]$env:AGENT_CONFIG_GATHER_TIMEOUT } else { 3600 }
$pollSeconds = if ($env:PRUN_GATHER_POLL) { [int]$env:PRUN_GATHER_POLL } else { 5 }
$stableWindow = if ($env:PRUN_GATHER_STABLE_WINDOW) { [int]$env:PRUN_GATHER_STABLE_WINDOW } else { 10 }

function Get-EpochSeconds {
    param([datetime]$Utc = ([datetime]::UtcNow))
    [long](($Utc - [datetime]'1970-01-01').TotalSeconds)
}

$n = $Files.Count
# Per-INDEX done flags (handles duplicate paths; parity with gather.sh).
$done = New-Object 'bool[]' $n

[Console]::Out.WriteLine("GATHER-START count=$n timeout=${timeout}s")

$startEpoch = Get-EpochSeconds
$remaining = $n
$hasFailure = $false
while ($remaining -gt 0) {
    $now = Get-EpochSeconds
    if (($now - $startEpoch) -ge $timeout) {
        [Console]::Out.WriteLine("TIMEOUT remaining=$remaining")
        exit 2
    }
    for ($idx = 0; $idx -lt $n; $idx++) {
        if ($done[$idx]) { continue }
        $f = $Files[$idx]
        $status = 'LANDED'
        if (Test-Path -LiteralPath $f -PathType Container) {
            $sd = $f
            $f = Get-Content -LiteralPath (Join-Path $sd 'result-file') -TotalCount 1 -Encoding UTF8 -ErrorAction SilentlyContinue
            $dpid = Get-Content -LiteralPath (Join-Path $sd 'dispatch-pid') -TotalCount 1 -ErrorAction SilentlyContinue
            $exitPath = Join-Path $sd 'dispatch-exit'
            $status = 'UNVERIFIED'
            $live = $dpid -match '^\d+$' -and (Get-Process -Id ([int]$dpid) -ErrorAction SilentlyContinue)
            if (Test-Path -LiteralPath $exitPath -PathType Leaf) {
                $status = if ((Get-Content -LiteralPath $exitPath -Raw) -ceq "0`n") { 'DONE' } else { 'FAILED' }
            } elseif ($live) {
                continue
            }
            if (-not $f) { $f = $sd }
        }
        if ((Test-Path -LiteralPath $f -PathType Leaf) -and (Get-Item -LiteralPath $f).Length -gt 0) {
            if ($status -in 'DONE', 'LANDED') {
                $cur = Get-EpochSeconds -Utc (Get-Item -LiteralPath $f).LastWriteTimeUtc
                if (($now - $cur) -lt $stableWindow) { continue }
            }
            $firstLine = Get-Content -LiteralPath $f -TotalCount 1 -ErrorAction SilentlyContinue
            if ($firstLine -cmatch '^# [A-Za-z0-9_-]+ result \(FALLBACK, ') { $status = 'FALLBACK' }
        } elseif ($status -eq 'LANDED') {
            continue
        } elseif ($status -eq 'DONE') {
            $status = 'FAILED'
        }
        $abs = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($f)
        [Console]::Out.WriteLine("$status $abs")
        if ($status -in 'FALLBACK', 'FAILED', 'UNVERIFIED') { $hasFailure = $true }
        $done[$idx] = $true
        $remaining--
    }
    if ($remaining -gt 0) { Start-Sleep -Seconds $pollSeconds }
}
if ($hasFailure) { exit 3 }
exit 0

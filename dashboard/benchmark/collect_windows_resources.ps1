# Windows-only, foreground, read-only benchmark sampler. Never launch or stop a process.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidateRange(1,2147483647)][int]$ProcessId,
    [Parameter(Mandatory=$true)][ValidateSet('tkinter','pyside6')][string]$Candidate,
    [Parameter(Mandatory=$true)][ValidateSet('idle','refresh')][string]$Mode,
    [Parameter(Mandatory=$true)][string]$OutputPath,
    [switch]$DiagnosticOnly
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Windows is required.' }
$destination = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputPath)
if ([System.IO.Path]::GetExtension($destination) -ne '.json') { throw 'Use a new .json file.' }
$partialPath = $destination + '.partial.json'
if ((Test-Path -LiteralPath $destination) -or (Test-Path -LiteralPath $partialPath)) { throw 'Output or diagnostic already exists. Choose a new filename.' }
$module = if ($Candidate -eq 'tkinter') { 'tk_candidate' } else { 'qt_candidate' }
$pattern = '(?:^|\s)-m\s+dashboard\.benchmark\.' + $module + '(?:\s|$)'
$identity = Get-CimInstance -ClassName Win32_Process -Filter "ProcessId = $ProcessId"
if ($null -eq $identity -or [string]$identity.CommandLine -notmatch $pattern) {
    throw 'PID does not identify the requested benchmark candidate.'
}
$started = (Get-Process -Id $ProcessId).StartTime.ToUniversalTime()
$logical = [int](Get-CimInstance -ClassName Win32_ComputerSystem).NumberOfLogicalProcessors
if ($logical -lt 1) { throw 'Unable to determine logical processor count.' }
function Read-Candidate {
    $p = Get-Process -Id $ProcessId
    if ($p.StartTime.ToUniversalTime() -ne $started) { throw 'Process identity changed.' }
    $children = @(Get-CimInstance -ClassName Win32_Process -Filter "ParentProcessId = $ProcessId")
    if ($children.Count -ne 0) { throw 'Child processes detected; single-process evidence is insufficient.' }
    $perf = @(Get-CimInstance -ClassName Win32_PerfFormattedData_PerfProc_Process -Filter "IDProcess = $ProcessId")
    if ($perf.Count -ne 1 -or $null -eq $perf[0].WorkingSetPrivate) { throw 'Private working set unavailable.' }
    $memory = [double]$perf[0].WorkingSetPrivate / 1000000.0
    if ($memory -le 0) { throw 'Invalid private working set.' }
    $p.Refresh()
    if ($p.HasExited -or $p.StartTime.ToUniversalTime() -ne $started) { throw 'Process identity changed.' }
    return [pscustomobject]@{ cpu_s = $p.TotalProcessorTime.TotalSeconds; private_ws_mb = $memory }
}
function Write-NewJson {
    param([string]$Path, [object]$Value)
    $json = ConvertTo-Json -InputObject $Value -Depth 6
    $stream = [System.IO.File]::Open($Path, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write)
    try {
        $writer = [System.IO.StreamWriter]::new($stream, [System.Text.UTF8Encoding]::new($false))
        try { $writer.WriteLine($json) } finally { $writer.Dispose() }
    } finally { $stream.Dispose() }
}
# Use actual elapsed intervals for CPU; tolerate bounded scheduling/query jitter.
# The Python evaluator enforces the same limits for complete 120-sample records.
$count = if ($DiagnosticOnly) { 6 } else { 120 }
Write-Host "Candidate: $Candidate | Mode: $Mode | PID: $ProcessId | Samples: $count"
Write-Host 'Check the GUI refresh toggle and leave the candidate untouched during sampling. Ctrl+C cancels.'
$confirmation = Read-Host 'Type MEASURE to begin sampling'
if ($confirmation -cne 'MEASURE') { throw 'Sampling not confirmed.' }
$samples = [System.Collections.Generic.List[object]]::new()
$timings = [System.Collections.Generic.List[object]]::new()
$clock = [System.Diagnostics.Stopwatch]::StartNew()
$i = 0
try {
    $previous = Read-Candidate
    $clock.Restart()
    $previousTime = 0.0
    for ($i = 1; $i -le $count; $i++) {
        $target = $i * 5.0
        $remaining = $target - $clock.Elapsed.TotalSeconds
        if ($remaining -gt 0) {
            Start-Sleep -Milliseconds ([int][Math]::Floor($remaining * 1000))
        }
        $queryStarted = $clock.Elapsed.TotalSeconds
        $sample = Read-Candidate
        $elapsed = $clock.Elapsed.TotalSeconds
        $dt = $elapsed - $previousTime
        $jitter = $elapsed - $target
        $timings.Add([pscustomobject]@{
            sample_index = $i; elapsed_s = $elapsed; target_s = $target
            jitter_s = $jitter; interval_s = $dt; read_duration_s = $elapsed - $queryStarted
        })
        if ([Math]::Abs($jitter) -gt 3.0 -or $dt -lt 2.0 -or $dt -gt 8.0) {
            throw "Sampling timing outside bounds: sample $i, elapsed $elapsed s, jitter $jitter s, interval $dt s."
        }
        $cpu = 100.0 * ($sample.cpu_s - $previous.cpu_s) / ($dt * $logical)
        if ([double]::IsNaN($cpu) -or [double]::IsInfinity($cpu) -or $cpu -lt 0 -or $cpu -gt 100) {
            throw 'Invalid CPU interval.'
        }
        $samples.Add([pscustomobject]@{ elapsed_s = $elapsed; cpu_pct = $cpu; private_ws_mb = $sample.private_ws_mb })
        $previous = $sample
        $previousTime = $elapsed
        Write-Progress -Activity "GTX $Candidate $Mode" -Status "$i / $count samples" -PercentComplete ($i * 100 / $count)
    }
    if ($DiagnosticOnly) {
        Write-NewJson -Path $destination -Value ([pscustomobject]@{
            status = 'DIAGNOSTIC_ONLY'; protocol = 'bounded-jitter-v2'; candidate = $Candidate
            mode = $Mode; sample_count = $samples.Count; samples = $samples.ToArray()
            timings = $timings.ToArray(); acceptance_eligible = $false
        })
        Write-Host "Recorded 6 diagnostic samples (not benchmark evidence): $destination"
    } else {
        Write-NewJson -Path $destination -Value ($samples.ToArray())
        Write-Host "Recorded 120 resource samples: $destination"
    }
} catch {
    $failure = $_
    try {
        Write-NewJson -Path $partialPath -Value ([pscustomobject]@{
            status = 'INCOMPLETE'; protocol = 'bounded-jitter-v2'; candidate = $Candidate
            mode = $Mode; expected_count = $count; sample_count = $samples.Count
            failed_sample_index = $i; elapsed_s = $clock.Elapsed.TotalSeconds
            error = $failure.Exception.Message; samples = $samples.ToArray()
            timings = $timings.ToArray(); acceptance_eligible = $false
        })
        Write-Warning "Incomplete diagnostic saved (not benchmark evidence): $partialPath"
    } catch {
        Write-Warning 'Unable to write incomplete diagnostic; original error follows.'
    }
    throw $failure
} finally {
    Write-Progress -Activity "GTX $Candidate $Mode" -Completed
}

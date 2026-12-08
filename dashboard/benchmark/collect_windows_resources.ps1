# Windows-only, foreground, read-only benchmark sampler. Never launch or stop a process.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidateRange(1,2147483647)][int]$ProcessId,
    [Parameter(Mandatory=$true)][ValidateSet('tkinter','pyside6')][string]$Candidate,
    [Parameter(Mandatory=$true)][ValidateSet('idle','refresh')][string]$Mode,
    [Parameter(Mandatory=$true)][string]$OutputPath,
    [switch]$DiagnosticOnly,
    [switch]$NativeCounters,
    [ValidateSet(6,60)][int]$DiagnosticSamples = 6
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Windows is required.' }

if (-not $DiagnosticOnly -and $DiagnosticSamples -ne 6) { throw 'DiagnosticSamples requires DiagnosticOnly.' }
$backend = if ($NativeCounters) { 'win32-ex2-toolhelp' } else { 'wmi-v2' }
if ($NativeCounters -and -not ('GtxBenchmark.NativeResourceReader' -as [type])) {
    Add-Type -Path (Join-Path $PSScriptRoot 'NativeResourceReader.cs') -ErrorAction Stop
}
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
$initial = Get-Process -Id $ProcessId
try {
    $started = $initial.StartTime.ToUniversalTime()
    if ($NativeCounters -and -not $DiagnosticOnly) {
        $expectedTitle = if ($Candidate -eq 'tkinter') { 'GTX | Benchmark Tkinter | SYNTHETIC' } else { 'GTX | Benchmark QML | SYNTHETIC' }
        if ($initial.MainWindowTitle -cne $expectedTitle) { throw 'Select the visible benchmark GUI process, not its launcher.' }
    }
} finally { $initial.Dispose() }
$logical = [int](Get-CimInstance -ClassName Win32_ComputerSystem).NumberOfLogicalProcessors
if ($logical -lt 1) { throw 'Unable to determine logical processor count.' }
function Read-Candidate {
    $p = Get-Process -Id $ProcessId
    try {
        if ($p.StartTime.ToUniversalTime() -ne $started) { throw 'Process identity changed.' }
        $readClock = [System.Diagnostics.Stopwatch]::StartNew()
        if ($NativeCounters) {
            if ([GtxBenchmark.NativeResourceReader]::HasChildren($ProcessId)) {
                throw 'Child processes detected; single-process evidence is insufficient.'
            }
        } else {
            $children = @(Get-CimInstance -ClassName Win32_Process -Filter "ParentProcessId = $ProcessId")
            if ($children.Count -ne 0) { throw 'Child processes detected; single-process evidence is insufficient.' }
        }
        $childRead = $readClock.Elapsed.TotalSeconds
        $totalMemory = $null
        $privateCommit = $null
        if ($NativeCounters) {
            $native = [GtxBenchmark.NativeResourceReader]::ReadMemory($ProcessId)
            $memory = $native.PrivateWorkingSetMb
            $totalMemory = $native.WorkingSetMb
            $privateCommit = $native.PrivateCommitMb
        } else {
            $perf = @(Get-CimInstance -ClassName Win32_PerfFormattedData_PerfProc_Process -Filter "IDProcess = $ProcessId")
            if ($perf.Count -ne 1 -or $null -eq $perf[0].WorkingSetPrivate) { throw 'Private working set unavailable.' }
            $memory = [double]$perf[0].WorkingSetPrivate / 1000000.0
        }
        $memoryRead = $readClock.Elapsed.TotalSeconds - $childRead
        if ($memory -le 0) { throw 'Invalid private working set.' }
        $p.Refresh()
        if ($p.HasExited -or $p.StartTime.ToUniversalTime() -ne $started) { throw 'Process identity changed.' }
        return [pscustomobject]@{
            cpu_s = $p.TotalProcessorTime.TotalSeconds; private_ws_mb = $memory
            working_set_mb = $totalMemory; private_commit_mb = $privateCommit
            child_check_s = $childRead; memory_read_s = $memoryRead
        }
    } finally {
        $p.Dispose()
    }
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
$count = if ($DiagnosticOnly) { $DiagnosticSamples } else { 120 }
Write-Host "Candidate: $Candidate | Mode: $Mode | PID: $ProcessId | Samples: $count | Backend: $backend"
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
            child_check_s = $sample.child_check_s; memory_read_s = $sample.memory_read_s
            working_set_mb = $sample.working_set_mb; private_commit_mb = $sample.private_commit_mb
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
            status = 'DIAGNOSTIC_ONLY'; protocol = 'bounded-jitter-v2'; backend = $backend; candidate = $Candidate
            mode = $Mode; sample_count = $samples.Count; samples = $samples.ToArray()
            timings = $timings.ToArray(); acceptance_eligible = $false
        })
        Write-Host "Recorded $count diagnostic samples (not benchmark evidence): $destination"
    } elseif ($NativeCounters) {
        Write-NewJson -Path $destination -Value ([pscustomobject]@{
            status = 'RESOURCE_RUN_COMPLETE'; protocol = 'bounded-jitter-v2'; backend = $backend
            scope = 'gui-process-only'; candidate = $Candidate; mode = $Mode
            sample_count = $samples.Count; logical_processors = $logical
            samples = $samples.ToArray(); timings = $timings.ToArray()
            acceptance_eligible = $false
        })
        Write-Host "Recorded 120 native resource samples (operator evidence, not acceptance): $destination"
    } else {
        Write-NewJson -Path $destination -Value ($samples.ToArray())
        Write-Host "Recorded 120 resource samples: $destination"
    }
} catch {
    $failure = $_
    try {
        Write-NewJson -Path $partialPath -Value ([pscustomobject]@{
            status = 'INCOMPLETE'; protocol = 'bounded-jitter-v2'; backend = $backend; candidate = $Candidate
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

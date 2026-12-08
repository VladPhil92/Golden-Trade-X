# Windows resource collection — UI-02 benchmark

Preparation under GTX 15.7. Base eb36c1bc37c538f78ff60fff3416ccc22bb5ab56. No toolkit decision, no UI-03 integration. This is an opt-in foreground collector for an already running benchmark GUI, not a monitoring service. It uses Windows process CPU time and WMI private working set, not total working set or private committed bytes. No package installation, administrator privileges requested, broker calls, process termination or capture changes. Windows execution remains unverified.

## Run only when the benchmark will not disturb an active capture

From repository root, with Python 3.12 and Tk available:

    $python = py -3.12 -c "import sys; print(sys.executable)"
    $candidate = Start-Process -FilePath $python -ArgumentList '-m','dashboard.benchmark.tk_candidate' -NoNewWindow -PassThru

Wait until the GUI is visible and verify the displayed fixture digest. Leave refresh unchecked for idle. Run:

    .\dashboard\benchmark\collect_windows_resources.ps1 -ProcessId $candidate.Id -Candidate tkinter -Mode idle -OutputPath "$env:TEMP\gtx-tk-idle.json"

Confirm MEASURE when ready. Then check Refresh 1 Hz in the GUI and run:

    .\dashboard\benchmark\collect_windows_resources.ps1 -ProcessId $candidate.Id -Candidate tkinter -Mode refresh -OutputPath "$env:TEMP\gtx-tk-refresh.json"

Close the benchmark window manually when done. For Qt, use the exact approved isolated Python executable with PySide6 installed, module dashboard.benchmark.qt_candidate and -Candidate pyside6; use separate output filenames. A venv launcher may spawn a child or exit; if the supplied PID is rejected, identify the actual Python process running the module, and do not substitute an unrelated PID. Do not bypass Windows execution policy or security controls. The script can be run only if local policy allows it.

Each complete run is 120 five-second interval samples. Four runs yield 480 samples. The script verifies candidate command line and process start time, refuses child processes rather than undercounting, uses a monotonic timer, and fails on missing counters or missed sample deadlines. It writes a complete array only after completion and refuses overwrite. A caught collection failure retains a separate .partial.json diagnostic with accepted samples, actual elapsed times, jitter and query durations; abrupt cancellation or process termination may prevent writing. Neither partial nor short diagnostic output is benchmark evidence. CPU is normalized by logical processors, memory is decimal MB. Mode is operator-declared; the collector does not verify GUI toggle state, actual rendered navigation timing, package size or license approval. Candidate identity and single-process checks are sampled, not continuous attestation. The WMI measurement itself can add overhead; use the same method for both candidates and retain logs.

The output is a JSON array matching idle_samples or refresh_samples in the integrated benchmark evidence schema. Copy the arrays to the respective candidate fields using the matching evaluator version. Record environment and toolkit versions, five cold-start and 30 navigation timings separately for each. Keep local logs private. Do not report a PASS solely on the basis of this collector.

References: [Microsoft WMI performance monitoring](https://learn.microsoft.com/en-us/windows/win32/wmisdk/monitoring-performance-data) and [Get-Process](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.management/get-process?view=powershell-5.1).

No Windows runtime test or benchmark was performed in this intervention. Review PowerShell syntax and behavior on the actual Windows host before treating samples as valid; GUI and independent acceptance remain pending.

## Timing correction and short diagnostic

Two operator refresh attempts failed at the old ±1-second absolute deadline, while an idle run completed. The corrected protocol allows absolute jitter up to 3 seconds and actual intervals of 2–8 seconds, still requiring 120 observations and a final time of 597–603 seconds. CPU uses actual interval lengths; the matching evaluator weights CPU by those lengths and reports jitter and interval bounds. No samples are fabricated or rescheduled retroactively. Process, memory and CPU checks are unchanged. For final comparability, repeat both candidates and both modes with the same corrected collector and evaluator, under comparable conditions; retain the old idle file as exploratory evidence, never overwrite it.

Before a full run, use the explicit short diagnostic (6 samples, approximately 30 seconds):

    .\dashboard\benchmark\collect_windows_resources.ps1 -ProcessId $candidate.Id -Candidate tkinter -Mode refresh -DiagnosticOnly -OutputPath "$env:TEMP\gtx-tk-refresh-diagnostic-v2.json"

Keep Refresh 1 Hz checked for this diagnostic and confirm MEASURE. The diagnostic is an envelope, not an array accepted by the benchmark evaluator. A new filename is required for retries. If the short run fails, inspect the .partial.json file rather than repeat blindly. This change has not yet been run on Windows. It cannot guarantee completion under severe host contention. No thresholds for trading or framework acceptance are changed.

## Native read-only diagnostic backend

Operator evidence from the incomplete v2 refresh run showed 55 accepted samples, median read duration 0.709 s, and sample 56 read duration 8.953 s (query started approximately 280.005 s). This locates the delay within the read path, not specifically one individual OS call. The six-sample diagnostic had median read duration 0.532 s. No raw local logs are committed.

The opt-in NativeCounters path replaces per-sample WMI process-tree and memory queries with Toolhelp and GetProcessMemoryInfo(EX2). Initial identity and processor-count checks still use WMI outside the timed loop. It preserves process identity, no-child, timing and resource bounds, reports separate child/memory read times and distinguishes private resident working set, total working set and private commit. EX2 requires supported updated Windows 10/11; unsupported or denied calls fail rather than substituting a different metric. Add-Type compiles the checked-in read-only helper before sampling; do not bypass local policy. Native mode is intentionally diagnostic-only until verified on the target Windows host; it cannot create acceptance-eligible arrays.

In the separate test checkout, with the benchmark already running, refresh enabled and no competing capture likely to be disturbed:

    .\dashboard\benchmark\collect_windows_resources.ps1 -ProcessId $candidate.Id -Candidate tkinter -Mode refresh -NativeCounters -DiagnosticOnly -DiagnosticSamples 60 -OutputPath "$env:TEMP\gtx-tk-native-diagnostic.json"

Confirm MEASURE. This is a 60-sample, nominal five-minute diagnostic (not a comparative benchmark); it extends beyond the previous failure at sample 56. A partial diagnostic is preserved on caught errors. If the native path succeeds, review its timing and memory evidence before enabling a common full benchmark protocol. No security policy bypass or new package. Native code compilation and runtime have not been verified on the target host.

References: https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-process_memory_counters_ex2 ; https://learn.microsoft.com/en-us/windows/win32/api/psapi/nf-psapi-getprocessmemoryinfo ; https://learn.microsoft.com/en-us/windows/win32/toolhelp/taking-a-snapshot-and-viewing-processes .

## Full native resource campaign (supersedes the diagnostic-only restriction above)

Two operator 60-sample native refresh diagnostics completed on Windows (Tk and Qt); these were diagnostic-only and are not full evidence. The native backend now permits explicit full runs with -NativeCounters and without -DiagnosticOnly. No timing or resource bounds have been relaxed. The full output is a RESOURCE_RUN_COMPLETE envelope with candidate, mode, backend, processor count and actual timing and memory observations. It does not grant acceptance. The assembler accepts four consistent native envelopes and rejects mixed protocols, incomplete/diagnostic envelopes and slot mismatches. Keep the raw envelopes separately; the assembled schema stores only the standard resource arrays. No raw local logs are committed.

For comparable GUI-process measurements use the same existing isolated Python 3.12 environment for both candidates if Tk is available there; launch with -NoNewWindow. Close the other candidate. Identify the actual visible GUI process using Get-Process and its exact window title rather than the virtual environment redirector PID. The collector requires that title for native full runs, checks process identity and rejects any detected child. Scope excludes the Python launcher and all unrelated processes; this is NOT total application-tree or GPU memory accounting. Report that limitation and account for launcher or other relevant overhead separately before full deployment acceptance. Keep display geometry, power plan and workload comparable and avoid concurrent capture interference.

Example for a verified Tk GUI PID:

    .\dashboard\benchmark\collect_windows_resources.ps1 -ProcessId $guiPid -Candidate tkinter -Mode idle -NativeCounters -OutputPath "$env:TEMP\gtx-tk-idle-native-full.json"

Confirm MEASURE. Keep Refresh 1 Hz unchecked for idle and checked for refresh. Use distinct filenames for four sessions, both frameworks and modes. After each completed run, preserve the file. On failure preserve the partial diagnostic; do not fabricate samples or override policy. Actual full native runs and revised QML visual behavior remain unverified at this commit. No toolkit selection or operational authority.

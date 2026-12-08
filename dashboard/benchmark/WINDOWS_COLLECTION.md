# Windows resource collection — UI-02 benchmark

Preparation under GTX 15.7. Base eb36c1bc37c538f78ff60fff3416ccc22bb5ab56. No toolkit decision, no UI-03 integration. This is an opt-in foreground collector for an already running benchmark GUI, not a monitoring service. It uses Windows process CPU time and WMI private working set, not total working set or private committed bytes. No package installation, administrator privileges requested, broker calls, process termination or capture changes. Windows execution remains unverified.

## Run only when the benchmark will not disturb an active capture

From repository root, with Python 3.12 and Tk available:

    $python = py -3.12 -c "import sys; print(sys.executable)"
    $candidate = Start-Process -FilePath $python -ArgumentList '-m','dashboard.benchmark.tk_candidate' -PassThru

Wait until the GUI is visible and verify the displayed fixture digest. Leave refresh unchecked for idle. Run:

    .\dashboard\benchmark\collect_windows_resources.ps1 -ProcessId $candidate.Id -Candidate tkinter -Mode idle -OutputPath "$env:TEMP\gtx-tk-idle.json"

Confirm MEASURE when ready. Then check Refresh 1 Hz in the GUI and run:

    .\dashboard\benchmark\collect_windows_resources.ps1 -ProcessId $candidate.Id -Candidate tkinter -Mode refresh -OutputPath "$env:TEMP\gtx-tk-refresh.json"

Close the benchmark window manually when done. For Qt, use the exact approved isolated Python executable with PySide6 installed, module dashboard.benchmark.qt_candidate and -Candidate pyside6; use separate output filenames. A venv launcher may spawn a child or exit; if the supplied PID is rejected, identify the actual Python process running the module, and do not substitute an unrelated PID. Do not bypass Windows execution policy or security controls. The script can be run only if local policy allows it.

Each complete run is 120 five-second interval samples. Four runs yield 480 samples. The script verifies candidate command line and process start time, refuses child processes rather than undercounting, uses a monotonic timer, and fails on missing counters or missed sample deadlines. It writes only after completion and refuses overwrite. An aborted collection is not evidence. CPU is normalized by logical processors, memory is decimal MB. Mode is operator-declared; the collector does not verify GUI toggle state, actual rendered navigation timing, package size or license approval. Candidate identity and single-process checks are sampled, not continuous attestation. The WMI measurement itself can add overhead; use the same method for both candidates and retain logs.

The output is a JSON array matching idle_samples or refresh_samples in the pending PR #268 evidence schema. Copy the arrays to the respective candidate fields after that evaluator is integrated. Record environment and toolkit versions, five cold-start and 30 navigation timings separately for each. Keep local logs private. Do not report a PASS solely on the basis of this collector.

References: [Microsoft WMI performance monitoring](https://learn.microsoft.com/en-us/windows/win32/wmisdk/monitoring-performance-data) and [Get-Process](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.management/get-process?view=powershell-5.1).

No Windows runtime test or benchmark was performed in this intervention. Review PowerShell syntax and behavior on the actual Windows host before treating samples as valid; GUI and independent acceptance remain pending.

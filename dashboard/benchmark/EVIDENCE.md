# UI-02 — Comparative benchmark evidence intake

GTX 15.7 offline preparation. Baseline eb36c1bc37c538f78ff60fff3416ccc22bb5ab56. PRs #259, #261 and #264 are integrated; exact-head workflows were successful at their prior/current inspection. Integration is not acceptance. This package does not implement UI-03, select a framework or authorize trading.

## Operator workflow

Use the existing [benchmark candidates](README.md) and the same Windows host, exact Python 3.12 patch version, fixture, resolution, DPI and power plan. Do not disturb an active capture. The isolated Qt dependency still requires approval, pinned version and license review; this package installs nothing. Record the actual toolkit versions and measurement method, not estimates.

From the repository root:

    py -3.12 -m dashboard.benchmark.evidence template dashboard-benchmark.json
    py -3.12 -m dashboard.benchmark.evidence evaluate dashboard-benchmark.json

The first command creates an empty record and refuses to overwrite it; the second initially reports NOT_MEASURED. Fill the environment fields and both candidate runs in a working copy from actual measurements; set status to OPERATOR_RECORDED only after both are complete. Keep raw performance-tool logs and screen timing evidence separately; the JSON is an operator transcription, not proof of independent observation. Use the same timing method for both candidates. Do not use a callback as a rendered-frame timing.

Each run requires five cold-start durations and thirty visible navigation durations in milliseconds; 120 idle samples and 120 refresh samples, each taken every five seconds for ten minutes. Each sample is an object with elapsed_s (5, 10, ... 600, absolute jitter up to ±3 s and actual successive intervals of 2–8 s, measured from zero), cpu_pct (normalized to the total logical processor capacity), and private_ws_mb (private working set in decimal MB, including applicable child processes; not commit size or total working set). Use Windows performance tooling with explicit process identity; collect 1 Hz refresh only during refresh measurement. Record timing resolution and raw logs. Set Python and fixture identifiers identically for both. Record date and operator reference as nonsecret text. The evaluator checks shape, bounds and matching declared Python/fixture; it does not independently verify hardware, dates, operator or measurement authenticity. No external data, MT5 or orders.

## Interpretation

The output computes cold-start median, navigation nearest-rank p95, time-weighted mean idle CPU and median idle private working set against the proposed UI-02 numeric targets (5 s, 200 ms, 3%, 250 MB). It also reports peak memory and refresh metrics separately. No rounding before threshold comparison. All four numeric targets are separate from licensing, original asset approval, package size, keyboard/screen-reader/DPI/visual inspection and owner/independent review. Meeting numeric targets is not acceptance. Missing or malformed evidence cannot become a successful result. All output explicitly leaves framework_selected null, ui02_accepted false and operational_authority false. Do not commit private machine logs or local account data.

## Regression checks

    python -m pytest tests/test_dashboard_benchmark_evidence.py -q

The tests use artificial measurements, not real performance results. Windows GUI and benchmark remain NOT_MEASURED until actual operator evidence is collected. Do not start dependent UI-03 integration while its prerequisites are unmet.

### Exact Python version validation

Record a canonical numeric Python 3.12 patch version (for example, `3.12.16`) in the environment and both runs. Incomplete versions, wildcards, prerelease suffixes and noncanonical numbers are rejected even if all three declarations match. This verifies consistency of the declared version only, not the installed runtime. Nine additional synthetic regression instances cover invalid and valid matching versions; independent review and fresh exact-head CI remain required.

### Bounded-jitter resource protocol (v2)

Collector and evaluator now share the same timing bounds. The evaluator reports actual duration, maximum absolute jitter and minimum/maximum intervals. The CPU mean is weighted by observed interval length; memory summaries remain sample-based. A short diagnostic or incomplete envelope is never accepted as a complete measurement. Old strict-window arrays can still be parsed if they meet the new constraints, but keep previously recorded sessions as exploratory evidence and repeat all four modes with the same corrected collector for the final comparison. The numeric acceptance targets remain unchanged. No Windows measurement or independent review is implied by synthetic regression tests.

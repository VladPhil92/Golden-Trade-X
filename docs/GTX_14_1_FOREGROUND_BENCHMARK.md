# GTX 14.1 — Foreground campaign benchmark

## Prior snapshot evidence

PR #329, candidate 229a942f31ff8a8d3325c511d98783d9ea9a0f4e, [run 48867585768](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/48867585768), attempt 1: all five jobs succeeded. Values transcribed from job logs (raw / compact). ZIP artifacts are listed by the run; their internal SHA256SUMS have not been independently checked in this review.

| Slots | Wall ns raw / compact | CPU ns raw / compact | Peak traced bytes raw / compact | Job ID |
|---:|---:|---:|---:|---:|
| 1 | 2552554 / 1668165 | 2547022 / 1663110 | 1063482 / 1063267 | 150275004362 |
| 30 | 46337971 / 27158522 | 46330642 / 27151316 | 1409246 / 1100087 | 150275004372 |
| 60 | 58994060 / 35308765 | 58988393 / 35304147 | 1749553 / 1115223 | 150275004516 |
| 150 | 253135930 / 139033830 | 253116321 / 139020428 | 2794295 / 1196869 | 150275003906 |
| 300 | 401194016 / 221172766 | 401163881 / 221155134 | 4488230 / 1280530 | 150275004839 |

All five logged comparisons had exact report parity, complete synthetic coverage and 2N versus N verification calls. The raw reference is the same checkout, not a prior release. These are single snapshots, not full session measurements or RSS.

## New package

Run explicitly with `python -m tests.test_agent_native_mtf_foreground_benchmark --slots 30`. The separate hosted workflow covers 1, 30, 60, 150 and 300 slots, with a synthetic clock and no actual waiting or broker access. Uses real foreground loop, temporary files, fake MT5 and existing verification and reconciliation. It measures cumulative wall and CPU time including simulated capture, filesystem publication and recovery, but excludes initialization and independent final replay. No memory measurement claimed.

The expected runtime evidence verification count for N successful slots plus the elapsed step is N(N+3)/2, including 45,450 for 300 slots. Exact final original-byte replay parity, coverage, expected status progression and seven native fake reads per slot are mandatory. Normal pytest runs only one- and three-slot regressions.

The workflow retains report, exact commit and SHA256SUMS; verify all five results and integrity before interpreting measurements. Historical full-campaign timings are recorded below; hosted environments vary. No operational performance threshold, new authorization, live MT5 or change to acquisition is introduced. Base #329 post-merge checks, candidate CI, all five jobs and independent review must pass before integration.

Status: historical full-campaign baseline observed in hosted job logs; new instrumented candidate results NOT_PROVIDED.


## Historical full foreground baseline (PR #330)

Candidate bc2c0793acae552814a53561609096e88b7c0041,
[run 48873215490](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/48873215490),
five jobs successful on 2026-12-11. Transcribed from job logs; the
historical ZIP contents and SHA256SUMS were not independently revalidated.

| Slots | Wall ns | CPU ns | Verify calls | Job |
|---:|---:|---:|---:|---:|
| 1 | 8593739 | 6172742 | 2 | 150294968939 |
| 30 | 679993364 | 522817338 | 495 | 150294968923 |
| 60 | 1547184716 | 1369820021 | 1890 | 150294968875 |
| 150 | 12129334007 | 10847656985 | 11475 | 150294968479 |
| 300 | 29823115761 | 28038044713 | 45450 | 150294968895 |

Every historical result logged exact final report parity. These are
synthetic hosted observations, not real MT5, RAM or per-slot latency.

## Cost attribution extension (instrumentation schema 1)

The existing benchmark now wraps seven existing functions only during the
synthetic foreground loop: step, recovery, runtime read, evidence verify,
reconciliation, capture, and publication. Each reports call count,
cumulative and maximum wall/CPU nanoseconds. Timings are inclusive and
nested, therefore **not additive**; read excludes other file-access
paths, verify is not isolated cryptographic cost, publication includes
its own work. Instrumentation overhead is included. Initialization and
unpatched final original-byte replay stay outside measured foreground
time. The total input bytes passed to evidence verification must match
the independently replayed sum of artifact length times (N-slot+2).
Existing status, seven-frame, verification count and replay parity checks
remain mandatory. Exact phase call counts are checked where defined.
A maximum step exceeding the synthetic 60-second budget is reported,
not used to pass or fail actual market operation. No actual wait, RSS,
broker access or operational wall budget verification. No cache, runtime
modification, permission, or new acquisition. The existing five-scale
workflow is reused; results must be collected before claiming improvement.


## Temporal-boundary optimization

On the verified #359 base, the evidence verifier evaluates identical receipt
and cutoff inputs only once, retaining both evaluations when timestamps differ.
No cache or cross-artifact reuse; exact raw-byte verification, context parsing,
digest checks and chronological/freshness checks remain unchanged. Regressions
cover equal times, distinct times and stale transition with repinned false
freshness rejection. The synthetic matrix now runs the exact PR base and
candidate sequentially on the same runner, retaining both reports and commits,
paired summary and SHA256SUMS. The comparison requires identical final report
digest, artifact bytes, verification counts, verified input bytes, native reads,
counts and synthetic scope; timing differences are observations, not a pass
threshold. Manual workflow dispatch still runs only the selected commit.
One sequential pair per scale is not a statistically controlled speedup or
real MT5/RSS measurement. No operational acceptance or permission is granted.
Candidate results NOT_PROVIDED until CI, matrix, review and artifact audit.


## Full foreground Python allocation baseline

The existing snapshot benchmark traces terminal recovery only. The new
foreground memory companion runs the same synthetic campaign in a separate
Python process after the timing runs, with tracemalloc limited to the
foreground loop. Initialization and independent final replay are excluded.
Reports retain current and cumulative peak traced bytes, and bounded samples
at WAITING, quartiles, last retained slot and CAMPAIGN_ELAPSED. Samples include
the synthetic adapter's accumulated calls, benchmark instrumentation and
status/sample lists; they are not exclusive runtime allocation or RSS.
Tracing overhead is not included in the timing comparison. The tracer must
not already be active and is stopped on exceptions. Reconciliation digest,
artifact bytes, weighted verification bytes, N(N+3)/2, 7N and scope flags
must agree with the untraced campaign. The existing five-scale workflow
retains and hashes memory-report.json alongside timing evidence. Job timeout
is bounded at 30 minutes to allow the separate traced pass. No runtime
algorithm modification, leak finding, savings claim, new acquisition or
operational acceptance. Allocation baseline results NOT_PROVIDED.


## Runtime reference lifecycle and paired allocation comparison

The foreground loop now releases its own nonfinal outcome reference after
progress notification, status processing and bounded delay validation, before
sleep or the next step. The final outcome is still returned unchanged.
External callbacks may retain outcomes intentionally. No changes to locks,
artifact verification, checkpointing, timing policy or operational permissions.
Two weak-reference regressions exercise the real runtime with a synthetic
terminal, including callback retention. Existing interruption and early wake
tests remain. The five-scale workflow now traces the exact base and candidate
in separate sequential processes on the same runner, after untraced timing
runs; compares report identity, counts, verification bytes and scope, and
retains both memory reports and a paired summary under SHA256SUMS. Deltas may
be positive or negative; no artificial savings threshold. A single pair per
scale includes synthetic harness allocations and is not RSS, proof of a leak,
or a real MT5 measurement. Results NOT_PROVIDED pending candidate checks.


## Adaptive bounded file reading

The runtime starts regular-file reads with min(limit+1, 16 KiB), requesting
the remaining budget only when the first read fills that initial request.
The total requested bytes never exceed limit+1 for nonnegative budgets;
the existing final oversize check and invalid-path rejection remain.
No stat-derived size is trusted, no bytes are cached, and original digest,
receipt, chronology and aggregate budget checks remain unchanged. Tests cover
17 size/budget boundaries, three invalid-path cases (symlink creation may
be unavailable), and four deterministic file-growth cases at a full first
block. This does not guarantee atomic snapshots or protection against
uncooperative writers. The existing five-scale paired timing and allocation
workflow is triggered by runtime changes; compare both resource metrics
with unchanged reconciliation, counts, bytes and scope. Large files may
require an extra read and concatenation. No universal performance claim,
RSS or real MT5 measurement. Candidate results NOT_PROVIDED.

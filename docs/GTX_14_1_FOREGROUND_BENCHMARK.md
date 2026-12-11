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

The workflow retains report, exact commit and SHA256SUMS; verify all five results and integrity before interpreting measurements. No comparison to historical full-campaign timings is available; hosted environments vary. No operational performance threshold, new authorization, live MT5 or change to acquisition is introduced. Base #329 post-merge checks, candidate CI, all five jobs and independent review must pass before integration.

Status: candidate implementation; new benchmark results NOT_PROVIDED.

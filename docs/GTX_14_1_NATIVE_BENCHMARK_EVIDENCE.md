# GTX 14.1 — Native synthetic snapshot benchmark evidence

This package reuses the benchmark integrated by #327 and the verifier optimization in #328. It is a validation task within 14.1, not a new roadmap phase.

The dedicated GitHub Actions workflow runs only when its definition changes in a PR to main, or by explicit manual dispatch after integration. Five isolated hosted Ubuntu jobs cover 1, 30, 60, 150 and 300 slots, at most two concurrently. Each job uses the existing bounded subprocess benchmark. Normal CI is unchanged. No MT5, credentials, local capture, orders, training or new runtime authority.

## Evidence and acceptance

- All five scale jobs must succeed on the exact candidate head; the underlying comparison rejects missing coverage, divergent report hashes/counts or incorrect verification call counts.
- Each successful job retains JSON output, checkout commit and SHA256SUMS for 30 days. Verify both file hashes and the commit before interpretation; keep the originating run and attempt identifiers. Failed/incomplete jobs do not demonstrate acceptance.
- Compare raw and compact CPU/wall time and peak traced Python allocations within each job. The raw reference uses the same checkout, not the old release. Separate jobs are hosted on potentially different machines, so cross-scale timing trends are descriptive only.
- This is one synthetic terminal snapshot, not a full acquisition session. RSS, Windows/MT5 performance, actual data provenance, operational acceptance and economic validity remain unknown. Do not infer resource acceptance from the benchmark; no preregistered performance threshold is being added here.
- Base #328 post-merge CI, exact-head normal CI, the benchmark and independent code review must be successful before integrating this package. The existing 14.1 acceptance gates remain unchanged.

Status at package creation: results NOT_PROVIDED; no performance claim or authorization.

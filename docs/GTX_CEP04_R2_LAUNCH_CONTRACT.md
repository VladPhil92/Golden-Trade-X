# CEP-04 candidate: R2 offline launch/stop contract (16 Dec 2026)

Base f559c870a5d16dfcc4aba55d3cb465c3aa1bb3f1 (#369 integrated;
four push workflows successful). #370 remains a separate open draft.
Operational issue #302 / 14.1 stays DEFERRED.

The 08:15 attempt was rejected before CLI launch and visible RAM samples
fell below the approved minimum. The 08:25 campaign completed six slots
rather than interrupting after two; the resource monitor was interrupted
before its consolidated report. These are characterization findings, not
acceptance of R2 or an authorization to repeat acquisition.

This isolated candidate models the requested monitor lead, one launch
request, resource policy, time window, two-observation stop request,
exit/marker evidence, and fail-closed terminal outcomes. Input snapshots
are synthetic and caller supplied. The module has no CLI, clocks,
process control, network, file writes, MT5, or order/training interfaces.
It does not implement durable monitor persistence or a live launcher.
The thresholds are the existing approved R2 policy, not revised limits.

Run the synthetic suite only:
`python -m pytest -q tests/test_cep04_r2_launch_contract.py`

Before an actual launcher can be considered: review exact-head tests and
CI; independently specify durable incremental monitor journal,
triplet-to-count verification, bounded stop delivery and child exit,
no-retry semantics, explicit prospective plan and owner scope, and
test the actual Windows control path with synthetic processes. Preserve
the existing operator CLI and guard until an authorized separate change.
No new PR integration while the existing change queue is unresolved.
No new capture, training, orders, or acceptance of R0-R5 by this package.

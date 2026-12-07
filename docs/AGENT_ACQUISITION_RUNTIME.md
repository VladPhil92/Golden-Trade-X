# GTX 14.1 — Production Runtime & Continuous Data Acquisition

Per [Master Roadmap](GTX_MASTER_ROADMAP.md), absorb D1 and D3 as one
operator-run acquisition and preservation workflow. The existing D1
plan initializer, account binding, R1 collection, fixed schedule and
exclusive lock remain the sole acquisition engine. This wrapper
delegates run to D1 and adds explicit terminal-campaign catalog and
verification commands. No automatic launch, service, order, account
switch, external resources or active journal migration.

Use after the current standalone capture has finished and been
preserved, with reviewed code and a separate new campaign. Do not
run two collectors. The D1 lock only excludes cooperating writers.

1. Initialize the retained plan with the existing D1 CLI documented
   in [AGENT_CAPTURE_ORCHESTRATOR](AGENT_CAPTURE_ORCHESTRATOR.md).
2. Retain its exact plan SHA-256 independently.
3. Run in foreground with explicit DEMO identity and read-only consent:

    python -m scripts.agent_acquisition_runtime run --campaign CAMPAIGN --expected-plan-sha256 PLAN-SHA --login DEMO-LOGIN --terminal TERMINAL --acknowledge-read-only

4. Once D1 exits, inspect the terminal outcome; do not resume blocked
   or missed opening states automatically. Confirm ALL collectors have
   stopped (including standalone R1 processes), then publish separately:

    python -m scripts.agent_acquisition_runtime catalog --campaign CAMPAIGN --expected-plan-sha256 PLAN-SHA --destination NEW-CATALOG --acknowledge-collectors-stopped

5. Retain the printed exact catalog SHA-256; independently reproduce:

    python -m scripts.agent_acquisition_runtime verify --catalog NEW-CATALOG --expected-catalog-sha256 CATALOG-SHA

Catalog accepts terminal COMPLETE/BLOCKED/missed-opening campaigns
with initialized sessions. It refuses pending campaigns and existing
locks or destinations. Each session uses existing 11.1 snapshot and
verification; the plan, exact final checkpoints, per-session manifest
digests, slot counts and terminal state are retained. Check source
inventory again before publication; catalog.json is the final marker.
An incomplete output has no valid catalog: do not overwrite or delete
source evidence. Verify recomputes the bundle and per-session outcomes
against the original plan, rejects extra files and sequence gaps.
Separate session chains remain separate. No inferred observations,
deduplication across campaigns, or aggregate training sufficiency.
Recorded/missed/IPC/blocked and unconsumed slots are distinct.
A COMPLETE campaign may contain zero valid observations.

Offline cataloging is explicit, not performed during the daily
rollover; this avoids extra work in the next slot window. The operator
must retain the plan/catalog hashes independently; local hashes are not
source or timestamp attestation. If cataloging is interrupted abruptly,
the cooperative lock can remain; follow D1 recovery instructions.
No automatic recovery, no bypass of a blocked session.
The current standalone R1 and legacy pilot are not adopted by this
catalog; separate preservation remains required. Historical and
multi-campaign analytical joins belong to 14.2.

Six synthetic regression cases cover terminal gates and locking,
blocked preservation and re-verification, tampering, exact inventory,
exclusive output and explicit missing slot counts. Existing D1
rollover/restart tests remain required. Windows/MT5 DEMO end-to-end
closure, actual coverage, and evidence sufficiency are not verified
by this implementation. Do not use for execution of trades.

Next: GTX 14.2 — Real-Time & Historical Data Intelligence after
dependency review.

Maintenance: cross-session chronological verification rejects a successor
initialized before its predecessor closes, even if both journals pass
R1 verification independently. The catalog also requires the bundle
creation time to equal the catalog's local creation time. Neither check
constitutes independent timestamp attestation.

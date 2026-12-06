# Operational Resilience R5 — Operational Supervisor

One-shot operator-run local diagnostics, not an always-on watchdog or
process supervisor. Composes R2 health, R4 incidents and optional R3
backup verification. R1 remains the separate foreground collector.
The supervisor never starts/stops/restarts a process, edits a journal,
creates a backup, restores a bundle, connects to MT5 or places orders.
Backup verification uses a bounded private temporary copy as in R3.

One hash-verified journal snapshot is shared by health and incident
analysis. Matching checkpoint is required before combining evidence.
Host resource sampling precedes journal verification and optional backup
verification follows it; timestamps do not imply atomic host observation.
Missing/invalid evidence is explicit. Legacy schedules are not inferred.

Backup comparison is local: same checkpoint, verified earlier prefix
with lag in events, divergent checkpoint, ahead of the pinned snapshot
(uncompared), or unknown when journal verification failed. A verified
bundle is not authenticated provenance. Future backup time is flagged.
No backup provided is review required, not evidence of corruption.

Critical conditions generate STOP_AND_REVIEW advisory status (journal
unverified, protective state, rejected archives, blocked session, low
disk, invalid/divergent/future backup, inconsistent component checkpoint).
Other flags produce REVIEW_REQUIRED. No flags means only the observed
checks were consistent; not evidence of uninterrupted operation, actual
broker connectivity or permission to trade. Every report explicitly
denies automatic recovery, shutdown and financial authorization.

    python scripts/agent_operational_supervisor.py --db research-session.sqlite
    python scripts/agent_operational_supervisor.py --db research-session.sqlite --backup-bundle backup-001 --output supervision-001.json

Optional --pid checks presence only, not identity or responsiveness.
Output is exclusive. Use a separate verified copy after the current
collection ends. No new dependencies. Eleven integration tests cover
pinned snapshots, backup relations, protective status and missing data.

R5 depends on R1–R4. Review the dependency PRs before integrating this
branch; no deployment to an operator's workstation is implied.

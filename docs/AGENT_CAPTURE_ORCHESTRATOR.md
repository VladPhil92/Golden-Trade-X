# GTX D1 — Continuous Data Acquisition Orchestrator

Experimental, operator-run foreground coordination of 1–30 independent
BTCUSD R1 sessions. Each contains 96 fixed UTC quarter-hour slots.
D1 does not adopt or alter existing sessions, including the current pilot.
No trading, resource acquisition, service installation or background launch.

Create a new directory and exact-byte retained plan digest. Each daily
journal is initialized exclusively before its first slot and only after
the previous journal is verified COMPLETE. Each has its own hash chain
and R1 incident outcomes. Restart reconstructs each existing journal,
checks the original runtime configuration and schedule, rejects gaps in
the journal sequence and retains all recorded/missed/IPC/blocked counts.
A blocked R1 session stops the entire campaign. If a new day was not
initialized before its first slot, stop for review; no backdated opening
or replacement of missing evidence. Already initialized R1 sessions retain
their normal expired-slot semantics. A plan digest is not independent
attestation of journal history; retain daily checkpoints separately.

Use only after the current standalone R1 capture has finished. Keep MT5
open, explicit DEMO account and Python trading disabled; Windows awake.
Example from repository root (replace all placeholders):

    python -m scripts.agent_capture_orchestrator --directory NEW-CAMPAIGN init --config config/research/agent_runtime.example.json --start-utc FUTURE-EPOCH --days 30 --server SERVER --login DEMO_LOGIN --offset VERIFIED_OFFSET
    python -m scripts.agent_capture_orchestrator --directory NEW-CAMPAIGN status --expected-plan-sha256 RETAINED-DIGEST
    python -m scripts.agent_capture_orchestrator --directory NEW-CAMPAIGN run --expected-plan-sha256 RETAINED-DIGEST --login DEMO_LOGIN --terminal TERMINAL_EXE --acknowledge-read-only

Start within the next 24 hours at UTC quarter-hour plus ten seconds.
Run/status use the independently retained printed digest. One operator
and one collector per terminal. The exclusive operator.lock protects
cooperating D1 runners only; it does not stop standalone R1 processes.
After an abrupt process termination, the lock is deliberately retained.
Do not remove it until the operator independently confirms no collector
remains and reviews all journals/checkpoints. No automatic lock recovery.
A normal Ctrl+C releases the lock and permits explicit resume. Do not
edit the plan or journals; do not start a new campaign to bypass a block.

2,880 slots is a scheduling ceiling, not guaranteed observations.
The plan binds the declared offset, not independent broker clock truth.
No aggregation of training cohorts, data backfill, external source
attestation, profitability or statistical sufficiency. D2/D3 will address
supervision and cataloging. Synthetic tests do not validate Windows/MT5.

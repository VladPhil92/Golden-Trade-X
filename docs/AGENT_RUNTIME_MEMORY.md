# GTX-FIO — Phase 3A: Agent Runtime, Memory and Operational Governance

## Delivery scope

This change integrates the existing cognitive research and financial-control contracts into a one-shot, offline research process. It never connects to a broker, opens orders, changes existing positions, acquires resources or promotes models. The MQL5 execution EA and real-money interlocks are unchanged. Economic viability does not create a goal of independent self-preservation.

## New components

- scripts/agent_runtime.py: explicit CLI, strict configuration and cycle contracts, bounded inputs, cognitive evaluation, financial state control, owner stop, read-only status/history/summary.
- scripts/agent_memory.py: SQLite initialization, cycle and stop records, unique event identity, SHA-256 chain, monotonic event timestamps, append-only SQL triggers and optional external checkpoint verification.
- config/research/agent_runtime.example.json: illustrative, unapproved research policy; DEMO permission must remain false in this runtime.
- tests/test_agent_runtime.py: integrated regression tests, including concurrent idempotency and subprocess CLI.
- Drawdown threshold regression from PR #106 review: exact-boundary protection uses a conservative floating-point tolerance.

## Lifecycle and authority

The operator explicitly initializes a new local journal. Genesis pins agent ID, normalized clock and owner policy; cycles cannot supply replacement policies. Every cycle validates the prior journal chain inside a SQLite write transaction and reads the prior state before evaluating financial or cognitive data. A stop event requires no financial snapshot or fresh market data, even if the system clock has regressed. It persists across process restarts. Emergency and shutdown are latched; protective financial states are also latched. No reset command exists in this phase. Do not create a new journal to bypass a stop. Owner-approved recovery and externally managed lifecycle identity are future work.

In RESEARCH, the runtime evaluates supplied candidate distributions using referenced facts available at decision time and still valid at evaluation. Invalid or expired candidates are rejected independently; results are deterministically sorted by research utility. CAUTIOUS, HIBERNATION, CAPITAL_PRESERVATION, EMERGENCY_STOP and SHUTDOWN suppress candidate evaluation. Missing/stale financial data suppresses cognition. New cycle requests in a latched state may be recorded as rejected observations, not evaluated. Every outcome is NO_TRADE with order and resource acquisition permission false. Evidence-ready is deliberately false until independently trusted evidence attestation exists.

## Working, episodic and procedural memory

The cycle payload is bounded working memory: financial snapshot, facts and candidate distributions. Complete input and output are recorded atomically as episodic memory. Genesis policy is a procedural record. Semantic memory, verified outcomes and learning are not implemented. No real performance claim is derived from scenario inputs.

Events carry previous/event SHA-256 hashes. Identical IDs and payloads return historical records with current state, never re-evaluate; conflicting reuse is rejected. A historical record is not a current decision. Separate writers serialize through BEGIN IMMEDIATE. This is not broker risk reservation or account-level order idempotency. The entire chain is checked on each operation, suitable for bounded research, not high-frequency production.

Hash chaining and SQL triggers are tamper-evident against accidental corruption, not proof against an administrator who can rewrite the database and hashes. Use an operator-controlled local directory, OS permissions/ACLs, backups and externally retained checkpoints. Owner-only permissions are requested at POSIX creation; Windows ACLs are the operator's responsibility. Never place broker secrets, passwords or private keys in cycle payloads. The local CLI relies on OS access control, not remote authentication.

## Manual operation

Run from repository root with Python 3.12. Create a dedicated journal directory. Do not use the example policy for live trading.

    python scripts/agent_runtime.py --db data/agent-research.sqlite init --config config/research/agent_runtime.example.json
    python scripts/agent_runtime.py --db data/agent-research.sqlite cycle --event-id cycle-0001 --input cycle.json
    python scripts/agent_runtime.py --db data/agent-research.sqlite status
    python scripts/agent_runtime.py --db data/agent-research.sqlite summary
    python scripts/agent_runtime.py --db data/agent-research.sqlite history
    python scripts/agent_runtime.py --db data/agent-research.sqlite stop --event-id operator-stop-0001

Use --emergency on stop for emergency latch. This stops research evaluation in the new runtime; it does not close or alter positions in a separate MT5 terminal. For status verification, save the checkpoint object from a trusted earlier output to a separate protected file and pass status --checkpoint checkpoint.json. Missing/corrupt journals fail closed; never silently recreate. External checkpoints are required to detect rollback to an otherwise valid prefix.

Clock is UTC Unix seconds, host time for CLI. Broker-server timestamps require verified upstream normalization; never label raw server times UTC. Cycle IDs must be unique across kinds. Input shape is defined in run_cycle and demonstrated in tests. Run the synthetic smoke tests:

    python -m pytest tests/test_agent_runtime.py tests/test_agent_cognition.py tests/test_agent_foundations.py -q

Subprocess test generates time-relative synthetic inputs and exercises init, cycle, stop, summary. No market data download or trade. Status/summary are local JSON reports, not hosted dashboard. Last cycle is historical and cannot override current state.

## Remaining hard gates

1. Authenticated broker/macro/news adapters, actual GOLD/BTC quote export, source/evidence attestation.
2. EMA comparison with frozen IS/OOS, fees, session/news policy and risk; quantify censored evidence and uncertainty.
3. Persistent semantic memory, reconciled actual DEMO outcomes, calibrated probabilities and champion/challenger review. No automatic promotion.
4. Verified accounting ledger and cash flow adjustments, independent owner authentication and authorized recovery, external checkpoints, retention and concurrent recovery tests.
5. Atomic account-scoped portfolio risk reservation before broker submission, partial fills, timeout and restart reconciliation. This phase does not solve that critical earlier gate.
6. Only after necessary gates, separately authorized DEMO execution path, deterministic risk validation and owner suspension. Production approval is separate from code merge.

No scheduled process, remote infrastructure, market-data subscription, real or DEMO trading was launched. Every cycle is explicitly invoked; no background agent is installed. CI proves software checks only, not financial performance.

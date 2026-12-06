# Phase 6E.2 — Atomic Risk Reservation (research-only)

This is an isolated simulated nominal-risk ledger, not an MT5 risk manager
replacement. Use a new SQLite file. Never point it at agent-memory.sqlite.
It reuses the append-only Journal and its BEGIN IMMEDIATE transaction:
the latest state is read and the limit checks and resulting event are
committed under one writer lock. Full semantic verification now runs inside
that same transaction before idempotence and after append, before commit. Different cooperating processes must use
the same exact ledger path and immutable policy. Separate files, broker
positions, other EAs and manual trades are not coordinated.

The MQL5 RiskManager still has separate global-variable read/write
operations and does not use this ledger. Live atomic reservation,
cross-terminal coordination and broker reconciliation remain unresolved.

All limits are explicit operator-provided integers in basis points of a
fixed hypothetical reference capital. No conversion to actual account
currency, equity, margin or loss cap. Gross reservations do not offset
opposite directions. Per-position, per-symbol, total and concurrent-count
limits apply. A rejected reservation consumes its identity so retries
cannot accidentally turn it into a new reservation. No strategy can change
the policy; initialize a separate research experiment if needed.
Maximum 128 distinct reservation identities per ledger; no pruning or
automatic rollover. A bounded state history favors auditability over
throughput. Each command is a local operator action, never a trading signal.

Transitions:
- RESERVE: HELD or REJECTED, based only on current simulated limits.
- MARK_UNCERTAIN: HELD to UNCERTAIN, retains entire nominal reservation.
- CANCEL_HELD: HELD to RELEASED, only a simulated cancellation before
  ambiguity. This does not assert a broker order was never sent.
- RESOLVE_SIMULATED: UNCERTAIN to RELEASED with an operator-declared
  simulated evidence identifier. Not authenticated broker evidence.
- HALT: irreversibly blocks new reservations in this research ledger,
  but permits outstanding simulated transitions and status reads.

No automatic time expiry, no automatic retry of rejected requests and no
actual execution. Same event ID and same input returns the historical
result; conflicting input under that ID fails. A returned historical HELD
event is not current admission. Read status for an as-of checkpoint.
Hash-chain verification and deterministic semantic replay detect
inconsistencies, not a privileged writer who can replace the entire DB.
Crash before commit rolls back; after commit, retry retrieves the existing
event. Lock timeouts fail without authorization. Use one local filesystem
with reliable SQLite locking, not a shared/network/sync directory.
Concurrent tests use independent connections in threads, not broker calls.
All writers must use this module; the generic Journal interface and direct
SQL writes are outside the cooperating-writer contract. Scope IDs and symbol
keys are research labels, not authenticated account or instrument identities.

Example config (hypothetical limits, not trading advice):
```json
{"model":"SIMULATED_ATOMIC_RISK_LEDGER_V1","scope_id":"synthetic-session",
 "limits":{"risk_per_position_bps":50,"max_symbol_risk_bps":50,
 "max_portfolio_risk_bps":100,"max_concurrent_positions":3}}
```

Example request:
```json
{"operation":"RESERVE","reservation_id":"synthetic-001","symbol":"BTCUSD","risk_bps":50}
```

    python scripts/agent_risk_reservation.py --db research-reservations.sqlite init --config limits.json
    python scripts/agent_risk_reservation.py --db research-reservations.sqlite apply --event-id trial-001 --request request.json
    python scripts/agent_risk_reservation.py --db research-reservations.sqlite status

No MT5 dependency, no active capture access, no journal permission changes,
no automatic promotion or resource acquisition. A genuine future execution
integration would require broker-authenticated reconciliation, a single
authoritative reservation domain, account-specific exposure and margin
checks, explicit operator approval and integration tests. Do not use this
simulated ledger as an execution gate or proof of available capital.

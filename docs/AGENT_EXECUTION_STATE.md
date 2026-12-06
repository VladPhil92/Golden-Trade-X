# Phase 6E.4 — Execution State Machine (offline rehearsal)

New separate SQLite ledger; never point at the active candle journal or the
standalone reservation database. No MT5 imports, actual order requests,
automatic retries, trading permissions or actual financial reservations.
All evidence is synthetic/operator-declared. No broker authorization.

The lifecycle and the Phase 6E.2 risk state are committed in the same
BEGIN IMMEDIATE journal transaction. Semantic replay runs before idempotence
and after append. A simulated PREPARE holds nominal risk or records rejection;
RECORD_ATTEMPT marks the sole hypothetical attempt and moves the reservation
to UNCERTAIN. There is no send function. Receipts describe cumulative fills
in integer millionths of a lot and canonical uint64 order tickets. UNKNOWN
does not assert new fills. PLACED, PARTIAL, FILLED, REJECTED and CANCELED do
not release risk. Repeated evidence IDs, ticket reassignment, decreasing
fills and more than eight receipts per intent are rejected. Same event ID
and payload retrieves historical output only. No automatic expiry.

CANCEL_PREPARED releases only an unattempted synthetic intent.
RESOLVE_SYNTHETIC releases a modeled attempted reservation after explicit
operator-declared synthetic resolution; it is not evidence of real closure.
HALT blocks new preparations and attempts, but allows observations and
simulated resolution. No automatic reset. 128 distinct intent maximum.

The read-only reconcile command reuses Phase 6E.3 on the exact combined
journal checkpoint. Explicit bindings must match recorded ticket, side and
requested volume. Observed opening volume must agree with cumulative
synthetic receipt volume. Reconciliation does not change the lifecycle or
release reservations. Unknown ticket cannot be inferred from symbol.
The adapter supports the existing normalized hedging schema only.

Config example:
```json
{"model":"SIMULATED_EXECUTION_LIFECYCLE_V1","risk_config":{
"model":"SIMULATED_ATOMIC_RISK_LEDGER_V1","scope_id":"synthetic-session",
"limits":{"risk_per_position_bps":50,"max_symbol_risk_bps":50,
"max_portfolio_risk_bps":100,"max_concurrent_positions":2}}}
```
Example PREPARE request (hypothetical only):
```json
{"operation":"PREPARE","intent_id":"case-1","symbol":"BTCUSD","side":"BUY",
"requested_units":20000,"risk_bps":50}
```

    python scripts/agent_execution_state.py --db rehearsal.sqlite init --config config.json
    python scripts/agent_execution_state.py --db rehearsal.sqlite apply --event-id e1 --request request.json
    python scripts/agent_execution_state.py --db rehearsal.sqlite status
    python scripts/agent_execution_state.py --db rehearsal.sqlite reconcile --snapshot normalized.json --output review.json

The CLI is intentionally manual and bounded. This is not a persistent live
order outbox, authenticated execution history, actual margin calculation,
or an integration of the MQL5 risk manager. Do not attach it to a broker.
A future supervised DEMO protocol requires independently authenticated data,
explicit human authorization, reviewed execution safeguards and tests.

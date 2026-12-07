# GTX 13.9 — Capital Preservation Engine

Per the [Master Roadmap](GTX_MASTER_ROADMAP.md), this is a synthetic
integration of the existing control evaluator, atomic reservation
transition and 13.4 margin screen, not a new broker-facing risk engine.
It does not ingest live account balances, alter risk settings or
access the active capture. Use a NEW dedicated SQLite journal.

The immutable schema is documented by the example
[config](../config/research/agent_capital_preservation.example.json).
All values are hypothetical, in integer cents of one declared currency.
Initial capital is fixed; nominal reservation bps refer to that amount.
Current-equity checks conservatively retain per-position, symbol and
portfolio limits as equity falls. Existing exposure in this isolated
model is exclusively the sum of held/uncertain reservation notionals;
it is not a reconciliation of external positions. Financial inputs are
operator-declared synthetic snapshots, with freshness checks; peak
equity cannot decline. Do not treat a snapshot as authenticated.
The control evaluator uses reported net P&L and costs exactly once.

ASSESS supplies financial (observed_at UTC seconds, period_days,
equity_cents, net_trading_pnl_cents, infrastructure_cost_cents,
operating_reserve_cents). RESERVE adds reservation_id, symbol,
risk_bps and notional_cents to that same request. No actual sizing
or leverage adjustment: compare existing and proposed exposure using
13.4's four unchanged synthetic collateral scenarios. Existing hard
breaches latch preservation. Proposed breaches reject the reservation
without modifying held exposure. A rejected proposal at the composite
margin gate does not consume a reservation ID; event IDs remain
idempotent. Caution or invalid/stale evidence prevents admissions.

STOP and EMERGENCY are operator commands (normal monotonic event
clock required); MARK_UNCERTAIN keeps the full nominal risk and
notional. No release, expiry, reset or risk change is implemented.
A latched state is persistent and requires operator review; do not
start a replacement journal to circumvent it. Actual reconciliation
and authorized recovery belong to GTX 14.4–14.7. No claim that synthetic
risk bps correspond to a real stop-loss, margin or fill.
The journal verifies the hash chain and recomputes every transition
inside the inherited SQLite writer transaction; one dedicated ledger,
512 total events, 128 reservation identities. No cross-process broker
or cross-journal coordination. Repeated event IDs return historical
results, not permission.

    python -m scripts.agent_capital_preservation --db NEW-synthetic.sqlite init --config config/research/agent_capital_preservation.example.json
    python -m scripts.agent_capital_preservation --db NEW-synthetic.sqlite apply --event-id unique-event --request synthetic-request.json
    python -m scripts.agent_capital_preservation --db NEW-synthetic.sqlite status

    python -m pytest tests/test_agent_capital_preservation.py -q

Six synthetic regression tests cover concurrent writers, loss latch,
restart, high-water tracking and shrinking equity, proposed stress and
staleness, uncertain reservations and shutdown, wrong journals and
semantic tampering. No new dependencies. Real portfolio identity,
13.2–13.6 empirical evidence and 13.8 economic/strategy-conditioned
validation remain outstanding; this layer does not claim joint
portfolio validation. Full CI required.

Next: GTX 13.10 — Portfolio Stress Validation.

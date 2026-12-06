# Phase 6E.3 — Order reconciliation

Offline diagnostic for the Phase 6E.2 simulated risk ledger. No account access,
order submission, release of reservations, or changes to SQLite.

Supply a normalized JSON snapshot with schema=1, scope_id, ledger_checkpoint
(seq and event_hash), observed_at (declared UTC integer seconds, not before
the ledger event), account_mode=HEDGING, source_type=SYNTHETIC or
OPERATOR_NORMALIZED, coverage_complete_declared (boolean), and four arrays:

- bindings: reservation_id, order_ticket, side, requested_units.
- orders: ticket, symbol, side, requested_units, remaining_units, state.
- deals: ticket, order_ticket, position_id, symbol, side, entry, volume_units.
- positions: identifier, ticket, symbol, side, volume_units.

Units are integer millionths of a lot (20000 = 0.02 lots); conversion from
broker volume and volume step remains unverified. All ticket/identifier
values are canonical positive uint64 decimal strings. Position identifier
and mutable position ticket are separate. Exact uppercase research symbol
keys and BUY/SELL sides. Order states are OPEN/PARTIAL/FILLED/CANCELED/REJECTED;
deal entry IN/OUT/INOUT/OUT_BY. These are normalized research records, not a
direct MetaTrader export schema. Only explicit one-to-one bindings to active
simulated reservations are accepted. No inference from symbol or price.
All supplied observations belong to the caller-declared scope, not an
authenticated broker account. Netting is unsupported.

The diagnostic checks identity, requested and remaining volumes, opening
fills, current positions, duplicate position claims and external or
unmatched records. Other orders/deals sharing a position require review;
the tool does not reconstruct close/reversal histories or infer a closed
position from its absence. Even a complete declared snapshot and
consistent fields do not authorize releasing risk or sending orders.
Every active nominal reservation remains unchanged. Report is bound to
the exact ledger checkpoint and input SHA-256, not guaranteed current.

    python scripts/agent_order_reconciliation.py --db research-reservations.sqlite --snapshot normalized.json --output reconciliation.json

Use a new output filename. Snapshot <=4 MiB and each row array <=10000.
Tests use synthetic records. No broker importer, actual account identity,
history completeness, market profitability or live execution integration.
The existing MQL5 order manager and its retry behavior are separate.

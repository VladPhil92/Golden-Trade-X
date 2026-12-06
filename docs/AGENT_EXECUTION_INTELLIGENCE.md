# GTX 9.11 — Execution Intelligence (synthetic rehearsal)

Operator-run, offline execution drills. Reuses the pure transition function
from the existing isolated execution lifecycle and nominal risk ledger, plus
the normalized hedging reconciler. It does not connect to MetaTrader,
read live accounts, invoke the existing DEMO preflight, send or modify orders,
or update any SQLite ledger. The decision and experience reports from
9.9/9.10 cannot confer execution authority. This is not a broker adapter.

## Input and arithmetic

The request is a strict JSON object (schema 1, source_type SYNTHETIC) with
account, contract, intent and the existing risk_config. All monetary amounts
are integer cents in a single hypothetical currency, all prices integer ticks,
all volume integer normalized units. These units are NOT broker lots. Use
a declared linear contract only; no FX conversions, tiered margin, exchange
specification or actual margin attestation. Example (entirely hypothetical):

    {
      "schema": 1, "source_type": "SYNTHETIC",
      "account": {"equity_cents": 1000000, "free_margin_cents": 500000},
      "contract": {"symbol": "BTCUSD", "tick_value_cents_per_unit": 2,
        "margin_cents_per_unit": 1000, "roundtrip_cost_cents_per_unit": 5,
        "min_units": 5, "max_units": 100, "step_units": 5},
      "intent": {"intent_id": "test-intent", "symbol": "BTCUSD", "side": "BUY",
        "requested_units": 20, "entry_ticks": 1000, "stop_ticks": 950,
        "adverse_gap_ticks": 10},
      "risk_config": {"model": "SIMULATED_ATOMIC_RISK_LEDGER_V1",
        "scope_id": "synthetic", "limits": {"risk_per_position_bps": 50,
        "max_symbol_risk_bps": 50, "max_portfolio_risk_bps": 100,
        "max_concurrent_positions": 2}}
    }

Reject incorrect side/stop geometry, non-grid volume, invalid bounds,
unexpected fields, noninteger amounts, incompatible symbols or non-synthetic
source. Compute loss per unit as (absolute stop distance + declared adverse
gap) times tick value plus declared round-trip cost. Multiply by requested
units and round nominal basis-point risk upward. Standalone margin equals
units times declared margin per unit. Calculate the largest grid volume
permitted by the declared risk cap, standalone margin and contract ceiling;
zero if below minimum. This is arithmetic, not a sizing recommendation.
The declared gap is not a maximum loss bound. No automatic resizing:
reject the entire rehearsal if requested risk or margin exceeds its cap.

## Five isolated drills

Each starts independently at empty simulated genesis. Prepare and reserve
the nominal risk using the existing lifecycle transition; record a single
synthetic attempt and receipt except in the halt-before-attempt case.

- FULL_FILL: complete declared receipt and consistent normalized hedging
  records; retain risk, halt, no real reconciliation.
- PARTIAL_FILL: grid-aligned partial receipt (not applicable for a single
  volume step), retain full reserved risk and flag nonterminal order.
- UNKNOWN_RECEIPT: no asserted fill or ticket, retain risk and flag lack
  of binding. Do not retry.
- REJECTED: explicit synthetic rejection, retain attempted risk pending
  review, no automatic release or retry.
- HALT_BEFORE_ATTEMPT: halt and cancel unattempted prepared intent; release
  only its simulated held reservation.

The reconciliation adapter constructs expressly synthetic order, deal and
position records with an ephemeral state digest as checkpoint; it does
not assert that actual broker history is complete or authentic. Report
per-transition state hashes, final intent, retained nominal risk and
normalized reconciliation findings. No persistent reservation, actual
trade fill, account equity update or P&L. The five independent drills do
not simulate concurrent portfolio exposures or market liquidity. There
is no automatic release after an attempt, even with consistent fields.

## Usage

    python -m scripts.agent_execution_intelligence --request synthetic-request.json --output execution-drills.json

Input <=16 KiB, exclusive new JSON output. Deterministic request and report
digests. No extra dependencies, background process, active capture changes,
broker access, real risk reservation or orders. A later DEMO stage would
require independent source/clock verification, prospective and official
OOS evidence, current account risk checks and explicit execution authority.

    python -m pytest tests/test_agent_execution_intelligence.py -q

Eleven synthetic cases cover arithmetic, rounded risk, volume/stop validation,
margin/risk rejections, full/partial/unknown/rejected receipts, halt,
single-step applicability, source restrictions and exclusive output.
Next: 9.12 Institutional Command Center, unified read-only presentation
of verified research evidence and rehearsal status, without changing authority.

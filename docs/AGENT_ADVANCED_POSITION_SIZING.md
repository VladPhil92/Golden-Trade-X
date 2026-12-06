# GTX 13.3 — Advanced Position Sizing

Offline synthetic batch sizing under the reconstructed GTX 13.2
dynamic allocation. This is not a broker position recommendation,
an order, an account reservation or a live risk calculation.

## Evidence and request

Supply original retained 13.1 matrix request, 13.2 allocation request
and both exact request byte SHA-256 values, plus the original verified
asset bundles. Reconstruct the allocation report and require its
retained canonical report_sha256. Block sizing when the allocation
comparison is insufficient. Select one explicit scheduled interval
from its decision ledger and verify the ledger digest; no selection
of an interval based on its outcome is performed by the engine.

The retained schema-1 sizing request contains source_type SYNTHETIC,
allocation_report_sha256, target_start_utc (M15 grid), equity_cents,
currency (three uppercase ASCII letters), limits, existing, candidates.
All monetary amounts are integer cents in the same declared synthetic
currency; no FX conversion or broker specifications are authenticated.

Limits contains position_risk_bps, symbol_risk_bps, portfolio_risk_bps
(positive integers ordered from position to symbol to portfolio,
at most 10000). Existing must cover every allocation symbol, each
with notional_cents and stress_risk_cents (nonnegative integers).
These are operator assumptions, not verified positions. Candidates
contains one to eight distinct symbols from that inventory, each with:

- symbol, entry_ticks, stop_ticks (positive; stop strictly below entry).
- tick_value_cents_per_unit (constant positive linear tick value).
- min_units, max_units, step_units, requested_max_units (positive).
  Min and max must be on a zero-anchored volume grid.
- base_cost_cents_per_unit, stress_cost_cents_per_unit and
  stress_gap_ticks (nonnegative; stress cost at least base cost).

The linear model defines entry notional per volume quantum as entry
ticks times tick value. Base stop loss per quantum is stop distance
times tick value plus declared round-trip cost. Stress loss adds
declared adverse exit gap ticks and uses declared stress cost.
This is not a guaranteed stop fill or maximum possible loss.

## Constraints and batch arithmetic

Convert the dynamic weight decision to per-asset notional caps,
rounding down to cents; round the cash reserve up. Gross notional
cannot exceed the sum of sleeves or equity minus reserve. Existing
notional and stress risk consume these budgets. If any existing
sleeve, gross exposure, symbol or total stress-risk limit is already
breached, block all additions; do not claim to close or resize
existing positions.

Process candidates in lexical symbol order, independent of request
ordering and subsequent outcomes. For each candidate calculate seven
integer volume ceilings: requested volume, instrument maximum,
position risk, remaining symbol risk, remaining portfolio risk,
remaining asset sleeve and remaining gross exposure. Use the
minimum and round down to the volume grid; if below instrument
minimum, size is zero. Reserve only synthetic stress loss and
notional in the batch, then process the next symbol. Cash fallback
from 13.2 gives zero new exposure. No short positions or leverage.
Report limiting constraints, base and stress loss, remaining
unallocated reference equity, complete ledger and digest.

Lexical ordering is an explicit deterministic experimental choice,
not priority optimization. No costs or risk parameters are inferred
from returns. The allocation's historical evaluation gate is an
offline research prerequisite, not a prospective approval.
No margin, actual lot conversion, execution or economic superiority.
Losses may exceed the supplied stress scenario.

## Usage

    python -m scripts.agent_advanced_position_sizing --matrix-request multi-asset.json --expected-matrix-request-sha256 RETAINED-MATRIX --allocation-request allocation.json --expected-allocation-request-sha256 RETAINED-ALLOCATION --asset BTCUSD evidence-btc --asset GOLD evidence-gold --request sizing.json --expected-request-sha256 RETAINED-SIZING --output sizing-research.json

Use actual retained artifacts and synthetic account assumptions.
Exclusive JSON outside evidence bundles, max 2 MiB, inherited
matrix and allocation reconstruction limits. No new packages.
Do not run expensive reconstruction on an active capture host.

    python -m pytest tests/test_agent_advanced_position_sizing.py -q

Six regression cases cover integer grid and shared risk, cash and
existing breaches, stress sensitivity, input validation, scored
decision binding using a synthetic matrix adapter, actual preserved
insufficient evidence and exclusive export. Full CI required.

Next: GTX 13.4 Leverage & Margin Intelligence.

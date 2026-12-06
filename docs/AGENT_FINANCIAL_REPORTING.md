# Phase 7C.2 — Offline Financial Reporting

Builds a consolidated report from the six original replay inputs. Calls the
existing bounded sampled-equity engine, which checks provenance hashes,
replays quotes and performs fixed nominal portfolio admissions. It does
not consume unverified result summaries or synthesize trades from candles.

Closed admitted positions only: net expectancy, profit factor, realized
payoff ratio, win/loss/flat counts, median, range, summed R and separate
symbol/strategy results. Undefined denominators are null, not infinity.
Reconciles closed audit events and nominal changes with the underlying
admission and aggregates simultaneous exits before measuring closed
drawdown. No actual account currency or cash P&L inferred from R.

Separate sampled liquidation path: valid/unknown samples, threshold
breaches, observed drawdown, and unresolved exposure. Missing values are
not filled. Retain unresolved reservation and null final index. No exposure
does not represent an achieved zero return. A known closed balance after
missing marks does not prove a complete equity path. Initial reference
index is 100; fixed nominal risk uses initial capital, not compounding.

Reports configured spread limit, per-side slippage, commission and financing
assumptions and nominal target/stop ratio. Net R already incorporates modeled
costs; no double deduction. Actual fills, broker charges, margin, continuous
drawdown extrema, calibration and out-of-sample profitability are unverified.
The cost stress engine in 7C.1 is separate; no automatic strategy promotion.

    python scripts/agent_financial_reporting.py --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --limits limits.json --equity equity.json --output financial-001.json

Output is exclusive. Use offline replay inputs, not the active journal.
No new dependencies; nine added regression cases including real synthetic
replay, unresolved exposures, no trades, same-time exits and tampering.

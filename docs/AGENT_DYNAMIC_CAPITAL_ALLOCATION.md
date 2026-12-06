# GTX 13.2 — Dynamic Capital Allocation

Offline rolling price exposure research on the exact original GTX 13.1
matrix. Reconstruct 13.1 from the original request and individually
verified preservation bundles, then check the retained canonical
matrix report digest. No automatic portfolio allocation, real capital
or order authority.

## Request and fixed policy

Retain a schema-1 JSON allocation request containing exactly
matrix_report_sha256 (canonical report body digest), training_cutoff_utc
(M15 grid), minimum_cash_bps (0–10000), maximum_asset_bps (1–10000).
Retain the request's exact byte digest separately. These constraints
are operator-supplied research assumptions, not recommended allocations.
The original matrix must satisfy its own sample floor.

Start the historical evaluation 24 hours after the initial cutoff.
Schedule every M15 interval within the remaining window, including
missing outcomes. At each target interval start minus 900 seconds,
use only common returns ending and archived by that decision cutoff,
with start at or after the cutoff minus seven days. Require at least
100 returns spanning three days, including for the initial history.
Use population standard deviation of log returns. If any asset
volatility is below 0.000001, or history is insufficient, the dynamic
policy is all cash. No extrapolation or artificial returns.

Distribute the available risky budget in proportion to inverse
volatility, capping each asset at the requested maximum and
redistributing remaining budget among uncapped assets. Any residual
remains cash. The equal-weight baseline uses identical caps and
cash reserve, but does not require the rolling history gate.
Both are long-only, unlevered exposure proxies. No correlation
estimate is used at this stage. The policy is fixed; rolling estimates
may use earlier evaluation observations only after recorded availability.
The one-interval lag prevents using the target start price to choose
its weights. This is not a guarantee that those prices can be traded.

## Evaluation

Construct the complete decision ledger before matching target outcomes.
For matched common returns only, convert asset log returns to simple
returns and compute weighted price return proxies; cash earns zero.
No compounding, gap bridging, missing-outcome imputation, currency
conversion, spreads, costs, slippage, financing, turnover or account
balance simulation. Compare both policies on identical opportunities.
Report matched fraction, missing outcomes, weight availability and
decision/return ledger digests. Publish descriptive mean, population
standard deviation and worst matched return only if initial history
passes its sample floors and at least 100 matched evaluation returns
span seven days with at least one matched dynamic decision. Coverage
is disclosed but no minimum coverage fraction is imposed; common-case
selection and market closures may bias comparisons. No Sharpe
annualization, economic profitability or significance claims.

## Usage

    python -m scripts.agent_dynamic_capital_allocation --matrix-request multi-asset.json --expected-matrix-request-sha256 RETAINED-MATRIX-REQUEST --asset BTCUSD evidence-btc --asset GOLD evidence-gold --request allocation.json --expected-request-sha256 RETAINED-ALLOCATION-REQUEST --output allocation-research.json

Use actual retained artifacts. Exclusive JSON outside evidence bundles,
max 16 MiB; inherited matrix and journal bounds. No new dependency.
Do not run reconstruction on an active capture host.

    python -m pytest tests/test_agent_dynamic_capital_allocation.py -q

Six synthetic cases cover concentration and cash, rolling evaluation,
future-data isolation, missing and degenerate samples, reconstruction
of insufficient preserved matrix, exact digest and exclusive output.
Full CI required. Next: GTX 13.3 Advanced Position Sizing.

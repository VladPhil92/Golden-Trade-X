# GTX-QRL 8B.7 — Adversarial Market Simulator

Reuses original shadow candidate replay, cost scenarios and nominal
portfolio admission. Verify original input hashes before generating
counterfactual paths. Each scenario replays identical original candidate
decisions; no strategy is re-evaluated on a shocked candle history.

Six cases: BASE, 10x spread, -5% price level, +5% price level, quote
outage, and combined -5% price level/3x spread/severe costs. All quote
changes apply to an explicitly declared half-open interval in broker
seconds, maximum one day. Combined cost policy applies globally.
The return to the original price at the end is an intentional shock
boundary, not a forecast. Price shocks scale mid and spread; pure spread
widening preserves mid. No interpolated quotes, invented timestamps,
clipped invalid prices or inferred fills. Quote outages may prevent entry
or censor an existing simulated position. The scenario report preserves
the number of affected, modified and removed quotes and hashes the
derived unique-tick representation without claiming broker provenance.

Per strategy, separately apply identical nominal limits for each case.
Compare common resolved outcomes with baseline and explicitly count
changed statuses and lost/gained resolution. No exposure and censored
positions have unknown final index; do not report a worst final index
across incomplete cases. Closed-only drawdown, not liquidation equity.
Scenario severity is a deliberate hypothetical choice, not estimated
market probabilities or observed charges.

Example plan (replace the bounds with your replay window):
    {"schema":1,"shock_start":1802,"shock_end":1804}

    python -m scripts.agent_adversarial_market --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --limits limits.json --plan stress-plan.json --output adversarial-001.json

Exclusive output, original 8B.4 byte/row limits, 30 million conservative
candidate/tick work bound including the baseline verification and all six cases. Eight synthetic regression
cases. No additional dependencies, scheduler, journal write, broker
connection, real profit claim, production approval or orders. The active
local research collector is not modified. This is conditional execution
stress, not end-to-end adaptation to synthetic markets.

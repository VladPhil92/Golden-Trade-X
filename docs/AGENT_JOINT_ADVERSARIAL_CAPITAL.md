# GTX-QRL 8B.9B — Joint Adversarial Capital Stress

Read-only integration of merged 8B.7, 8B.8 and 8B.9A. Four imported
shadow strategies, two to six explicit fixed nominal risk profiles and
eight fixed stress cases (64–192 independent portfolio simulations).
The cases are BASE, MODERATE_COST, SEVERE_COST, SPREAD_WIDEN_10X,
PRICE_DOWN_5PCT, PRICE_UP_5PCT, QUOTE_OUTAGE, COMBINED_DOWN_COST.
The last applies the inherited down shock, 3x spread and severe global
costs. This is not a full quote-path/cost factorial or a parameter search.
Original signals and snapshots do not change. Shock interval is half-open
in broker seconds and at most one day; all supplied symbols are affected
during that interval.

The original input hashes are checked by shadow replay. Derived paths
and canonical policies receive separate hashes and per-symbol affected,
changed, removed and retained quote counts. Each scenario reuses one
isolated outcome per archived opportunity across capital profiles.
Compare matched isolated outcomes, admissions and resolved returns
against same-risk BASE and compare risk profiles against the reference
within each scenario. Keep closed and sampled liquidation drawdowns
separate; preserve missing marks, censored exposures and no-exposure
results as unknown, not zeros. Gross reserved bps-hours, exposure
fraction and simultaneous-close batch streaks reuse 8B.8; efficiency is
index points per reserved percent-hour, not account ROI or margin.
Outage outcomes inherit replay gap and mark freshness tolerances; no
continuous quote availability or guaranteed fills are asserted.

Example plan (illustrative, only for compatible limits/window):
    {"schema":1,"capital":{"schema":1,"risk_profiles_bps":[10,25,50],"review_drawdown_bps":20,"max_mark_age_seconds":5},"shock":{"schema":1,"shock_start":1807,"shock_end":1813}}

    python -m scripts.agent_joint_adversarial_capital --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --limits limits.json --plan adversarial-capital-plan.json --output adversarial-capital-001.json

Input and window bounds: 32 MiB per input, 5,000 unique observations,
250,000 unique ticks, seven days; conservative global budgets of
30 million replay visits, 20 million sample/position visits and 30
million tick-index visits. These bounds are not hard runtime/memory
guarantees and can reject otherwise valid large campaigns. Exclusive
JSON output. Synthetic regression checks reconcile BASE to 8B.8 and
cost-only cases to 8B.9A, and exercise outages, spread rejection, price
shock, hashes, work bounds and no exposure.

No broker access, changes to local capture, live orders, margin model,
compounding, scenario probabilities, risk-of-ruin estimates, automatic
selection, official OOS certification or actual profitability claim.
Future research: preregistered ensemble comparison on chronological
training/holdout evidence, not optimization against this stress suite.

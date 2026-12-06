# GTX-QRL 8B.8 — Capital Efficiency Engine

Read-only nominal risk sensitivity using the same provenance-checked
shadow replay, portfolio admission, financial report and sampled
liquidation-value engines. Replay once; simulate each of the four
original shadow strategies independently over two to six explicit
risk-per-position profiles. Portfolio/symbol caps, concurrency, closed
drawdown breaker and original execution policy remain fixed. Include
the reference risk. Profiles are strictly ascending unique integer bps.

The report distinguishes closed returns from sampled liquidation
drawdown, unresolved exposure, incomplete price marks and no exposure.
Integrate gross nominal reserved basis-point-hours, mean reserved bps
over the entire replay window and fraction of time exposed. Same-time
entries/exits have zero elapsed duration between them. Censored positions
stay reserved to window end. Index change per reserved percent-hour
is descriptive, not actual ROI, annualized return or margin efficiency.
Count consecutive negative simultaneous-close batches without imposing
an artificial order on same-millisecond exits. Compare admissions and
shared closed trades against the original risk profile; identical
opportunity net R must not change solely with nominal sizing.

Example plan, only with compatible reference limits:
    {"schema":1,"risk_profiles_bps":[10,25,50],"review_drawdown_bps":20,"max_mark_age_seconds":5}

    python -m scripts.agent_capital_efficiency --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --limits limits.json --plan capital-plan.json --output capital-001.json

Exclusive JSON output. Seven-day sampled window; inherited 32 MiB
inputs, 5,000 observations, 250,000 ticks; 30 million conservative
replay visits and 20 million conservative sample/position visits.
Eight synthetic cases. These are initial research budgets, not
performance guarantees. No compounding, broker margin/lot sizing,
liquidation model, risk-of-ruin probability or optimal allocation.
No actual P&L, live activity, promotion, journal writes or broker
connection. Compare separately under adverse scenarios in later work;
this module does not silently combine or optimize stress parameters.

Audit hardening: 30 million conservative tick-index visits across all profiles and arms.

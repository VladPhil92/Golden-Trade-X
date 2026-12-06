# GTX-QRL 8B.9A — Joint Capital/Cost Stress

Independent follow-up to the adverse-scenario comparison proposed in 8B.8,
built on consolidated 8B.4 main while PRs #147–#150 remain unmerged.
Crosses the existing BASE, MODERATE and SEVERE hypothetical execution-cost
policies with two to six explicit nominal risk profiles and all four original
shadow arms. The other portfolio limits remain fixed. No search, ranking,
or selection is performed. Example (only with compatible reference limits):

    {"schema":1,"risk_profiles_bps":[10,25,50],"review_drawdown_bps":20,"max_mark_age_seconds":5}

    python -m scripts.agent_joint_capital_stress --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --limits limits.json --plan joint-plan.json --output joint-001.json

Original provenance is verified by the existing cost-resilience engine;
derived costs have explicit policy hashes. Each scenario is replayed once,
then the same isolated outcomes are independently admitted per strategy and
risk profile. Closed returns and sampled liquidation drawdown are reconciled.
Comparisons use the same risk's base case, distinguish shared admissions and
matched closed trades, and preserve missing or censored values. A lowest
final index is unavailable if any scenario has no measured final index.
Observed sampled drawdown extrema may be partial and are explicitly labeled.
No exposure, incomplete marks, unresolved exposure and circuit breakers are
separate diagnostics.

Bounded initial research scope: 32 MiB per input, 5,000 unique observations,
250,000 unique ticks, seven-day sampled window, 30 million conservative
replay visits and 20 million sample/position visits. These bounds are not
hard memory/time guarantees. Exclusive JSON output. Synthetic regression
tests do not establish market performance. No order, MT5 connection,
SQLite writes, changes to local collection, resource acquisition, automatic
promotion or real-money authority.

This subphase crosses costs with nominal capital only: quote paths are
unchanged. After #149 and #150 are integrated and validated, 8B.9B should
reuse their quote shocks, outage semantics and risk-time accounting in a
joint matrix with a global work budget. Neither stage estimates scenario
probabilities, broker margin, real account P&L, risk of ruin, or profitability.
No official OOS claim. Keep the current local capture unchanged.

Audit hardening: reuse the 8B.8 valuation and plan contract; preserve the
8B.9A output schema and add a 30 million global tick-index visit budget.

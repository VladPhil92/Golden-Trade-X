# GTX-QRL 8B.11 — Portfolio Allocation Research

Offline gross fixed-nominal risk comparison across all four imported
shadow strategies and up to four symbols. Reference uses the existing
shared portfolio risk limits. One to four operator-specified allocation
profiles can only tighten maximum simultaneous reserved bps by symbol
and by strategy. Zero caps disable a sleeve. Every symbol and strategy
must appear in the plan. Per-position risk, overall caps, concurrency and
closed drawdown breaker are unchanged. The inherited deterministic
identity ordering governs same-time admissions; no outcome-based ranking,
netting, correlation credit, or broker margin model.

Recompute isolated outcomes from original provenance-checked inputs,
then independently replay each profile. Compare shared admissions,
closed outcomes and final index when known. Report gross reserved
basis-point-hours by symbol and strategy, peak and terminal reservations,
and risk-time concentration (HHI). Unknown/censored positions remain
reserved to window end. No-exposure HHI and final return are undefined.
Pairwise Pearson diagnostics use same decision timestamps and matched
evaluable net R per opportunity, including valid no-signal zeros.
Require at least 30 matched pairs, seven-day span and 80% matched coverage;
constant series produce no coefficient. Coverage is conditional on imported
common opportunities, not expected market slots. Pairwise dependence is
not asset-return covariance or a permission to reduce risk.

Example for a two-symbol dataset and compatible limits:
    {"schema":1,"profiles":[{"name":"BALANCED_CAPS","symbol_caps_bps":{"BTCUSD":50,"GOLD":50},"strategy_caps_bps":{"TREND_CONTINUATION_V1":50,"RANGE_BREAKOUT_V1":50,"MEAN_REVERSION_V1":50,"LIQUIDITY_SWEEP_V1":50}}]}

    python -m scripts.agent_portfolio_allocation --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --limits limits.json --plan allocation-plan.json --output allocation-001.json

This phase is independent of pending ensemble integration; combined
ensemble and multi-asset allocation is subsequent research. No optimizer,
risk recommendations, actual P&L, marked equity, execution, automatic
promotion, live broker connection, or local capture changes.
Input 32 MiB, 5,000 observations, 250,000 ticks, 30 million replay visits.
Exclusive JSON output. Synthetic regression tests exercise cap precedence,
censored exposure, reconciliation, correlation and source integrity.

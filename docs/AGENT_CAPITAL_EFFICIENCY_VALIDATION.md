# GTX 10.8 — Capital Efficiency Validation

Offline descriptive capital sensitivity of the frozen 9.7 scenario policy.
Use the original selection request, pinned journal copy, observations,
bid/ask ticks, replay policy and provenance. Recompute selection and reuse
the exact validated replay groups. Insufficient matched evidence produces
a null comparison. No retrospective strategy reselection.

Compare the conditional policy, marginal policy, four fixed strategies
and deliberate abstention on the original common-complete matched
holdout opportunities. Reuse the 9.8 moderate-cost, severe-cost and
triple-spread-plus-severe-cost transformations and original quote replay.
Each arm is replayed once per stress and shared across policy/risk cells.
No synthetic gap filling. A missing or censored stressed execution
suppresses complete-path metrics even if the nominal admission rejected
that trade; partial closed results and reserved risk remain visible.
A known no-signal or abstention is distinct from missing evidence.
All comparisons remain conditional on the baseline common-complete set.

## Capital contract

Provide an explicit JSON capital plan with exactly schema (1), limits,
risk_profiles_bps (2–6 sorted unique positive integers including the
reference risk), and review_floor_index (integer 1–99). Limits use the
existing portfolio contract: risk_per_position_bps,
max_portfolio_risk_bps, max_symbol_risk_bps, max_concurrent_positions,
max_closed_drawdown_bps. All profiles must satisfy those same caps.
No default or recommended risk profile is selected.

The existing portfolio admission engine uses fixed nominal initial
capital risk, starting reference balance 100, chronological entries
before exits at identical timestamps, gross reservations, symbol and
portfolio caps, concurrency and a latched closed drawdown breaker.
Risk remains reserved for censored admitted trades. No compounding,
netting, actual lot sizing, leverage, margin or liquidation model.
Loss can exceed nominal reservation. Use the same modeled interval from
the first matched decision to the last scenario horizon (clipped to
original replay window) for every cell. Report closed trade statistics,
profit factor when defined, realized closed balance, drawdown,
reserved-risk hours, exposure fraction, return per reserved percent-hour
and recovery times. Known cash-only paths have index 100 but no
risk-time efficiency or profit factor. A missing path is not cash.

Daily diagnostics use UTC calendar buckets of closed balance changes
divided by initial capital 100, including partial boundary days and
zero closed changes on days without modeled closes. These are closed-only
changes on matched opportunities, not actual daily portfolio returns.
Report unannualized Sharpe-like and Sortino-like ratios with zero
reference rate/target only for complete modeled paths of at least
20 calendar days and nonzero denominator. The total return to closed
drawdown ratio is nonannualized, not Calmar. Recovery measures time
between first observed closed balance below a peak and subsequent
closed recovery, not intratrade equity. Floor breach is a deterministic
observed closed-balance diagnostic; no risk-of-ruin probability is
estimated. Absence of breach on incomplete paths remains unknown.
No statistical or prospective economic validation, actual P&L or
optimal risk selection.

## Usage

    python -m scripts.agent_capital_efficiency_validation --db research-copy.sqlite --plan selection-plan.json --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --capital-plan capital-plan.json --output capital-validation.json

Stable verified journal copy only. Inherited byte/row bounds, aggregate
60 million conservative quote visits, 366 UTC calendar days, six risk
profiles, 16 MiB output, exclusive new JSON. No runtime/memory guarantee.
No new dependencies, broker access, journal mutation or orders.

    python -m pytest tests/test_agent_capital_efficiency_validation.py -q

Six synthetic tests cover original replay binding, fixed policies,
cash, censored exposure, calendar diagnostics, risk plan and insufficient
evidence. CI must validate before integration.

Next: 10.9 Prospective DEMO Validation, initially a protocol and evidence
registration/reconciliation workflow, not permission to execute trades.

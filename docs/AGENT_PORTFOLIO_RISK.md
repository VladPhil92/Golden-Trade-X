# Phase 6A — Portfolio risk admission replay

Offline simulation of concurrent opportunities from the existing strict
strategy_shadow_replay engine. It does not access MT5, change the local
journal, modify MQL5 RiskManager or place orders. It does not resolve the
existing live risk reservation concurrency problem.

Use authentic shadow candidate CSV, bid/ask history, replay policy and
provenance. The current candle-only session does not supply these inputs.
The strict replay validates input hashes, identities and quote chronology.

The operator must supply all five limits in a JSON object. Example only,
not a recommendation or production policy:
```json
{"risk_per_position_bps":50,"max_portfolio_risk_bps":100,
 "max_symbol_risk_bps":50,"max_concurrent_positions":3,
 "max_closed_drawdown_bps":100}
```
Nominal reserves are integer basis points of initial reference capital
(100 bps = 1%). Gross reserves are summed, no offset for opposite directions
or assumed correlations. Fixed initial capital sizing is not dynamic equity
sizing. Each modeled entry has a deterministic identity order. All same-ms
entries are considered before same-ms exits; no benefit from an exit not
yet observed. Admission uses only current simulated reserves and latched
closed-result drawdown, never the future outcome or profitability ranking.
No entry is invented for missing quotes or rejected opportunities.

When a position closes, its modeled net R (already cost-adjusted) changes
the closed-result reference balance index (initial 100) by net R times
nominal bps divided by 100. Simultaneous closures are aggregated for
drawdown. Breaching the specified closed peak-to-trough limit latches a
simulation-only block on subsequent entries; it does not force-close
existing positions. Loss may exceed nominal stop-distance reserve. The
drawdown metric ignores intratrade mark-to-market changes, margin calls,
cash flows and actual account equity. Actual account returns are not
estimated. Censored admitted positions stay reserved through the end of
the replay, and the final reference balance is null. The closed-only
subtotal is separately disclosed. The reserve is not a guaranteed loss cap.

    python scripts/agent_portfolio_risk.py --observations shadow.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --limits portfolio-limits.json --output portfolio-report.json

Use a new output filename. Report includes limit and provenance hashes,
admission/closure audit, exposure peaks, rejected and censored counts,
closed-result drawdown and explicitly false authorization flags. Inputs
are limited to 128 MiB each and 20,000 parsed observations; these limits do
not guarantee a runtime or memory bound in the inherited tick parser.
Synthetic regression tests do not establish market performance.

Next work: mark-to-market risk with synchronized quotes and stale-price
guards, scenario stress across correlated instruments, contract-specific
margin/volume and account currency accounting, prospective validation,
and separate atomic broker risk reservation/reconciliation. No execution
authorization or automatic parameter promotion.

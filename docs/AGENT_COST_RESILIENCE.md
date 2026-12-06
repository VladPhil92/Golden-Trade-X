# Phase 5D–5E — Shadow replay cost sensitivity

Optional offline cost stress report using the existing strategy_shadow_replay
engine and its strict observation/tick CSV and provenance contracts. Does not
connect to MT5, read the running SQLite journal, place orders, alter policies
or train a model. The current 24-hour capture contains candle observations,
not the shadow candidate CSV and bid/ask tick history needed for this replay.

Run with a genuine broker-clock-aligned shadow export, tick export and
predeclared base policy/provenance, not invented quotes:

    python scripts/agent_cost_resilience.py --observations shadow.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --output cost-resilience.json

The three fixed scenarios are:
- BASE: exact original policy.
- MODERATE: slippage 1.5 times base plus 1 basis point per side; commission and financing 1.5 times base.
- SEVERE: slippage 2 times base plus 2 basis points per side; commission and financing 2 times base.

Observed spread and all other policy fields are unchanged. These are hypothetical
stress assumptions, not measured XM charges. Derived policies and their
provenance hashes are explicit and do not assert new independent source
attestations. The original input hashes must pass the existing replay checks.
The replay uses actual bid/ask data supplied by the operator, with all existing
gap/entry/window guards. Upstream completeness, clock and actual fills remain
unverified. Entry slippage changes stop/target geometry; sensitivity is not
necessarily monotonic. Exit classification follows the existing simulator,
including its priority of stop/target over expiry at a sampled quote.

Net expectancy is the arithmetic mean of already cost-adjusted R outcomes,
not a prospective EV estimate or a model-derived probability. All-resolved
and matched-across-all-three-scenarios metrics are separate. The matched
population excludes any opportunity unresolved in any scenario; all status
counts and base-resolved opportunities missing in stress are retained. This
reduces denominator mismatch but does not eliminate selection bias. No-signal
windows are not losses, and censored positions are not assigned zero P&L.
No aggregate portfolio return or drawdown is claimed. No trade or risk policy
is promoted even if all scenarios show positive descriptive expectancy.

Tests use synthetic inputs, including the existing replay itself. Next steps:
capture genuine shadow candidates and broker quotes, independently attest
timestamps and cost assumptions, add spread/latency stress and actual
portfolio constraints, predeclare frozen OOS windows and compare alternatives
with dependency-aware uncertainty. No automatic execution or resource access.

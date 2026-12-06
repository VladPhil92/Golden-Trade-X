# GTX-QRL 8B.4 — Comparative Backtesting

Uses the original provenance-checked MQL5 shadow candidate CSV and bid/ask
ticks, same fixed replay policy and nominal risk limits for every arm.
Four imported strategies (trend continuation, breakout, mean reversion,
liquidity sweep), two explicitly offline reference controls (fast/slow
mean direction and deterministic hash direction). Not an EMA EA parity
test, an adaptive FIO execution test or a claim of superiority over bots.
No shadow telemetry is invented from candle archives. The controls reuse
only the causal observation snapshot, not future returns. Hash control
is fixed, not a randomization/significance test.

Two distinct comparisons per symbol: all-arm common opportunities with
valid deliberate no-signals scored as zero, and pairwise both-traded,
resolved comparisons. Invalid snapshots, out-of-window/boundary
opportunities, missing executions and censored outcomes are not zeros.
Exclusion reason counts can overlap. Pairwise populations differ; do not
rank models by unmatched means. Common rows preserve pairing for later
statistical work. No significance or OOS certification.

Each arm is also simulated independently across supplied symbols with
the same initial nominal reference index and risk limits using the
existing portfolio admission engine. A no-exposure final index is
reported as null. Censored admissions retain reservations and null final
index. Closed-only drawdown is not liquidation drawdown. No market
impact, account margin, actual fills or monetary P&L. No automatic
selection, adaptation, promotion or execution.

    python -m scripts.agent_comparative_backtesting --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --limits limits.json --output comparative-001.json

Exclusive output, 32 MiB per input, 5,000 unique observations, 250,000
unique ticks and conservative 30 million candidate/tick scan work budget.
These are initial research limits, not hard memory/time guarantees.
Seven synthetic regression tests. Use original verified offline inputs
after collection, not the running journal or terminal. Next: statistical
validation of paired outcomes with chronological separation and dependence
awareness. Actual financial advantage remains untested.

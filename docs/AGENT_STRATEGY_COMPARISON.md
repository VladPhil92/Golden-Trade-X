# Phase 5B — Archived strategy comparison

Optional offline reader for the journal created by the operator's MT5 capture
sessions. Reads the existing hash-verified archive and reproduces perception
via the semantic reader. No DB migration, capture process changes, MT5 access,
network request, fitting, execution or trading authorization.

The four fixed research rules are ported from StrategyOrchestrator.mqh:
TREND_CONTINUATION_V1, RANGE_BREAKOUT_V1, MEAN_REVERSION_V1, LIQUIDITY_SWEEP_V1.
WORLD_MODEL_CONTINUATION_V1 is the original descriptive continuation hypothesis.
The four ports use the original 31-bar context, prior-only ATR/means/range and
fixed thresholds; the offline reader additionally requires a contiguous M15
window. Python tests verify both directions and representative guards; exact
cross-language floating-point parity is not yet certified. No new parameters
are tuned. The baseline is evaluated only on the same eligible windows.

For each server/symbol/offset, repeated latest closed M15 bars are deduplicated.
An observation must have been archived before the next full future M15 bar
starts. The future candle direction is resolved only using a later valid
archive with matching source and offset, received after target close.
Conflicting OHLC, missing targets, flat outcomes, invalid windows and late
archives remain distinct. No retroactive order intent is claimed; the strategy
rules are evaluated retrospectively from originally archived observations.

Outputs include signals, no-signal counts, resolved outcomes, descriptive
directional accuracy, and paired counts against the original baseline when both
signaled on the same resolved windows. Different strategies may select different
populations; do not rank raw accuracy as if the denominators were comparable.
No signal is not a loss. The target is open-to-close direction, not a fill or
account return. No spread, slippage, commission, financing or portfolio
exposure is modeled. No statistical promotion gate is passed.

Run after the current capture session, from a compatible project directory:

    python scripts/agent_strategy_comparison.py --db agent-memory.sqlite --output strategy-comparison-001.json

Use a new output path. The CLI verifies the journal and does not alter its
events. The result is bounded exploratory evidence, not a deployable strategy.

For actual cost-aware evaluation, reuse the existing
scripts/strategy_shadow_replay.py with genuine shadow observations and bid/ask
tick history, explicit policy/provenance and a predeclared validation window.
Do not manufacture quotes from OHLC bars. Future work: shared MQL5/Python
parity fixtures, broker tick capture, clock provenance, cost stress, portfolio
simulation, purged out-of-sample tests and human-approved promotion.

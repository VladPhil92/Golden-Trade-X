# Phase 2A — Independent multi-strategy shadow research

Status: implemented research candidate, automated validation pending. **No order execution, no capital-real authorization, no evidence of profitability.**

## Scope and activation

The existing GoldenTradeX.mq5 execution EA, presets, production interlocks, fingerprints, and Setup A behavior are unchanged. The new implementation extends GoldenTradeXOpportunityShadow.mq5 (the separate research-only expert), so Phase 1 and its official baseline can remain frozen independently.

Use the experimental preset config/research/GoldenTradeX_XM_GOLD_BTC_MultiStrategy_Shadow.set on the shadow expert, with GOLD and BTCUSD symbol names confirmed at XM. Run one instance per account/magic on M15. InpEnableOpportunityShadow and InpEnableIndependentStrategies must both be true, and telemetry enabled. The new switch defaults to false and prior presets remain unchanged. This expert never sends an order.

## Candidate definitions (v1, fixed hypotheses)

All prices used to identify a candidate are from closed bars. Index 0 of the internal array is the just-closed signal bar. The prior 30 closes determine SMA30; the prior 10 determine SMA10. Prior range uses 20 bars and ATR uses the arithmetic mean of 14 prior true ranges (not Wilder ATR). The signal bar is excluded from those context estimates.

| Strategy | BUY rule (SELL mirrored) |
| --- | --- |
| TREND_CONTINUATION_V1 | SMA10 minus SMA30 >= 0.25 prior ATR; previous low touches or falls below SMA10; signal closes above prior candle high and SMA10 with body >= 0.2 ATR. |
| RANGE_BREAKOUT_V1 | Close above prior 20-bar high by > 0.1 ATR, positive body >= 0.3 ATR. |
| MEAN_REVERSION_V1 | Absolute trend <= 0.2 ATR; prior range >= 2 ATR; previous close in lower 20% of range; bullish body >= 0.1 ATR, close rises but remains below midpoint. |
| LIQUIDITY_SWEEP_V1 | Signal low breaks prior range low by > 0.1 ATR, bullish close inside range; reject two-sided sweeps. |

These are independent research observations, not probability estimates. They do not use the confluence threshold, Setup A cross or its ranking. A signal is not an executable opportunity: session, news, slippage, costs, risk and exit policy have not been applied to these new candidates. Multiple strategies may emit different directions on one symbol; preserve them for independent analysis rather than inventing a winner.

## Telemetry

The Common Files CSV GoldenTradeX_strategy_shadow_v1_<account>_<magic>_<year>.csv is separate from existing opportunity CSVs. Each scheduled scan produces four observations per symbol, even on missing data or no signal. Columns include schema, broker server/account, magic, symbol, timeframe, decision bar, actual observed time, signal bar, strategy ID, direction (+1/-1/0), data validity, quote validity, reason, reference OHLC context and quote. Timestamps are broker-server epoch seconds as returned by MT5; do not combine brokers without timestamp normalization.

Data is invalid if the symbol's current bar is not synchronized to the scan bucket, closed history is missing/invalid or the latest closed bar is stale. Quote is valid only when positive, non-crossed and timestamped during the current bucket no more than 60 seconds before observation. Raw direction is retained even with invalid quote, but it must not be counted as executable. No fill, SL, TP, estimated net R or P&L is fabricated.

Use (Server, Account, Magic, Symbol, Timeframe, DecisionBar, Strategy) as logical observation identity. The existing timer is once per bucket in a running process; restarts may produce repeated identities, which must be deduplicated before any analysis. Startup mid-bar may observe quotes later than bar open; use ObservedAt and QuoteTime, not a fictitious opening fill. Missing observations or file-write errors invalidate completeness claims. The closed-bar history may span older session gaps; only the immediate prior bar is checked for staleness.

## Verification

TestStrategyOrchestrator.mq5 is mandatory in the Windows verification manifest. It checks both directions for all four candidates, direction/volatility buffer guards, two-sided sweep rejection, unavailable history, time ordering, invalid OHLC and exclusion of the signal candle from prior context. Existing Setup A tests remain in the suite. CI success is necessary but not proof of quantitative edge.

## Next development (Phase 2B)

- Implement a strict observation importer with duplicate/conflict checks and provenance manifests.
- Freeze separate research policies and replay candidates with real broker ticks, spread, commission, slippage, explicit exits and time horizon. Apply risk/market/session guards before hypothetical fill.
- Evaluate each candidate independently per symbol using rolling IS and frozen OOS; compare against unchanged Setup A. Correct for multiple testing, costs and dependence.
- Develop a calibrated net-expectancy ranker only after evidence exists. A new execution path, if ever approved, must reuse hard risk guards and atomic account-level risk reservation; Phase 1 risk concurrency and baseline validation remain open.
- Keep actual order execution unchanged until explicit review and successful gates.

This is Phase 2A, not a production multi-strategy EA or a completed official campaign.

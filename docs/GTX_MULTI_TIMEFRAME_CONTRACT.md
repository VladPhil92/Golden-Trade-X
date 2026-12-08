# GTX — Multi-Timeframe Intelligence & Decision Contract (proposed)

Owner request, 8 December 2026. Scope: M1, M5, M15, M30, H1, H4, D1.
This is an explicit additional requirement within 14.1–14.3 and their
downstream validation dependencies, not a new phase or a claim of implementation.
Preserve the existing M15 benchmark and all owner authorization boundaries.

## Audit at fb4eb67

| Component | Current implementation / limitation |
|---|---|
| agent_perception.py | TIMEFRAMES = M15, H1, H4; alignment combines M15 with H1/H4 |
| agent_mt5_capture.py | Iterates that exact registry; MT5 closed bars from position 1 |
| agent_capture_session.py | PERIOD=900, slot attribution and offset constraints coupled to existing M15 campaign |
| agent_scenario_intelligence.py | PERIOD=900, HORIZON_BARS=4, M15 origin and label; fixed one-hour scenario |
| agent_causal_data_intelligence.py | M15 horizon keys; causal label witnesses must be generalized |
| agent_historical_training_dataset.py | Uses existing scenario horizon count and alignment |
| agent_integrated_economic_replay.py | M15 reference index and boundary geometry |
| GoldenTradeX.mq5 / SignalEngine.mqh | Configurable EA timeframe default M15, H4 filter; not evidence of independent seven-frame decisions |

Existing predictive 100-origin test and economic four-origin rehearsal
validate the existing contract only. Do not relabel any previous result as
multiframe. Cadence, candle period, forecast horizon, holding duration and
execution trigger are different parameters. M1 bars are not tick-level order-book
evidence; realistic execution still requires timestamped bid/ask.

## Target profile and initial research grid

| Frame | Nominal period (seconds) | Initial candidate forecast horizon (four bars) | Research use |
|---|---:|---|---|
| M1 | 60 | 4 minutes | short-horizon hypothesis and tactical timing |
| M5 | 300 | 20 minutes | short-horizon confirmation |
| M15 | 900 | 1 hour | existing reference and challenger |
| M30 | 1800 | 2 hours | intraday structure |
| H1 | 3600 | 4 hours | intraday direction and regime |
| H4 | 14400 | 16 nominal hours | broader regime and independent hypothesis |
| D1 | 86400 nominal | four eligible broker daily bars | structural context and independent hypothesis |

Four bars is a proposed preregistered starting grid, not a universal optimum
or forced holding period. Actual broker sessions, holidays, weekends, DST and
bar alignment must be explicit; D1 is not necessarily exactly 86400 UTC
seconds between observed boundaries. Do not manufacture closed bars in gaps.
All frames must be able to form independent candidates, abstain, and provide
context to other frames. A higher-frame trend is evidence, not an automatic veto
or seven independent votes on overlapping market observations.

## Ordered engineering packages

1. **14.1 — Data profile and acquisition.** Introduce a versioned frame
   registry and explicit capture profile separate from legacy V1. Preserve
   existing active campaigns, journal semantics, byte limits and digest identity.
   Obtain broker-native closed candles at each frame, exact source/account,
   broker grid and clock, archive timestamp, availability, gaps and history
   completeness. Fast-frame decisions require a suitable prospective capture
   cadence, not 15-minute polling followed by backdating hypothetical origins.
   Separate historical backfill from prospective observations. Define bounded
   fetches, resource measurements, restart and deduplication; no silent
   second collector. Only operator-approved migration after preservation.
2. **14.2 — Causal multiframe dataset.** Bind timeframe, grid/calendar,
   origin, as-of cutoff, forecast and label horizon to versioned row identity.
   As-of join only completed and actually available higher-frame bars; isolate
   absent/stale/conflicting frames and distinguish retrospective from
   contemporaneous evidence. Explicit horizon closure and label-availability
   timestamps; purge/embargo by overlapping time intervals, not row count.
   Preserve legacy serialized bytes/digests and retain original timestamps.
3. **14.3 — Multiframe decision/replay.** Train/evaluate per horizon with
   the existing minimum requirements or justified preregistered stricter ones;
   no pooling merely to reach a sample floor. Compare independent candidates,
   uncertainty and calibrated predictive metrics; benchmark conditional,
   marginal, simple rules, abstention and official EA where applicable.
   Versioned decision and economic contracts must bind frame, horizon,
   model/policy, account/symbol and cost policy. Match identical opportunities
   within a horizon; compare across horizons over common chronological
   portfolio windows, not raw cumulative R or nominal win rate alone.
   Model spread, fees, slippage, financing, session gaps, missed entries,
   duration and exposure. Missing quotes remain unknown. Evaluate directional
   conflict and stale context with explicit reason codes and NO_TRADE;
   do not assume every frame must agree. Use a frozen common selection policy.
4. **14.4–14.6 — Independent risk and execution.** Bind frame and expiry to
   one intent; prevent duplicated exposure from overlapping candidates and
   symbols, include outstanding reservations and open positions, use owner
   policy independent of model; apply only after required prior gates. Frame
   selection must not change risk limits or authorization. No broker order
   implementation or live deployment in this design.
5. **14.9 / 15.3 / 15.4 — Validation.** Prospective preregistration,
   time-blocked walk-forward and untouched holdout, calibration, net economics,
   correlated candidate and aggregate portfolio stress, baseline EA, observed
   runtime costs, and explicit no-trade behavior. No empirical claims from
   synthetic tests. Rare D1 outcomes may require substantially longer evidence
   windows; no shrinking existing gates or inventing missing observations.

## Acceptance matrix before calling the engine multi-timeframe

- All seven native frame contracts validated; unknown frames, open candles,
  mixed clock/account, duplicate/conflicting bars rejected or quarantined.
- Legacy M15/H1/H4 V1 capture and report fixtures remain byte-reproducible.
- Per-frame origin and label provenance verified; stale/missing frame has
  explicit impact, no future close or backfilled receipt treated as known.
- Boundary regressions: nonzero phase, session gap, D1 holiday/DST,
  partial frame, restart, out-of-order timestamps and overlapping horizons.
- At least one original-evidence synthetic test per frame with positive,
  missing/late/conflicting cases; multi-horizon signed campaign identity,
  deterministic replay, same-policy costs and aggregate no-double-counting.
- Independent evaluation with sample floors and chronology appropriate to
  each horizon, resource observations and official EA comparison; no
  automatic extrapolation from M15 or four-origin economics.
- Shadow decisions recorded before outcomes; risk and execution gates
  remain independent and fail closed. G1/G2 review required for integration;
  explicit G3 authorization and subsequent gates required for orders.
  
## Migration decision

Proceed first with an isolated frame registry / versioned input contract and
compatibility tests, then capture adapter, causal dataset and decision/replay.
Keep the existing M15 validation line progressing in parallel where independent.
No phase extension beyond 15.10. This document proposes acceptance obligations;
it does not approve any profile, increase collection frequency, request broker
credentials, change capital limits or authorize orders.

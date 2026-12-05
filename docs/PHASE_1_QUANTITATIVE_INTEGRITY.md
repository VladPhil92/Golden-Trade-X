# Phase 1 — Quantitative integrity and controlled development

Status: engineering candidate; official quantitative validation pending. No release, broker execution or real-money authorization.

## Delivered in this change

- The exploratory ML pipeline requires a valid entry and exit timestamp; it no longer uses future exit time as an entry feature.
- Outcome-dependent features use only positions closed strictly before the candidate's entry, including overlapping trades; equal-second closes are excluded because event order is unknown.
- Correct streak direction transitions. Keep feature names and the 15-column interface unchanged, but **retrain all old models** because feature semantics changed.
- Split by entry time, group equal entry timestamps, and purge unresolved training labels at the test boundary. Never pass the held-out set into model.fit.
- Report Brier score and actual train/test/purged counts. A Brier score measures probabilistic error; it does not establish calibration or profitability.
- Deduplicate the automatic CSV glob. Use a single canonical ledger/timezone per experiment; cross-account duplicates and clock synchronization still require upstream controls.
- Regression tests: missing timestamps, invalid chronology, loss-to-win streak transition, overlap and equal-second handling, input row order, and purged splits.

## Remaining Phase 1 gates (not complete)

1. **Risk correctness**: implement account-scoped atomic risk reservation, before order submission, with reconciliation on confirmed execution, rejection, timeout and restart. Test two concurrent chart instances, partial fills and orphan reservations. Preserve broker-side confirmation and existing Initial R semantics. Do not enable multi-instance portfolio execution merely by toggling the existing cap.
2. **Data provenance**: capture exact DEMO broker/company/server, symbol specifications, time zone, account currency/leverage, MT5 build, real ticks, and cost assumptions. Resolve duplicate positions using account/server/position identifier; reject incompatible clocks and incomplete ledgers.
3. **Campaign preflight**: create reviewed immutable contracts from the templates (do not simply change approved flags), verify canonical economic-calendar coverage for each fold, and freeze a build SHA, presets and selection/promotion policies before observing OOS outcomes. Follow existing pre_campaign_readiness and official campaign workflow.
4. **Baseline campaign**: run the existing rolling IS → frozen OOS Strategy Tester pipeline separately for GOLD and BTCUSD; retain raw reports, normalized results, registry, reproducibility metadata and cost stress. Run fixed-window DEMO only after the appropriate gates.
5. **ML validation**: use event-time feature snapshots and independent rolling/purged folds; fit calibration only on a separate calibration segment, compare against logistic regression and no-ML baselines; track Brier score, calibration, net expectancy and uncertainty. A CSV of executed trades cannot establish counterfactual outcomes of rejected signals.

## Phase 2 — Multi-strategy research specification

Maintain the existing EMA crossover as an unchanged control. New candidates should be disabled by default and have distinct strategy identifiers, independent presets and deterministic unit tests.

| Candidate | Hypothesis | Invalidation |
| --- | --- | --- |
| Trend continuation | A directional impulse after a closed-bar pullback has positive net expectancy | Failure of directional structure or expiry |
| Breakout | A closed-bar range break with adequate liquidity has positive net expectancy | Re-entry into range or expiry |
| Mean reversion | In a validated ranging regime a return toward the mean covers trading costs | Range invalidation or expiry |
| Liquidity sweep | A documented sweep/reclaim pattern has positive net expectancy | Structural invalidation or expiry |

Suggested interface: Candidate(strategy_id, symbol, side, decision_timestamp, feature_snapshot_id, entry, initial_sl, initial_tp, expiry, cost_estimate, estimated_net_R). Estimated net R must come from independently validated evidence, not the existing heuristic confidence score. Start with independent single-strategy research, then compare orchestration against the frozen baseline. Log all candidates and rejection reasons with timestamps; simulate counterfactuals with explicit fill assumptions, without treating them as actual fills.

Acceptance gates: no look-ahead; deterministic candidate identity; no duplicate orders; identical baseline behavior when disabled; hard risk guards unchanged; closed-bar and execution timing verified; net-of-cost performance and uncertainty measured in independent OOS folds; no real-trading authorization.

## Operational boundary

Do not change InpAllowRealTrading=false, mark example contracts as approved without evidence, promote models from this exploratory pipeline, or bypass manual release review. This document specifies remaining development, not proof of an edge.

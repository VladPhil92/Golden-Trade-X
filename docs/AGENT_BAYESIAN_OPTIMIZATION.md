# Phase 5G — Bayesian shadow policy optimization

Optional offline research tool. Optimizes three execution-policy parameters for
one explicit symbol/strategy using existing shadow candidate telemetry and
bid/ask tick replay. Does not connect to MT5, modify the journal, edit presets,
place orders, retrain production models or promote any candidate.

## Search contract

The discrete grid is SL in ATR units {1, 1.5, 2, 2.5, 3}, TP in ATR units
{1.5, 2, 3, 4, 5}, and maximum holding time {900, 1800, 3600} seconds.
The exact declared baseline is included, with hold at most 3600 seconds.
75 grid combinations plus baseline if different; at most 12 evaluations,
including baseline. First explore by distance until three complete results
exist; then use a Gaussian-process surrogate with fixed RBF kernel, fixed
noise regularization and acquisition posterior mean plus one standard
deviation (UCB). No fitted kernel hyperparameters. Ties are deterministic
within the same numerical environment; preserve dependencies and the artifact.

Every candidate uses identical pre-outcome eligible opportunities and the
three cost scenarios from agent_cost_resilience. Hold the spread limit and
all other policy fields fixed. Exclude the common maximum holding boundary
before evaluating any outcome. Require every eligible opportunity to resolve
in all three scenarios; if not, the configuration has no objective score.
Do not replace missing/censored trades with zero or choose populations based
on their outcome. If the declared baseline is incomplete, do not optimize.
Objective: maximize the worst of the three mean net R scores. The risk
denominator changes with SL: interpretation is per unit of initial risk,
not fixed-lot USD profit. No portfolio simulation or significance claim.

Minimum 30 eligible opportunities across 7 distinct broker-clock decision
days per package, not a statistical sufficiency guarantee. Size budgets:
128 MiB per input, 2 million parsed ticks, 20,000 parsed observations, and
1 million estimated tick visits per replay, checked before legacy replay.
The input parser still allocates before row counts are checked. Fixed search
budget is not a strict wall-clock or memory guarantee.

## Separate packages

Each folder contains observations.csv, ticks.csv, policy.json, provenance.json
using the existing strategy_shadow_replay schemas. All observations and ticks
must fall inside that package's declared broker-clock window. Preserve actual
shadow telemetry and authentic quotes; do not generate it from candle OHLC.
Base policy/provenance hashes are checked by the existing replay. Training and
holdout must have matching server, source type, clock ID, code hash, preset
hash, account/magic, symbol, strategy and base policy (except window dates).
A minimum seven-day gap separates the end of training from start of holdout.
This reduces overlap; does not establish independence or historical clock
attestation. It is not official OOS certification.

Freeze the training-only artifact and preserve it externally before opening
holdout data. Then validate only the selected candidate and the baseline;
reproduce the frozen search from the identical training input first. Do not
tune on the holdout or repeat selection using validation results. If either
holdout replay is incomplete, no comparison delta is reported. Results are
descriptive and conditional on the selected signal population. No automatic
selection of strategies for trading or financial authorization.

    python scripts/agent_bayesian_optimization.py freeze --training-dir train --symbol BTCUSD --strategy TREND_CONTINUATION_V1 --output frozen-search.json
    python scripts/agent_bayesian_optimization.py validate --training-dir train --holdout-dir holdout --frozen frozen-search.json --symbol BTCUSD --strategy TREND_CONTINUATION_V1 --output holdout-comparison.json

Use new output paths. The current 24-hour candle collection cannot supply the
required inputs or time coverage. Synthetic tests are not market evidence.
No new dependencies beyond the existing scikit-learn/numpy environment.
Future work: prospective preregistration, multiple-testing correction,
dependency-aware confidence intervals, portfolio risk constraints, authentic
cost and clock attestation, and separately approved validation campaigns.

# GTX 12.1 — Advanced Market Regime Detection

Read-only research screen for verified 11.1 preservation bundles.
Reuses causal archived observations, perception and contiguous dynamic
world features rather than replacing the existing directional selector
or predictive drift engine. No broker access or strategy changes.

## Inputs and reference

Retain exact bytes and SHA-256 of a schema-1 JSON request with source
(server, symbol, offset_seconds), training_checkpoint and
evaluation_checkpoint (seq/event_hash). Both pins must be increasing
prefixes of the same verified journal and source. The preserved audit
must not require conflict review. Reproduce valid archives at their
original decision time, reject regressions, exclude late or stale
archives and keep only the first eligible observation per M15 close.
Use only contiguous frame tails of at least 31 bars for the inputs.
The training prefix is reconstructed separately and compared with
its corresponding history in the evaluation prefix.

Freeze per-frame empirical 25th/75th nearest-rank quantiles of the
10-return standard deviation in basis points. Each M15/H1/H4 reference
requires at least 30 distinct observed frame closes spanning seven
days, and strictly separated quartiles. Repeated H1/H4 closes do not
increase counts; inconsistent repeated values reject the experiment.
These are descriptive screening floors, not statistical power claims.
No fitting from evaluation data.

## Classification

Direction: TREND_UP or TREND_DOWN requires signed 20-return momentum
and normalized SMA trend agreement, absolute trend/ATR at least 0.5,
and directional efficiency at least 0.55. Otherwise range/transition.
Volatility: LOW, NORMAL or HIGH based on the frozen quartiles;
SHOCK when the latest true range is at least three times its prior
reference. Missing inputs or unavailable reference levels are unknown
(except an identifiable shock). Aggregate directional agreement and
volatility severity separately across frames, only when all axes are
known. These fixed heuristic thresholds are experimental, not
learned trading rules or calibrated state probabilities.

Evaluation is restricted to new M15 closes and archives at least 24
hours after the training cutoff. Start without a confirmed context.
Ordinary context transitions require two consecutive M15 closes with
the same raw context. A fully classified shock context is confirmed
immediately. Exiting shock requires the ordinary confirmation rule.
Gaps and unknown states reset persistence. No filling missing closes.
Pending transitions preserve the prior context until confirmation.
Report raw and confirmed contexts, counts, gaps and the origin-linked
ledger; the reference remains frozen. Insufficient evidence is explicit.
No future labels or economic outcomes enter classification.

## Usage

    python -m scripts.agent_advanced_market_regime --bundle evidence-pilot --expected-manifest-sha256 RETAINED-EVIDENCE-DIGEST --request regime-request.json --expected-request-sha256 RETAINED-REQUEST-DIGEST --output market-regime.json

Use actual preserved evidence and retained digests. New exclusive
JSON output outside the preservation directory (16 MiB limit).
No additional dependencies. The sample is observed closes, not complete
market capture or independent observations. No latent-state inference,
probability calibration, validated predictive accuracy, profitability,
adaptive promotion or order authority.

    python -m pytest tests/test_agent_advanced_market_regime.py -q

Six regression tests cover quantiles, repeated closes, degenerate
references, transition persistence, shock and gaps, unknown state,
preserved insufficient evidence, request/source checks and output.
Full CI required. Next: GTX 12.2 Predictive Model Drift Detection,
building on the existing historical drift infrastructure.

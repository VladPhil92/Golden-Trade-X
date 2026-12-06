# GTX 10.4 — Advanced Feature Engineering

Operator-run, offline extension of the pinned 10.3 scenario dataset.
Recompute the original partitions and their labels, then reconstruct
each origin's market world using only the original archived bundle at
its declared archive/decision time. Bind the origin event, source and
scenario-contract digest. No future candle or label is used to calculate
an origin's raw features. The upstream chronology and conflict checks
remain unchanged. Use a stable journal copy.

## Explicit feature schema

56 raw variables: 45 numeric and 11 categorical. Preserve the five
10.3 variables (three normalized range distances and two categories).
For each of M15, H1 and H4 add 14 numeric variables: cumulative log
momentum over 5/10/20 returns (bps), acceleration, 20-return directional
efficiency, signed streak, recent/prior 10-return standard deviations,
their ratio, distances to prior high/low, ATR in bps, ATR-normalized
trend, and relative tick volume. Add three categories per timeframe:
contiguous regime, closed breakout, and regime change. Reuse the 9.4
definitions. ATR, trend and relative volume are recomputed from the
last 31 contiguous candles; do not bridge missing intervals.

Feature metadata includes quality flags, observed gap diagnostics,
origin identifiers and time/bundle/contract hashes. These are not
model columns. Missing or undefined numerical/category values remain
null in the raw features. No absolute timestamps, IDs, labels, future
witnesses, or economic outcomes are included in the feature allowlist.
Single symbol and source only; no cross-instrument correlation feature
or inferred order book/liquidity.

## Frozen preprocessing

Do not fit a preprocessor unless the original training sample floor
passes. Use only resolved training origins to compute each numerical
feature's median and population standard deviation. Require at least
30 observed values and scale > 1e-12; otherwise omit that feature from
the transformed matrix (record low coverage or constant exclusion).
Scale active values as (x - training median) / training standard
deviation. Map a missing value to zero on this centered scale and
append an explicit binary missing indicator for each active numerical
variable. This is median imputation, not an observed market value.
No clipping or adaptive evaluation normalization.

Categorical one-hot vocabulary is fixed in code, with a dedicated
missing category. Reject unknown categories and nonfinite numerical
values. Use the same ordered column list and fitted parameters for
training, evaluation and optional monitoring. Preserve original labels
including unresolved rows; downstream supervised fitting must join by
row_id and use resolved training labels only. Transformation is not
predictive model training. If the training floor fails, export raw
features, labels and missingness counts but no fitted preprocessor
or transformed matrices.

Report raw-feature, label, matrix, partition, preprocessing and report
hashes, plus the original dataset body hash. The frozen preprocessor
binds its exact resolved training feature rows. These are local
reproducibility checks, not independent timestamp/source attestation.
Feature choice and thresholds are experimental, not optimized.

## Usage

Reuse the exact 10.3 dataset request, with source and training/evaluation
checkpoints and optional monitor checkpoint.

    python -m scripts.agent_advanced_feature_engineering --db research-copy.sqlite --request dataset-request.json --output advanced-features.json create

    python -m scripts.agent_advanced_feature_engineering --db research-copy.sqlite --request dataset-request.json --output advanced-features.json verify

Create exclusive JSON output; verify compares exact recomputed bytes.
Inherited 16 KiB request and 10,000-event prefix ceiling; 64 MiB
artifact limit. No runtime/memory guarantee. No new dependencies,
network access, journal writes, real orders or model promotion.

    python -m pytest tests/test_agent_advanced_feature_engineering.py -q

Eight synthetic test cases cover training-only preprocessing, missingness,
nonfinite inputs, arithmetic/gap handling, original label preservation,
pinned isolation, origin binding and exact artifact verification.

Next: 10.5 Machine Learning Benchmarking. Compare fixed baseline and
candidate models using only resolved training rows, evaluating against
the untouched chronological holdout. No tuning on evaluation labels.

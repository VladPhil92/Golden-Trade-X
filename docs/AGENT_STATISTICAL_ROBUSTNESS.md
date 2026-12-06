# GTX 10.7 — Statistical Significance & Robustness

Offline, exploratory paired uncertainty analysis of the 10.6 nested
walk-forward policy. Recompute the entire upstream report from the
original request and stable verified journal, rather than accept an
imported prediction ledger. No model search or selection on outer scores.

## Paired estimand

For each unique outer origin and each of two fixed references (Laplace
and GTX conditional), compute reference loss minus nested-selected loss
for multiclass Brier, multiclass log loss, binary expansion Brier and
binary expansion log loss. Positive differences favor the nested policy.
Use the same probability normalization and logarithmic floor as 10.5.
Eight contrasts form the fixed primary family. The estimand is the
observation-weighted historical loss reduction on resolved scored
origins, not a causal or economic treatment effect.

## Time-block uncertainty

Group paired differences by fold and UTC calendar block. Primary width
two days; sensitivity widths one and seven days. Preserve all paired
losses and row counts inside each occupied block, resample blocks with
replacement within each fold, using the original number of occupied
blocks per fold. Calculate the ratio of total loss difference to total
row count in each replicate. Use 12,000 draws and NumPy seed 19427.
Require every outer fold scored, at least two folds, twenty occupied
blocks overall and four occupied blocks in every fold for each width.
These are experimental screening thresholds, not a power guarantee.
Missing blocks are not filled or joined across calendar gaps.
Partial folds retain descriptive means and diagnostics only.

Report approximate 95% percentile intervals at each eligible width.
For the primary width only, also report Bonferroni-adjusted percentile
intervals across all eight contrasts, approximate two-sided centered
bootstrap p-values (plus-one correction), and Holm-adjusted p-values.
Degenerate bootstrap distributions have null inference, not zero
uncertainty; missing p-values still count in the primary family.
Sensitivity widths have no adjusted tests and cannot replace the
primary width after inspection.

Report per-fold mean differences, number of positive folds, leave-one-
block-out ranges, largest occupied block share and lag-one Pearson
correlation of adjacent block means within the same fold only.
No adjacency across missing blocks or folds. These are descriptive
stability checks, not tests of independence or stationarity.

## Interpretation limits

Resampling conditions on fixed fitted historical predictions and
observed resolved origins. It does not reproduce training variability,
cross-fold dependence from expanding training, selection of windows,
unresolved outcomes or historical research choices. Calendar blocks
can remain dependent or nonstationary. Centered bootstrap p-values and
percentile intervals are approximate; Holm only covers the eight
declared primary contrasts, not previous research or sensitivity
analyses. The module deliberately never sets statistical significance,
independent prospective validation, calibration or profitability to
verified. More data alone does not fix selection bias.

## Usage

    python -m scripts.agent_statistical_robustness --db research-copy.sqlite --request walk-forward-request.json --output statistical-robustness.json

Original 10.6 request with four to seven pinned checkpoints. Use a
consistent separate journal copy. Inherits upstream fitting limits;
additional 10,000 paired rows, 1,000 occupied blocks per width,
8 MiB output, exclusive new JSON. NumPy is already an existing
project dependency. No broker access, journal writes, active capture
changes, model promotion or order authority.

    python -m pytest tests/test_agent_statistical_robustness.py -q

Seven synthetic tests cover paired arithmetic, bootstrap and sensitivity,
degenerate distributions, partial folds, Holm family, time gaps,
invalid probabilities and pinned exclusive export. Full CI pending.

Next: 10.8 Capital Efficiency Validation, requiring original economic
replay evidence and explicit capital assumptions. Predictive loss
reduction alone cannot establish economic edge.

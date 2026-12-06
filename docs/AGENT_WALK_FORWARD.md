# GTX 10.6 — Walk-Forward Optimization

Offline nested expanding-window probability research. Recompute the
source-specific scenario cohorts from four to seven explicit, strictly
increasing journal checkpoints (two to five consecutive outer folds).
Validate each prefix using the 10.3 checks, reconcile earlier origins and
resolved outcomes, and reconstruct causal 10.4 features. Cache raw
features by immutable origin only; never cache fitted preprocessing
across folds. Use a stable verified copy, not the active capture.

## Nested procedure

For consecutive checkpoints A, B, C:

1. Fit preprocessing and each candidate only on resolved outcomes
   available by A.
2. Validate candidates on resolved origins with decision time at least
   A cutoff + 24 hours and outcomes available by B. Choose the minimum
   sum of multiclass and binary log loss; lexical candidate ID breaks ties.
3. Refit preprocessing and only the chosen candidate using all resolved
   origins available by B. Refit the Laplace and GTX conditional references
   on the same expanded training population.
4. Score these three policies on resolved origins with decisions at least
   B cutoff + 24 hours and outcomes available by C. No tuning using this
   fold's outer labels. Record probabilities, actual labels, identities,
   per-fold metrics and evidence/fit digests.

Advance by one checkpoint. Earlier outer results may enter later
training/validation once their labels are available. This is an adaptive
historical walk-forward protocol, not a collection of mutually independent
experiments or an externally registered prospective test. Each outer
origin is scored at most once. Do not alter the protocol after inspecting
outer results and call those results untouched validation.

Check actual label-horizon overlap and label availability at every
cutoff. Apply the 9.6 training/evaluation floors independently to inner
training, inner validation, expanded training and outer test. An
insufficient fold returns no fit or scores. Report incomplete folds
explicitly; pooled scores are conditional on scored folds and may be
selective. Pooled metrics are recomputed over the disjoint outer
predictions, not averages of fold-level accuracy or ECE.

## Fixed search

Five configurations: logistic regression C in {0.1, 1, 10}; random
forest maximum depth in {3, 5}. Other parameters inherit the 10.5
settings, including seed 42. Each configuration fits separate primary
four-class and binary expansion estimators. The joint loss objective
uses equal coefficients for the two losses; this weighting, grid,
sample floors and embargo are experimental design choices. Gradient
boosting and XGBoost remain in the 10.5 fixed benchmark but are not
searched here. The current shared estimator factory imports XGBoost,
so retain the existing dependencies. No persisted model, selection for
deployment, profitability or calibration certification.

## Usage

Request JSON: schema 1, source (server, symbol, offset_seconds),
checkpoints (four to seven actual seq/event_hash pairs in order).

    python -m scripts.agent_walk_forward --db research-copy.sqlite --request walk-forward-request.json --output walk-forward.json

Report binds the request bytes, cohort hashes, checkpoints, preprocessing,
training and validation row digests, fold digests and pooled outer
predictions. Environment versions and fixed seeds do not guarantee
bitwise cross-platform reproduction. Inherited 16 KiB request and
10,000-event prefix bounds, 10,000 rows per snapshot, 160 columns,
32 MiB report. At most five folds and 60 estimator fits (five candidates
times two targets plus two refits per fold). These bounds do not provide
a hard runtime or memory guarantee. New exclusive JSON output. No
broker access, active capture change, order or promotion authority.

    python -m pytest tests/test_agent_walk_forward.py -q

Six synthetic regression tests include actual fits, outer-label
invariance, insufficient folds, unavailable labels, overlapping horizons,
revised evidence, pooled uniqueness and pinned exclusive export.

Next: 10.7 Statistical Significance & Robustness, using paired outer
predictions, dependence-aware uncertainty and explicit multiple-testing
limitations. Price-path labels alone cannot establish economic edge.

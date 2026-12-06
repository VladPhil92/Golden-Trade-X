# GTX 10.5 — Machine Learning Benchmarking

An operator-run, retrospective probability benchmark over the original
10.3 request and recomputed 10.4 feature matrices. No broker connection,
strategy recommendation, automatic selection or persisted model artifact.

## Evidence and fitting

Recompute the locally verified journal partitions and frozen preprocessing.
Use only resolved origin IDs; join features, labels and matrix vectors
by exact identity. Preserve original checkpoints, 24-hour embargo,
nonoverlapping horizons and separate label availability. Require the
existing training and evaluation sample floors before fitting any model.
An optional monitoring window is scored only if its own floor passes.
No evaluation or monitoring labels enter any estimator's fitting inputs.
Both windows use exactly the same fitted candidates and columns.
No hyperparameter search, resampling, class reweighting, early stopping,
holdout-based feature selection or calibration fitting.

Compare six fixed families on the same rows: marginal Laplace,
GTX conditional shrinkage (20), logistic regression, random forest,
gradient boosting and XGBoost. Each ML family fits two classifiers:
the four mutually exclusive scenario classes and a separate binary
volatility expansion target. Primary classes are encoded in the exact
scenario.OUTCOMES order. All estimator class orders and probability
distributions are checked. The reference models are reconstructed
from the same resolved training rows using original GTX definitions.

Fixed experimental candidate parameters:

| Model | Parameters |
|---|---|
| Logistic | C=1, lbfgs, max_iter=2000 |
| Random forest | 100 trees, depth 5, min leaf 5 |
| Gradient boosting | 100 estimators, learning rate 0.05, depth 2, min leaf 5 |
| XGBoost | 100 estimators, learning rate 0.05, depth 3, min child weight 5, L2=1, hist, full row/column sampling |

All stochastic estimators use seed 42; RF and XGBoost use one job.
Reject a convergence warning. Use the existing project dependencies;
report Python and numpy/scikit-learn/xgboost versions. Fixed seeds and
versions do not guarantee bitwise reproducibility across platforms.
No pickle or executable serialized model output. The fit digest
binds the input rows, not the estimator's internal learned parameters.

## Evaluation

Report multiclass Brier (sum over four classes), multiclass log loss,
binary expansion Brier and log loss, accuracy, balanced accuracy,
actual-by-predicted confusion counts, five equal-width top-label
reliability bins and descriptive ECE. Clip the realized-class probability
only for the logarithm at 1e-15; otherwise preserve normalized
predictions. Ties in top-label prediction follow the declared class order.
Return per-origin probability vectors for paired future analysis.
Return descriptive Brier and log-loss ordering, not a selected model
or a promotion decision. No significance or independently witnessed
prospective evaluation; comparing several candidates on one holdout
does not establish a winner for deployment.

## Usage

    python -m scripts.agent_ml_benchmark --db research-copy.sqlite --request dataset-request.json --output ml-benchmark.json

Use a stable journal copy, actual source and original checkpoint request.
The current pilot session cannot satisfy the sample floors. Insufficient
evidence produces null comparison and no fit. Existing floors: 200
resolved training origins, 100 evaluation and optional 100 monitoring
origins; 30/20 per primary class and binary outcome, seven-day minimum
span per window. No claim that these floors guarantee adequate power.

Inherited 16 KiB request and 10,000-event prefix ceiling; matrix limit
10,000 rows per partition and 160 columns. Report <=32 MiB, exclusive
new output. No hard runtime/memory guarantee. No real account P&L,
profitability, calibration certification or official EA out-of-sample test.
No journal mutation or order authority.

    python -m pytest tests/test_agent_ml_benchmark.py -q

Eleven synthetic cases include actual estimator fits, common samples,
future-label invariance, score arithmetic, invalid probabilities,
identity binding, overlap rejection, pinned insufficient evidence and
exclusive output. CI must validate the new code before merging.

Next: 10.6 Walk-Forward Optimization, with expanding or rolling
training-only fits, nested chronological selection and an untouched
outer test. Do not tune against the 10.5 evaluation window and call it
independent validation.

# GTX-FIO Phase 5A — Frozen directional learning benchmark

This is an offline, optional research comparator. It reads a verified journal
snapshot, never writes to SQLite and does not connect to MT5 or any external
service. Existing captures, policies, permissions and scheduler are unchanged.

## Target and model

The existing semantic memory supplies the target: direction of the first full
M15 candle starting strictly after the original observation. Only resolved
nonflat directional hypotheses enter the binary target. This is conditional
directional evidence, not entry/exit execution, profitability, or an estimate
of the probability that a trade will win. Pending, conflicting, flat and late
archives are disclosed in status counts. Source authenticity and historical
broker offset are not independently attested.

Per server, symbol and offset, compare:
- neutral probability of upward direction (0.5);
- frozen training base rate with Laplace smoothing;
- frozen conditional upward probability based on supported hypothesis direction
  and number of aligned higher timeframes (H1/H4), with 20 pseudo-observations
  of shrinkage toward the training base rate. Unknown buckets fall back to it.

Brier score and log loss evaluate probabilities; lower is better. Directional
hypothesis accuracy is reported separately, not converted to financial returns.

## Chronological contract

Freeze on an explicit journal checkpoint (seq + event_hash). The hash-verified
prefix is the only information used for training, including the semantic
outcome resolution and conflict detection. Labels must be available at or
before the cutoff. Evaluation recomputes the frozen model from that prefix
and rejects changed artifacts. The evaluation checkpoint must be later.
A fixed 24-hour embargo excludes subsequent observations near training cutoff.
Evaluation uses only later archived observations and outcomes available within
the evaluation prefix. No fitting occurs on holdout observations.

Minimum research gates, not statistical guarantees:
- training: 200 resolved observations, 30 of each class, at least 7 days span;
- evaluation: 100 resolved observations, 20 of each class, at least 7 days span.

These counts do not establish effective independent sample size. Overlapping
market contexts (particularly H4), label selection and serial dependence remain.
A prefix chosen retrospectively does not prove a prospective experiment; choose
and preserve a checkpoint externally before collecting new holdout observations.
Do not repeatedly tune on this holdout. A later evaluation rechecks every resolved training row against the evaluation
prefix and rejects scoring if an original row is missing, revised, or conflicting.
Reconcile provenance and preserve the original frozen artifact; do not silently
refit using the holdout. The report discloses the number of training rows rechecked.
The training model is frozen and cannot be automatically promoted. Scores,
if available, are descriptive; calibration and profitability flags remain false.

## Operator workflow (after current local capture session)

Use separate copies or read-only inspection; no need to replace the existing
database. The runtime status includes the checkpoint object with seq and
event_hash. Save that object as a UTF-8 JSON file without BOM.

    python scripts/agent_frozen_learning.py --db agent-memory.sqlite freeze --checkpoint train-pin.json --output frozen-model.json

An insufficient-evidence artifact is a valid result. The current four-attempt
capture session cannot satisfy these gates. No fabricated sample is used.
Once adequate later data and a separately preserved checkpoint exist:

    python scripts/agent_frozen_learning.py --db agent-memory.sqlite evaluate --model frozen-model.json --checkpoint test-pin.json --output holdout-report.json

Use new output files; the script does not overwrite outputs. Inputs are local
research data, not repository fixtures. Unit tests use synthetic observations
and do not establish broker performance.

## Remaining work

Independent source/vintage validation, prospective checkpoint attestation,
walk-forward experiments with purging of overlapping feature windows,
uncertainty under serial dependence, calibration diagnostics, robust baseline
comparison, actual bid/ask execution replay and net expectation after costs.
No online retraining, strategy deployment, order authorization or resource
acquisition.

# GTX 9.10 — Experience & Learning Engine

Operator-run historical feedback for the frozen 9.6–9.9 research pipeline.
Recompute the original economic and adversarial reference review using
the original replay bytes. Add a strictly later journal checkpoint and
reconstruct training, reference and monitoring scenario cohorts. Reject
any change to resolved training/reference outcomes. No supplied reports
are accepted as evidence; use a stable copy of the verified journal.

## Chronological separation

Training and reference use the existing 9.7 selection plan and 9.6 sample
floors. The monitoring checkpoint must follow the reference checkpoint
and at least 24 hours of separation; monitoring decisions begin no
earlier than reference cutoff plus 24 hours. Require at least 100 resolved
nonoverlapping monitoring observations, 20 per primary class and binary
expansion outcome, and seven days of span. The same reference floor applies.
No monitor metrics or challenger comparison if either floor fails. Local
checkpoints are not independently witnessed prospective commitments.

## Error diagnosis

Compute actual-by-predicted four-class confusion matrices and the fraction
of unseen feature buckets (marginal fallback). Report top-label error rate
and log loss by momentum/alignment bucket only with at least 20 observations.
Compare reference and monitoring Brier and log loss for the unchanged
champion. Fixed diagnostic alerts: Brier deterioration >= 0.05, log loss
deterioration >= 0.10, unseen-bucket fallback >= 20%, or no Brier advantage
over the marginal baseline. Thresholds are experimental heuristics, not
significance tests.

For the original reference economic ledger, group frozen conditional
choices by arm and observed class. Count losses and report group mean net R
and hindsight gap (best realized matched arm minus the actual historical
choice) when at least 20 observations exist. Hindsight is not a realizable
strategy, trade return or new learning target. Monitoring has no economic
replay requirement and does not estimate later account P&L.

## Champion–challenger experiment

The champion is exactly the 9.6 fitted model (shrinkage 20). The single
fixed alternative SHRINKAGE_40_V1 uses shrinkage 40 with the same marginal
prior, features and original training rows. Reconstruct the champion
first and refuse a mismatch. Fit the alternative only from the original
training prefix; never use reference or monitoring labels to change
parameters. Compare both on the separate monitoring window, report Brier,
log loss, expansion scores, reliability diagnostics and whether both
primary scores are lower. Bind the candidate training/model hashes.
This is a retrospective experiment, not an independently registered
forward test. Even a better score does not promote a candidate.

Map explicit 9.9 review reasons and window alerts to fixed suggestions
for further data, probability calibration/features, bucket coverage,
economic payoff transportability or cost/stress review. Proposals require
operator review and a new untouched validation sample before application.
No automatically applied changes, adaptive weight search, continuous
learning, scheduler or strategy promotion.

## Usage

    python -m scripts.agent_experience_learning --db research-copy.sqlite --plan selection-plan.json --monitor-checkpoint monitor.json --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --output experience-report.json

The monitor JSON contains exactly seq and event_hash. Original replay
inputs and selection plan follow phase 9.7. Use stable copies, not active
capture. Inherited replay budgets and 10,000-event checkpoint limit;
4 MiB report, new exclusive file only. Whole-journal verification is
not a hard runtime or memory guarantee. No dependencies, broker access,
journal writes, actual P&L, automatic retraining or order authority.

    python -m pytest tests/test_agent_experience_learning.py -q

Nine synthetic cases cover fixed challenger normalization and isolation,
drift, unseen buckets, chronology, revised evidence, model tampering,
hindsight diagnostics, proposals and insufficient end-to-end evidence.
The next phase, 9.11, should build a separately controlled DEMO execution
rehearsal interface; no historical review or learning report may grant
live authority.

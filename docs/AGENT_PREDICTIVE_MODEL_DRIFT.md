# GTX 12.2 — Predictive Model Drift Detection

Offline historical same-candidate review of a reconstructed 11.5
three-window model experiment. Requires the original 11.1 preservation
bundle, exact retained bundle and dataset request digests, and retained
11.5 canonical report_sha256. Rebuild the experiment and reject a
different report digest. Internal 11.5 adapters expose the chosen
candidate's validation and final probabilities from the same training
fit; the public 11.5 report body and selection policy are unchanged.
No new model fit beyond the reconstruction, no alternative candidate
selection, and no automatic adaptation. Insufficient or blocked 11.5
evidence suppresses the drift comparison.

## Diagnostic populations

Feature diagnostics include all eligible observed nonoverlapping origins
in the evaluation (validation) and monitor (final) partitions, including
unresolved labels. Use all 56 original raw feature fields; no model
input imputation hides missingness. Numeric reference quartiles (25th,
50th, 75th nearest rank) are computed from observed validation values,
deduplicated and frozen for final comparison. Bins are left-inclusive
from each cutpoint (bisect_right). Constant reference distributions
distinguish below, equal and above. Require 30 nonmissing values per
window for numeric distribution comparison; otherwise null distance,
but missing-rate change remains visible. Categorical bins follow the
original fixed vocabulary plus missing. Use total variation distance,
half the sum of absolute bin-proportion differences.

Prediction and outcome diagnostics use the resolved common-case
population within each partition, as in 11.5. Compare average primary
probabilities, mean expansion probability, fixed 0.2-step confidence and
expansion-probability histograms, realized class proportions and
expansion rate. Report changes in Brier, log loss and top-label ECE.
Compare metrics against the original selected candidate's validation
and final scores. Also expose the fraction of origins resolved in each
window, since changes in complete-case coverage may bias the results.

## Experimental review thresholds

- Total variation or absolute binary probability/rate change >= 0.20.
- Absolute missingness or resolved-coverage change >= 0.15.
- Log loss increase >= 0.10 or Brier increase >= 0.05.
- ECE change is descriptive, not an alert threshold.

These are fixed review heuristics, not hypothesis tests, p-values,
calibrated detectors or significance claims. No multiplicity correction.
The reference window was used to select the candidate, so worse final
metrics may reflect selection optimism rather than actual regime change.
No alert does not establish stability. No causal explanation, portfolio
performance, prospective drift verification or retraining permission.

## Usage

    python -m scripts.agent_predictive_model_drift --bundle evidence-pilot --expected-manifest-sha256 RETAINED-EVIDENCE-DIGEST --dataset-request dataset-request.json --expected-request-sha256 RETAINED-REQUEST-DIGEST --expected-experiment-sha256 RETAINED-11-5-REPORT-DIGEST --output predictive-drift.json

Retain actual inputs and the original experiment report. Output is new
exclusive JSON outside the preserved bundle, maximum 2 MiB. Inherited
11.5 sample, chronology and matrix limits apply. No additional packages,
network access or order authority. Do not run expensive reconstruction
on a computer actively collecting data.

    python -m pytest tests/test_agent_predictive_model_drift.py -q

Six synthetic regression tests cover reference bin freezing, constant
and missingness shifts, loss vs probability shift, same-fit parity,
insufficient preserved evidence, retained digest and exclusive output.
Full CI required before integration. Next: GTX 12.3 Contextual Strategy
Selection, using research-only context and economic evidence.

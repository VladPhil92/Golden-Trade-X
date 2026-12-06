# GTX 12.8 — Uncertainty Intelligence

Offline uncertainty review of the exact retained GTX 11.5 experiment.
Reconstruct its original training fits and selected candidate, require
the original canonical report_sha256, and reuse all six model families
without additional fitting. Inadequate original evidence blocks the
review. No online inference or trading authority.

## Diagnostic measures

For both the four-class scenario prediction and binary expansion
prediction, separately compute selected-candidate normalized Shannon
entropy (divide by log of class count), normalized generalized
Jensen-Shannon disagreement among the six equally weighted predictive
distributions, top-class probability and top-versus-second margin.
Report the number of training origins in the original GTX 9.6
momentum/alignment context; an unseen context has zero count. These
are descriptive proxies, not an identified aleatoric/epistemic
uncertainty decomposition or a calibrated confidence interval.

Use resolved validation origins to freeze the empirical nearest-rank
90th percentile of 1 minus the selected model's probability of the
observed class, separately for each head. Include all classes whose
nonconformity is at or below this threshold; an empty set is possible.
The same validation window also selected the candidate. Neither
exchangeability nor independent calibration is established; these
are empirical prediction sets, not conformal coverage guarantees.

## Selective evaluation

Freeze reference cutoffs and fixed review thresholds before screening
monitor origins: normalized entropy <= 0.8, normalized JS <= 0.15,
top margin >= 0.1, training context count >= 20, and prediction set
equal to the singleton top class. All must pass for diagnostic
acceptance. Primary and expansion heads are assessed separately.
No rule or threshold is tuned using monitor labels.

Screen all eligible monitor feature rows including unresolved labels.
Use exact original frozen feature matrix, source and model fits; bind
resolved selected probabilities to the original retained predictions.
Reject identity mismatches. Record uncertainty measures, prediction
sets, explicit review flags and origin-linked ledger digest. Only
resolved origins contribute to outcome metrics. Report total and
accepted populations, resolved acceptance rate, empirical set coverage,
mean set size, all-resolved and accepted-resolved top-class error,
and a fixed confidence threshold/error curve. Empty scored subsets
have null error. Reference diagnostics are in-window descriptions.
These are not economic returns or evidence that a trading abstention
policy is profitable.

## Usage

    python -m scripts.agent_uncertainty_intelligence --bundle evidence-pilot --expected-manifest-sha256 RETAINED-MANIFEST --dataset-request dataset-request.json --expected-request-sha256 RETAINED-DATASET --expected-experiment-sha256 RETAINED-11-5-REPORT --output uncertainty.json

Use independently retained digests and verified preserved evidence.
Exclusive JSON output outside bundle, max 16 MiB; inherited 11.5
journal and model limits. No new dependencies. Do not run expensive
research on an active capture host.

    python -m pytest tests/test_agent_uncertainty_intelligence.py -q

Six synthetic regression cases cover entropy/disagreement, support,
empirical sets, unresolved outcomes, actual frozen fits and label
isolation, blocked evidence, retained digests and exclusive output.
Full CI required. No automatic model or strategy change, statistical
coverage guarantee, source attestation, economic validation or orders.
Next: GTX 12.9 Explainable Financial Intelligence.

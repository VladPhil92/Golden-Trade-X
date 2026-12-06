# GTX 11.6 — Model-to-Strategy Economic Integration

Offline historical research. Reconstruct the exact 11.5 model experiment
from the preserved 11.1 journal, original dataset request and retained
digests. Reject if the canonical experiment report digest differs. The
original 9.7 replay selection plan must match the training and final
(monitor) checkpoints and exact source; the validation window is excluded
from economic payoff fitting. The original replay contract validates
observations, bid/ask ticks, costs, clock identity and provenance. No
broker access or orders.

## Frozen economic policy

Use the 9.7 matched training opportunities, class-specific mean net R and
mean downside R, minimum 80% common coverage, 200 resolved training
origins with class/binary and span floors, and at least 30 resolved trades
per eligible strategy. Compare each strategy's probability-weighted
class mean return minus 0.25 times mean downside. The explicit
abstention arm has zero utility; ties favor abstention, then lexical
strategy order. The chosen 11.5 model and both statistical references
use exactly the same payoff table. Only primary scenario probabilities
enter the economic decision; the expansion probabilities are not used.

Freeze every final resolved prediction's decision before using the final
matched returns. Validate exact origin identity, decision time, horizon,
contract hash and label witnesses against the original final cohort.
Use the evaluation cutoff plus the 24-hour embargo, not the training
cutoff, as the start of the final window. Retain every frozen decision
even if it later cannot be matched. The existing matching rules exclude
unresolved scenario outcomes, missing shadow opportunities and
incomplete execution. Require the final sample floor and 80% common
coverage before publishing scores; do not treat missing evidence as
zero profit. A real no-signal or abstention remains zero. Report paired
net R and cumulative closed R drawdown for the chosen model policy,
Laplace, GTX conditional, four fixed strategies and abstention. Do not
choose a model or retune the payoff table based on final returns.

## Usage

    python -m scripts.agent_model_economic_integration --bundle evidence-pilot --expected-manifest-sha256 RETAINED-BUNDLE-DIGEST --dataset-request dataset-request.json --expected-request-sha256 RETAINED-REQUEST-DIGEST --expected-experiment-sha256 RETAINED-11-5-REPORT-DIGEST --selection-plan selection-plan.json --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --output model-economics.json

The experiment digest is the report_sha256 field, not the hash of
serialized file bytes. Use original inputs, not guessed values. A
blocked model experiment does not invoke replay; only input byte limits,
plan alignment and input hashes are checked in that case. Inherited
replay limits and 16 MiB exclusive JSON output outside the evidence
directory apply. No new packages.

This is a retrospective same-model research comparison, not a broker
fill, account P&L, portfolio allocation, statistical significance or
prospective validation. Common-complete selection bias and payoff
transportability remain limitations. Retained hashes alone cannot
prove independent preregistration or source authentication.

    python -m pytest tests/test_agent_model_economic_integration.py -q

Five synthetic regression cases cover expected utility, abstention,
invariance to final return changes, missing matches, witness integrity,
training floors, retained report/plan binding and exclusive publication.
The comparison adapter uses synthetic matched outcomes in its unit
tests; upstream original replay has separate regression coverage.
Full CI required before integration.

Next: 11.7 Independent Evidence Attestation.

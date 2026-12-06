# GTX 9.9 — Decision Intelligence

An operator-only historical evidence review. Recompute the original 9.7
selection and 9.8 adversarial diagnostics in a shared replay pass. Never
accept arbitrary supplied reports as authority. Check exact report and
input bindings, source classification and denial flags.

## Review criteria

The fixed experimental criteria are: matched historical evidence, declared
non-synthetic DEMO source, available probability holdout, strictly lower
conditional multiclass Brier and log loss than the marginal baseline,
positive conditional mean net R, strict improvement over the marginal
policy and every fixed arm on the common holdout, no adversarial review
flags, and a complete paired positive-mean conditional path in each of the
three execution stress families. Missing evidence cannot pass. Criteria
are descriptive research gates, not a statistically justified promotion
policy. Strict comparisons and stress thresholds are design choices.

Three verdicts are possible:

- INSUFFICIENT_RESEARCH_EVIDENCE: missing required sample evidence or
  synthetic source.
- HISTORICAL_REVIEW_REQUIRED: evidence available but one or more descriptive
  criteria fail.
- DESCRIPTIVE_RESEARCH_CRITERIA_MET: all descriptive criteria pass.

Every verdict has decision RESEARCH_ONLY, no selected live strategy and
no execution authority. Explicit outstanding requirements are independent
source and clock attestation, prospective frozen-policy and forward
evidence, official EA OOS and statistical validation, and current account
risk and execution authorization. None is satisfied by local historical
reports or favorable synthetic stress. No live LONG/SHORT recommendation,
promotion, risk allocation, network, order or account P&L.

## Usage

    python -m scripts.agent_decision_intelligence --db research-copy.sqlite --plan selection-plan.json --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --output decision-report.json

Original inputs follow 9.7. Use a stable verified copy after capture.
Inherited input and aggregate replay budgets; 2 MiB output, exclusive
new file. No independent attestation or hard memory/time guarantees.
The output binds selection/adversarial report hashes, original input
hashes and pinned checkpoints, with a deterministic decision digest.

    python -m pytest tests/test_agent_decision_intelligence.py -q

Fourteen synthetic test cases cover favorable and adverse evidence,
ties, synthetic insufficiency, authority rejection, binding consistency
and end-to-end insufficient evidence. No real market performance claim.

Next: 9.10 Experience & Learning Engine, a separate research feedback
and candidate-change proposal process, without automatic retraining or
promotion on the same holdout.

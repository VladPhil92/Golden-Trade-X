# GTX 12.9 — Explainable Financial Intelligence

Offline, bounded local explanation of the exact retained 11.5 model
experiment. Reconstruct its original fit and 12.8 uncertainty screen.
No additional fit, automatic decisions or order authority.

## Inputs and scope

Provide verified 11.1 bundle and retained manifest SHA-256, original
three-window dataset request and exact byte digest. The schema-1
explanation request contains exactly experiment_report_sha256 (11.5
canonical body digest), row_ids (one to eight distinct monitor origin
event hashes), and economic_report_sha256 (null or SHA-256 of exact
retained 11.6 economic report bytes). Retain the explanation request
byte digest independently. Block when original experiment is
insufficient. For a scored experiment, all requested origins must
belong to the monitor. Resolved and unresolved origins can be
explained predictively.

## Local feature sensitivity

For each requested origin, reconstruct its frozen transformed matrix
row and verify the selected prediction against 12.8. Choose three
deterministic resolved training donors (first, middle, last).
For each of the 56 raw fields, replace only that field with each
donor value, then apply the original frozen preprocessing. This
changes a numerical value and its missingness indicator together,
and categorical values and their one-hot encodings together.
Momentum/alignment replacements also change the corresponding
conditional-model contract. Keep all other raw fields fixed.
Batch inference through the same selected frozen fit. Report
signed changes for every primary class and binary expansion
probability, mean absolute change for the original top class
and expansion, and five highest-ranked fields for each head.
Retain raw values, donor identities and original uncertainty
diagnostics. An excluded field can have zero effect. No claim
that any replacement is feasible in actual market dynamics.

This is a local three-donor sensitivity probe, not additive SHAP,
causal attribution, feature necessity, global importance or a
counterfactual trading recommendation. Correlated features can
create unrealistic combinations. No subsequent outcomes enter
the sensitivity calculation.

## Economic explanation (optional)

Check the original 11.6 report's exact retained byte hash, body
digest, model/source/checkpoint/request lineage and authority flags.
Reconstruct its frozen decisions from the 11.5 predictions and
retained training payoff table; require equality and digest match.
For requested origins with original frozen decisions, decompose
every eligible arm's utility into class terms: probability times
mean net R minus 0.25 times probability times mean downside R.
Show the expected return, expected downside, exact utility,
chosen arm, gap to the next arm and abstention reason. Verify
the sums and selected arm against the original frozen decision.
This validates decision arithmetic and retained lineage, not
the original replay or economic payoff fit independently.
No actual returns enter the utility decomposition. If no
original decision exists, economic explanation is null.

## Usage

    python -m scripts.agent_explainable_financial_intelligence --bundle evidence-pilot --expected-manifest-sha256 RETAINED-MANIFEST --dataset-request dataset-request.json --expected-request-sha256 RETAINED-DATASET --explanation-request explanation-request.json --expected-explanation-sha256 RETAINED-EXPLANATION --output explanation.json

Add --economic-report economics.json only when its exact retained
byte SHA-256 is in the explanation request. Exclusive new JSON
output outside the bundle, max 8 MiB; inherited model and journal
limits. No additional dependencies. Use actual retained evidence.
Six synthetic regression cases cover grouped raw replacement,
frozen predictions, utility arithmetic and abstention, retained
report decision integrity, bounds, blocked evidence and exclusive
output. Full CI required. No economic superiority, causal
explanation or live readiness implied.

Next: GTX 12.10 Adaptive Intelligence Validation.

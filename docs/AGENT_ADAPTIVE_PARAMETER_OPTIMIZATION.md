# GTX 12.4 — Adaptive Parameter Optimization

Offline four-window historical experiment over the 12.3 contextual
strategy architecture. No live parameter changes, orders or broker access.

## Fixed experiment design

Retain the exact schema-1 request and SHA-256. The request contains
source (server, symbol, offset_seconds), regime_checkpoint,
training_checkpoint, validation_checkpoint and evaluation_checkpoint.
All four seq/event_hash pins must be increasing prefixes of the same
verified preservation journal, with 24-hour embargoes. Freeze 12.1
volatility quantiles in the first window; fit 9.6 probabilities and
12.3 contextual payoff estimates in the second; rank candidate
policies on the third; compare the winner with the fixed 12.3 baseline
in the fourth. No refit after selection. Each later regime screen
starts unknown, using causal observations and exact origin joins.

Use the original 9.7 selection plan matching the source, training
and evaluation checkpoints, and original observation/tick CSVs,
policy and provenance. Replay once; training, validation and final
matching are scoped to their respective pinned prefixes. Inherit
training sample, context class and arm floors, matched sample floors
and 80% common coverage. Audit review or insufficient regime reference
blocks dependent work; replay input hashes alone are not validation.

## Grid and objective

18 configurations: context shrinkage (10,20,40), downside penalty
(0,0.25,0.5), minimum expected utility (0,0.1 R). The default
(20,0.25,0) is first. Reuse bounded parameter adapters preserving
the previous default behavior. Fit only three contextual tables on
training, with pooled fallback for sparse/unknown/pending context.
Freeze every validation choice before matching its returns. Rank by
mean realized net R minus 0.25 times mean downside R, the SAME
objective for all candidates regardless of the decision penalty.
Ties favor the default and then fixed grid order. Require matched
contextual estimates in validation and final, as well as sample floors.
Retain validation scores and decision digests, selected configuration
and frozen final decisions. Score only the selected and fixed policies
on identical final opportunities. No final-return ranking, automatic
promotion, parameter application or optimization of the replay costs,
stop/target rules or leverage. Missing outcomes are not zero.

## Usage

    python -m scripts.agent_adaptive_parameter_optimization --bundle evidence-pilot --expected-manifest-sha256 RETAINED-BUNDLE-DIGEST --request optimization-request.json --expected-request-sha256 RETAINED-REQUEST-DIGEST --selection-plan selection-plan.json --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --output parameter-research.json

Use actual retained evidence. New exclusive JSON output outside
preserved evidence, max 16 MiB. Inherited journal and replay limits.
No additional packages. Six regression cases include default parity,
fixed grid, final-return isolation, validation gating, tie behavior,
insufficient preserved evidence, request binding and exclusive output.
Full CI required before integration.

Selection optimism and multiple testing remain limitations. This is
not a statistically confirmed improvement, independent prospective
validation, account equity or profitability. Uses 9.6 statistical
probabilities, not the 11.5 ML candidate. Next: GTX 12.5
Champion–Challenger Models.

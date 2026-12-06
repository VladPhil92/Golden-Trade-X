# GTX 12.3 — Contextual Strategy Selection

Historical research, not a live strategy selector. Use the 12.1
multitimeframe regime screen, 9.6 frozen statistical probabilities and
9.7 exact shadow replay bridge. No broker connection or orders.

## Three separated windows

Retain a schema-1 JSON request with source (server, symbol,
offset_seconds), regime_checkpoint, training_checkpoint and
evaluation_checkpoint, each an increasing verified seq/event_hash
prefix. Pin its exact byte SHA-256 separately. First window fits
12.1 volatility reference on unique closes; second estimates scenario
probabilities and payoff tables using only new observations at least
24 hours after the first cutoff; third compares fixed policies after
another 24-hour embargo. Start regime confirmation from unknown in
each later window. Missing/pending context uses pooled estimates.
Reconcile original archives and scenario cohorts across prefixes.
Only exact origin hash, sequence and decision time joins are accepted.
Audit contradictions block research. Inadequate regime reference
blocks replay; in that case replay bytes are bounded and hashed but
not semantically validated.

## Contextual economic estimates

Require original 9.7 selection plan matching source and second/third
checkpoints, observation and tick CSVs, policy and provenance. Reuse
original exact matching, modeled cost and training sample/coverage
floors. Fit GTX 9.6 probabilities only on resolved training origins.
Fit pooled class-conditional arm payoffs only on matched training
opportunities. Context-specific estimates require at least ten matched
origins per primary scenario class and thirty resolved trades per arm
in that confirmed context, plus pooled arm eligibility. Shrink each
local mean return and downside mean toward the pooled class mean with
twenty pseudo-observations. These thresholds are fixed experimental
choices, not statistically calibrated. A sparse arm falls back to
its pooled class estimates; unknown or pending contexts use pooled
estimates for all arms. No forced trading based on context.

Apply the same frozen probabilities to both policies. Expected
utility is probability-weighted mean net R minus 0.25 times mean
downside R; zero-utility abstention and lexical tie-break remain.
Freeze both choices for every eligible observed holdout origin before
matching final economic outcomes, including unresolved origins.
Require existing final sample and 80% common matched coverage floors
and at least one matched origin with a contextual estimate before
reporting comparative metrics. Missing outcomes are not zeros.
Compare contextual vs pooled, all four fixed arms and abstention on
identical matched opportunities. Record all decisions and matched
ledger with digests. No choice or estimate fitted from final returns.

## Usage

    python -m scripts.agent_contextual_strategy_selection --bundle evidence-pilot --expected-manifest-sha256 RETAINED-EVIDENCE-DIGEST --request context-request.json --expected-request-sha256 RETAINED-REQUEST-DIGEST --selection-plan selection-plan.json --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --output contextual-policy.json

Use actual retained digests. Exclusive output outside preserved
evidence, 16 MiB maximum. Inherit existing replay/work and journal
limits. No additional dependency. Six regression tests cover
shrinkage, sparse/pending fallback, exact origin identity, final-return
isolation, insufficient preserved evidence, checkpoint binding and
exclusive output. Full CI required before integration.

No statistical significance, market completeness, prospective
validation, actual P&L, portfolio equity, or automatic strategy
promotion. Uses 9.6 probabilities, not the 11.5 ML candidate; no
requirement to infer live trading permission from 12.2 review alerts.
Next: GTX 12.4 Adaptive Parameter Optimization.

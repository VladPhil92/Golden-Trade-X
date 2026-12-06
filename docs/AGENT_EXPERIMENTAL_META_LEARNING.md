# GTX 12.7 — Experimental Meta-Learning

Offline historical selection of a learning rule for the GTX 9.6
conditional probability count model. This is a bounded episodic
meta-learning experiment, not neural meta-learning, a cross-market
transfer model or adaptation of the 11.5 ML champion.

## Seven chronological windows

Supply a verified 11.1 preservation bundle and independently retained
manifest SHA-256. The schema-1 JSON request contains source (server,
symbol, offset_seconds) and seven increasing seq/event_hash pins:

- training_checkpoint
- meta_update_1_checkpoint, meta_test_1_checkpoint
- meta_update_2_checkpoint, meta_test_2_checkpoint
- final_update_checkpoint, final_test_checkpoint

Retain the exact request byte SHA-256. Reconstruct each cohort at
its own pinned cutoff, reconcile earlier origins and resolved labels,
validate label witness chronology and enforce a 24-hour embargo from
the preceding cutoff. No reuse of earlier origins or late-resolving
test labels. Report each partition digest, eligible and unresolved
counts. Review-required preservation blocks the experiment.

Initial training requires 200 resolved origins and 30 per scenario
class and binary outcome. Each subsequent window requires 100 and 20
respectively. All seven require seven-day span. At least 800 distinct
resolved origins are necessary, not sufficient. If any initial or
meta-window floor fails, no method is selected; if either final window
fails, no final comparison is published.

## Learning rules

Every episode starts from the same cumulative history, initially
the training counts. Compare four fixed rules after receiving its
update batch:

- CUMULATIVE: add the batch to the prior counts using 12.6.
- FROZEN_HISTORY: ignore this episode's update for prediction.
- RECENT_ONLY: derive smoothed probabilities from only this batch.
- BALANCED_BLEND: average the frozen-history and recent-only
  predictive distributions with equal weights. For a context absent
  from either model, use that model's marginal prior.

All use the original Laplace and fixed 20-observation shrinkage
formula. Recent-only uses the update sample floor, not a claim
that it passes the original 200-origin training floor. Carry only
the cumulative count state forward to the next episode regardless
of scores. Test labels never enter that state. This compares
learning rules from common starting information rather than
independent long-running adaptive trajectories.

Score the four methods on both meta-test windows with joint
multiclass plus binary expansion log loss. Choose the smallest
equal-episode average (each episode receives equal weight despite
potentially unequal resolved counts). Ties favor cumulative, then
fixed declared order. Freeze the chosen rule before applying the
final update. Evaluate the chosen rule, cumulative and frozen
history on the same final origins, deduplicating identical methods.
Report Brier/log loss, prediction and model hashes, outcomes and
selected-minus-reference final joint loss differences. Negative
differences favor the selected rule. No final test label is used
for method selection or state fitting.

## Usage

    python -m scripts.agent_experimental_meta_learning --bundle evidence-pilot --expected-manifest-sha256 RETAINED-MANIFEST --request meta-request.json --expected-request-sha256 RETAINED-REQUEST --output meta-learning.json

Exclusive new JSON outside preserved evidence. Inherited journal
limits, maximum 10,000 resolved origins and 16 MiB output. No new
packages. Two meta episodes and one final episode do not establish
generalization, significance or economic superiority. No model
promotion, automatic learning rule changes, broker access or orders.

    python -m pytest tests/test_agent_experimental_meta_learning.py -q

Six synthetic regressions cover probability normalization, context
fallback, immutable shared history, isolation of meta and final test
labels, sample/chronology gates, preserved evidence and exclusive
output. Full CI required. Next: GTX 12.8 Uncertainty Intelligence.

# GTX 12.5 — Champion–Challenger Models

Offline paired predictive review, not production model replacement.
Champion denotes the original 11.5 historical validation winner;
Challenger is the original validation runner-up among the same six
fixed model families, ties resolved by their original declared order.
The comparison pair is frozen before accessing later evidence. Neither
model is deployed. No selection by original final or later returns.

## Evidence and chronology

Provide the original 11.1 preservation bundle and a later preserved
extension of the same journal, both with independently retained exact
manifest SHA-256 digests. Reconstruct the exact original 11.5 report
using its original dataset request and retained request digest.
Require the canonical report_sha256 in the new comparison contract.
The contract contains exactly schema (1), experiment_report_sha256,
comparison_checkpoint (seq/event_hash); retain its exact byte SHA-256.

The new checkpoint must strictly follow the original monitor and
original preserved snapshot. Verify the original snapshot tip in the
later journal chain; the comparison cutoff must satisfy a 24-hour
embargo from both original monitor and original snapshot tip.
Reconcile earlier and later scenario cohorts. Use only new origins
after the embargo, with labels resolved by the new pinned cutoff.
A later audit requiring review or an insufficient original experiment
blocks comparison. A later sample failing existing 100-origin, class,
binary and seven-day floors is explicitly insufficient. The observed
unresolved count remains visible; no invented labels.

Reconstruct the original training fits once through an internal
11.5 adapter (public report unchanged), reuse frozen preprocessing
and the two fixed candidate fits on the later feature matrix.
No fitting using comparison data, no saved executable model and
no new selection. Record exact pair, origin predictions, labels,
per-origin losses and their digests. The original report digest
must match on reconstruction, otherwise reject.

## Review criteria

Compare paired multiclass and binary expansion log loss and Brier
scores. Positive loss reduction favors the challenger. The review
candidate status requires all of the following fixed screens:

- Joint log loss reduction >= 0.02.
- None of the four component losses increases by more than 0.01.
- At least ten occupied nonoverlapping two-day UTC calendar blocks.
- At least 70% of occupied blocks have positive mean joint gain.
- The minimum joint gain after leaving out any single block is positive.
- Existing evaluation sample floors are satisfied.

Report block counts, mean gains, largest block share and minimum
leave-one-block-out gain. These are descriptive stability screens,
not statistical significance or an independent prospective experiment.
Calendar blocks may still be dependent. The thresholds are experimental
design choices, not calibrated acceptance probabilities. Passing
means CHALLENGER_REVIEW_CANDIDATE, never automatic promotion.

## Usage

    python -m scripts.agent_champion_challenger --original-bundle evidence-original --original-sha256 RETAINED-ORIGINAL --later-bundle evidence-later --later-sha256 RETAINED-LATER --dataset-request dataset-request.json --dataset-request-sha256 RETAINED-DATASET --comparison-request comparison-request.json --comparison-request-sha256 RETAINED-COMPARISON --output champion-challenger.json

Supply actual retained artifacts; no automatic checkpoint selection.
Exclusive JSON output outside both bundles, max 16 MiB. Inherit
journal and model limits. No new dependencies. Do not run model
reconstruction on a host actively collecting market evidence.
No authenticated source, independent timestamp, economic advantage,
official OOS, production model or order authority implied.

    python -m pytest tests/test_agent_champion_challenger.py -q

Six synthetic cases cover fixed pair, paired losses, block review
criteria, actual reconstructed model fits, future label isolation,
insufficient preserved evidence, request binding and exclusive output.
Full CI required. Next: GTX 12.6 Controlled Incremental Learning.

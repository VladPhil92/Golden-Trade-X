# GTX 12.6 — Controlled Incremental Learning

Offline incremental research for the GTX 9.6 conditional scenario
probability model. This is an actual additive update of sufficient
statistics, not a refit of the 11.5 ML champion or 12.5 challenger.
No automatic model replacement or execution authority.

## Four chronological windows

Use a verified 11.1 preservation bundle and an independently retained
manifest digest. The schema-1 request contains source (server, symbol,
offset_seconds), training_checkpoint, retention_checkpoint,
update_checkpoint and evaluation_checkpoint, each an increasing
seq/event_hash pin. Retain the exact request byte SHA-256 separately.
Use 24-hour embargoes from the preceding pinned cutoff, original
nonoverlapping scenario cohort and resolved labels known at each
window's own cutoff. Reconcile prefixes, reject revised origins or
resolved labels and validate their evidence witnesses. Audit review
blocks the experiment. Never reuse a holdout origin in the update,
including labels that resolve late in an earlier window.

Training uses the 9.6 floor of 200 resolved origins and 30 per primary
class and binary outcome. Each other window uses 100 and 20
respectively. All windows require the existing seven-day span.
Report observed eligible and unresolved counts and partition hashes.
The update is not performed if training, retention or update floors
fail. If the final floor fails, report the two learned states and
retention diagnostics but no final score or review candidate.

## Additive model versioning

Accumulate global and per-context counts of the four scenario classes
and the binary expansion outcome. Preserve exact original origin IDs
and decision-time range. Reject duplicate or out-of-order origins.
Freeze the original counts and verify its distribution equals 9.6
training fit. Copy the state and add only the update batch. Recompute
Laplace priors and the fixed 20-observation conditional shrinkage.
No count decay, old row replay or fitting on retention/final labels.
For this count model, additive updates are mathematically equivalent
to fitting the union of the original and update rows. Store both
states and distribution digests in the report, not executable models.

Compare the frozen and updated models on the earlier retention
holdout (a retrospective forgetting diagnostic) and the later final
holdout. Record paired predictions, observed labels, Brier and log
loss changes. Review candidate requires no component loss increase
greater than 0.01 in either holdout and final joint log loss
reduction of at least 0.02. These fixed descriptive thresholds
are not significance tests or proof of absence of forgetting.
No automatic promotion, rollback, retraining, deployment, or
economic performance claim.

## Usage

    python -m scripts.agent_controlled_incremental_learning --bundle evidence-pilot --expected-manifest-sha256 RETAINED-MANIFEST --request incremental-request.json --expected-request-sha256 RETAINED-REQUEST --output incremental-learning.json

Exclusive JSON output outside the evidence directory. Maximum 10,000
resolved origins in the four windows, 16 MiB report, inherited journal
limits. No new dependencies. Use actual retained digests and preserved
evidence, never an active journal.

    python -m pytest tests/test_agent_controlled_incremental_learning.py -q

Six synthetic cases cover additive parity, immutable state and batch
equivalence, holdout isolation, sample gates, adverse update,
preservation and request binding, and exclusive publication.
Full CI required before integration. Next: GTX 12.7 Experimental
Meta-Learning.

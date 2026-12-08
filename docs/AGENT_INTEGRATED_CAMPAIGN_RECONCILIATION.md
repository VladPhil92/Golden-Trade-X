# GTX 14.3 — Integrated campaign reconciliation

Offline observed-origin accounting, on the same registered 14.3 model.
No actual campaign activation, order execution or profitability test.

Retain the registration request and exact registration bytes, witness
policy and external receipts from the registration module. The evaluation
request has exactly schema 1, campaign_request_sha256, registration_sha256,
commitment_index_sha256 and sorted unique preservation_manifest_sha256.
Include all original training pins plus the final evaluation snapshots.
Pin the exact evaluation request bytes separately. The cutoff is fixed
to the registered window end, not chosen after inspecting outcomes.
Require a retained local checkpoint at or after window end for scoring.
No late-arriving labels are retroactively added; a missing label remains
unresolved. Later conflicts outside the cutoff are not evaluated here.

The index is an array ordered by origin_event_sha256, unique. Every entry
contains that origin hash and exact raw SHA-256 values for
decision_request_sha256, decision_artifact_sha256, envelope_sha256 and
receipts_sha256. Use a bundle root with one ordinary directory per exact
manifest hash, containing the original five preserved files; the
commitment root contains one ordinary directory per indexed origin
containing exactly decision-request.json, decision.json, envelope.json
and receipts.json. The module verifies all exact bytes and reconstructs
every submitted commitment through the existing registration verifier.
Do not synthesize or backdate receipts.

The full eligible observed nonoverlapping cohort is reconstructed from
the evaluation snapshots, independent of the index. Missing commitments,
blocked quorum, abstentions, unknown labels and candidate parity
mismatches stay in the ledger. Unexpected or tampered entries reject.
Training identity is reconstructed and compared after removing only
redundant witness memberships. A changed origin contract, model,
decision candidate, label, or quarantined conflict blocks evaluation.
Predictive Brier/log-loss and directional breakout agreement are only
scored when registration, all observed commitments, candidate parity,
all labels, checkpoint and existing 9.6 sample floors pass. Exactly seven-day
windows cannot meet the minimum seven-day observed decision span. The
reconciliation now reports the latest geometrically possible decision
(strict next M15 boundary plus four-bar horizon), maximum possible span,
and a blocking diagnostic if that span is insufficient. This is a
necessary condition only, not a guarantee of enough observed samples.
Existing registration bytes and sample floors remain unchanged. Choose
a feasible longer window before registration, never extend a frozen
campaign after observing results.
No claim of complete market capture or independent witness control.

    python -m scripts.agent_integrated_campaign_reconciliation --bundle-root retained-bundles --commitment-root commitments --campaign campaign.json --expected-campaign-sha256 RETAINED --registration registration.json --trust-policy witness-policy.json --registration-receipts registration-receipts.json --evaluation evaluation.json --expected-evaluation-sha256 RETAINED-EVAL --index index.json --output reconciliation.json

Existing 32-bundle and causal budgets per reconstruction; at most 1024
origins, 8 MiB index, 64 MiB aggregate commitment artifact bytes, 32 GiB
conservative cumulative revalidation input budget and 16 MiB output.
This is bounded offline verification, not a high-throughput live path.
Inputs exceeding the budget reject rather than subsampling. All output
paths are exclusive and outside evidence. Economic metrics and actual
P&L remain null. The separate matched-cost replay and official EA
comparison must be reconciled before any economic gate is promoted.

Tests exercise real preserved insufficient evidence, index integrity,
synthetic complete/blocked predictive screens and origin identity;
the existing full registration integration additionally checks a
genuinely signed commitment against a later preserved evaluation cohort.
Synthetic fixtures are not financial evidence.

The insufficient-registration fixture now explicitly verifies rejection
of a late-created training snapshot before using an original separately
preserved pre-window synthetic prefix. Boundary regressions exercise
aligned and off-boundary starts, exact seven-day windows and the first
geometrically feasible end. The full signed 100-origin integration and
capacity benchmark identified in audit #223 remain acceptance gaps.


### Interrupted publication remediation (audit A4)

The final reconciliation report is now written to a new temporary file
in the destination directory, flushed and fsynced, closed, and published
by an exclusive hard link. An existing final path is never overwritten.
A filesystem that does not support exclusive hard-link publication
rejects the operation instead of falling back to a non-atomic write.
Caught write/fsync/link failures clean up only the temporary file
created by this invocation; an interrupted process may leave an
unpublished temporary file, never a partially written final report.
This is atomic visibility, not a claim of directory-metadata durability
under power loss. Use a supported local filesystem (e.g. NTFS on
Windows), not an unsupported share. No automatic deletion of retained
reports. Three regression tests cover existing output, simulated fsync
failure, simulated link failure and clean retry. The new exact head
must pass Linux and Windows checks; tests have not been executed locally.


### Repeated registration verification (audit A3, bounded first remediation)

A reconciliation now constructs one invocation-local verified registration
context from original training bundles, the exact registration bytes,
the pinned trust policy and signed receipts. Every indexed commitment
still independently reconstructs its exact decision, training-model
binding and envelope and checks every receipt. Standalone verification
continues to construct a fresh context; no cross-run cache or externally
provided PASS report is accepted. Existing report bytes, model identity,
sampling criteria and all limits remain unchanged. The full preserved
signed-origin regression counts actual registration reconstructions and
requires exactly one for the report. Additional negative checks reject
a forged registration and prevent mutation of a returned screen from
altering the verified context.

This removes N repeated registration reconstructions for N indexed
commitments, compared with the former N+1 calls. It does not remove
decision-specific reconstruction, and the existing conservative 32 GiB
preflight work budget remains in force. No measured throughput claim:
the 100-origin signed passing-campaign integration and capacity
benchmark remain acceptance gaps. No trading authorization or new gate.

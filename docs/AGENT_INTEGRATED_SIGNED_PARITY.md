# GTX 14.3 — Integrated signed decision parity (single origin)

Independent offline verification task based on the integrated decision
engine already in main. Does not depend on the economic reference-price
correction. Reuses 14.3 exact decision reconstruction and 11.7
Ed25519 GENERIC_ARTIFACT receipt verification without modifying the
existing signature domain or prospective campaign protocol.

Inputs are the original preserved bundles and their pinned decision
request, exact output bytes from the integrated decision engine, a pinned
11.7 trust policy and the external signed receipt list for those exact
decision bytes. The verifier reconstructs the entire decision and
rejects byte mismatch, unknown origin, or a preservation checkpoint
after the requested decision (even if its later events would otherwise
be filtered out). The exact pinned manifest creation claims must be no
earlier than their checkpoints.

Count only valid distinct signatures with claimed receipt time at or
after the decision and every bundle's claimed creation, strictly before
the reconstructed horizon start, and inside the configured key validity.
If creation is too late, no qualifying interval exists. Retain per-witness
reasons, artifact, policy and model hashes. Exact decision reconstruction
can succeed with insufficient training and a recorded NO_TRADE abstention;
a quorum is not a directional model approval. Inputs and evidence remain
unchanged. No credentials, private keys or network operations.

    python -m scripts.agent_integrated_signed_parity --bundle preserved-a --request decision-request.json --expected-request-sha256 RETAINED-REQUEST --decision decision-report.json --trust-policy witness-policy.json --expected-policy-sha256 RETAINED-TRUST --receipts receipts.json --output parity.json

Exclusive output, 512 KiB report, existing 14.3 input and 11.7 signature
budgets. No signatures are generated in production code. Synthetic tests
use ephemeral keys solely for positive and negative verification.
Declared time and organization claims do not establish true independence,
trusted timestamp, prospective registration or market source authenticity.
This is the first single-origin parity task; campaign-wide preregistration,
complete origin accounting, independently witnessed collection, economic
parity and empirical validation remain open. No gate is promoted.

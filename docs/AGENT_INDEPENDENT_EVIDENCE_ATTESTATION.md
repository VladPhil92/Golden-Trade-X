# GTX 11.7 — Independent Evidence Attestation

Offline verification of externally signed receipt statements. This is
an initial witness-signature layer, not a timestamp authority, PKI,
notary service or broker attestation. No private keys are handled by
the production module. Use externally established public keys and
independently retained trust policy bytes/digest. PyCA cryptography
51.0.1 compatible patch releases implement Ed25519 verification.

## Trust and receipt contracts

Trust policy JSON schema 1 contains exactly schema, trust_domain,
threshold and witnesses. Use 2–8 witnesses and a threshold of at least
two, at most the witness count. Each witness contains witness_id,
organization_id, public_key_hex (32 raw Ed25519 public-key bytes as
lowercase hex), valid_from_utc and valid_until_utc (exclusive).
Identifiers are 1–64 ASCII letters/digits/underscore/dot/hyphen and
start with a letter or digit. Duplicate keys, IDs or organization IDs
(case-insensitive identifiers) are rejected. UTC times are positive
integer epoch seconds through 2100-01-01 UTC. Retain the exact policy
SHA-256 independently BEFORE collecting statements. The policy's
declared organizations are not proof of independent ownership.

The external witness must receive the exact artifact and sign a
statement with the following fields (the Python statement() function
constructs the message):

- domain: GTX_EXTERNAL_EVIDENCE_RECEIPT_V1
- schema: 1
- trust_domain: exact policy domain
- trust_policy_sha256: SHA-256 of exact policy bytes
- witness_id: exact configured identifier
- subject_kind: GENERIC_ARTIFACT, FORWARD_REGISTRATION or FORWARD_PREDICTION
- artifact_sha256: SHA-256 of exact received bytes
- artifact_bytes: exact byte length
- received_at_utc: witness's claimed receipt time

Sign the canonical bytes from scripts.agent_scenario_intelligence.encoded
(no appended newline). Each receipt is a JSON object containing exactly
statement and signature_hex (64 signature bytes as lowercase hex).
The receipts file is an array with at most one receipt per witness.
Production code only verifies; external signing and secure key custody
are separate responsibilities. Invalid signature, unknown witness,
duplicate receipt, wrong policy or subject binding rejects the report.

## Time screening and limitations

For generic artifacts there is only the claimed key validity interval.
For 10.9 frozen registration, claimed receipt time must be at or after
registration cutoff and strictly before window start. For prediction,
at or after claimed decision time and strictly before horizon start.
Both also require the declared key validity interval. Valid signatures
with out-of-window times remain visible but cannot satisfy the quorum.
Forward artifacts are screened for model, status, authority denial and
timing/identity fields; they are NOT semantically reconstructed against
the journal by this module. Use 10.9 separately for reconstruction.

A signature quorum establishes verification under the supplied keys,
not witness independence, key revocation status, trusted clock accuracy,
externally authenticated policy, independent timestamp certification,
genuine prospective commitment, source authenticity, release attestation
or profitability. Those flags remain false even for a successful quorum.
There is no RFC 3161 integration or external service in this phase.
A generic receipt over a manifest signs that manifest's bytes, not
the correctness of referenced files; verify the bundle separately.

## Usage

    python -m scripts.agent_independent_evidence_attestation --artifact prediction.json --kind FORWARD_PREDICTION --trust-policy witness-policy.json --expected-policy-sha256 RETAINED-POLICY-DIGEST --receipts external-receipts.json --output attestation.json

Supply real out-of-band retained policy digest and external receipts;
do not create fictitious signers or backdate receipts. Limits: artifact
32 MiB (128 KiB forward artifacts), policy 16 KiB, receipts 64 KiB,
report 128 KiB. Exclusive new JSON output. No network or journal access.
No orders or trading authority.

    python -m pytest tests/test_agent_independent_evidence_attestation.py -q

Six synthetic tests use ephemeral keys and actual Ed25519 signatures
for quorum, changed bytes, invalid signatures, duplicates, claimed
deadlines, authority screening and exclusive output. Full CI and
dependency security audit required before integration.

Next: 11.8 Operational Security & Fault Tolerance.

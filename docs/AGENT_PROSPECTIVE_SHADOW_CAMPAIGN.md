# GTX 11.9 — Prospective Shadow Campaign

Offline reconciliation of the existing 10.9 shadow protocol with the
11.7 Ed25519 witness receipt verifier. This module does not start a
campaign, generate signatures, schedule predictions, connect to MT5 or
trade. Use 10.9 register/commit at the actual prospective times, retain
each exact artifact, and arrange external witnesses separately.

## Campaign contract and evidence

Retain a JSON contract with exactly schema (1), registration_sha256
(exact registration bytes), and trust_policy_sha256 (exact 11.7 trust
policy bytes). Retain its exact SHA-256 independently before the
declared campaign begins. The original registration request and frozen
registration are required; both are reconstructed from the original
journal prefix. The 10.9 model is the frozen GTX 9.6 statistical model,
not the ML candidate from 11.5.

Retain the 11.7 registration receipt array, and an ordered prediction
index array. Each entry has exactly origin_checkpoint (seq/event_hash),
prediction_sha256 (exact 10.9 commitment bytes), and receipts (11.7
signed receipt array). Order by increasing origin sequence; no duplicate
or out-of-window origins. No fabricated receipts or backdated signatures.
The later evaluation must use a verified 11.1 preservation bundle,
its retained manifest digest, and an explicit evaluation checkpoint
after registration. Use a separate output path.

## Scoring gate

Reconstruct all eligible observed nonoverlapping origins and reconcile
the registration and evaluation cohorts. Rebuild each submitted
prediction from its causal fields, validate the exact digest and original
archive event before its horizon, and verify signatures against the
pinned trust policy. A witness's claimed receipt time must be at or after
the archive time, within key validity, and strictly before horizon start.
The registration requires its own quorum before the declared window.
Invalid signatures or unexpected entries reject evaluation; missing
entries or insufficient quorum stay in the denominator. Score only
when the registration quorum, every eligible observed prediction
quorum, resolved outcomes, elapsed window and 10.9 sample floors
are all satisfied. Otherwise conditional and baseline metrics are null.
An insufficient registration cannot carry signed commitments. Audit
contradictions block research or reject invalid reconstruction.
Retain signature diagnostics, original outcome witness ledger and
report digest. This is not independent timestamp certification.

## Usage

    python -m scripts.agent_prospective_shadow_campaign --bundle evidence-campaign --expected-manifest-sha256 RETAINED-EVIDENCE-DIGEST --request forward-request.json --registration registration.json --campaign campaign.json --expected-campaign-sha256 RETAINED-CAMPAIGN-DIGEST --trust-policy witness-policy.json --registration-receipts registration-receipts.json --prediction-index prediction-index.json --evaluation-checkpoint evaluation-checkpoint.json --output shadow-campaign.json

Inherit 10.9 registration and sample limits, 1,024 observed origins,
8 MiB signed index and 16 MiB report. Output exclusive, outside preserved
evidence. No additional packages beyond 11.7. Distinguish verified
signature statements from proof of independent key control, authenticated
clock, source identity, complete market capture, genuine preregistration
or actual profitability. All authorization and certification flags remain
false even for scored campaigns. No economic or operational gate bypass.

    python -m pytest tests/test_agent_prospective_shadow_campaign.py -q

Six synthetic tests include actual ephemeral Ed25519 signatures,
complete and incomplete cohort gates, archive time bounds, tampering,
index ordering and a preserved insufficient journal. Full CI required.
Next: 11.10 Institutional Release Audit.

# GTX 10.9 — Prospective DEMO Validation (shadow protocol)

Operator-run research protocol for fixed-window scenario forecasts. It does
not connect to MetaTrader or submit DEMO orders. It complements, and does
not replace or bypass, the existing forward-demo EA readiness gates.
It uses the 9.6 frozen conditional and marginal probability models, not
the 10.6 nested ML policy or the 10.8 economic simulation.

## Registration and commitments

Use a stable, consistent journal copy. Request schema 1 has exact fields
source (server, symbol, offset_seconds), declared_source_type (DEMO_SHADOW
or SYNTHETIC), training_checkpoint, registration_checkpoint,
window_start_utc and window_end_utc. Checkpoints contain seq and event_hash.
The registration prefix must follow or equal training and precede the
window. Window starts at least 24 hours after the training cutoff and
lasts 7–90 days. Freeze original training model and bind exact request
bytes, source and registration cohort. The existing 200 resolved training
and class/span floors must pass before any prediction commitment.

For each eligible greedy nonoverlapping origin, use its exact checkpoint
as the prediction prefix. Require an unresolved origin at the checkpoint
and a future four-M15-bar horizon wholly within the registered window.
Compute both probability vectors from causal origin features and the
frozen training model. Save the exact prediction artifact and retain its
SHA-256 and origin checkpoint independently before the horizon begins.
Retain the registration artifact and its exact-byte digest independently
before the registered window begins. An external witness or trusted
timestamp service is necessary for actual prospective attestation.
Local command execution against an old prefix is reconstructible after
the fact and does NOT prove the forecast existed at the claimed time.
The declared DEMO source is not authenticated.

## Reconciliation

Submit the retained receipt list in increasing origin sequence order.
Each receipt has exactly origin_checkpoint and prediction_sha256.
The evaluator recomputes the registration and predictions from original
evidence and compares externally supplied digests, rejecting unexpected
origins, duplicate or tampered receipts, and conflicting source bars.
The full eligible cohort is the denominator, not only successful
predictions. Missing receipts and unresolved committed labels are
explicit. Suppress scores unless the window has elapsed at the chosen
checkpoint, all eligible origins are committed and resolved and the
existing 100-origin, 20-per-class/binary and seven-day evaluation floors
pass. Later outcome witnesses and availability are retained. This is
conditional on observed archives, not proof of capture completeness.
No independent timestamp verification, economic return, profitability,
calibration certification, official OOS or order permission follows.

## CLI

    python -m scripts.agent_prospective_demo_validation register --db research-copy.sqlite --request forward-request.json --output registration.json

    python -m scripts.agent_prospective_demo_validation commit --db research-copy.sqlite --request forward-request.json --registration registration.json --expected-sha256 <retained-registration-digest> --checkpoint origin-checkpoint.json --output prediction-001.json

    python -m scripts.agent_prospective_demo_validation evaluate --db research-copy.sqlite --request forward-request.json --registration registration.json --expected-sha256 <retained-registration-digest> --checkpoint evaluation-checkpoint.json --receipts retained-receipts.json --output forward-report.json

The CLI prints exact artifact digest. Use real pinned values and retain
the originals separately. No automation or trusted timestamp service
is included. Output exclusive JSON; no writes to journal. Request 16 KiB,
registration and prediction 128 KiB, report/receipt list 8 MiB, 1,024
eligible origins/receipts, inherited 10,000-event prefix ceiling. These
bounds do not guarantee runtime or memory. The 96-attempt pilot does
not meet the initial training floor. Do not run on active capture.

Six synthetic regression tests cover insufficient evidence, prefix
commitment, subsequent reconciliation, omitted and altered receipts,
label-independent prediction, and exclusive export. CI pending.
Next: 10.10 Institutional Readiness Assessment, integrating evidence
and unresolved gates without granting execution authority.

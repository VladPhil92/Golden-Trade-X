# GTX 11.2 — Unified Empirical Research Pipeline

Offline operator-run orchestration of a verified 11.1 preservation bundle.
No connection to the live journal, broker, orders or automatic recovery.
Use the exact independently retained preservation manifest SHA-256.

## Stages

Verify the preservation bundle by reconstruction; copy the standalone
database to a private temporary directory and bind its bytes and tip.
Recheck the preserved audit request and report bytes. The pipeline
always exports the preserved empirical audit and recomputed 10.10
institutional assessment. With an optional original 10.3 dataset
request, bind every explicit source/checkpoint to the verified tip.
Reconstruct the base dataset once, share that body with the 10.4
feature engine, and share the resulting feature matrix with 10.5.
Existing standalone module APIs and output formats remain unchanged.
Verify the intermediate body hashes and retain full stage artifacts.

The 10.10 assessment optionally runs the original 10.6/10.7 walk-forward
and statistical analysis, 10.8 economic analysis, 10.9 shadow protocol
reconciliation and independent 9.11 execution rehearsal. It retains
their distinct scopes and shared anchor. These are not evidence of
the same deployable model. Complete original input groups are required.
A conflicting anchor blocks dependent research; insufficient data
produces explicit insufficient statuses rather than invented scores.
No automatic checkpoint selection, training on incomplete samples,
external timestamp attestation or operational authorization.

## Usage

Pilot audit and inventory assessment:

    python -m scripts.agent_unified_empirical_pipeline create --bundle evidence-pilot --expected-manifest-sha256 RETAINED-PRESERVATION-DIGEST --destination research-pilot

Add --dataset-request dataset-request.json and optionally
--walk-request walk-forward-request.json to run the corresponding
historical experiments. Both require actual retained source/checkpoint
values. Optional economic group: --selection-plan, --observations,
--ticks, --policy, --provenance, --capital-plan. Optional forward group:
--forward-request, --registration, --receipts, --evaluation-checkpoint,
--registration-sha256. Optional --execution-request is synthetic only.
Use original 10.10 input contracts. Preserve original request and quote
files separately: the pipeline manifest retains their exact byte hashes,
not copies of all inputs.

New destination outside the preserved evidence directory contains
empirical-audit.json, institutional-readiness.json, optionally
historical-dataset.json, advanced-features.json, ml-benchmark.json,
and pipeline-manifest.json written last. Keep the printed output
manifest digest separately. A failed publication is not a valid
complete package. Verify published bytes without rerunning models:

    python -m scripts.agent_unified_empirical_pipeline verify --directory research-pilot --expected-manifest-sha256 RETAINED-PIPELINE-DIGEST

Verification checks the exact manifest and artifact bytes, not
independent scientific validity. To reproduce research, create another
destination from the original evidence and requests. Fixed seeds and
software versions do not guarantee cross-platform bitwise equivalence
of fitted models. Inherited upstream limits apply, plus 128 MiB total
output and 64 KiB manifest. No hard runtime guarantee. No new packages.

Seven synthetic regression tests cover pilot-only output, stage parity,
source/checkpoint binding, conflicting evidence, incomplete groups,
tampering and exclusive publication. Full CI required before integration.

Next: 11.3 Historical Data Expansion. Expand evidence without
fabricating historical receipt times or merging unrelated sources.

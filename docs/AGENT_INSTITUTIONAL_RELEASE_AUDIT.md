# GTX 11.10 — Institutional Release Audit

This is a local research-release review, not an institutional production
release or a replacement for the existing official EA campaign gate.
The tool never authorizes execution, promotion or use of capital.

## Technical inventory

Inspect the registered agent modules, ten GTX 11 phase test files,
registry and permission files, requirements and exact direct dependency
lock, README, lock checker and four selected CI workflow definitions.
Hash exact file bytes, parse Python source for syntax without executing
target modules, and check capability catalog consistency, declared
package metadata and dependency lock completeness. Recheck fingerprints
before returning. Missing, unsafe or syntactically invalid source files
are flagged. Package availability is not runtime compatibility.
A local source-scope digest is not a Git commit or full repository
attestation. The tool does not run tests or query GitHub. Obtain the
actual four workflow results for the exact reviewed release separately.

## Evidence review

Optional input pairs consist of a path and an independently retained
SHA-256 of the exact manifest/report bytes (not the internal report
body digest). Evidence preservation is reconstructed via 11.1.
11.2 pipeline, 11.3 historical expansion and 11.8 worker outputs are
checked by their original bundle verifiers. These verify retained
bytes, not all underlying experiments. With a preserved journal,
verify the same manifest and exact source/checkpoint lineage for
pipeline, worker and applicable historical reports. Use a private
copy for journal verification, never an active journal.

Optional individual reports: 11.4 performance, 11.5 model experiment,
11.6 model economics, 11.7 attestation and 11.9 shadow campaign.
Verify exact retained bytes, expected model/schema, canonical body
digest and authority denial. This does not reconstruct the reports or
validate their complete semantics. If both model and economic reports
are provided, verify exact report digest, request, source, evidence,
checkpoints and model status lineage. Missing evidence is explicit.
Separate expansion and witness scopes are not automatically matched to
the other experiments. A signed 9.6 shadow model is not the 11.5 ML
candidate. No aggregate readiness percentage or automatic promotion.

## Usage

Local technical screen:

    python -m scripts.agent_institutional_release_audit --output release-audit.json

With retained evidence and results:

    python -m scripts.agent_institutional_release_audit --evidence evidence-pilot --evidence-sha256 RETAINED-EVIDENCE-DIGEST --pipeline research-pilot --pipeline-sha256 RETAINED-PIPELINE-DIGEST --output release-audit-with-evidence.json

Other optional pairs: --expansion / --expansion-sha256, --worker /
--worker-sha256, --performance / --performance-sha256,
--model-experiment / --model-experiment-sha256, --model-economics /
--model-economics-sha256, --attestation / --attestation-sha256,
--shadow-campaign / --shadow-campaign-sha256.
Use original artifacts and actual independently retained digests.

Exclusive JSON output (2 MiB), outside reviewed bundles.
Inherited artifact size limits; source scope 2 MiB per file and
32 MiB total. Reject conflicting or invalid input; no repair or
automatic retries. All release and trading authority flags remain
false. Independent source, release/runtime attestation, sufficient
data, same-policy statistical/economic and prospective validation,
official EA OOS/DEMO gates, broker reconciliation and separate
operational authorization remain outstanding.

Six tests cover catalog, evidence reconstruction, real pipeline bundle
verification, synthetic retained report linkage, digest/authority/pin
rejection and exclusive output. Full CI required.

GTX 11 implementation roadmap closes at 11.10, not operational
acceptance. GTX 12 Adaptive Trading Intelligence is a proposed next
cycle. Empirical evidence and validation must guide any adaptive model
changes; no automatic promotion or deployment.

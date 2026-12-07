# GTX 14.3 — Critical integration and stability audit (2026-12-07)

Status: review required. Independent offline audit under existing 14.1–14.3 and future 15.1/15.6 obligations; not a new phase, release attestation or authorization. Base main `95cc8f86c9168548e22cbf926d166518adf54009`; pending #222 head `e19c6b0e45dffe2491b921387314b0b1d41e6ccc` inspected separately. Plan Maestro 2.0 #212 merged as `49771e9cdd3fb7cac7a909bdd98ed6136c84825d`. No broker/terminal access, local tests, production data, or financial results. Findings are static analysis and GitHub metadata, not independently executed regression tests.

## Recorded checks and governance

| PR | Exact head | CI | Security | MQL5 Windows Verification | Reproducible Validation | Review |
|---|---|---|---|---|---|---|
| [#219](https://github.com/VladPhil92/Golden-Trade-X/pull/219) | d71ea594bb6050208b9d8efaa5b698b4b16ed3b1 | success | success | success | success | none returned |
| [#220](https://github.com/VladPhil92/Golden-Trade-X/pull/220) | 9b901b27ebdf8caab338028c2b6930b018f650fb | success | success | success | success | Codex COMMENTED on earlier 2d7deadda5; no approval returned; P2 thread unresolved/outdated |
| [#221](https://github.com/VladPhil92/Golden-Trade-X/pull/221) | 0f4b2fb34318e91644bda75b9d083edbf89f41b5 | success | success | success | success | none returned |
| [#222](https://github.com/VladPhil92/Golden-Trade-X/pull/222) | e19c6b0e45dffe2491b921387314b0b1d41e6ccc | in progress | success | success | success | none returned |

At inspection, #219–221 merged, #222 open and mergeable. The push workflows for base main were Security, Windows and Reproducible Validation successful, CI in progress. PR #222 CI had Python tests + coverage in progress; other ten returned jobs successful. These are point-in-time results, not perpetual status; recheck exact head/merge candidate. Repository protection settings and out-of-band reviews were not inspected. Absence of recorded approval is a governance evidence gap; do not represent it as proof of unauthorized integration.

## Architecture and findings

Positive: causal evidence is verified from retained original manifests; decision uses the same training fit helper as matched economic replay; registration pins model and policy and projects only redundant witness memberships; #222 reuses commitment verification, retains missing commitments and unresolved outcomes, leaves economic results null and authority false. #221 is maintenance of 14.1, not a conflicting new phase. No order path is added in #222. Review scope: the causal dataset, integrated decision, probability policy, registration, #222 full changed Python module and relevant tests, preservation read helper; not the entire repository.

### A1 — High: incompatible minimum campaign duration / sample span (main + pending #222)
`scripts/agent_integrated_campaign_registration.py:request` permits 7–90 days. `scripts/agent_probabilistic_intelligence.py:summary` requires MIN_SPAN = 7 days between first and last decision, plus 100 test observations, 20 per class and expansion balance. `#222:eligible` requires window_start <= decision < horizon_start < horizon_end <= window_end. For an exact seven-day window every decision is strictly before window_end, so max(decision)-min(decision) < 7 days. Even perfect coverage cannot score. This is a static mathematical proof, not an executed test. The request contract can admit an intrinsically insufficient campaign.
Action before 14.3 closure: define explicit feasibility diagnostic and preregister a longer window accounting for horizon and observed coverage; review any registration contract change with owner, preserve old artifacts, do not lower MIN_SPAN or alter a frozen campaign. Tests: exact 7 days impossible; boundary around last feasible decision; longer feasible synthetic sample; legacy requests explicitly insufficient rather than mislabeled. No automatic change to window or sample floors.

### A2 — High: no complete signed passing campaign end-to-end regression (#222)
`test_full_sample_floor_and_missing_or_rejected_commitments` builds a ledger with synthetic success flags and calls summarize directly; it does not exercise receipt verification, preserved bundles, identity projection and full report on 100 signed observations. The extended full preserved regression verifies one signed origin and intentionally produces no metrics. Both useful, but not sufficient to prove the entire successful path. Action: add full preserved synthetic passing cohort with >=100 eligible, >=20 per class, >=7-day decision span and real ephemeral signatures; repeat with a missing envelope, invalid signature, late outcome and changed model; verify byte-identical report on repeat and no authority. Do not replace existing negative fixtures.

### A3 — Medium/high: capacity and repeated evidence verification (#222)
`load_entries` charges 4*(training bytes + decision bundles bytes) per commitment against 32 GiB; causal MAX_BYTES = 256 MiB, MAX_BUNDLES = 32. At 100 commitments, even ignoring initial work, average combined size must remain below 81.92 MiB to fit; 32 GiB/(4*100). Training and decision bundles share pins and the verifier reconstructs many identical artifacts. This is a static capacity constraint, not measured performance. A 30–90 day campaign with multiple training/evaluation sessions may hit the 32-bundle or work limit, even with valid evidence. Action: representative synthetic capacity benchmark at 100 and more commitments; profile time, peak RSS, temporary disk and exact report hash; if necessary reuse verified immutable evidence in an explicit bounded context keyed by digest/source/cutoff, with negative tests for changed bytes and stale cache. Do not raise budgets blindly.

### A4 — Medium: interruption during exclusive publication (#222)
`main` uses `args.output.open("xb")` followed by write; exclusivity prevents overwrite but does not make publishing atomic. Interruption or disk-full can leave a partial report at final path and prevent retry. Action: reuse existing safe atomic/exclusive publication primitive if available, or design a fail-closed publish protocol with no overwrite; regression for existing destination, failed write and restart. Verify on Windows/Linux. Do not delete existing evidence automatically.

### A5 — High acceptance gap: observed cohort is not complete market evidence
Evaluation request selects original snapshots; all observed eligible origins are reconciled, but missing market observations or entirely omitted snapshots cannot be counted from the supplied set alone. #222 correctly sets campaign_completeness_verified, preregistration_verified, witness_independence_verified, economic_parity_verified false. Do not reinterpret predictive scoring as G2 completion. Bind externally preregistered acquisition/session schedule, exact terminal journal checkpoints and expected/missing slots; independently verify witness/time authority; retain distinct missing/out-of-window/abstention statuses. Validate matched costs/EA baseline for the exact same policy before G2 acceptance. The seven-day horizon boundary and late archival exclusions need explicit preregistration, not post hoc adjustment.

### A6 — High governance and deployment gap
Three recent merges have no recorded independent APPROVED review; #220's Codex P2 thread is outdated but unresolved. Main integration tests not fully completed at audit time. Require an independent reviewer to inspect the exact merged heads and #220 projection regression, record findings and close threads only after review. Check main CI and exact #222 head before integration; owner authorizes merge separately. No weakening branch controls or self-approval. Windows CI is not a sustained local MT5 capture or a live broker validation.

## Ordered acceptance actions

1. Recheck #222 CI and independent review; address A1/A2 before closure in the existing phase/PR or bounded follow-up after review. A3/A4 require explicit disposition and test evidence before phase acceptance; no dependent PR stacking.
2. Record retrospective review evidence on #219–221 and verify main post-merge checks. Retain #221's fail-closed clock incident categories and validate a separate authorized read-only session when operator evidence is available; do not touch the active capture.
3. Establish preregistered evidence completeness and same-policy economic/EA comparison (A5); no positive financial conclusion until genuine retained evidence and independent assessment.
4. Advance 14.4 implementation only after dependency acceptance under roadmap; G1/G2 empirical acceptance remains unverified. G3–G5 not approved by this audit. Keep horizon 15.10.

Verdict: engineering progresses coherently but stability and acceptance are not yet demonstrated. GO for bounded offline remediation/review; DEFERRED for G2 acceptance and downstream operational deployment. No actual orders, permission changes, secrets, interlocks, limits, local computer or active capture modifications. This document does not change roadmap, tests, workflows, gates or protections.

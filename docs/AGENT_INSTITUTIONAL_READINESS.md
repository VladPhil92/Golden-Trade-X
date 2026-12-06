# GTX 10.10 — Institutional Readiness Assessment

Read-only operator research assessment, not an execution gate. The final
GTX 10 module recomputes selected upstream analyses from original inputs
and a single verified, pinned journal prefix. No imported report can
assert readiness. Existing operational EA gates remain separate.

## Evidence dimensions

| Panel | Source | Scope |
|---|---|---|
| Technical | 9.1 registry | Local source/package metadata, not CI attestation |
| Data | 10.1 audit | Pinned archive consistency and sample screening |
| Predictive | 10.6 walk-forward | Nested ML historical outer predictions |
| Statistical | 10.7 paired blocks | Approximate conditional historical uncertainty |
| Economic | 10.8 capital sensitivity | Frozen scenario policy, nominal closed index |
| Prospective | 10.9 commitment protocol | Frozen 9.6 local shadow forecasts |
| Execution | 9.11 drills | Independent synthetic rehearsal |

Inventory-only assessment requires no journal. For historical analyses,
provide the 10.1 audit request and a stable journal copy. All historical
components must use the same exact server, symbol and clock offset and
checkpoints within that audit prefix. Recompute the walk-forward report
once and use that exact result in statistical analysis. Verify local
component hashes and explicit authority denials. Summarize scope-specific
results; retain original reports and inputs for detailed audits.

A conflicting or invalid anchor audit blocks requested downstream
historical analyses; omitted inputs stay NOT_PROVIDED. An incomplete
input group is rejected. Insufficient evidence stays insufficient.
Invalid supplied evidence in a running component rejects the assessment.
Independent synthetic execution drills remain separate. No same-policy
end-to-end claim: the historical ML policy, frozen scenario economic
policy and shadow forecast model differ, even with matching source.
Local source metadata and component hashes do not authenticate a release,
source, clock or prospective receipt timestamp.

The top-level status is always RESEARCH_ONLY_NOT_READY_FOR_EXECUTION.
Eight independent requirements remain outstanding: independent release
and runtime attestation; source, clock and completeness attestation;
preregistered prospective predictive evidence; independent statistical
validation; independent economic validation of the same deployment policy;
official EA OOS and forward DEMO gate; current account margin, risk
and broker reconciliation; and separate explicit operational authorization.
No weighted percentage, optimization, model promotion or trading authority.
Passing component screens cannot substitute for those gates.

## CLI

Inventory only:

    python -m scripts.agent_institutional_readiness --output readiness-inventory.json

Data and predictive/statistical assessment:

    python -m scripts.agent_institutional_readiness --db research-copy.sqlite --audit-request audit-request.json --walk-request walk-forward-request.json --output readiness-research.json

Optional complete economic group: --selection-plan, --observations,
--ticks, --policy, --provenance, --capital-plan (original 10.8 inputs).
Optional complete forward group: --forward-request, --registration,
--receipts, --evaluation-checkpoint, --registration-sha256 (original
10.9 inputs and retained digest). Optional --execution-request
(original independent 9.11 synthetic request). All file options accept
paths. Do not provide an active journal. Input bounds inherit original
modules; report is limited to 8 MiB and written exclusively to a new JSON
file. Combined recomputation is not a hard runtime/memory guarantee.
No network or broker access, live orders, journal mutation or new packages.

    python -m pytest tests/test_agent_institutional_readiness.py -q

Eight synthetic regression cases cover inventory-only, shared pinned
analysis, conflict blocking, source/checkpoint mismatch, hash and authority
checks, incomplete input groups, exclusive output, and economic/forward
composition on insufficient evidence.

GTX 10 roadmap implementation ends here. Next priority: reconcile the
actual pilot capture, retain evidence and conduct controlled empirical
validation before planning a further operating release. No proof of
profitability or operational readiness is implied by implementation.

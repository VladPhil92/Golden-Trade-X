# GTX-QRL 8B.13 — Evaluation registration

This offline contract binds the exact bytes of the replay policy, nominal risk
limits, integrated evaluation plan and declared capture source identity before
a later evaluation. Freeze validates the existing 8B.12 plan without reading
market observations or ticks. Keep the resulting SHA-256 independently (for
example in a protected, externally timestamped record) before observing the
reserved evaluation window. Do not treat an already observed window as
prospective merely because a registration is created now.

The source contract is a JSON object with exactly these keys:

- source_type: demo, strategy_tester or synthetic
- server and clock_id: exact values from the expected capture provenance
- git_sha: full capture build commit, lowercase hexadecimal
- preset_sha256: exact 64-character lowercase hexadecimal preset digest
- symbols: sorted, unique array of one or two exact broker symbol names

Use the actual source values, not placeholders. The contract does not prove
source authenticity or bind the evaluator build itself; separately retain the
evaluation repository commit and environment. Broker epoch is not asserted to
equal UTC. No timestamp is supplied by the tool: local hashes alone cannot
prove that a registration predates observation, and an operator can regenerate
a registration if its digest is not independently retained.

From repository root, after selecting the intended evaluation policy and
future reserved window:

    python -m scripts.agent_evaluation_registration freeze --policy policy.json --limits limits.json --plan integrated-plan.json --source-contract source-contract.json --output registration.json

Record the printed output_sha256 separately. Later, with original verified
shadow CSV and quote CSV, run:

    python -m scripts.agent_evaluation_registration evaluate --registration registration.json --expected-sha256 RETAINED_DIGEST --observations observations.csv --ticks ticks.csv --provenance provenance.json --policy policy.json --limits limits.json --plan integrated-plan.json --source-contract source-contract.json --output registered-evaluation.json

Replace RETAINED_DIGEST with the independently retained hash. Evaluation rejects
changed configuration bytes, mismatched source or symbol set, and original
evidence failing the existing 8B.12 checks. It recomputes all integrated
diagnostics instead of trusting a submitted report. A registration match is
not evidence of an edge, independent prospective registration, official OOS,
or authority to trade. Synthetic inputs remain insufficient under 8B.12.
No automatic strategy selection, account access, broker connection, live order,
capture restart, or SQLite mutation. Existing capture can continue unchanged.

The current local PowerShell observation count is not itself an 8B.12 shadow
and tick dataset. Reconcile the actual capture journal and acquire the
required original quote/observation files before attempting evaluation.

# GTX 14.3 — Signed observed-campaign economic replay

Bounded first integration of prospective signed decision reconciliation and
the existing matched hypothetical bid/ask replay. This is not actual broker
execution, independent economic validation, official EA OOS or approval.

Before campaign start, retain and sign exact economic contract bytes
(schema 1, campaign_request_sha256, registration_sha256, policy_sha256,
clock_id, git_sha, preset_sha256, execution_convention
NEXT_M15_BOUNDARY_SHARED_SNAPSHOT_THEN_COST_AWARE_TICK_REPLAY). The policy
digest binds the original ReplayPolicy bytes, including costs and window.
Use the same pinned witness trust policy as registration. Claimed receipt
quorum must be between registration's not-before claim and window start,
exclusive at the end. The original campaign registration schema is unchanged;
a separate signed economic contract does not retroactively certify it.

At evaluation, supply original campaign/registration/receipts/index/bundles,
the separate signed economic contract, the original replay request and
observations/ticks/policy/provenance. Exact source type, source/offset, clock,
build, preset, policy, cutoff/window and evaluation pin set must agree.
Reconstruct the predictive campaign through its existing verifier; never
accept a user-supplied PASS report. If predictive or signature checks fail,
keep every observed eligible origin and null net R, with no aggregate
comparison. If passed, reconstruct the same evaluation cohort and compare
its digest, use the registered frozen fit, bind every origin, horizon,
contract and conditional hypothesis to its signed ledger, and replay all
existing arms on the same retained quote path and reference snapshot.
No fit on evaluation outcomes. Preserve missing/censored paths as null;
use existing sample, coverage and conditional-trade floors. Withhold
aggregate metrics on blocked screens; retain descriptive common-complete
comparison only when screens pass. No profitability or authority flag
becomes true. A scored screen is not independent verification.

The declared capture schedule screen remains separate and no full market
coverage is inferred. The official EA baseline, independent trusted time,
witness/source authentication, actual execution, 100-origin economic
integration and financial validation remain outstanding. Do not lower
existing budgets or floors; use stable closed evidence. Shared atomic
publication helper, 16 MiB output, inherited replay and reconciliation
limits. No active captures, terminal access, credentials or orders.

CLI: python -m scripts.agent_signed_campaign_economic_replay --help

Three synthetic regressions: binding and provenance mismatch; exact
observed denominator, signed hypothesis and actual two-sided quote replay;
blocked original-evidence campaign with no financial scores and late
policy receipt rejection. Full-scale economic success is not yet tested.


## Version 2: declared observation identity

New contracts may use schema 2, with exactly the V1 fields plus
`account_binding` (the SHA-256 identity derived by the durable capture
session from server and login) and `observation_magic` (positive signed-64-bit
integer). Sign the complete exact V2 bytes before the campaign. Every
retained observation's account binding and magic must match the contract.
A homogeneous replay from another account or magic is not sufficient.
V1 remains readable with unchanged semantics and report shape; it does
not bind account/magic. V2 reports add the declared hashed identity and
magic and an explicit false account-authentication flag. Hash matching
is not broker authentication; ticks are not account-authenticated.
No raw login is added to the report. No existing signed artifact, capture
policy, limits or order authority is changed. Future schedule integration
must also compare this identity with the original schedule; that requires
#233 and is not implemented here. Regression covers identity mismatch,
strict schema validation and V1 compatibility.


The V2 original-evidence regression also exercises the full report with
an insufficient registered model and real ephemeral pre-window signatures.
It checks reproducibility, null returns, V1 report shape, and replacement
CSV files with recomputed observation, provenance and replay-request pins.
Both account and magic substitution are rejected. Changing the signed
declaration to match the replacement still cannot reuse the old receipts.
This is an integrity regression, not a passing 100-origin economic screen.


## Schedule-linked economic screen (optional, schema 2)

Supply all five CLI arguments together:
`--schedule`, `--expected-schedule-sha256`, `--schedule-receipts`,
`--schedule-index`, `--expected-schedule-index-sha256`.
The economic contract must be V2. The original independently signed
schedule must bind the same campaign and declared account as the
economic contract and the original quote observations. Reconstruct
schedule coverage, run geometry/capacity preflight, reconstruct signed
predictive decisions once, and reuse the internal verified lineage
continuation. No externally supplied PASS report is accepted. Any
schedule, geometry or lineage review flag blocks economic aggregate
metrics and preserves the observed denominator with null net R.
The new compact `declared_schedule_screen` includes exact schedule,
index and reproducible coverage/lineage/preflight digests, identity
correspondence, counts and flags; use the linked coverage command to
reproduce the complete slot ledger. A V2 contract without these optional
arguments retains its existing behavior and report bytes. V1 cannot
use this mode. Separate signed artifacts do not prove a joint schedule
and economic contract commitment, independent timestamp or account
authentication. All authority and completeness flags remain false.
Schedule support is BTCUSD-only until the durable capture contract
supports additional symbols. The original-evidence regression exercises
missing slots, geometry, mismatched account, late schedule signatures,
one predictive reconstruction and exact linked report parity. The
CLI regression rejects partial arguments. No 100-origin success claim.


## Optional observed replay boundary inventory

Use `--include-boundary-inventory` with either contract schema and, optionally,
the original schedule evidence. Reuse the retrospective boundary inventory
helper on the internally reconstructed observed predictive ledger, including
missing or ineligible commitments. The diagnostic binds the predictive
report and replay request digests, retains matched, missing and unused
boundaries in UTC, and explicitly distinguishes whether economic scoring
is blocked. It does not select new opportunities, infer quote completeness,
certify signatures or change economic metrics, review flags, null returns,
or authority. A matching boundary is not necessarily a usable quote path.
The original default report shape and bytes remain unchanged. The optional
inventory is subject to the existing output budget. Synthetic regressions
exercise blocked original evidence, deterministic output and coexistence
with the schedule screen without extra predictive reconstruction.


## Separate signed V2 economic scale validation

The opt-in test `tests/test_agent_signed_campaign_economic_scale.py`
reuses the original signed predictive scale fixture (200 retained training
origins, 4 or 100 observed evaluation origins, preserved commitments and
late outcome archives). It assembles one synthetic observation/tick
inventory under a single unchanged replay policy using original retained
M15 reference closes. Alternating artificial quote paths are independent
of the selected hypotheses. V2 contract receipts bind declared account,
magic, policy, build and registration. Reconcile from original artifacts;
no precomputed predictive PASS or mocked economic score is accepted.

The 4-origin rehearsal must keep scores blocked. The 100-origin test
requires the unchanged sample and coverage floors, full common-complete
comparison and reference-close correspondence; a second invocation
omits one quote group without changing the policy or observed denominator
and must suppress aggregate scores at the existing sample floor.
A failing or timed-out test is an engineering finding, not justification
for relaxing any criteria. The regular suite only runs the inexpensive
multiple-quote-group parser regression; the full test requires explicit
opt-in.

GitHub Actions: **Signed Campaign Economic Scale Validation** runs the
4-origin rehearsal on changes to its test or workflow. After integration,
manually choose mode 100 and the reviewed revision. It uses the same
frozen dependency lock, read-only permissions and 300-minute budget as
the predictive workflow, without changing or interrupting that workflow.
Successful runs print two economic report digests and synthetic scope.
This new workflow does not yet retain a separately verified resource
artifact or run the declared durable capture-schedule test at 100 origins.
It does not establish an official EA baseline, profitability, broker
authentication, prospective DEMO evidence, G2 acceptance or authorization.
No measured result is claimed by this implementation.


## Retention for economic scale runs

The existing Linux resource profiler supports explicit `--economic` mode.
It selects only the economic test module and requires the separate
GTX_SIGNED_ECONOMIC_SCALE environment variable. Its resource model is
GTX_SYNTHETIC_ECONOMIC_CAMPAIGN_RESOURCE_PROFILE_V1, deliberately distinct
from the predictive model. The workflow retains the existing bounded
two-file format for 30 days, with XML digest and resource observations.
After all assertions succeed, the economic test records one
`gtx_economic_scale_reconciliation_v1` JUnit property containing both
report digests, denominators, matching and missing counts, status,
fixed-policy and suppressed-aggregate claims, and false authority.
The predictive verifier must reject this economic resource identity;
a dedicated economic verification path is still required. No changes
to predictive default test selection, resource bounds, scale thresholds,
or financial authority. This enhancement is not a measured 100-origin
economic result.

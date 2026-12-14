# GTX 14.4 — Independent Risk Guardian: interface preparation

Status: DESIGN ONLY / NOT ACCEPTED. Source inventory reviewed at
`e4d0b77fd516de79b0650386d6fb4fbd86adb553` (merged PR #347). This document is the offline preparation
explicitly permitted by the [Master Roadmap](GTX_MASTER_ROADMAP.md),
[implementation status](GTX_IMPLEMENTATION_STATUS.md) and
[CIV-I07](GTX_CONSOLIDATION_INTEGRATION_VALIDATION.md).
14.1/W02/#302 remains the sole active acceptance phase. 14.4 depends
on 14.3, 13.9 and 6E; no dependent implementation, live or DEMO
execution, gate promotion, risk setting change or operational acceptance
is authorized here. No code, registry or policy changes.

## 1. Inventory and reuse boundary

| Existing interface (source blob at reviewed cut) | Present contract | Remaining gap |
| --- | --- | --- |
| [Integrated decision](../scripts/agent_integrated_decision_engine.py) `754ff4cd` | `build` reconstructs pinned research hypothesis; shadow_action NO_TRADE, no cost-adjusted expectancy | Accepted typed, expiring, same-policy intent; 14.3 acceptance |
| [Capital preservation](../scripts/agent_capital_preservation.py) `82d2af9d` | `transition/validate_history/apply/status`; synthetic immutable policy, high-water and protective latches, held and uncertain notionals | Authenticated account, positions, margin, release and recovery |
| [Risk reservation](../scripts/agent_risk_reservation.py) `476f719d` | `transition/apply/status`; BEGIN IMMEDIATE on a single synthetic ledger, position/symbol/portfolio/concurrency limits | Authoritative cross-terminal domain, expiry, authenticated resolution |
| [Execution rehearsal](../scripts/agent_execution_state.py) `3f22f84d` | PREPARE, RECORD_ATTEMPT, OBSERVE_SYNTHETIC, CANCEL_PREPARED, RESOLVE_SYNTHETIC, HALT; atomic simulated lifecycle and risk | Actual gateway handoff, current authorization, expiry, crash ambiguity |
| [Reconciliation](../scripts/agent_order_reconciliation.py) `c6000fc6` | Read-only normalized hedging snapshot; exact checkpoint and identifiers; no release | Authenticated broker coverage, external orders/positions, netting, actual closure |
| [Portfolio stress](../scripts/agent_portfolio_stress_validation.py) `233645e7` | Frozen synthetic 13.9 ledger, declared cost and margin stresses | Empirical joint portfolio stress, executable quote/FX/contract evidence |

Existing source modules remain distinct research contracts. In particular,
13.9 has no release/reset/expiry; 6E.2 synthetic release is not a broker
resolution; 6E.4 cannot send an order; the existing MQL5 RiskManager
is not coordinated with the synthetic SQLite reservation ledger.
Do not connect them by treating a simulated HELD result as permission.
Do not create a parallel risk ledger or automatically translate a
research LONG/SHORT hypothesis into an executable intent.

## 2. Proposed future boundary (non-executable)

    Orchestrator / accepted decision engine
         -> immutable candidate intent (no authority)
         -> independent guardian (owner policy, current state)
         -> reject / abstain OR atomic reserved admission
         -> separately authorized gateway (14.5, not implemented here)
         -> authenticated reconciliation (14.6)
         -> guardian exposure update

The guardian, not the decision engine, owns admission. The guardian's
owner-controlled configuration, kill state and reservation domain
must not be writable by an intelligence skill. The orchestrator sees
a read-only verdict and evidence references; it cannot waive a limit,
release exposure, manufacture authorization, reset a latch or retry
an ambiguous attempt. Even a reserved admission is not broker execution
permission. No admission is currently available.

### Proposed field groups, not an approved runtime schema

| Group | Required binding before future implementation |
| --- | --- |
| Candidate | Unique consumed intent ID, exact decision report/policy/build digest, source origin and candidate contract; explicit NO_TRADE handling |
| Time | Trusted decision time, receipt/availability cutoff, expiry, current trusted clock and monotonic high-water evidence; expiry boundary now >= expiry rejects |
| Identity | Account/server and instrument identity, account mode, broker contract/volume grid and currency; session/domain and policy identity; no credentials in reports |
| Current exposure | Fresh reconciled positions/orders/deals, held and uncertain reservations, equity/peak/drawdown, quote/FX/margin evidence and checkpoint; unknown coverage blocks |
| Owner policy | Retained version/digest and immutable approved hard limits, freshness and expiry rules; no numeric thresholds proposed here |
| Result | Intent/policy/evidence digests, evaluated checkpoint, reason codes, admission status and reservation identity if applicable; separate current gateway authority |

Exact fields, units, freshness thresholds, clock trust, lifecycle and
schema must be reviewed and frozen before testing. Risk arithmetic must
use conservative units, no unapproved netting or cross-currency
assumptions. Existing and proposed exposure must be evaluated separately.
Do not use future research labels, predicted probability, confidence
or a backtest score as a substitute for authenticated risk state.

## 3. Atomicity, expiry and protective state requirements

Future implementation must demonstrate one authoritative cooperating
writer domain per authenticated account, including external exposure.
Check state/kill switch, freshness, identity, expiry, all hard limits,
deduplication and reservation commit under the same serialization
boundary. Crash before commit rolls back; after commit a duplicate
retrieves history and revalidates current authority, never a new
admission. Conflicting payload for an existing identity is rejected.
A lost lock or unverifiable journal fails closed; do not infer approval
from cached reports, a green CI or a historical reservation.

Expiry prevents new admission and gateway consumption, not release
of uncertain or actual exposure. A known unattempted reservation
may only be released under a reviewed, authenticated contract after
proving it cannot have been consumed. After any ambiguous attempt,
retain full exposure and block unsafe new admissions until independent
reconciliation establishes the actual position. Partial fills must
not erase the remainder or actual exposure. No time-based release of
uncertainty, no ambiguous automatic retry, no automatic replacement
ledger to bypass a latch.

A protective latch must persist across process restart; the kill
switch must block new admission and consumption, without silently
closing orders or treating unresolved positions as absent. An owner
review is not by itself a reset or release; recovery authorization
and evidence requirements must be defined separately under 14.4–14.7.
No changes to live MQL5 or existing operator commands in this phase.

## 4. Proposed acceptance test inventory (not executed)

| ID | Scenario | Required observable behavior |
| --- | --- | --- |
| RG01 | NO_TRADE, missing decision pin, mismatched policy/build | Reject; zero new reservation |
| RG02 | Intent expires at admission or at consumption boundary | Reject new admission/consumption; no automatic exposure release |
| RG03 | Stale or future quote, equity or position timestamp | Abstain; no fabricated state |
| RG04 | Unknown account, instrument, volume step, margin or FX | Reject; no cross-scope substitution |
| RG05 | Same-ID concurrent replay, equal bytes | At most one committed reservation; historical response not new admission |
| RG06 | Same ID with changed bytes | Reject conflicting identity |
| RG07 | Two concurrent requests individually valid but jointly over aggregate limit | At most allowable exposure committed; invariant holds |
| RG08 | Concurrent kill and admission/consumption | Defined serial order, no admission/consumption after committed kill |
| RG09 | Existing breach, shrinking equity, proposed breach | Persistent protection for existing breach; proposed breach rejected |
| RG10 | Crash before commit, after commit, interrupted consumption | Rollback or exact historical recovery; ambiguous attempt remains uncertain |
| RG11 | Duplicate receipt, partial fill, unknown result, lost response | No double counting or auto retry; retain unresolved exposure |
| RG12 | Missing/contradictory broker snapshot, external trade or netting ambiguity | Block; no inference of closure or release |
| RG13 | Restart with stale lock, damaged/truncated/replaced journal | Reject; no auto-clearing, re-pin or bypass |
| RG14 | Operator reset/release without authenticated authority | Reject; preserve protection and reservation |
| RG15 | Intelligence skill requests larger limits or directly invokes gateway | Denied; unchanged policy, no broker call |
| RG16 | Repeat under frozen build/policy/evidence, independent reviewer | Identical diagnostic verdicts and reconciled audit records |

These are design acceptance scenarios, not implemented tests or
approved outcomes. Reuse existing synthetic fixtures for prerequisites
and later add independent concurrent, crash and reconciliation tests
only when the roadmap permits dependent integration. Existing tests
do not establish cross-terminal or broker correctness.

## 5. Handoff

Keep `signal_generated` deferred in generic event planning. The
orchestrator must not import mutating risk adapters or invoke their CLI
from automatic routes. Retain actual evidence and review the current
14.1 acceptance blocker first. After 14.3, 13.9 and 6E prerequisites
are independently accepted, freeze the precise contract, thresholds
and tests before implementation. Review separate execution and
reconciliation boundaries with 14.5/14.6; require exact-head CI,
independent review and official gate decision. No DEMO/live permission
or change of G1–G5, 15.10 horizon or existing policy is implied.

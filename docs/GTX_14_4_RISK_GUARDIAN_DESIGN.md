# GTX 14.4 — Independent Risk Guardian: preparatory design

Design-only work authorized by the preparation row of the Master Roadmap
(section 2, critical path updated at dad60a8). Source baseline:
b79b4b98415f4934d94126a14ddc43093e913e03. No implementation or gate approval
is implied. 14.3, 13.9 and 6E remain the integration dependencies.

## Existing interfaces and gaps

| Component | Existing interface | Reuse and unresolved boundary |
|---|---|---|
| scripts/agent_integrated_decision_engine.py | build(directories, raw, retained) | Reconstruct research candidate; shadow action only. Not executable intent or risk grant. |
| scripts/agent_memory.py | Journal.transact(..., validate_history=...) | BEGIN IMMEDIATE, semantic replay before idempotence and after append. Single cooperating SQLite writer domain; no cross-terminal guarantee. Historical response is not current permission. |
| scripts/agent_risk_reservation.py | apply(path,event_id,req,now), status(path), transition | HELD/UNCERTAIN gross nominal basis-point reserves, immutable limits, HALT, 128 identities; no expiry, real broker exposure, or common authority with capital ledger. |
| scripts/agent_capital_preservation.py | apply(path,ident,req,now), status(path), transition | Synthetic equity/cost and stress controls, persistent protective latch; 512 events, 128 identities, no release or expiry. Separate journal/config; cannot independently grant a second reserve for same intent. |
| scripts/agent_control.py | evaluate_state(snapshot,policy,now=...) | Reuse control evaluation; reported finances are not authenticated. No permission to alter owner policy. |
| scripts/agent_portfolio_risk.py | portfolio_report / simulation | Offline gross exposure and censored outcomes; not authoritative live positions. |
| scripts/agent_order_reconciliation.py | normalized checkpoint-bound snapshot diagnostic | Explicit one-to-one bindings, hedging only, no release; absent positions do not prove closure. |
| scripts/agent_demo_preflight.py | operator read-only preflight | Requires separate rehearsal, frozen environment and double inventory check after capture. Consistency is not execution-ready, inventory is not atomic. |
| MQL5/Include/GoldenTradeX/RiskManager.mqh | terminal global-variable risk and kill-switch state | Separate read/write operations, not coordinated with Python ledger or other terminals. Do not connect or replace before authority and broker reconciliation design is accepted. |

See AGENT_RISK_RESERVATION.md, AGENT_CAPITAL_PRESERVATION.md,
AGENT_PORTFOLIO_RISK.md, AGENT_ORDER_RECONCILIATION.md and
AGENT_DEMO_PREFLIGHT.md for existing limitations.

## Proposed integration boundary (not an active schema)

The decision engine supplies an immutable candidate reference, never a risk
grant. A future typed intent must bind campaign/decision/envelope digests,
frozen policy and build/preset identity, declared account binding, symbol,
side, creation and expiry timestamps, and an independently verified quote
and financial snapshot reference. Exact schema, expiry policy, numeric units
and owner limits require review; no defaults are adopted here. A unique
intent identity must bind all these fields; identical retries retrieve
history, conflicting retries reject. The guardian must recompute applicable
risk using an independently retained immutable owner policy, not trust risk
numbers or PASS flags declared by the strategy.

One authoritative reservation domain per account is necessary. For offline
implementation, reuse a dedicated synthetic journal and existing pure
control/reservation transitions with one atomic admission boundary. Do not
call two independent apply() transactions and consider them atomic. Under
the writer lock verify history, account/policy binding, current checkpoint,
clock freshness, expiry, persistent halt, and gross aggregate active
exposure; then append an immutable rejection or simulated reservation.
Use integer units and explicitly document conversions and rounding before
any real-account integration. Unknown exposure or stale inventory blocks.
A read-only report is never a reservation. Do not migrate the active
acquisition journal or treat a hash chain as privileged-writer protection.

## Proposed lifecycle and failure rules

- Candidate -> rejected or simulated HELD; no broker calls in 14.4 preparation.
- Duplicate same intent returns a historical outcome, not renewed admission.
- Expiry blocks new submission and replays; does not release an uncertain
  or sent reservation. A future unsent cancellation needs proof of no send
  under the same authority, not time alone.
- Ambiguous submission/restart retains full gross risk; no automatic retry
  or release. Authenticated reconciliation belongs to 14.5–14.6.
- Persistent kill switch blocks further admissions, including after restart;
  do not bypass by opening a replacement ledger. Recovery is a separate
  owner-controlled procedure with evidence; no reset in this design.
- Lock failure, integrity failure, inconsistent account identity, unknown
  clock, missing limits or invalid financial inputs fail closed. No fallback
  to MQL5 admission or another journal. Record an incident only if durable
  storage actually succeeded.
- Existing trading and resource-acquisition authority flags stay false.
  This preparation never authorizes DEMO or real orders.

## Acceptance matrix for subsequent implementation

All scenarios below are proposed tests, not executed results.

| ID | Adversarial scenario | Required result |
|---|---|---|
| R01 | Two independent connections contend for the final available gross risk | At most one HELD; committed exposure within all unchanged limits |
| R02 | Identical and conflicting retries after commit, expiry and HALT | Historical result only for identical bytes; conflict rejected; no renewed grant |
| R03 | Failure before commit; lost response after commit; restart | Rollback before commit; retrieve exact committed result after; no double reserve |
| R04 | Exact expiry boundary and regressed/unknown clock | No new admission at or after expiry; no unsafe release |
| R05 | Mismatched account, symbol, policy, build or decision digest | Reject without reserve; no authority change |
| R06 | Gross same-symbol/opposite-side and cross-symbol exposure | Sum without unsupported offset; position, symbol, aggregate and concurrency limits independently enforced |
| R07 | Equity decline, stale/unknown financial or inventory evidence | Block; retain all existing uncertain risk; no assumed zero exposure |
| R08 | HALT concurrent with admission and restart | Linearizable order under lock; no admissions after committed HALT |
| R09 | Simulated send ambiguity and expired uncertain reservation | Keep entire reservation; never infer fill, cancellation or closure |
| R10 | Journal corruption, lock timeout, conflicting ledger or missing state | Reject; no alternative reservation domain or fabricated durable record |
| R11 | Strategy supplies own limits, PASS or permission | Reject invalid contract; immutable owner policy unaffected |
| R12 | Candidate/replay/shadow identity regression | Exact decision lineage; no promotion from synthetic PASS to DEMO |

Record original synthetic inputs, checkpoints, policy digests, exact head,
test results and independent review. R01/R03/R08 require real cooperating
connections, not mocked success. These tests do not certify broker behavior,
cross-terminal atomicity, actual capital protection or profitability.

## Integration hold

At the baseline #242 and #243 are merged, #245 is in review. A newly
completed manual scale run 47977661337 used four origins (2 tests passed in
478.81 s; 4 adversarial cases); not 100. A2/A3 full-scale validation,
economic comparison over the frozen universe and actual G1/G2 evidence
remain unresolved. No 14.4 implementation acceptance until dependencies
and evidence are reviewed under the current roadmap. This document changes
no code, limits, workflows, capture, credentials or operational permission.
No extra numbered phase beyond 15.10.

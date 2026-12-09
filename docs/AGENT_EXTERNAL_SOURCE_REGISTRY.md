# GTX 14.1 — CMI-02.2 External financial data source registry (V1)

Baseline 3d110d5c6d0315bf6fbd8f6f21865f49e5e36a96. Preparatory package for CMI proposal [#285](https://github.com/VladPhil92/Golden-Trade-X/pull/285) and independent of scheduler [#286](https://github.com/VladPhil92/Golden-Trade-X/pull/286). Reuses the existing official context module and hard-coded three-feed adapter. No change to SOURCES, HTTP calls, permissions, capture cadence or trading. No automatic activation, new subscription, credentials, source validation or provider expenditure.

The [versioned registry](../config/external_financial_sources.v1.json) describes 13 candidate/implemented source roles: three exact existing RSS adapters and ten disabled research candidates. A role is not a count of distinct providers. GOLD and BTCUSD mappings are hypotheses for research, not a verified financial signal. Candidate providers are descriptive and their endpoints deliberately null. Unknown quotas, actual costs, rights and availability are null or explicitly unreviewed. The five-minute cadence describes the proposed existing-feed pilot only; no quota approval or live measurements. Public unauthenticated access does not imply permission to redistribute.

Run offline:

    python -m scripts.agent_official_context source-registry --registry config/external_financial_sources.v1.json --output NEW-REPORT.json

The command validates exact schema, unique IDs, known topics, instrument mapping, legacy identity and fixed metadata. It rejects any attempt to configure a candidate endpoint, assert rights/availability, add a paid commitment or loosen known bounds. It writes a new exclusive report including the exact input SHA-256 and explicit false authority flags. It never calls fetch_feed, starts a scheduler or mutates the legacy allowlist. This is not a cryptographic approval of the provider or an independently pinned registry. V1 supports no verified quota/cost/rights claim; later reviewed schemas must preserve unknown versus verified status. No live HTTP tests performed by this package.

Acceptance next: exact-head CI and review, then verify terms and provider interfaces in an isolated authorized environment, separately approve rights/quotas/budget, implement reviewed adapters and bounded recovery. Next CMI-02.3 may build the offline publication ledger using retained legacy RSS snapshots; no new provider needed. Preserve 14.1 critical path and 15.10 horizon. Tests exercise registry identity, fail-closed status, invalid metadata, injection-like URLs, exclusive report output and deterministic inventory.


## CMI-02 — Offline terminal campaign reconciliation

The existing RSS campaign scheduler, source registry and original-publication
ledger remain canonical. After an explicitly authorized RSS observation
campaign has stopped, preserve its original directory and independently
retained plan digest. On a separate preserved copy with reviewed code:

    python -m scripts.agent_official_context_campaign audit --directory CAMPAIGN --expected-plan-sha256 PIN --as-of CUTOFF

CUTOFF is an explicit UTC epoch at or after the end of the planned campaign.
This is a caller claim, not proof of current time or process exit. Do not
run against an active campaign. The audit acquires the existing cooperative
campaign lock, verifies retained attempts, receipts, original snapshots and
the exact ledger, and returns a deterministic report without changing
original evidence or performing HTTP calls. Save output outside the evidence
directory. Missing slots, unavailable feeds and partial parses require
review. An empty but successfully parsed feed is distinct from an outage;
neither establishes absence of news. Repeat observations, unique
publications and possible URL variants are separate counts. The report
binds the plan and canonical publication-ledger bytes by SHA-256; it does
not return article titles. An empty campaign has no ledger digest.

Eight synthetic regression instances cover complete reproducible evidence and
canonical digest parity, missing slots/provider failure, empty campaign,
empty feed, partial parse, early cutoff/lock/tampering, and two locally
repinned timing violations. Reconstruction rechecks the same 120-second
capture budget and latest admissible start used by the live step. Tests are
defined, not locally executed; exact-head CI and independent review are
required. A structural screen is not operator acceptance, source
authentication, verified quota compliance, provider rights, coverage,
or financial validation. No new sources, network activation, schedule
change, orders, training or capture migration. Provider terms, quotas,
bounded recovery and separately authorized isolated real-provider
validation remain pending. 14.1 remains the sole active phase.


## CMI-02 — Persistent campaign clock and restart boundary

New RSS campaigns use plan schema 2. Initialization creates a plan-bound
clock.json using the existing native runtime's bounded checkpoint
publication and atomic replacement primitives; no new clock engine.
At each cooperative step, validate the original plan and persisted clock,
reconstruct committed receipts, reject an inconsistent checkpoint, then
advance the high-water mark before any new fetch. A completed capture
advances the checkpoint before the receipt is written. Failure to persist
prevents a new acquisition or leaves an incomplete attempt for review.
A rollback after a gap or late launch cannot reopen an observed elapsed
window even when no artifact was retained. The clock is a local claim,
not an independent timestamp or a protection against arbitrary local
file replacement.

Schema-1 plans remain readable and executable under their historical
contract; no automatic migration or replacement of pinned plans. The
offline audit reports schema, checkpoint support and retained clock;
it rejects a cutoff earlier than the retained clock or a receipt beyond
that clock without advancing it. No automatic recovery of incomplete
attempts or stale locks. No change to provider allowlist, cadence,
subscription, or HTTP activation. No hard network deadline is introduced
in this package. Seven synthetic regression instances cover rollback
across an empty window, missing/wrong-pin checkpoint, failed persistence,
checkpoint/receipt inconsistency, read-only audit and legacy compatibility.
Exact-head CI and independent review remain required. 14.1 remains active.


## CMI-02 — Preparatory storage resource screen

On a stopped, preserved schema-2 RSS campaign copy, the operator may
evaluate a proposed storage policy without contacting providers:

    python -m scripts.agent_official_resource_budget --directory CAMPAIGN --expected-plan-sha256 PIN --as-of CUTOFF --max-retained-bytes CAP --min-free-bytes FLOOR

CAP and FLOOR are explicit byte budgets supplied by the operator, not
approved defaults. The screen uses the existing campaign verification,
cooperative lock and retained clock; no changes to original evidence.
It counts retained logical file bytes and obtains a point-in-time free
space measurement on the copy's filesystem. Each remaining eligible
slot is projected at six million bytes (three bounded RSS originals
and three bounded metadata records), with a temporary clock and lock
allowance for the free-space calculation. Already elapsed or too-late
slots are never projected as new opportunities. Distinguish next-slot
admission from whole-campaign projection.

This is an offline advisory check, not a physical disk reservation,
filesystem allocation guarantee, scheduler admission gate, CPU/RAM
limit or provider quota measurement. No deletion, automatic policy
selection, source activation, live collection, training or orders.
Ten regression instances cover exact byte accounting, policy boundaries,
remaining-campaign projection, elapsed slots, invalid policy, lock,
incomplete evidence and clock rollback. Tests are defined but not yet
executed. Integrate only after PR #307 and current main checks plus
independent review; subsequent work must bind a reviewed policy to
the plan and recheck admission immediately before the actual attempt.

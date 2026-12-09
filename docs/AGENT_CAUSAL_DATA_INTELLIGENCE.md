# GTX 14.2 — Real-Time & Historical Data Intelligence: causal evidence integration

First implementation task (D4 and D5 interface). Offline operator-run
adapter; uses verified 11.1 preservation bundles, including per-session
bundles published by 14.1. No active journal or broker connection. No
new dependencies. Each bundle is copied into a private bounded directory,
verified by reconstruction and pinned by its independently retained
manifest SHA-256. A single explicit server/symbol/offset is required.
The supported perception clock is UTC_UNIX_SECONDS.

An explicit UTC cutoff filters archived events by actual retained archive
time, not candle time. Duplicate event hashes in multiple preserved
snapshots count once; original journal chains are never merged. Closed
bars are keyed by symbol, timeframe and UTC boundaries; same OHLCV
values are deduplicated (receipt times can differ), earliest archived
witness and its source pins are retained. Conflicting variants are
quarantined and never substituted, with the first time a conflicting
value became known. The report is a snapshot AS OF the specified cutoff;
do not use a later snapshot to construct earlier training decisions.
It is not an origin-level scenario dataset, prospective commitment,
live data gateway, source attestation, or proof of independent samples.

Optional 11.3 historical expansion directory and independently retained
manifest digest are paired. The published artifact bytes are verified,
source and end-window checked; only a reference and coverage metadata
are included, separately from observed bars. This does not reconstruct
original exports or invent observation/receipt times. The existing
exporter's default 24-hour lookback remains unchanged. D5 adds an explicit
schema-2 retrospective mode for a bounded seven-day lookback, audited by
11.3; see [broker tick export](AGENT_BROKER_TICKS.md). It is not a live
collection mode and must not run alongside the active capture. Later
15.3 training and holdout validation remain unchanged.

Request schema 1: source (server, symbol, offset_seconds), cutoff_utc,
preservation_manifest_sha256 (sorted unique array), and
historical_expansion_sha256 (null or exact retained digest).

    python -m scripts.agent_causal_data_intelligence --bundle preserved-a --bundle preserved-b --request request.json --output causal-snapshot.json

Optional: --historical-expansion retained-expansion.
Output must be outside input evidence and must not already exist.
Repeat with identical original artifacts and request into another path
to reproduce. Bounds: 32 bundles, 256 MiB total copied bytes, 10,000
events, 500,000 bar witnesses and 64 MiB report; not performance claims.
No model training, labels, orders, live permissions or capture changes.
Six synthetic regression cases cover deduplication, prefix reuse,
time-cutoff conflicts, delayed availability, tampering, and exclusive
publication. Actual broker/Windows evidence and exact-head CI required.

## Multi-campaign scenario dataset (D4)

Use the same pinned request and verified original bundles with a new
output path and the additional flag:

    python -m scripts.agent_causal_data_intelligence --scenario-dataset --bundle preserved-a --bundle preserved-b --request request.json --output scenario-dataset.json

The dataset reuses 10.3 normalized features and the existing scenario
contract and label rule. It never merges journal sequences. Event hashes
and original preservation digests identify origin and outcome witnesses.
Origin features use only the selected archived perception at its own
local decision time. Independently archived events with the same
timestamp cannot be ordered reliably and are excluded as origins.
An origin with a conflict already known at its decision is excluded.
Nonoverlapping horizons are selected before outcomes; a later conflict
does not remove an already selected origin or free its reserved horizon.
It invalidates the label instead. A label requires all four exact M15
future bars archived after the origin and by the explicit cutoff.
Missing or conflicting paths remain unresolved or explicitly flagged.
The retrospective tick expansion is a reference only, never a substitute
for archived bars. A later report can contain additional lineage and
conflict information, not evidence of an earlier external commitment.

This is an unpartitioned research cohort, not a drop-in input to the
10.3 single-journal trainer. Purged chronological partitions, minimum
samples, actual evidence, independent validation and training remain
separate gates. The CLI output is exclusive and the original capture
is unchanged. Four additional synthetic tests cover cross-journal
outcomes and cutoff, late origin or outcome conflict without origin
deletion, and same-time ambiguous origins. The historical reference positive test
also checks the actual 11.3 create/verify boundary. CI is required.


## Native seven-frame causal normalization (preparatory 14.2)

The isolated `scripts.agent_native_mtf_causal_normalization.normalize`
function consumes original observation artifact bytes and independently
retained SHA-256 pins, a single profile/calendar digest pair and an
explicit UTC cutoff. It reuses `agent_native_mtf_ledger.consolidate`
and does not replace the existing M15 multi-campaign adapter. Every
distinct artifact is replayed by the existing verifier before projection.
Artifacts after the cutoff, mixed offsets, invalid pins and excessive
input/output bytes fail closed.

Rows are ordered by timeframe, UTC origin and origin digest. A unique
payload exposes the original OHLCV/spread fields, opening/closing time
and earliest retained sweep cutoff; conflicting origins expose no usable
bar, end time or single availability. All variant digests and witnesses
remain, including claimed receipt, sweep cutoff and observed freshness.
Partial/missing frames remain visible in artifact diagnostics and counts;
no filling, forward propagation or retrospective receipt reconstruction.
The original payload can be recovered from its pinned witnesses.
The ledger report digest links the derivation to the existing canonical
consolidation. Freshness is that of each witness at its own sweep, not
a new assertion of freshness at the snapshot cutoff.

The earliest retained sweep cutoff is a conservative local boundary,
not independently attested historical availability. Do not use a later
snapshot for an earlier decision. Calendar renewal and cross-profile
lineage, as-of joins, labels, partitioning, feature construction and
training remain separate tasks. No input files are written, no live
connection, no automatic scheduler, no authority granted.
The existing operator-only capability owns this module. Ten synthetic
test instances cover seven-frame projection, duplicate evidence,
quarantine, missing frames, late sweep availability, pin/cutoff rejection,
output bounds and the capability contract. Exact-head CI and independent
review are required. This is permitted isolated preparatory work, not
acceptance of 14.1 or 14.2; the real pilot and sustained campaign require
separate evidence and review. No operator artifacts committed.


## Cross-calendar native evidence memory (preparatory 14.2)

`scripts.agent_native_mtf_campaign_memory.consolidate(groups, as_of_utc)`
rebuilds an offline snapshot from original artifact bytes. Each group is
an exact mapping of profile_sha256, calendar_sha256 and artifacts (a list
of original byte/digest pairs). Groups identify profile/calendar versions,
not proven independent campaigns. All original inputs must be independently
pinned and accessible; this does not accept self-asserted derived reports.

Reuses the native normalizer and canonical ledger for every group. Source
(account binding, server, symbol, clock), fixed UTC offset, frame geometry
and cadence must match exactly; only the calendar digest may vary. Explicit
overlapping but nonidentical daily intervals across declarations fail closed;
omitted intervals are not inferred closed or open. Calendar renewal does not
rewrite prior profiles, timestamps or witnesses. The same origin across
compatible calendars counts once; matching payloads retain all witnesses with
both profile and calendar hashes. Contradictory payloads are quarantined with
no usable bar, single end or availability. Missing/partial/stale diagnostics
remain grouped by original artifact; no fill, backdating or chronology claim
from later evidence. Availability is the earliest retained sweep cutoff, not
independently authenticated archive time. Do not use a later snapshot to
reconstruct an earlier decision.

Global bounds: 32 groups, 512 supplied artifacts (including repeats), 64 MiB
original bytes, 8 MiB output. Deterministic order and report SHA-256 are
retained along with group-level normalization and ledger digests.
`publish(output, groups, as_of_utc)` uses existing exclusive report
publication; caller selects a new path outside retained evidence. This is
rebuildable persistent snapshot publication, not a mutable database, full
campaign continuity audit, unbounded history, independently authenticated
calendar or market completeness. No collection, permissions, labels,
training, trading or automatic restoration. Real sustained evidence and
independent acceptance remain pending. Thirteen synthetic test instances
cover renewed calendar deduplication, cross-calendar conflict, partial
groups, identity/geometry/session conflict, duplicate groups, cutoff,
global limits, exclusive publication and operator-only registration.


## Native seven-frame context projection (preparatory 14.2-C)

`scripts.agent_native_mtf_campaign_memory.project_context(groups, as_of_utc,
max_close_age_seconds)` reuses the original-byte cross-calendar memory
contract. It constructs one offline context at the requested UTC cutoff;
it does not accept a derived memory report or filter a later snapshot
backwards. The caller supplies the seven exact frame keys with integer
positive maximum close ages (seconds, at most 31 days); there is no
implicit trading policy, and D1 age is a research tolerance, not a
claim that broker sessions occur every 86400 seconds.

For each frame select the latest retained origin by opening timestamp.
A conflict stays quarantined even if an earlier bar was valid. The
selected unique payload must be witnessed as fresh in every original
artifact at the latest retained sweep cutoff; contradictory, rejected,
stale or missing sweep observations cannot silently fall back to older
context. Re-evaluate age at the requested cutoff, with age >= the
declared limit treated as stale. Statuses: AVAILABLE, MISSING, CONFLICT,
LATEST_SWEEP_REJECTED_OR_STALE, NOT_CONFIRMED_BY_LATEST_SWEEP, or
STALE_BY_CLOSE_AGE. Only AVAILABLE exposes a bar. Latest sweep issues,
origin/payload references, retained availability, age and candidate
counts are retained even when an unavailable bar is withheld, where
known. Report binds the memory digest, exact source, geometry and
freshness policy digest. Later snapshots are not historical availability
attestations. A latest sweep is an observed group of artifacts, not
proof of complete market coverage or a complete schedule.

The existing memory input/output bounds apply; output size is checked
again for the projection. No acquisition, persistent writer, automatic
feature/label generation, candidate selection, training, risk or order
authority. This is a single-context preparatory API, not a multi-origin
dataset or a completed G1/G2 gate. Eleven new synthetic test instances
cover deterministic seven-frame projection, conflicts, missing/rejected
sweeps, age recomputation, D1 threshold, malformed policy and pin/cutoff
rejection. These tests are defined, not locally executed in this change;
review exact-head CI and independent acceptance. Actual Windows
campaign evidence remains a separate prerequisite for acceptance.


## Native seven-frame descriptive features (preparatory 14.2-D)

`scripts.agent_native_mtf_campaign_memory.project_features(groups,
as_of_utc, max_close_age_seconds)` rebuilds original pinned memory once
and projects its context with the same internal function used by
project_context. It reuses the existing 10.4 frame_values and 9.4
descriptive arithmetic; the legacy three-frame dataset/schema and
preprocessing are not modified.

For each AVAILABLE frame, take up to the newest 32 contiguous retained
unique bars, ending at the exact context origin. A conflict, gap or
overlap terminates the backward window; no older values are substituted.
D1 uses actual retained boundaries, not a fixed 86400-second grid.
Session gaps are conservatively treated as discontinuities even if
declared; a future calendar-aware feature contract may distinguish
session adjacency after separate review. The 32-bar cap bounds the
signed streak and other feature lookback; it is not a claim of optimal
parameters. Availability is the retained sweep cutoff, not an
independently authenticated historical archive time.

Each frame exposes 14 existing numeric and three categorical descriptive
fields, for 119 potential fields across the seven frames, with explicit
nulls when unavailable. No new prediction or calibrated probability.
Statuses: CONTEXT_UNAVAILABLE, PARTIAL_WINDOW, FULL_WINDOW,
ARITHMETIC_UNAVAILABLE. FULL_WINDOW means 32 contiguous retained bars,
not that all numerical fields are defined or statistically useful.
Arithmetic domain/variability failures withhold the entire frame;
no NaN, imputation or hidden fallback. The report contains the exact
memory/context/freshness policy hashes and ordered origin/payload pins
and availability per window. Ten-bar momentum alignment reuses the
existing descriptive function; horizons differ and alignment is not
correlation, an independent vote or an execution signal.

Six synthetic regression tests cover seven-frame insufficient history,
legacy arithmetic and deterministic replay, gap, conflict, degenerate
arithmetic, future evidence and stale context. Tests are defined;
actual CI and independent review are required. This isolated task
does not establish feature sufficiency for every frame, labels, a
training dataset, model fitting, cross-horizon return correlation,
fundamental/news fusion, market authenticity or G1/G2 acceptance.
No capture/MT5 changes, training or order authorization. Next:
causal label witnesses and chronological cohort, subject to
integration and evidence gates.


## Native label horizon geometry (preparatory 14.2-E, first package)

`scripts.agent_scenario_intelligence.plan_native_horizon(profile_raw,
profile_sha256, calendar_raw, calendar_sha256, timeframe, decision_at_utc)`
defines expected future intervals from the independently pinned seven-frame
profile and daily calendar. It consumes neither feature reports nor outcomes.
The calendar declaration must precede or equal the decision cutoff; its
declared coverage must contain the decision and the planned horizon.

For M1/M5/M15/M30/H1/H4, choose the strict next grid boundary after
the decision, respecting the declared nonzero phase. Require four exact
successive fixed intervals. This is expected grid geometry, not evidence
that the market was open or that a bar was actually observed. For D1,
select four complete declared sessions whose start is strictly after
the decision; variable session lengths and gaps are retained. If there
are not four eligible declared sessions, return an explicit unavailable
status, empty intervals and null horizon boundaries. Never invent daily
sessions or extend the declared coverage. No revised calendar may silently
replace the original pinned declaration.

The report binds source identity, frame, decision cutoff, profile and
calendar hashes, geometry and exact intervals. The digest is deterministic;
it does not authenticate the archive time or the source. The legacy
M15 classifier, serialized reports and fixtures are unchanged.
Nine synthetic test instances cover six fixed frame geometries including
nonzero phases, four daily sessions with gaps, incomplete coverage, invalid
pins/unknown frame and future declarations. Tests defined; actual CI and
independent review required.

This is only the horizon geometry package, independent of 14.2-D
feature arithmetic. Remaining 14.2-E work: freeze the original feature
report and range levels; verify future outcome witnesses against the
exact frozen intervals; invalidate conflicts without deleting origins;
record mature label availability; reuse the four-class rule without
changing legacy geometry. Cohort selection and purged chronological
partitions remain later tasks. No labels, training, acquisition, trading,
economic evidence or G1/G2 acceptance is provided by this package.


## Native frozen label origin (preparatory 14.2-E.2, first package)

`scripts.agent_native_mtf_campaign_memory.freeze_label_origin(groups,
decision_at_utc, max_close_age_seconds, timeframe, profile_sha256,
calendar_sha256)` reconstructs original pinned memory exactly once,
reusing the unchanged public feature projection and horizon planner.
Only the predecision evidence inventory is accepted. A supplied later
artifact fails the existing cutoff validation rather than silently
changing the past. The chosen profile/calendar pair must be present
in that verified original inventory, and the declared horizon must
be available under the existing geometry contract.

The selected frame must have an available feature context, at least
21 contiguous unique observations, defined ten-return momentum and
defined closed-breakout structure. Freeze range limits using the
lowest low and highest high of the previous 20 bars (excluding the
anchor bar), expanded if necessary to include the anchor close. The
range rule matches the existing M15 scenario geometry; no parameters
are fitted. If the horizon, structure or range is insufficient, retain
an explicit unavailable origin with null levels. Bind source, geometry,
fixed offset, selected frame, decision cutoff, feature/memory/policy
digests, exact horizon and every frame's retained feature-history
origin/payload pins. Include original group and artifact references.
The report digest is a deterministic content binding, not proof of
prospective external commitment. Rebuilding identical originals must
reproduce the same result regardless of input ordering.

Six synthetic tests are defined for exact range and feature parity,
later evidence rejection, insufficient/discontinuous history, missing
daily horizon, unbound calendar and tampering, and frame/policy binding.
CI and independent review remain required. This is an origin contract,
not a completed label resolver. Next package must independently
rebuild this frozen origin, verify a separate future evidence inventory
against the four frozen intervals and invalidate conflicting origin or
outcome witnesses without altering the origin. No training, trading,
acquisition, external archive-time attestation or empirical gate
acceptance. No legacy feature/report API or output schema change.

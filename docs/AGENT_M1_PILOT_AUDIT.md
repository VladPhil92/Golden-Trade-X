# GTX 14.1 — MTF-01: isolated frame profile and M1 pilot audit

The owner requested 300 M1 closed bars per instrument. The independent
Windows pilot exports gtx_m1_300.csv; this package does not start it,
replace it, or read the active M15 journal. The new seven-frame registry
is nominal and separate from V1 perception. D1 close boundaries require
broker calendar evidence. No MT5 calls, orders, training, or runtime migration.

Offline review in PowerShell, from the repository root after integration:

    python scripts/agent_m1_pilot_audit.py "$HOME\GTX_M1_300\gtx_m1_300.csv"

For a single-symbol campaign:

    python scripts/agent_m1_pilot_audit.py "$HOME\GTX_M1_GOLD\gtx_m1_300.csv" --symbols GOLD

Exit 0: structurally complete (300 unique M1 rows for every expected symbol).
Exit 1: valid but incomplete; exit 2: rejected. Keep the original SQLite and
CSV intact. Copy a stable snapshot after pausing or completion if necessary.
The report hashes the bytes reviewed; it does not authenticate the broker,
account, clock or receipt history. Grid gaps are not proven market outages.
No inferred timestamps, no backfill, no labels, no training acceptance.
A later 14.2 package must verify original evidence, provenance and causal
label availability before importing any pilot data into training datasets.

The existing M15 benchmark and capture remain unchanged. Synthetic tests
cover registry, incomplete/complete cases, chronology, price geometry,
mixed source, duplicate and size/count constraints. Windows/MT5 evidence
remains pending. No change to G1–G5 or horizon 15.10.

## Canonical registry consolidation

The pilot profile is now a compatibility view of the already integrated
agent_timeframe_registry.py; no duplicate period constants. Its existing
report profile identifier remains unchanged. Both pilot modules are listed
under the existing operator-only capture capability, without a new runtime
or planning permission. Regression checks compare the complete registry
and institutional inventory. This is an offline CSV screen only.


## Paired SQLite and CSV review (14.1)

After the independent M1 collector has stopped, preserve the original
database, CSV, and any SQLite sidecars. On a separately preserved,
standalone rollback-journal database copy (no pending journal or WAL),
the optional paired audit is:

    python -m scripts.agent_m1_pilot_audit CAPTURE.csv --symbols BTCUSD --sqlite CAPTURE.sqlite --expected-server SERVER --expected-offset OFFSET_SECONDS

An independently retained account digest can optionally be supplied with
--expected-account-pin. Do not send credentials or account identifiers
to the repository. Without that digest, account binding is not independently
matched. The existing CSV-only invocation remains supported.

The audit loads bounded SQLite bytes into memory (maximum 8 MiB),
disables trusted schema and writes, checks integrity, exact table
inventory and column types, collector metadata and prospective start.
It reconstructs the collector's canonical ordered CSV export from the
database and requires exact byte equality. The existing M1 validator
continues to verify timestamp alignment, reception delay, OHLC, unique
bar keys, volume/spread, target and unobserved grid minutes. No historical
gap fill, normalization of mismatched exports or database repair.
Stop and preserve evidence on mismatch. A partially completed but
consistent capture remains INCOMPLETE; a structurally complete capture
is not source authentication or training approval.

Ten synthetic regression instances are defined; exact-head CI and review
are required. This offline preparation reuses the existing registered
capture capability; no new module, permissions, terminal connection
or changes to the active collector. Issue #302 and 14.1 acceptance
remain open.


## Continuity and observation quality (14.1)

Add --continuity to the paired SQLite/CSV invocation. The report is
computed only after successful exact export comparison and includes
contiguous observed runs, longest run, half-open internal gap intervals
[start_utc, end_utc), counts of unobserved grid minutes, flat OHLC,
zero tick volume, zero real volume and receipt-delay min/max/sum/count.
Empty input has no runs or measured delays. No extrapolation outside
the observed interval. A 300-row campaign can have gaps; zero real
volume is common in broker quotes and neither flat OHLC nor zero tick
volume alone proves fabricated evidence. Preserve the indicators for
review rather than deleting rows. The original paired audit is embedded
and the report is digest-bound. No data consolidation across profiles,
imputation, training labels, dataset acceptance or acquisition authority.

Six synthetic regression instances cover exact boundaries, empty and
complete-but-gapped evidence, export mismatch, flat/zero tick indicators
and the paired CLI requirement. Tests are defined, not locally executed.
Use only a stopped preserved copy with independently retained metadata.
The active collector is not changed. Issue #302 remains open.


## Independent M1 multi-session inventory (14.1)

The offline library function inventory_sessions() reviews 1–16 stopped
SQLite/CSV pairs using the existing exact paired auditor. Supply original
bytes and independently retained SHA-256 pins for both files, a common
expected symbol list, broker server, fixed offset and account pin, and
an explicit UTC cutoff. The input budget is 32 MiB across all submitted
pairs (including duplicates); the report budget is 8 MiB. Reject source
policy mismatches, invalid pairs and receipts or session starts after
the cutoff. Exact duplicate pairs are counted once. For each symbol and
minute, retain all distinct payload digests and their pair/receipt
witnesses. Price OHLC, volumes and recorded spread form the payload;
a spread difference is a conservative review conflict, not proof of
corrupt broker data. Never select a winning variant. Report counts
distinguish distinct origins, consistent origins, conflicted origins
and witnesses. Input order does not change the result.

This is an inventory, not a combined training dataset or a native
MTF ledger. Keep the two evidence formats separate: their account
binding, observation availability and payload contracts have not been
shown compatible. A matching hash does not authenticate a provider,
prove independent sessions, establish prior availability or certify
market coverage. Do not use a later inventory to reconstruct past
decision availability. No raw price rows emitted, imputation, repair,
orders, training or capture activation. No new CLI or new capability.
Nine synthetic regression instances are defined for overlap, duplicate
pairs, conflicting spread, empty data and invalid inventory/policy.
Run exact-head CI and independent review before integration. The active
M1 collector is unaffected; Issue #302 remains open.


## Explicit 60-bar and 300-bar M1 pilot targets (14.1)

The operator may explicitly select a 60-bar or 300-bar campaign. The
default remains 300 for backwards compatibility. For the independently
distributed one-hour M1 pilot, use a stopped, preserved pair:

    python -m scripts.agent_m1_pilot_audit CAPTURE.csv --symbols BTCUSD --sqlite CAPTURE.sqlite --expected-server "XMGlobal-MT5 6" --expected-offset 7200 --expected-target 60 --continuity

The target must match the planned count and the SQLite configuration.
Do not infer it from the number of available rows, a filename, or a
possibly truncated export. The existing collector may retain filenames
containing 300 even when its recorded target is 60. The command does not
modify either original. A complete count may still contain gaps; 60
observations do not imply exactly one uninterrupted hour.

For inventory_sessions(), each evidence entry may additionally carry
an explicit expected_target (60 or 300); omission retains the previous
300 policy. Identical pairs with conflicting expected targets reject.
Mixed planned lengths may contribute deduplicated minute origins under
the same independently supplied account/server/offset/symbol policy;
separate paired audits and witness provenance remain intact. No
historical imputation or native MTF pooling. Existing row, byte and
session bounds remain in effect. No source authentication, dataset
acceptance, training or order authority. Fourteen new synthetic
regression instances are defined; exact-head CI/review required.

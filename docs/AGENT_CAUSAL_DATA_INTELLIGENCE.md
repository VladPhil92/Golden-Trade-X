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

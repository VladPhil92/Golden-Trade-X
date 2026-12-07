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
exporter's 24-hour lookback remains unchanged. Historical acquisition
extension and scenario feature/label derivation remain open work in
14.2, with later 15.3 training and holdout validation unchanged.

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

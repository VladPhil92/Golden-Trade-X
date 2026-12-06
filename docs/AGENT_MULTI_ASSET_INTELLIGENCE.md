# GTX 13.1 — Multi-Asset Intelligence

Offline common observation and return matrix for portfolio research.
No live collection, allocation, account returns or trading authority.

Supply a retained schema-1 request and its exact byte SHA-256. Fields
are start_utc, end_utc (M15 close grid, start exclusive, end inclusive),
as_of_utc (at or after end), and assets (two to eight). Each asset
contains source (server, symbol, offset_seconds), checkpoint
(seq/event_hash) and manifest_sha256. V1 requires distinct symbols
on the same broker and clock offset. Up to 31 days of M15 slots.
Map each symbol to its individually preserved 11.1 bundle.

Revalidate each bundle, copy its database privately, verify exact
source and checkpoint, and require its pin to cover the common as-of
time. Review-required evidence blocks the entire matrix. Reconstruct
complete original archived observations. Keep only latest observed M15
closes within the window, archived by as-of, with existing 120-second
archive-age limit. Keep earliest valid duplicate; conflicting duplicate
bar values reject. Never backfill a missing close using later history.
Record close price, regimes, original event pin, bar value digest,
capture and archive time for every available asset.

Build every scheduled UTC slot. Missing assets remain null, including
market closures (no verified market calendar). All assets must have a
matching close and recorded archive times within 120 seconds for a
synchronized slot. Availability is the latest recorded archive time.
Compute log close-to-close price returns only between two consecutive
synchronized slots; no bridging gaps, no forward fill, no zero-imputation.
Retain full observation and return ledgers and digests. A descriptive
sample floor requires 100 common adjacent returns spanning at least
seven days. These are experimental sample floors, not a statistical
guarantee or independent observations. Insufficient evidence still
reports the matrix; blocked evidence does not.

Returns are not FX-converted, executable, cost-adjusted or portfolio
P&L. Complete-case coverage can bias results. No correlation model,
allocation, position sizing, leverage or broker integration is added
here. No independently authenticated market data or timestamps.

    python -m scripts.agent_multi_asset_intelligence --request multi-asset.json --expected-request-sha256 RETAINED-REQUEST --asset BTCUSD evidence-btc --asset GOLD evidence-gold --output multi-asset-matrix.json

Use actual retained artifacts. Exclusive JSON outside all evidence
bundles, max 16 MiB. Inherited journal limits. No new dependencies.
Six synthetic regressions cover two genuine preserved synthetic
journals, missing and skewed slots, archive cutoffs, duplicate
conflict, source binding and exclusive output. Full CI required.

Next: GTX 13.2 Dynamic Capital Allocation (offline research).

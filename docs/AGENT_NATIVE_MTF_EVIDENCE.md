# GTX 14.1 — Independent native multiframe evidence screen

The offline reader consumes the observation envelope specified by #266.
Requires separately retained SHA-256 pins for exact artifact bytes,
profile and calendar. It does not import the native MT5 adapter, connect
to a terminal, write files or run a scheduler. Strict bounded JSON,
exact field inventories, nested digests, source/profile identity and
clock chronology are checked. Each retained bar's raw offset, price and
volume geometry, receipt and final cutoff, declared daily membership
and freshness are checked. Native timeframe identifiers must match the
independent [MT5 enumeration](https://www.mql5.com/en/book/applications/timeseries/timeseries_symbol_period)
(M1=1, M5=5, M15=15, M30=30, H1=16385, H4=16388, D1=16408);
swapped or unknown identifiers are rejected even when repinned.
Contradictory missing/stale/complete reports
and new authority claims are rejected even if repinned.

The result contains stable origin and separate payload digests. Origin
binds source, frame and start; payload binds end and native bar values.
Different receipts of the same bar need not become distinct training
samples. Changed payload for one origin is a conflict candidate, not a
new observation to count. This package emits those keys only; it does
not yet consolidate, quarantine or persist a campaign index. A later
bounded ledger must retain earliest observed availability and all
conflict provenance, with restart and exact profile compatibility.

Structural verification is not source authenticity, independent clock
attestation, market completeness, historical receipt proof or training
approval. The external pins must originate from separately retained
operator records. Current tests construct independent synthetic envelopes;
an actual producer-to-consumer roundtrip and real DEMO verification
remain required after #266 integrates. No trading or acquisition rights.

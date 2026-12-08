# GTX 14.1 — Bounded native evidence ledger

Consolidates up to 512 original externally pinned artifacts and 64 MiB
of total input using the independent verifier. A single profile/calendar
pair, fixed offset and explicit as-of cutoff are required; later artifacts
are rejected. Every distinct artifact is verified and retained by digest,
including partial sweeps. Exact duplicate artifacts are counted but not
reprocessed. Origins group source/frame/start; variants bind end and
native bar data. All witness receipts and artifact pins are retained, with
earliest claimed receipt per variant. Conflicting variants quarantine the
whole origin; no winner is selected. Deterministic ordering permits
replay from original artifacts after restart; exclusive publication
never overwrites an existing report. The index does not store original
artifact bytes; originals must remain available. No incremental checkpoint,
continuous scheduler, source authentication or training/order authority.
No missing candles or receipt times are manufactured. Actual producer
roundtrip and measured DEMO campaign remain pending.

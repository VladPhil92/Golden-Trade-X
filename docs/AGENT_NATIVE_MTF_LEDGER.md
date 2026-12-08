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

## Distinguish receipt from retained sweep cutoff

Every witness also retains its original capture cutoff, and each variant
reports the earliest retained sweep cutoff separately from its earliest
claimed receipt. This is a lower boundary for using that complete sweep in
subsequent offline research, not evidence of actual file publication or
historical availability. A later sweep cannot enter an earlier ledger even
if its individual candle receipt predates the cutoff. No single availability
is assigned to a conflicted origin; all variants remain quarantined.
Historical artifact availability remains explicitly unverified, and causal
training must later bind actual archive evidence and availability. Two new
synthetic regressions cover delayed sweep and conflict semantics.

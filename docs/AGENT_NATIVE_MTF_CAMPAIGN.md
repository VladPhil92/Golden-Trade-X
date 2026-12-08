# GTX 14.1 — Prospective minute campaign contract

The bounded plan binds exact profile/calendar hashes, one fixed offset,
declared timestamp, a start at UTC minute +10 seconds and up to 300
60-second slots. These are provisional engineering limits, not activated
scheduling or an approved DEMO campaign. The declaration is a retained
claim, not an authenticated timestamp.

The offline reconciler verifies original pinned artifacts, demands both
the initial clock check and final capture cutoff inside the assigned
half-open slot, prevents duplicate artifact/slot attribution and rejects
future evidence and changed offsets. Missing elapsed slots are explicit;
open and future windows are distinct. It never fills missed slots or
equates gaps with market closure. The same plan and originals can
reconstruct the report after interruption. The ledger still provides
deduplication and quarantine separately. No collector, persistent
checkpoint, exclusive session lock, CLI, retry, automatic resume,
training or order authority is introduced. Those require additional
operator-only integration and real resource measurements.

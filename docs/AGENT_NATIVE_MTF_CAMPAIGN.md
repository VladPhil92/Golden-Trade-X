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

## Immutable campaign checkpoints

The new checkpoint() / publish_checkpoint() functions reuse the exact
original campaign reconciliation. A first checkpoint freezes the observed
slot inventory; a successor requires the original canonical predecessor
bytes and an independently retained SHA-256, a strictly increasing cutoff,
and the original artifacts required to reconstruct the predecessor exactly.
Previously committed observations cannot disappear or be replaced. A
previously closed missing slot cannot be silently filled; review newly
discovered evidence separately. An open slot may later receive valid
evidence. All outputs retain explicit false historical availability,
training, acquisition and order flags. The successor includes the prior
byte pin and a bounded sequence; the final byte pin is returned separately.
The 256 KiB checkpoint limit and existing input limits apply. Exclusive
publication never overwrites a checkpoint. Eleven synthetic regression
instances exercise restart reconstruction, cutoff/pin, missing/replaced
evidence, open/closed slots and publication failure.

This validates one predecessor link and rebuilds its report from supplied
original evidence. It is not a complete chain verifier, privileged-writer
protection, automatic checkpoint discovery, proof of archive time, or a
global lock preventing sibling checkpoints. Caller retains originals and
trusted pins. The next package must establish a single operator-controlled
session directory and locking/recovery protocol before starting a collector.
No active acquisition, retry, terminal access, live validation or order
permission is added. Existing reconciliation output remains unchanged.

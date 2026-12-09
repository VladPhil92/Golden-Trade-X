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


## Prospective campaign authoring and preregistration

Preparation for the operator's next unified MTF session: use the same
reviewed seven-frame profile and declared daily calendar only when their
independently retained pins, exact source/account binding, phase geometry,
fixed offset, and relevant coverage still match the intended session.
Never regenerate a missing pin from recovered evidence and call it
independent, copy a synthetic calendar, or infer a broker schedule.

The offline authoring entrypoint (placeholders, not a launch command):

    python -m scripts.agent_native_mtf_campaign --profile PROFILE.json --profile-sha256 PROFILE_PIN --calendar CALENDAR.json --calendar-sha256 CALENDAR_PIN --server-offset-seconds VERIFIED_OFFSET --start-utc FUTURE_UTC_SECOND --slots 300 --output NEW_PLAN.json

It writes only a new canonical plan via exclusive publication; requires a
future start at minute+10 UTC seconds and 1–300 minute slots; uses local
wall time as a declaration claim. The calendar must have been declared
by preparation time, cover the full proposed window and contain at least
one preceding closed daily interval. These are conservative authoring
checks, not a change to existing historical plan parsing or proof of
market availability. Preserve the returned plan SHA-256 independently
before initialization. A 60-slot plan has a one-hour nominal window;
300 slots have a five-hour nominal window. A seven-frame sweep is up to
seven witnesses, not seven new distinct candles. D1 boundaries remain
explicit calendar claims.

After exact-head CI/review and operator confirmation that the current
standalone M1 collector is stopped, review source inputs, preregister
resource policy and verify no other acquisition process is active.
Only then use the existing native operator preflight, init, and separately
authorized read-only DEMO run. Use a new runtime, retain originals and
pins, and audit a stopped preserved copy. Do not clear stale locks,
change historical cutoffs, backfill, or repeat an interrupted campaign
automatically. The preparation command cannot connect to MT5 or create
a runtime; it grants no launch, training or order authority.

Fourteen offline regression instances are defined; exact-head CI and
independent review remain necessary. Issue #302 remains open. No
dependent implementation beyond 14.1 is opened.

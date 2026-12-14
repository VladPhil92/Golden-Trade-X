# GTX 14.1 — Foreground native multiframe runtime step

An explicit operator initializes a new dedicated directory before the
preregistered first slot. Each call to step processes at most one currently
open 60-second slot using the existing DEMO-only capture and offline
verification. It never backfills elapsed slots, resamples retained slots,
or invokes a background service. A local exclusive lock prevents cooperating
steps within the same directory. It does not lock other directories,
processes, or the legacy M15 collector; operator coordination remains required.

An exclusive attempt marker precedes broker reads. The exclusive artifact
and its producer receipt are retained separately. On restart, all retained
triplets are reverified against the plan, original bytes, receipt pin,
clock and slot chronology. Any incomplete triplet, unexpected file,
stale lock, tampered artifact or clock regression blocks new reads.
An ambiguous interruption requires inspection, not automatic adoption,
retry or lock removal. Missing elapsed slots are reported by the existing
reconciler. A deadline guard checks each host-clock callback, but does not
interrupt a hung native IPC call; process timeout isolation remains pending.

The receipt is a locally retained producer claim, not independently
authenticated evidence. No protection against an adversary rewriting
all files, directory replacement, or power loss is claimed. No order,
training, automatic resume, CLI, real terminal test, resource measurement
or scheduler is provided. Next: operator-reviewed bounded foreground loop,
terminal lifecycle/IPC deadline isolation and explicit recovery procedure.


## Persisted observed clock high-water mark

The local mutable clock.json checkpoint is initialized before the first slot
and advanced under the existing directory lock, including WAITING,
SLOT_ALREADY_RETAINED and CAMPAIGN_ELAPSED outcomes. It uses a complete
temporary write, fsync and same-directory atomic replacement. Evidence,
attempt markers and receipts are never replaced. Missing, inconsistent or
regressed checkpoints stop the runtime. A process interruption leaving an
unexpected temporary file remains fail-closed. This is local cooperative
state, not an external immutable time attestation; it does not certify
power-loss durability or protect against rewriting all retained files.
PR #280's aggregate external checkpoint is complementary and must remain
outside the runtime directory.


## Bounded foreground scheduler

run_foreground explicitly drives the existing step function, with at most
slot_count+2 calls and waits of at most 60 seconds. Launch within one
minute of the first slot or resume a retained campaign explicitly.
It waits for the next scheduled boundary, records overslept slots as
missing through reconciliation, stops on early wake or ambiguous error,
and propagates operator interruption. No retries or historical fill.
Locks are per step, not an exclusive whole-campaign process lease.
No daemon, automatic initialization, CLI or hard IPC timeout. A native
call that never returns can still block this foreground loop; subprocess
isolation and actual Windows/XM validation remain mandatory before use.


## Persistence-failure regression coverage

Additional synthetic tests inject failures in clock-checkpoint fsync and
atomic replacement before the next slot's broker reads. They require the
previous checkpoint and retained triplet to remain byte-identical, no new
attempt/artifact/receipt, no temporary file or held cooperative lock, and
an explicit successful retry only after the injected error is removed.
A separate test rejects clock rollback into an already reported missing
slot while the campaign is still active. These tests do not establish
power-loss durability or authorize automatic retry; actual CI results
and independent review remain required.

## Isolated foreground worker diagnostic

The optional supervise_step() API runs exactly one existing step in a fresh
Python spawn process. It requires explicit trusted importable factory code,
not a shared terminal object. No actual terminal factory or CLI is included.
The integer timeout is 1–60 seconds after process start; process creation,
OS scheduling and cleanup can add time. Timeout terminates the Python worker
and escalates to kill with bounded joins if necessary. Unconfirmed exit
raises; no automatic retry, external terminal termination, native IPC
cancellation guarantee, stale lock removal or ambiguous triplet adoption.
The result is a diagnostic exit status, not evidence of a retained slot.
Review the retained runtime evidence before another step. The existing
lock/attempt/artifact/receipt protocol remains canonical; the foreground
loop is not yet wired to this supervisor. Windows callers need the standard
__main__ guard and an approved isolated environment. Seven synthetic
regression instances cover a spawned fake-terminal step, timeout during
factory startup, failed worker and invalid timeout bounds. Actual blocked
MT5 IPC behavior and Windows resource measurements remain unverified.
No active capture, scheduler activation, credentials or trading authority.


### Timeout after a retained slot

An additional spawned synthetic regression blocks the next native rate read
after the previous slot has been retained. It requires confirmed worker
termination, byte-identical previous evidence, a retained attempt marker
and stale cooperative lock, no new artifact or receipt, and refusal of
subsequent reads. The test removes the lock only inside its temporary
fixture to verify the separate ambiguous-attempt barrier; this is not an
operator recovery procedure. Real native IPC cancellation, terminal state
and Windows behavior remain unverified. No automatic retry is authorized.


## Fail-fast unexpected runtime inventory

Recovery now checks the allowed directory entry names before verifying
retained artifacts and again after verification. An unexpected entry
present at admission is rejected without verifying earlier triplets;
an entry appearing during verification is still rejected by the final
check. Both compact and original-byte recovery retain the same rejection
message and preserve all files. Healthy inventories still reverify every
original; no cache, automatic cleanup, recovery authority, or new resource
threshold is introduced. This is a fail-closed diagnostic improvement,
not evidence of real Windows performance or phase acceptance.

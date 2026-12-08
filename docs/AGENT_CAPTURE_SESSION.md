# Operational Resilience R1 — persistent capture schedule

New dedicated runtime-format research journal. DO NOT run against an existing
or active agent-memory.sqlite. The original local 24-hour session is not
migrated or changed. Initialization creates an exclusive new journal and a
session opening record; if interrupted between them, the incomplete file
is rejected, never silently recreated. Use a separate filename.

Schedule: up to 96 fixed 15-minute slots at UTC quarter-hour boundaries
plus ten seconds. A 120-second grace window permits bounded late execution.
A completed observation must refer to the scheduled M15 close and be archived
within that window, including the clock observations and bar receipt times.
Expired slots become explicit missed events, never
retroactively invented observations. A restart resumes the next unconsumed
slot from verified history, without resetting the window. A successful
archive and its slot outcome are one journal transaction; existing semantic
memory and dashboard consume its MARKET_OBSERVATION_ARCHIVED record.
Incident records are not observations. All history is rechecked before and
after append. One operator-run collector per session; no cross-process
coordination beyond journal integrity and slot identity.

The existing read-only MT5 connector is launched as a bounded subprocess
with explicit terminal executable, DEMO server/login pin and disabled
external Python trading. Only the exact pre-initialization IPC error is
retried, at most three attempts and five seconds apart within the window.
Other rejections, timeout and invalid artifacts block this session; no
automatic restart or bypass of safety checks. Child output and full login
are not written to the journal; the account binding is a local digest,
not authentication or a secret. A crash during a read may repeat that
read on explicit restart; no broker orders or account modifications.
Clock regressions reject execution. No service installation or watchdog.

Commands (future dedicated session, not current capture):
    python scripts/agent_capture_session.py --db future-session.sqlite init --config config/research/agent_runtime.example.json --server SERVER --login DEMO_LOGIN --offset OFFSET --start-utc UTC_EPOCH
    python scripts/agent_capture_session.py --db future-session.sqlite status
    python scripts/agent_capture_session.py --db future-session.sqlite run --login DEMO_LOGIN --terminal TERMINAL_EXE --acknowledge-read-only

The start must be in the next 24 hours, at quarter-hour +10s. A run is a
foreground operator action. Re-run explicitly after interruption; a blocked
session requires review and cannot be reset. Keep Windows awake. The native
terminal may still be unavailable; no guarantee of continuous coverage,
historical offset verification, actual broker authentication or profitability.
Synthetic tests do not demonstrate Windows/MT5 integration.


## Clock rejection diagnostics (14.1 corrective maintenance)

The session now categorizes exact allowlisted read-only connector
diagnostics when exit code is 2 and the child did not publish a capture
directory. Exhausted one-second reference retries, stale/offset rejection,
missing reference quote and reported clock regression have distinct
journal incident codes. These remain terminal blocked slots, not IPC
failures and not additional retry opportunities. Unknown, modified or
partially published errors remain generic connector rejections.
Raw child stderr is never retained. The incident report exposes the
recorded class, not a verified root cause.

All existing slot and incident codes remain valid; historical generic
rejections are not retroactively reclassified. No journal migration,
permission changes, timing tolerance or automatic recovery. The existing
strict connector retry policy is unchanged. Fourteen synthetic cases
exercise exact classification, preservation round-trip, rejection
fallback and original IPC retry behavior. No local terminal was used.


A process launch failure, text decoding exception or absent stderr on a
nonzero child exit is a generic connector rejection, not an unhandled
exception or a reason to retry. The scheduler records the blocked slot
and prevents further collection on that journal. Exception messages are
not persisted. Three additional cases exercise these boundary failures
through the real session journal and incident-report adapter.

## Collection boundary normalization (14.1 corrective maintenance)

The scheduler validates the connector response before using it in a slot:
only a two-item tuple, a known outcome, and the exact successful artifact
fields are accepted. Unknown or contradictory failure responses, including
an IPC outcome accompanied by data, become generic blocked incidents.
Malformed success responses become invalid-artifact blocked incidents;
they cannot override slot identity or attempt counters. Filesystem and
Unicode failures escaping the connector workspace boundary also block
without persisting exception text. Candidate and output serialization is
preflighted before proposing a successful event. No journal schema,
historical classification, grace window, retry limits or permission
rules changed. Operator interruption, clock regression and journal
storage/transaction failures are not converted into fabricated durable
outcomes. A durable incident still requires a functioning journal.
Fourteen synthetic regression cases exercise these boundaries; existing
IPC retry and valid capture tests are unchanged. No live MT5 claim.

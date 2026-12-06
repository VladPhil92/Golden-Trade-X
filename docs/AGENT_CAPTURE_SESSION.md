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

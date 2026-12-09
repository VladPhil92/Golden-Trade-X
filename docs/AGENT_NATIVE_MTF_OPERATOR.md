# GTX 14.1 — Windows operator interface (experimental)

Run the Python module from the repository root after reviewed integration.
The following is the interface contract, not permission to start a real
campaign or a claim that operator data is ready:

    python -m scripts.agent_native_mtf_operator --plan PLAN.json --plan-sha256 PIN --profile PROFILE.json --calendar CALENDAR.json preflight

All input bytes must already exist and match the separately retained
plan pin; profile and calendar pins are bound in the plan. No calendar,
account, UTC offset or broker session is guessed. preflight is offline.
init --runtime NEW_DIR creates a dedicated directory before the first slot.
status --runtime DIR reconstructs retained evidence at the persisted
clock high-water mark (not current wall-clock coverage), using the local
runtime lock. No MT5 access in these three commands.

run --runtime DIR --terminal PATH_TO_TERMINAL64_EXE --clock-reference SYMBOL
--confirm-dedicated-demo requires Windows, explicit operator confirmation,
an existing valid runtime and matching DEMO login entered interactively.
The worker has no password or order function. The confirmation means the
operator has stopped other capture sessions, selected a dedicated DEMO
terminal and disabled external Python trading. Never start alongside the
legacy collector. JSON progress is emitted after each completed runtime
step, not an independent performance or financial report.

A cooperative per-user lease in LOCALAPPDATA/GoldenTradeX protects operator
CLI runs even across separate runtime directories. It is not a global
OS lock or protection against legacy/direct callers or other Windows users.
Abnormal exit retains it. Never delete a stale lock blindly: establish
that the Python worker/terminal capture is stopped, retain and inspect the
runtime and original evidence; an incomplete triplet requires separate
review. No automatic resume, deletion or adoption. No actual Windows
campaign, performance measurement or market certification has been
executed by this package. Synthetic tests only; CLI integration and
operator-approved real terminal validation remain required.


## Offline terminal campaign audit (14.1 closure support)

Only after the operator confirms that the existing collector and worker
have exited, preserve all original runtime files and plan/profile/calendar
bytes and the independently retained plan pin. On a separate preserved
copy using reviewed code, run:

    python -m scripts.agent_native_mtf_operator --plan PLAN.json --plan-sha256 PIN --profile PROFILE.json --calendar CALENDAR.json audit --runtime DIR

The new audit command reuses runtime recovery, slot reconciliation and
the existing native evidence ledger under a single cooperative runtime
lock. It does not connect to MT5, prompt for identity, advance the retained
clock, alter capture logic, or persist a report inside the runtime.
Redirect stdout to a NEW file outside the preserved runtime if desired.
It refuses a nonterminal persisted cutoff, held lock, ambiguous triplet,
tampered evidence or invalid input; do not clear locks, alter the clock,
or retry blindly to force a report.

The report separates complete/partial/missing slots and, per frame,
unique origins, conflicted origins, witnesses, fresh witnesses, rejected
sweeps and stale-or-unknown sweeps. Witness counts are not distinct
candles. A terminal campaign with no artifacts is a review-required
result with zero counts, not a successful capture. A complete artifact
inventory without conflicting origins receives
TERMINAL_STRUCTURAL_SCREEN_COMPLETE; partial/missing/conflict receives
TERMINAL_REVIEW_REQUIRED. Neither status is acceptance. The report
binds plan/profile/calendar, persisted cutoff and reconciliation/ledger
digests. It cannot attest process exit, historical availability, source
authenticity, market completeness, Windows resource performance, or
independent review. The cooperative lock is transient; no original
evidence bytes are rewritten. No training, acquisition or order authority.
Eight synthetic cases are defined, including a partial sweep and conflicting
payloads for one origin despite a complete slot inventory. CI and
independent review are required.
Real operator evidence and the outstanding criteria in issue #302 are
still required to close 14.1.


## Recovery Engine — Connection health observation (preparation)

The existing read-only connector's terminal and reference validation now
exposes typed diagnostic failure codes while retaining ValueError
compatibility and the original capture rejection messages. The optional
connection_health() library function accepts an already attached terminal,
explicit expected DEMO server/login, fixed offset and reference symbol.
It checks identity and the external Python trading block before and after
a single reference tick, checks clock chronology and rejects freshness
that expires during verification. It distinguishes disconnected terminal,
unavailable terminal/account, changed identity, disabled protection,
missing reference, stale/future reference or offset mismatch, clock
regression and unverified IPC read. It returns a digest-bound observation
without account login, server identity or raw exception details.

A disconnected terminal does not prove an internet outage; a stale tick
may instead reflect market inactivity, a wrong offset or a provider issue.
This is a one-shot diagnostic library, not a watchdog, reconnect controller,
network test or proof of continuous availability. It does not initialize,
login, query candles, issue orders, change capture cadence, sleep or retry.
It has no hard IPC deadline and must not be invoked concurrently with an
active collector. Later integration must use existing isolated worker
boundaries, with reviewed timeout and process ownership rules. Nineteen
synthetic regression instances are defined for failure classes, rechecked
identity, time regression, freshness expiry and invalid policy.
This independent preparation does not replace the interrupted evidence
inspection, and must undergo CI and independent review after PR #309.
No new capture, training, automatic recovery or trading authority.

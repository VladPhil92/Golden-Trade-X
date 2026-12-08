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

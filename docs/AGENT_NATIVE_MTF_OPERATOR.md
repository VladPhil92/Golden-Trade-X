# GTX 14.1 — Windows operator interface (experimental)

## Enmienda propuesta de gobernanza unipersonal — 15 diciembre 2026

Para el incidente 14.1 y únicamente tras integración aprobada, consultar el [procedimiento U0–U4 del protocolo de resiliencia](GTX_14_1_RESILIENCE_VALIDATION_PROTOCOL.md#enmienda-propuesta--validación-unipersonal-verificable-15-diciembre-2026). El propietario-operador puede documentar una revisión reproducible limitada sin segundo humano, manteniendo explícita la falta de independencia y los flags existentes. No se modifica ningún comando ni mecanismo de lease: el marcador permanece retenido hasta completar los controles, obtener autorización específica y revalidar el host. No se permite borrar, forzar, sobreescribir, reiniciar automáticamente ni ejecutar una campaña no autorizada. Las referencias posteriores a revisión independiente de recuperación del incidente se leen conforme a esa excepción limitada; las exigencias de pins retenidos separadamente y verificación de código permanecen. No existe equivalencia entre una revisión automatizada, una segunda cuenta del propietario y una observación humana independiente.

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
OS lock or protection against direct callers or other Windows users.
This describes the original native-only implementation; the later shared
cooperative lease section below supersedes its legacy-route scope for
supported Windows module entrypoints. Older checkouts and independently
distributed collectors remain outside the lease. Abnormal exit retains it. Never delete a stale lock blindly: establish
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
## Interrupted campaign evidence inspection (Recovery Engine, 14.1)

After an unexpected shutdown, preserve the original directory, including
all lock files, the original plan, profile, calendar and independently
retained plan pin. Only on a separate stopped copy, run:

    python -m scripts.agent_native_mtf_operator --plan PLAN.json --plan-sha256 PIN --profile PROFILE.json --calendar CALENDAR.json inspect-interruption --runtime COPY_DIR --confirm-stopped-copy

This is not status, audit, or resume. It reuses the canonical complete
triplet verifier, reconciler and ledger at the actual retained high-water
mark. A missing component is quarantined by inventory only; its artifact
cannot enter the verified ledger. Distinguish absent slot files from
elapsed gaps, open windows and not-due slots. The report includes the
original file names, sizes and SHA-256 values, complete triplet count,
interrupted slot inventories, absent slots, ledger digest and per-frame
unique origins, witnesses and conflicts. Unexpected entries, invalid
complete triplets and changed inventory reject the inspection. A retained
runtime lock is reported and preserved, not deleted. One orphan
`.clock-XXXXXXXX.tmp` matching the current CPython temporary-file naming
pattern (eight lowercase ASCII letters, digits or underscores) is allowed
only in this stopped-copy inspector, with the existing record byte limit
as a separate budget. Empty or complete temporary bytes are inventoried
by size and SHA-256; the optional interrupted_clock_publication field
marks them UNCOMMITTED_BYTES_ONLY. They are never decoded or adopted.
Only the retained clock.json determines the cutoff; a missing or invalid
committed clock still rejects inspection. Multiple temporary files,
nonmatching names, directories, symlinks or oversize files are rejected.
Live recovery/status/audit continue rejecting the temporary file. No
deletion, promotion, retry or permission change. The before/after byte
inventory check is not synchronization or an adversarial tamper guarantee.

No writes to the copy, no lock acquisition or clearing, no clock
advancement, no MT5 connection, no automatic resume, and no financial,
acquisition or training authority. The confirmation is the operator's
claim, not verified process exit. Save stdout outside the original
runtime. All existing run/status/audit fail-closed behavior remains;
independent review is still required for any recovery decision. A new
prospective campaign must have separate plan, pin and runtime and explicit
operator authorization. Seven synthetic regression cases are defined for
interruption, orphan artifact, tampering, confirmation, unexpected files,
inventory change and offline CLI routing. No real terminal test or
acceptance is implied. Issue #302 remains open.


## 14.1 — Shared cooperative acquisition lease (preparation)

The native operator and the Windows module CLI run routes of
agent_capture_session, agent_capture_orchestrator and
agent_acquisition_runtime share the existing per-user
LOCALAPPDATA/GoldenTradeX/native-mtf-campaign.lock. Legacy routes acquire
the same exclusive marker before invoking their top-level runner.
A legacy marker contains a fixed entrypoint label rather than a native
plan digest; preserve either form after an abnormal exit. Nested library
calls and connector subprocesses do not reacquire the marker. Existing
per-directory locks remain in place. Offline commands do not acquire the
global marker. Non-Windows legacy behavior is unchanged.

This is cooperative exclusion only, not a system-wide mutex, a process
identity check, an OS resource quota or a guarantee that no external
collector exists. Direct library calls, older checkouts, independently
distributed M1 collectors, direct connector commands and other Windows
users are outside its scope. Use the supported python -m entrypoints
from a reviewed checkout. Do not remove a retained marker without
independent process-exit and evidence review. Nine offline regression instances cover mutual exclusion, interrupted
exit, route validation, CLI rejection before launch and actual child
process contention on the CI filesystem. The child test simulates the
Windows route selection; it does not use MT5. Actual Windows concurrency and
recovery acceptance remain pending. No change to the active collector,
training, live orders or automatic restart. The branch incorporates the validated PR #315 base. Exact-head CI and
independent review are required before merge; Issue #302 remains open.


## 14.1 — Windows cooperative exclusion verification

The existing required CI Windows Python job now runs the nine shared
lease regressions from #316 plus four Windows-only cases. These exercise
the real Windows route selection, exclusive marker creation under an
isolated temporary LOCALAPPDATA, actual child-process contention in both
directions for all three supported legacy routes, successful acquisition
after normal release, and preservation of a fixture marker after an
abrupt child exit. The tests never use the operator's real marker,
MetaTrader terminal, credentials or market data. Linux skips the four
platform-specific cases; the Windows job must execute them.

Run from a clean, reviewed Windows checkout with the project dependencies:

    python -m pytest tests/test_agent_native_mtf_operator.py -v --tb=short -k "legacy_and_native_share_windows_marker or legacy_marker_retained_on_abnormal_exit or legacy_non_windows_unchanged_and_unknown_route_rejected or legacy_run_cli_checks_lease_before_runner or shared_marker_blocks_an_actual_child_process or windows_native_lease"

Retain the exact commit, runner OS, test output and exit code. This
extends the existing required gate rather than adding a separate
workflow or loosening any requirement. Four new Windows cases are
defined; no Windows execution is claimed before exact-head CI.
A passing hosted Windows test demonstrates cooperative filesystem
exclusion in that test environment, not exclusive ownership of the
operator's actual terminal, real sustained Windows/MT5 resources,
power-loss recovery, or acceptance of the interrupted native campaign.
Those obligations and the final independent verdict remain open in
Issue #302. No collector is launched and no training or order authority
is granted.

## 14.1 — Operational validation handoff

Reference main 0c703e29: #320 integrated, all four post-merge workflows
successful. This is an operator checklist, not a launch script or a
change of acceptance policy. The independent 300/60 M1 pilots do not
establish native seven-frame runtime acceptance.

1. **Preserve and inventory.** Confirm that all previous collectors and
   workers have stopped. Retain previous runtimes, logs, lock markers,
   profile/calendar/plan originals and independently retained pins.
   Record checkout revision and whether it is clean. Do not pull into a
   running or evidence-bearing checkout, delete a marker, or expose
   account numbers, passwords or full process command lines. If the
   previous native runtime is interrupted, use the existing
   inspect-interruption command on a separate stopped copy; do not
   substitute an M1 pilot report or silently resume.
2. **Measure baseline on reviewed code.** Before any new acquisition,
   collect a bounded idle-host trace on the intended runtime volume.
   From the verified repository root, the following PowerShell example
   uses a new local directory outside the checkout and does not connect
   to MT5:

       $out = Join-Path $HOME ("GTX-14-1-Baseline-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
       New-Item -ItemType Directory -Path $out -ErrorAction Stop | Out-Null
       python -m scripts.agent_system_health --db (Join-Path $out "volume-anchor.sqlite") --trace-samples 12 --trace-interval-seconds 5 --output (Join-Path $out "resource-baseline.json")
       if ($LASTEXITCODE -ne 0) { throw "Baseline failed; preserve diagnostics." }
       Get-FileHash (Join-Path $out "resource-baseline.json") -Algorithm SHA256

   Twelve samples at five-second start spacing are a proposed short
   baseline, not sustained resource acceptance or a hard duration
   guarantee. Use a different existing parent volume if the intended
   runtime is not on HOME. Record exact revision, workload, volume and
   retained report pin. Missing observations or resource anomalies
   require review. Preregister workload-specific CPU ceiling, RAM/disk
   reserves, expected task budgets and sampling policy before evaluating
   resource admission. No default thresholds or automatic approval.
3. **Prepare separately authorized prospective session.** Review the
   exact seven-frame profile, calendar coverage, independent pins,
   fixed offset and dedicated DEMO terminal. Use the existing
   agent_native_mtf_campaign authoring CLI. The following command
   templates are offline, with placeholders to replace only from reviewed
   original inputs and independently retained pins; do not run them as-is:

       python -m scripts.agent_native_mtf_campaign --profile PROFILE.json --profile-sha256 PROFILE_PIN --calendar CALENDAR.json --calendar-sha256 CALENDAR_PIN --server-offset-seconds OFFSET --start-utc START --slots 60 --output NEW_PLAN.json
       python -m scripts.agent_native_mtf_operator --plan NEW_PLAN.json --plan-sha256 PLAN_PIN --profile PROFILE.json --calendar CALENDAR.json preflight

   START must be a future UTC Unix timestamp in seconds with remainder 10
   modulo 60 (HH:MM:10 UTC); OFFSET must be the reviewed fixed server
   offset in seconds, divisible by 900 and within +/-50400. Do not infer
   offset from the Windows timezone. The retained profile must use a
   60-second observation interval, and declared calendar coverage must
   include the complete planned window and a prior closed daily session.
   Verify the authoring exit code and retain the returned plan_sha256
   separately before using it as PLAN_PIN. Compare the preflight result
   OFFLINE_PLAN_VALID, symbol, seven frames, start/end and slot count
   against the approved inputs; a mismatch or nonzero exit stops the
   handoff. Neither authoring nor preflight connects to MT5 or grants
   acquisition rights. Only after separate authorization may init create
   a new runtime; no run command is authorized by these templates.
   A proposed first smoke window is 60 minute slots; this is not an
   approved acceptance sample size. A sweep is not seven distinct
   new candles. No calendar or identity may be fabricated.
4. **Sustained test and audit.** Only after the operator approves the
   reviewed prerequisites, run the native collector in read-only DEMO
   mode with external Python trading disabled. Use a separately
   preregistered host trace on the same volume as observational evidence
   (not a second market collector), with resource and interruption
   handling reviewed beforehand. Do not intentionally interrupt this
   campaign. Preserve terminal output, trace, revision, originals and
   pins after confirmed exit; audit a stopped preserved copy. Separate
   retained slots, missing slots, frame origins, witnesses and conflicts.
   Report resource trace limitations: sampled host data cannot prove
   collector-specific usage, continuous coverage or exact resource peaks.
5. **Acceptance.** Independently review sustained Windows/MT5 evidence,
   continuity across independent sessions, recovery, exclusion and all
   original 14.1 criteria under issue #302. A successful baseline or
   smoke window is not a closure decision. If any item is missing,
   retain 14.1 and report the blocker. No training, orders, capital
   authorization, auto-recovery or dependent 14.2 work is enabled.

No changes to runtime, permissions, captures, or acceptance thresholds
are introduced by this documentation package.


## 14.1 — Offline retained host resource trace verification

Use the existing system-health module to validate a preserved trace
against its separately retained lowercase SHA-256 byte digest:

    python -m scripts.agent_system_health --verify-trace TRACE.json --trace-sha256 RETAINED_PIN

This is a separate read-only mode (no database, PID, output file or
sampling options). It bounds input to 1 MiB, checks original and internal
digests, strict JSON fields, authority flags, sample order, both recorded
clock sequences, minimum sampling spacing, capacity counters and the
reconstructed summary. Missing observations stay unknown. The output
reports the original digest, observed means and extrema, and sample
completeness; it is not a new host observation or admission decision.
The retained pin is an operator/reviewer input, not authentication of
the host or evidence availability time. No thresholds or budgets are
chosen, no process is stopped, no collector is launched, and no
training or orders are authorized. A reviewed trace remains sampled
host evidence, not continuous coverage or collector-specific usage.
Independent resource policy and native campaign evidence remain
required under issue #302. Thirteen synthetic regression instances
are defined; exact-head CI and independent review required.


## 14.1 — Independent dual-asset pilot evidence review

The operator's standalone BTCUSD/GOLD observation pilot is not the
native seven-frame runtime. Its separate evidence format contains
metadata.json, market-data.sqlite, bars.csv and observations.csv.
Only after confirmed collector exit and completed exports, preserve the
originals and independently retain the four file digests. Do not copy
an active database or discard unresolved SQLite sidecars.

    python -m scripts.agent_dual_pilot_audit --bundle STOPPED_COPY --metadata-sha256 META_PIN --market-data-sha256 DB_PIN --bars-sha256 BARS_PIN --observations-sha256 OBS_PIN

The offline auditor uses a bounded in-memory SQLite copy and compares
its rows with the CSV exports. It validates declared identity structure,
minute-slot geometry, closed-bar timestamps, OHLC, receipt deadlines,
duplicate origins and recorded-observation correspondence. Counts
distinguish recorded bars, missing observation slots, and nominal
grid closes calculated using the declared offset; a nominal grid is
not a verified broker calendar. No market closure or missing bar is
inferred as a successful capture. Reports contain no login binding.
This is structural review only, not source authentication, native
runtime acceptance, continuous resource evidence, or permission for
training, collection or orders. Interrupted pilots without final
exports require separate preservation/review, not fabricated CSVs.
Eleven synthetic regression instances are defined; exact-head CI and
independent review are required before integration.


### Cross-timeframe evidence consolidation (14.1)

The stopped-pilot auditor now reports an additive cross_frame_ohlc
section. For each retained M5/M15/M30/H1/H4 bar it compares the exact
OHLC against all constituent M1 bars of the same symbol and timestamps,
using only structurally validated rows. It never creates replacement
bars. Incomplete coverage is not a match or a price conflict; missing
minute references before the declared observation window and within it
are counted separately (references can overlap across higher frames).
Discrepancies are explicit review findings, not an authorization or a
claim of source authentication. No comparable bars is an explicit
unknown, not a successful cross-frame test. The report remains advisory
and its digest includes the additional section. The CLI and all
existing permission boundaries are unchanged.

This does not verify D1, resource coverage, broker-calendar authenticity,
native acquisition continuity, or operational acceptance. Original
operator bundles remain local; no market rows or account bindings are
committed as test fixtures. Five additional synthetic regression cases
cover matching, disagreement, incomplete coverage and symbol isolation.


### Native failure stage diagnostics (14.1)

The isolated worker now uses a fixed exit-code protocol: 20 request,
21 dependency, 22 MT5 initialization, 23 sweep, 24 shutdown, 25
receipt, 26 clock, and 130 interruption. Other nonzero exits remain
unknown. The parent maps these plus launch, timeout, clock, receipt,
reference and publication failures to ValueError-compatible diagnostics.
A shutdown failure may supersede a sweep failure; the stage is not a
verified cause. No worker artifact is adopted after nonzero exit.

The operator emits one JSON failure record on stderr for classified
failures and existing handled rejections or interruptions. Redirect
stderr to an operator-chosen external log to retain the record; no new
file is created automatically inside the runtime inventory. The record
contains only fixed fields and allowlisted codes; no traceback, path,
login, request bytes or unverified plan identifier. It is not a receipt
or a verified root cause, and retry, acquisition, training and order
authority remain false. Existing attempt and lease semantics remain
unchanged. Unexpected ordinary exceptions escaping execute() produce
OPERATOR_UNEXPECTED at the CLI boundary after context unwinding, with
no traceback or retry. Argument parsing, output serialization/write
failures, process termination and failures of stderr itself are outside
this guarantee. No resource policy change or automatic retry.
Synthetic tests and exact-head independent review are required.


### Compact verified reconciliation (14.1)

Within a single locked native runtime step, each retained triplet is
still reopened and fully verified from its original bytes and receipt.
The step now retains only a four-field projection of the verified
screen and reuses it to render the reconciliation report. Each new
artifact is verified once by the runtime before receipt publication.
The public original-byte recover(), verify_triplet(), reconcile() and
offline audit contracts remain available; no persisted summary or
caller-supplied cache is trusted by the live step. All existing byte
budgets, identity, chronology, inventory and missing-triplet checks
remain in force. The report schema and digest are unchanged.

For N consecutive successful slots plus the final elapsed step,
excluding worker-side verification and independent audits, the modeled
parent evidence.verify count changes from N*(N+3) to N*(N+3)/2
(90,900 to 45,450 at N=300). This is a structural call-count estimate,
not a measured CPU, RSS or Windows/MT5 performance gain. The algorithm
still revalidates every retained artifact on every step. New regression
tests compare actual native synthetic-fixture reports and call counts,
compact vs raw recovery, same-length tampering and aggregate budget
rejection. Fresh exact-head CI and independent review are required;
real resource measurements remain pending. No new authority, retry,
capture policy or file format.


### Synthetic native snapshot benchmark (14.1)

Run explicitly from a reviewed checkout with test dependencies installed:

    python -m tests.test_agent_native_mtf_benchmark --slots 30

Without --slots, the bounded scales are 1, 30, 60, 150 and 300.
Each mode runs in a separate fresh Python subprocess, with a 180-second
per-child timeout after process creation. The fixture uses the existing
fake MT5 adapter and real native producer to build temporary triplets;
no live terminal or operator files are accessed. Fixture construction
is excluded from measurements. The raw reference invokes the retained
original-byte recovery and public reconciliation APIs on the same
checkout; it is not a checkout of the old release. Compact mode uses
the current in-step verification/projection path. Both measure one
terminal snapshot, not an entire foreground campaign.

The report requires exact digest/count parity, full synthetic coverage,
and the expected 2N versus N verification calls. Wall and process CPU
times are measured without allocation tracing; a separate repeated
pass records Python tracemalloc peak allocations, not RSS or OS memory.
OS RSS remains explicitly unknown. No fixed performance threshold,
resource acceptance or live MT5 timing is asserted. The small pytest
regression set checks parity and both paths rejecting altered originals,
missing receipts, unknown inventory, clock rollback and byte budget
overflow without changing retained files. Run benchmarks separately from
normal CI, and avoid concurrent collection or other heavy work.


### Per-artifact verified profile and calendar context (14.1)

The evidence verifier validates the exact pinned profile and calendar
once per artifact, then reuses local parsed inputs only while replaying
its receipt and cutoff boundaries. Public profile, calendar and
boundary functions continue validating caller-supplied raw bytes and
pins; private evaluators are not input or authorization APIs. No
cross-artifact cache, external parsed context, persisted summary or
reduced freshness/chronology validation is accepted. A calendar must
still be valid even when the D1 observation is absent.

For a complete seven-frame artifact the previous source-level counts
were 18 profile parses and 3 calendar parses; the candidate performs
one of each and still evaluates all 14 boundaries. These are expected
call-count reductions, not measured CPU, RAM or Windows/MT5 gains.
Regression cases assert parse counts, repeated independent verification,
invalid repinned inputs and byte-identical public/private boundary
reports at receipt and later cutoffs. The report schema and digest
contract, limits and authority flags remain unchanged. Full-scale
benchmark measurements and independent exact-head review remain
required. No capture, trading or training is enabled.


## 14.1 R0 — Prospective offline preregistration review

For a **new, not yet started** isolated test window, retain the original
canonical plan and separately recorded byte digests of plan, profile and
calendar. Use the reviewed checkout, from the repository root:

    python -m scripts.agent_native_mtf_operator --plan NEW_PLAN.json --plan-sha256 PLAN_PIN --profile PROFILE.json --calendar CALENDAR.json review-preregistration --profile-sha256 PROFILE_PIN --calendar-sha256 CALENDAR_PIN

The R0 screen reads only these existing bounded files. It replays the
canonical plan authoring checks, checks the independently supplied
profile and calendar pins, requires exact canonical plan bytes, and
requires the review clock to be at or after declaration but strictly
before the first slot. An expired calendar, missing preceding daily
closure, incompatible digest, noncanonical plan, or review outside the
prospective interval is rejected. The JSON report binds the original
pins, review timestamp, planned duration, frame-witness upper bound,
offset and a reproducible report digest. Retain stdout outside the
original evidence directory if needed.

The review clock is the local host clock; its accuracy and independent
custody of the pins are **not** certified. The status is always
R0_OFFLINE_REVIEW_REQUIRED, never an authorization or a live readiness
decision. No connection, prompt, lock, runtime initialization or
market access occurs. All authentication, external clock, DEMO identity,
external Python trading block, cooperative exclusion, resources,
independent review and owner authorization flags remain false.
Verify those prerequisites separately under the resilience protocol.
No change to existing preflight/init/status/audit/run or historical
evidence interpretation. Do not apply this prospective command to
historical campaign plans. No new local campaign is authorized.

### R2-B — Prevent premature operator launch

The native foreground runtime supports a bounded initial wait of at most
one cadence (60 seconds). On 15 December 2026 a reviewed retained incident
recorded a 324-second lead, zero attempted slots, and an abnormal exit
retaining the global lease. The CLI now checks this upper bound before
runtime status/prompt/lease and again after the identity prompt, before
lease acquisition. A premature invocation returns the redacted diagnostic
OPERATOR_START_TOO_EARLY, without retry authority. The existing runtime
guard and abnormal-exit retention are unchanged; clock movement after
lease acquisition can still cause a fail-closed exit.

Wait outside the operator until the supported launch window; review the
exact plan, revision, independent pins, resource policy and dedicated
DEMO authorization. No automated wait loop or permission is introduced.
Seven synthetic regression instances cover leads of 61 and 324 seconds,
preservation of an existing marker, the 60-second boundary, a changed
clock during prompting and the redacted diagnostic. This change neither
releases the existing retained marker nor repairs, resumes or accepts
the original runtime. Independent process-exit and evidence review
remain mandatory for marker recovery.

### R3-C — Review the separate 41-case local regression report

The exact checkout for this local selection is the #355 merge
2a93680dc2b6595e298296ddfd4c2c33d0ce89f0. It contains 7 launch guard,
24 JUnit integrity and 10 campaign-pair synthetic cases. The offline
review_local_regression_report API verifies the bounded original JUnit
bytes against an independently retained digest and exact identities,
and checks the declared before/after marker digests against an
independently retained marker pin. It reports structural consistency
only; neither the claimed revision nor matching supplied marker strings
prove execution or observation of the actual Windows marker. The prior
15-case API and report contract remain unchanged. Thirteen additional
synthetic cases cover exact inventory, invalid claims and separation
of the two contracts. No CLI acquisition path, marker release, resume,
training, permission change or independent acceptance is introduced.

Compatibility note: pytest versions can serialize the oversized-bytes
test parameter as its literal 262,145-character x payload rather than
raw3. The 41-case screen alone admits that exact alias and a 512 KiB
byte ceiling; the 15-case ceiling stays 256 KiB. Alias normalization
precedes duplicate detection and never accepts arbitrary parameter
names. A subprocess regression generates actual JUnit XML with the
installed pytest using the original 41-case selection and isolated
LOCALAPPDATA; additional tests reject wrong aliases and overbudget XML.

### R3 — Stopped incident evidence cross-check

The offline review_stopped_incident API accepts a preserved stopped
runtime copy, original plan/profile/calendar bytes and plan pin, original
retained inspection report transport bytes and independent SHA-256,
and preserved native global marker bytes and independent SHA-256. It
requires explicit stopped-copy confirmation. The marker must contain
the exact plan pin plus LF or CRLF. Reports are bounded to 2 MiB and
support UTF-8, UTF-8 BOM and Windows UTF-16LE BOM. Duplicate JSON keys,
invalid values, mismatched pins and any difference from a newly
reconstructed inspection are rejected, including boolean/integer
substitution. The original byte digest is retained even after decoding.
The API does not read the live marker, write evidence, repair runtime,
connect to MT5 or infer process exit or original-runtime identity.
A matching report remains STOPPED_COPY_MATCH_REVIEW_REQUIRED; it grants
no marker-release, acquisition, resume, training or order authority.
Thirteen regression instances cover transport variants and rejection
paths. No new local capture or acceptance is implied; follow section 7
of GTX_14_1_RESILIENCE_VALIDATION_PROTOCOL.md for independent review.

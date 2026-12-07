# Phase 5F — Broker tick capture

Optional one-shot Windows research export. Use after the active candle capture
session ends; this tool is not an additional concurrent terminal process.
It does not read or modify agent-memory.sqlite, place orders, switch accounts,
enable trading or change existing capture code. Explicit demo server/login pins
and disabled external Python API trading are checked before and after each read.

The MetaTrader5 API copy_ticks_range accepts epoch-second range bounds and
COPY_TICKS_ALL. Reference:
https://www.mql5.com/en/docs/python_metatrader5/mt5copyticksrange_py

The API documentation describes UTC timestamps. The operator observed a
7200-second difference between XM raw quote time and host UTC in the current
session. Do not assume that this applies universally or historically. This
adapter explicitly requests the raw numeric clock range (host UTC candidate
plus the verified current offset), and rejects returned rows outside that
range. It preserves raw milliseconds for compatibility with MQL5 shadow
telemetry. The optional normalized timestamp column is a candidate only.
The actual query behavior must be tested on the operator's terminal; the
current offset check is not historical clock attestation.

## Manual operation after the 24-hour session

Choose a single symbol, a recent closed interval up to one hour, within the
last 24 hours and ending at least 60 seconds before the request. Start/end
are integer UTC epoch seconds. The offset must be checked against fresh
quotes, not inferred automatically. The known current session used 7200.

    python scripts/agent_broker_ticks.py --server "XMGlobal-MT5 6" --login DEMO_LOGIN --symbol BTCUSD --server-offset-seconds 7200 --start-utc START --end-utc END --output-dir tick-capture-001

Replace placeholders locally; do not send credentials or commit account data.
No password is requested. Use --terminal if several terminals exist.
Queries are split into five-minute chunks with half-open retained intervals
and an overall row budget of 250000 (checked after each API read). This is
not a hard bound on the native API's temporary allocation or duration.
No retry loop, service, or scheduler is installed.

## Outputs

- raw-quote-projection.csv: original raw millisecond quote timestamps, bid,
  ask, flags, source and candidate corrected time; not a full binary dump
  of every MT5 tick field. Same-ms rows are preserved.
- ticks.csv: exact replay schema (Server,Symbol,TimeMsc,Bid,Ask), written only
  when no invalid quote, conflicting same-ms price or empty chunk was found.
  Identical same-ms quotes are accepted and deduplicated by the replay parser.
- tick-manifest.json: source, bounds, clock checks, reception times of requests,
  chunk counts, boundary/internal gaps, hashes and diagnostic status.

Malformed/out-of-range/nonchronological rows, account changes or failed reads
abort. No quote interpolation or inferred sequence is performed. Output
directories are exclusive; manifest is written last. A directory without a
manifest is not finalized. A compatible CSV is not evidence of complete
ticks, verified historical clock mapping, verified historical receipt times or
actual fills. Gap metrics are descriptive; a large gap is not proof of outage.
Do not merge exports across offset changes without independent attestation.
If a market has no quotes in a chunk, the diagnostic is deliberately cautious.

## Remaining replay requirements

The current candle journal does not supply the four-strategy MQL5 shadow
candidate CSV, account/magic identity or quote-at-decision evidence required
by strategy_shadow_replay.py. This phase deliberately does not manufacture
those fields or pretend to backtest the current 24-hour observations as
executed orders. Collect separate genuine shadow telemetry, reconcile clock
and symbol/session coverage, predeclare a replay policy, and construct the
existing provenance contract using verified input hashes. The export is
one symbol per run; combine independently verified compatible symbol exports
only after explicit reconciliation. No production promotion, profitability
claim or execution authorization.

## GTX 14.2 D5 — explicit extended retrospective acquisition

The original CLI remains schema 1 and retains its 24-hour lookback.
Only an explicitly selected extended export may request a one-hour-or-
shorter closed interval within the last seven days (at least 60 seconds
old). This is a conservative experimental bound, not broker coverage.
Use only after all terminal collectors have stopped. The acknowledgement
is an operator assertion, not cross-process exclusion.

    python -m scripts.agent_broker_ticks --terminal TERMINAL_EXE --server SERVER --login DEMO_LOGIN --symbol BTCUSD --server-offset-seconds OFFSET --start-utc START --end-utc END --output-dir NEW-DIRECTORY --extended-history --acknowledge-collectors-stopped

Schema 2 binds the mode, fixed seven-day lookback and explicit historical
clock hypothesis; all previous source, row, time, account and permission
checks remain. The current fresh-quote offset is not evidence of the
historical offset, particularly across clock changes. Do not claim UTC
historical attestation or use ambiguous clock windows for official
validation. Only raw server times and candidate corrected times are
retained; chunk reception refers to the actual export time. No historical
receipt times, observed decisions or training labels are manufactured.

The existing historical audit accepts both schemas, validates their
distinct bounds and refuses legacy downgrade of older exports. The
existing 11.3 expansion supports both, with its original gap, overlap,
build, row and byte limits. A seven-day lookback does not imply a
seven-day continuous download; each call is bounded and operator-run.
No new package, scheduler, auto-retry or account changes. Actual Windows
MT5 behavior and clock mapping remain unverified. Five additional
synthetic regression tests cover explicit mode, permissions, CLI
acknowledgement, schema downgrade and mixed-bundle expansion.

### Integrity maintenance

Both exporter modes pin the initial terminal build as an immutable
integer and reject build changes during reads. The exporter rejects
receipt-clock regression between adjacent chunks, not only regression
relative to the initial clock check. The offline audit also requires
the same nonempty clock-reference symbol in both clock checks. These
checks detect local inconsistencies; they do not authenticate the broker
or historical clock. Regression tests use a synthetic terminal and
mutated manifests, with no access to the active collector.

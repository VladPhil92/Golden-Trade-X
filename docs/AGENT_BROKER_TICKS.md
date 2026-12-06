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

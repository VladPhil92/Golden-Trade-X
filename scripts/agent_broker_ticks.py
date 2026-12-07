"""Bounded local DEMO bid/ask tick export for offline shadow replay.

Uses raw server timestamps to match MQL5 shadow telemetry. Never trades,
changes terminal settings, writes the agent journal or starts a scheduler.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import time
from pathlib import Path

try:
    from scripts.agent_mt5_capture import verify_terminal, check_clock, save_json
    from scripts.strategy_shadow_replay import TICK_HEADER, parse_ticks
except ModuleNotFoundError:
    from agent_mt5_capture import verify_terminal, check_clock, save_json
    from strategy_shadow_replay import TICK_HEADER, parse_ticks

MAX_WINDOW = 3600
MAX_LOOKBACK = 86400
EXTENDED_LOOKBACK = 7 * 86400
EXTENDED_CLOCK_POLICY = "CURRENT_OFFSET_HYPOTHESIS_NOT_HISTORICALLY_ATTESTED"
CHUNK = 300
MAX_ROWS = 250000
RAW_HEADER = ["Server", "Symbol", "TimeMsc", "Bid", "Ask", "Flags", "TimeUtcCandidateMsc"]


def csv_bytes(header, rows):
    handle = io.StringIO(newline="")
    writer = csv.writer(handle, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return handle.getvalue().encode("utf-8")


def capture_ticks(mt5, *, server, login, symbol, start_utc, end_utc,
                  offset, clock=time.time, reference="BTCUSD", extended_history=False):
    if type(extended_history) is not bool:
        raise ValueError("explicit boolean extended history mode required")
    if not isinstance(server, str) or not server.strip() or type(login) is not int or login <= 0:
        raise ValueError("explicit DEMO server and login required")
    if any(not isinstance(s, str) or not s.strip() or len(s) > 64 for s in (symbol, reference)):
        raise ValueError("invalid symbol")
    if (type(start_utc) is not int or type(end_utc) is not int
            or not 0 < start_utc < end_utc or end_utc-start_utc > MAX_WINDOW):
        raise ValueError("select a positive UTC window of at most one hour")
    now = int(clock())
    lookback = EXTENDED_LOOKBACK if extended_history else MAX_LOOKBACK
    if end_utc > now-60 or start_utc < now-lookback:
        period = "7 days" if extended_history else "24 hours"
        raise ValueError(f"window must be within the last {period} and end at least 60 seconds ago")
    _, terminal = verify_terminal(mt5, server, login)
    initial_build = terminal.build
    if type(initial_build) is not int or initial_build <= 0:
        raise ValueError("invalid terminal build")

    def check_identity():
        _, current = verify_terminal(mt5, server, login)
        if type(current.build) is not int or current.build != initial_build:
            raise ValueError("terminal build changed during capture")

    before = check_clock(mt5, offset, reference, clock)
    if before["host_utc"] < now or start_utc < before["host_utc"]-lookback:
        raise ValueError("clock regression or lookback expired before capture")
    if start_utc+offset <= 0:
        raise ValueError("invalid raw clock window")
    check_identity()
    info = mt5.symbol_info(symbol)
    if info is None or not info.visible:
        raise ValueError("symbol must already be visible in Market Watch")
    rows, chunks, issues = [], [], set()
    last_ms, previous_prices = None, None
    duplicates, ambiguous, invalid = 0, 0, 0
    last_received = before["host_utc"]
    for start in range(start_utc, end_utc, CHUNK):
        end = min(start+CHUNK, end_utc)
        raw_start, raw_end = start+offset, end+offset
        check_identity()
        ticks = mt5.copy_ticks_range(symbol, raw_start, raw_end, mt5.COPY_TICKS_ALL)
        received = int(clock())
        check_identity()
        if received < last_received:
            raise ValueError("host clock regressed between chunks")
        last_received = received
        if ticks is None:
            raise ValueError("MT5 tick history request failed")
        if len(rows)+len(ticks) > MAX_ROWS:
            raise ValueError("tick row budget exceeded; request a shorter interval")
        count, boundary, prior = 0, 0, None
        for tick in ticks:
            ms, sec = int(tick["time_msc"]), int(tick["time"])
            bid, ask, flags = float(tick["bid"]), float(tick["ask"]), int(tick["flags"])
            if ms <= 0 or ms//1000 != sec or flags < 0 or not math.isfinite(bid) or not math.isfinite(ask):
                raise ValueError("malformed source tick")
            if prior is not None and ms < prior:
                raise ValueError("source ticks not chronological")
            prior = ms
            # Query bounds are seconds; retain half-open chunks without inventing
            # subsecond ordering. Accept the terminal's inclusive end second.
            if not raw_start*1000 <= ms < (raw_end+1)*1000:
                raise ValueError("tick outside requested raw clock range")
            if ms >= raw_end*1000:
                boundary += 1
                continue
            if last_ms is not None and ms < last_ms:
                raise ValueError("nonmonotonic tick export")
            if ms == last_ms:
                if (bid, ask) == previous_prices:
                    duplicates += 1
                else:
                    ambiguous += 1
                    issues.add("AMBIGUOUS_SAME_MILLISECOND_QUOTES")
            if not 0 < bid <= ask:
                invalid += 1
                issues.add("INVALID_BID_ASK")
            rows.append((server, symbol, ms, bid, ask, flags, ms-offset*1000))
            last_ms, previous_prices = ms, (bid, ask)
            count += 1
        if not count:
            issues.add("EMPTY_CHUNK")
        chunks.append({"start_utc_candidate": start, "end_utc_candidate": end,
                       "query_start_raw": raw_start, "query_end_raw": raw_end,
                       "received_at_utc": received, "retained_rows": count,
                       "excluded_end_boundary_rows": boundary})
    after = check_clock(mt5, offset, reference, clock)
    check_identity()
    if after["host_utc"] < last_received:
        raise ValueError("host clock regressed")
    if not rows:
        issues.add("NO_TICKS")
    raw = csv_bytes(RAW_HEADER, rows)
    replay = None
    if not issues:
        replay = csv_bytes(TICK_HEADER, (r[:5] for r in rows))
        parse_ticks(replay, server)
    start_ms, end_ms = (start_utc+offset)*1000, (end_utc+offset)*1000
    manifest = {"schema": 1, "source": "MT5_DEMO_COPY_TICKS_ALL", "server": server,
                "terminal_build": initial_build, "symbol": symbol,
                "clock_id": "MT5_RAW_SERVER_EPOCH_MILLISECONDS",
                "server_offset_seconds": offset, "clock_check_before": before,
                "clock_check_after": after, "requested_start_utc_candidate": start_utc,
                "requested_end_utc_candidate": end_utc, "chunks": chunks,
                "raw_rows": len(rows), "same_millisecond_same_quote_rows": duplicates,
                "ambiguous_same_millisecond_rows": ambiguous, "invalid_quote_rows": invalid,
                "first_raw_time_msc": rows[0][2] if rows else None,
                "last_raw_time_msc": rows[-1][2] if rows else None,
                "start_gap_ms": rows[0][2]-start_ms if rows else None,
                "end_gap_ms": end_ms-rows[-1][2] if rows else None,
                "max_internal_gap_ms": max((b[2]-a[2] for a, b in zip(rows, rows[1:])), default=None),
                "raw_sha256": hashlib.sha256(raw).hexdigest(),
                "replay_sha256": hashlib.sha256(replay).hexdigest() if replay is not None else None,
                "status": "REPLAY_SCHEMA_COMPATIBLE_UNVERIFIED" if replay is not None else "DIAGNOSTIC_ONLY",
                "issues": sorted(issues), "historical_offsets_verified": False,
                "historical_receipt_times_verified": False, "tick_completeness_verified": False,
                "broker_clock_alignment_verified": False, "source_authentication_verified": False,
                "new_order_authorized": False, "resource_acquisition_authorized": False}
    if extended_history:
        manifest.update(schema=2, historical_acquisition_mode="EXTENDED_RETROSPECTIVE",
                        maximum_lookback_seconds=EXTENDED_LOOKBACK,
                        historical_clock_policy=EXTENDED_CLOCK_POLICY)
    return raw, replay, manifest


def save_capture(folder, raw, replay, manifest):
    folder = Path(folder)
    folder.mkdir(mode=0o700, parents=False, exist_ok=False)
    with (folder/"raw-quote-projection.csv").open("xb") as handle:
        handle.write(raw)
    if replay is not None:
        with (folder/"ticks.csv").open("xb") as handle:
            handle.write(replay)
    save_json(folder/"tick-manifest.json", manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--terminal", type=Path)
    parser.add_argument("--server", required=True)
    parser.add_argument("--login", required=True, type=int)
    parser.add_argument("--symbol", default="BTCUSD")
    parser.add_argument("--clock-reference", default="BTCUSD")
    parser.add_argument("--server-offset-seconds", required=True, type=int)
    parser.add_argument("--start-utc", required=True, type=int)
    parser.add_argument("--end-utc", required=True, type=int)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--extended-history", action="store_true",
                        help="explicit retrospective candidate export, at most seven days old")
    parser.add_argument("--acknowledge-collectors-stopped", action="store_true",
                        help="confirm all terminal collectors have stopped before extended export")
    args = parser.parse_args()
    if args.extended_history and not args.acknowledge_collectors_stopped:
        parser.error("extended history requires explicit confirmation that all collectors have stopped")
    if args.output_dir.exists():
        parser.error("output directory already exists")
    if args.terminal and not args.terminal.is_file():
        parser.error("terminal executable not found")
    try:
        import MetaTrader5 as mt5
    except ImportError:
        parser.error("Install MetaTrader5 on Windows")
    initialized = (mt5.initialize(str(args.terminal), timeout=10000) if args.terminal
                   else mt5.initialize(timeout=10000))
    if not initialized:
        parser.error("MT5 IPC initialization failed")
    try:
        raw, replay, manifest = capture_ticks(mt5, server=args.server, login=args.login,
            symbol=args.symbol, start_utc=args.start_utc, end_utc=args.end_utc,
            offset=args.server_offset_seconds, reference=args.clock_reference,
            extended_history=args.extended_history)
        save_capture(args.output_dir, raw, replay, manifest)
        print(json.dumps(manifest, indent=2))
    except (ValueError, TypeError, OSError, KeyError, OverflowError) as exc:
        parser.exit(2, "GTX tick capture rejected: "+str(exc)+"\n")
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()

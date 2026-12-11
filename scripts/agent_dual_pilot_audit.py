"""Offline review of the independent BTCUSD/GOLD pilot; no MT5 or authority."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime
import io
import json
import math
from pathlib import Path
import sqlite3

from scripts import agent_timeframe_registry as tf

SYMBOLS = ("BTCUSD", "GOLD")
FRAMES = {"M1": 60, "M5": 300, "M15": 900, "M30": 1800,
          "H1": 3600, "H4": 14400}
FILES = ("metadata.json", "market-data.sqlite", "bars.csv", "observations.csv")
LIMIT = 16 * 1024 * 1024
MAX_SLOTS = 360
BAR_COLUMNS = ("symbol", "timeframe", "open_utc", "close_utc", "received_utc",
               "open", "high", "low", "close", "tick_volume", "spread", "real_volume")
OBS_COLUMNS = ("slot_utc", "symbol", "timeframe", "status")
STATUSES = {"RECORDED", "NO_NEW_VERIFIED_BAR", "MISSED_WINDOW"}


def timestamp(value):
    if type(value) is not str or len(value) > 40:
        raise ValueError("invalid timestamp")
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None or dt.utcoffset().total_seconds() != 0:
        raise ValueError("explicit UTC required")
    result = dt.timestamp()
    if not 0 < result < tf.MAX_TIMESTAMP:
        raise ValueError("timestamp out of range")
    return result


def cross_frame_review(bars, first_close):
    """Compare retained higher-frame OHLC with complete same-symbol M1 coverage.

    Called only after structural validation. Do not synthesize missing bars.
    Missing pre-window and in-window minute counts are reported separately.
    """
    minute = {(row[0], int(timestamp(row[2]))): tuple(row[5:9])
              for row in bars if row[1] == "M1"}
    series = {s: {f: {"matched": 0, "mismatched": 0, "incomplete_m1": 0,
                       "missing_pre_window_minutes": 0, "missing_in_window_minutes": 0}
                  for f in FRAMES if f != "M1"} for s in SYMBOLS}
    for row in bars:
        symbol, frame = row[:2]
        if frame == "M1":
            continue
        start, end = (int(timestamp(v)) for v in row[2:4])
        metrics = series[symbol][frame]
        children = []
        missing = False
        for instant in range(start, end, 60):
            child = minute.get((symbol, instant))
            if child is None:
                missing = True
                key = ("missing_pre_window_minutes" if instant < first_close-60
                       else "missing_in_window_minutes")
                metrics[key] += 1
            else:
                children.append(child)
        if missing:
            metrics["incomplete_m1"] += 1
            continue
        expected = (children[0][0], max(x[1] for x in children),
                    min(x[2] for x in children), children[-1][3])
        key = "matched" if expected == tuple(row[5:9]) else "mismatched"
        metrics[key] += 1
    totals = {key: sum(row[key] for frames in series.values() for row in frames.values())
              for key in ("matched", "mismatched", "incomplete_m1",
                          "missing_pre_window_minutes", "missing_in_window_minutes")}
    return {"comparison": "EXACT_OHLC_SAME_SYMBOL_M1",
            "status": ("DISCREPANCIES_REQUIRE_REVIEW" if totals["mismatched"]
                       else "NO_COMPARABLE_BARS" if not totals["matched"]
                       else "MATCHED_COMPARABLE_BARS_ONLY"),
            "totals": totals, "series": series, "source_authenticated": False}


def audit(raw, pins):
    """Validate a stopped, exported pilot bundle against independently retained pins."""
    tf.exact(raw, FILES)
    tf.exact(pins, FILES)
    for name in FILES:
        if type(raw[name]) is not bytes or not 0 < len(raw[name]) <= LIMIT:
            raise ValueError("pilot byte budget exceeded")
        if tf.digest(raw[name]) != tf.pin(pins[name]):
            raise ValueError("pilot file digest mismatch")

    def reject(_):
        raise ValueError("nonfinite metadata")

    m = json.loads(raw["metadata.json"].decode("utf-8"),
                   object_pairs_hook=tf.strict_object, parse_constant=reject)
    tf.exact(m, ("mode", "server", "account_binding", "offset_seconds", "symbols",
                 "frames", "first_planned_close_utc", "last_planned_close_utc",
                 "training_authorized", "orders_authorized"))
    if (m["mode"] != "independent_prospective_mtf_pilot"
            or m["symbols"] != list(SYMBOLS) or m["frames"] != list(FRAMES)
            or m["training_authorized"] is not False or m["orders_authorized"] is not False):
        raise ValueError("unexpected pilot contract")
    tf.identity(m["server"], 128)
    tf.pin(m["account_binding"])
    offset = tf.integer(m["offset_seconds"], -50400, 50400)
    if offset % 900:
        raise ValueError("invalid declared offset")
    first, last = (timestamp(m[k]) for k in
                   ("first_planned_close_utc", "last_planned_close_utc"))
    if first % 60 or last % 60 or not first <= last:
        raise ValueError("invalid minute window")
    n = tf.integer(int((last-first)//60)+1, 1, MAX_SLOTS)
    due = range(int(first), int(last)+1, 60)

    # Use only retained bytes, not the live journal, WAL or filesystem database.
    conn = sqlite3.connect(":memory:")
    try:
        conn.deserialize(raw["market-data.sqlite"])
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")
        ticks = 0

        def budget():
            nonlocal ticks
            ticks += 1
            return int(ticks > 10000)

        conn.set_progress_handler(budget, 1000)
        schema = conn.execute("SELECT name,type FROM sqlite_master "
                              "WHERE name NOT LIKE 'sqlite_%'").fetchall()
        if set(schema) != {("bars", "table"), ("observations", "table")}:
            raise ValueError("unexpected pilot database schema")
        if conn.execute("PRAGMA integrity_check(1)").fetchone() != ("ok",):
            raise ValueError("pilot SQLite integrity failure")

        def rows(table, columns):
            actual = tuple(x[1] for x in conn.execute("PRAGMA table_info("+table+")"))
            if actual != columns:
                raise ValueError("unexpected pilot columns")
            values = conn.execute("SELECT * FROM "+table+" LIMIT ?",
                                  (MAX_SLOTS*len(SYMBOLS)*len(FRAMES)+1,)).fetchall()
            if len(values) > MAX_SLOTS*len(SYMBOLS)*len(FRAMES):
                raise ValueError("pilot row budget exceeded")
            exported = csv.reader(io.StringIO(raw[table+".csv"].decode("utf-8"), newline=""),
                                  strict=True)
            if next(exported, None) != list(columns):
                raise ValueError("pilot CSV header mismatch")
            for row in values:
                if any(v is None for v in row) or next(exported, None) != [str(v) for v in row]:
                    raise ValueError("pilot CSV/SQLite mismatch")
            if next(exported, None) is not None:
                raise ValueError("unexpected additional CSV rows")
            return values

        bars, observations = rows("bars", BAR_COLUMNS), rows("observations", OBS_COLUMNS)
    finally:
        conn.close()

    counts = {(s, f): {"recorded": 0, "nominal_grid_closes": 0,
                       "recorded_on_nominal_grid": 0, "missing_nominal_grid_closes": 0,
                       "missed_windows": 0, "no_new_verified_bar": 0}
              for s in SYMBOLS for f in FRAMES}
    origins, captured = set(), set()
    delays = []
    for s, f, start, close, receipt, o, h, low, c, volume, spread, real in bars:
        if (s, f) not in counts:
            raise ValueError("unexpected bar series")
        a, b, t = map(timestamp, (start, close, receipt))
        if (b not in due or b-a != FRAMES[f] or not b <= t < b+45
                or any(type(x) not in (int, float) or not math.isfinite(x) or x <= 0
                       for x in (o,h,low,c))
                or not low <= min(o,c) <= max(o,c) <= h
                or any(type(x) is not int or x < 0 for x in (volume,spread,real))):
            raise ValueError("invalid pilot bar")
        key = (s, f, a)
        close_key = (s, f, b)
        if key in origins or close_key in captured:
            raise ValueError("duplicate pilot origin")
        origins.add(key)
        captured.add(close_key)
        counts[s,f]["recorded"] += 1
        if (b+offset) % FRAMES[f] == 0:
            counts[s,f]["recorded_on_nominal_grid"] += 1
        delays.append(t-b)

    observed, reported = set(), set()
    for slot, s, f, status in observations:
        b = timestamp(slot)
        key = (s, f, b)
        if (s,f) not in counts or b not in due or key in observed or status not in STATUSES:
            raise ValueError("invalid or duplicate observation")
        observed.add(key)
        if status == "RECORDED":
            reported.add(key)
        elif status == "MISSED_WINDOW":
            counts[s,f]["missed_windows"] += 1
        else:
            counts[s,f]["no_new_verified_bar"] += 1
    if reported != captured:
        raise ValueError("recorded observation/bar mismatch")

    for (s,f), row in counts.items():
        row["nominal_grid_closes"] = sum((b+offset)%FRAMES[f] == 0 for b in due)
        row["missing_nominal_grid_closes"] = (
            row["nominal_grid_closes"] - row["recorded_on_nominal_grid"])
        row["missing_observation_slots"] = n - sum((s,f,b) in observed for b in due)

    result = {"schema": 1, "model": "GTX_INDEPENDENT_DUAL_PILOT_AUDIT_V1",
              "status": "STRUCTURAL_REVIEW_REQUIRED",
              "source_pins": dict(pins), "declared_first_close_utc": m["first_planned_close_utc"],
              "declared_last_close_utc": m["last_planned_close_utc"],
              "planned_minute_slots": n, "bars": len(bars), "observations": len(observations),
              "missing_observations": n*len(counts)-len(observed),
              "series": {s: {f: counts[s,f] for f in FRAMES} for s in SYMBOLS},
              "mean_recorded_receipt_delay_seconds": round(sum(delays)/len(delays),3) if delays else None,
              "max_recorded_receipt_delay_seconds": round(max(delays),3) if delays else None,
              "cross_frame_ohlc": cross_frame_review(bars, first),
              "source_authenticated": False, "broker_calendar_verified": False,
              "resource_acceptance_verified": False, "native_campaign_accepted": False,
              "training_authorized": False, "acquisition_authorized": False,
              "new_order_authorized": False}
    result["report_sha256"] = tf.digest(tf.encoded(result))
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bundle", type=Path, required=True)
    for name in FILES:
        p.add_argument("--"+name.split(".")[0]+"-sha256", required=True)
    a = p.parse_args(argv)
    try:
        if any((a.bundle/("market-data.sqlite"+suffix)).exists()
               for suffix in ("-wal","-shm","-journal")):
            raise ValueError("unresolved SQLite sidecar")
        raw, pins = {}, {}
        for name in FILES:
            path = a.bundle/name
            if path.is_symlink() or not path.is_file():
                raise ValueError("regular evidence file required")
            with path.open("rb") as stream:
                raw[name] = stream.read(LIMIT+1)
            pins[name] = getattr(a, name.split(".")[0].replace("-","_")+"_sha256")
        result = audit(raw, pins)
    except (ValueError, TypeError, OSError, sqlite3.Error, csv.Error, OverflowError,
            RecursionError, AttributeError) as exc:
        p.exit(2, "Independent pilot audit rejected: "+str(exc)+"\n")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

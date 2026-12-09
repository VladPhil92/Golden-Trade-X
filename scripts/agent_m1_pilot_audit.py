"""Offline structural review of an independent M1 pilot CSV; never training approval."""
import argparse
import csv
import hashlib
import io
import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

try:
    from scripts.agent_mtf_profile import PROFILE_ID, nominal_seconds
except ModuleNotFoundError:
    from agent_mtf_profile import PROFILE_ID, nominal_seconds

FIELDS = ("symbol", "timeframe", "open_utc", "close_utc", "received_utc",
          "open", "high", "low", "close", "tick_volume", "spread_points",
          "real_volume", "broker_server")
TARGET = 300
SUPPORTED_TARGETS = (60, TARGET)
MAX_BYTES = 2_000_000


def utc_seconds(value):
    if not isinstance(value, str) or len(value) != 20 or not value.endswith("Z"):
        raise ValueError("expected canonical UTC second")
    dt = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if dt.strftime("%Y-%m-%dT%H:%M:%SZ") != value:
        raise ValueError("noncanonical UTC second")
    return int(dt.timestamp())


def campaign_target(value):
    if type(value) is not int or value not in SUPPORTED_TARGETS:
        raise ValueError("unsupported explicit M1 campaign target")
    return value


def audit(raw, symbols=("GOLD", "BTCUSD"), *, expected_target=TARGET):
    target = campaign_target(expected_target)
    if not isinstance(raw, bytes) or len(raw) > MAX_BYTES:
        raise ValueError("CSV size limit exceeded")
    if (not symbols or len(symbols) > 8 or len(set(symbols)) != len(symbols)
            or any(not isinstance(s, str) or not s.strip() or len(s) > 64 for s in symbols)):
        raise ValueError("invalid expected symbols")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8"), newline=""), strict=True)
    if tuple(reader.fieldnames or ()) != FIELDS:
        raise ValueError("unexpected M1 CSV header")
    timestamps = {s: [] for s in symbols}
    seen = set()
    server = None
    duration = nominal_seconds("M1")
    for row in reader:
        if None in row or any(v is None for v in row.values()):
            raise ValueError("invalid row width")
        symbol = row["symbol"]
        if symbol not in timestamps or row["timeframe"] != "M1":
            raise ValueError("unexpected symbol or timeframe")
        origin = row["broker_server"]
        if not origin.strip() or len(origin) > 256 or (server is not None and origin != server):
            raise ValueError("mixed or invalid broker server")
        server = origin
        opened, closed, received = (utc_seconds(row[k]) for k in FIELDS[2:5])
        if opened % duration or closed != opened + duration or not 0 <= received - closed <= 55:
            raise ValueError("invalid bar or receipt timing")
        key = (symbol, opened)
        if key in seen:
            raise ValueError("duplicate bar")
        seen.add(key)
        if len(timestamps[symbol]) >= target:
            raise ValueError("campaign target exceeded")
        prices = [float(row[k]) for k in FIELDS[5:9]]
        o, h, low, c = prices
        if not all(math.isfinite(p) and 0 < p <= 1e15 for p in prices) or not low <= min(o, c) <= max(o, c) <= h:
            raise ValueError("invalid OHLC")
        if any(not row[k].isascii() or not row[k].isdigit() or len(row[k]) > 19
               or int(row[k]) > 2**63-1 for k in FIELDS[9:12]):
            raise ValueError("invalid volume or spread")
        timestamps[symbol].append(opened)
    report = {}
    for symbol, values in timestamps.items():
        ordered = sorted(values)
        gaps = sum((b-a)//duration-1 for a,b in zip(ordered, ordered[1:]))
        report[symbol] = {"rows": len(ordered), "target": target,
                          "unobserved_grid_minutes_between_bars": gaps}
    return {"schema": 1, "profile": PROFILE_ID,
            "source_sha256": hashlib.sha256(raw).hexdigest(),
            "broker_server": server, "symbols": report,
            "status": "STRUCTURALLY_COMPLETE" if all(len(v) == target for v in timestamps.values()) else "INCOMPLETE",
            "source_authenticity": "UNVERIFIED",
            "training_authorized": False,
            "gap_interpretation": "Unobserved grid minutes, not proven market outages"}



MAX_SQLITE_BYTES = 8 * 1024 * 1024


def audit_pair(csv_raw, database_raw, *, symbols, expected_server,
               expected_offset, expected_account_pin=None, expected_target=TARGET):
    """Compare a stopped standalone SQLite copy with its exact CSV export.

    Operate in memory, not against the original file. No WAL replay or
    repair; this is structural consistency, not broker authentication.
    """
    from contextlib import closing
    from scripts import agent_timeframe_registry as tf

    target = campaign_target(expected_target)
    report = audit(csv_raw, symbols, expected_target=target)
    tf.identity(expected_server, 256)
    tf.integer(expected_offset, -50400, 50400)
    if expected_offset % 60:
        raise ValueError("invalid expected offset")
    if expected_account_pin is not None:
        tf.pin(expected_account_pin)
    if (type(database_raw) is not bytes or not 100 <= len(database_raw) <= MAX_SQLITE_BYTES
            or database_raw[:16] != b"SQLite format 3\x00"
            or database_raw[18:20] != b"\x01\x01"):
        raise ValueError("standalone rollback-journal SQLite copy required")
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(database_raw)
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        budget = 5000

        def bounded():
            nonlocal budget
            budget -= 1
            return int(budget <= 0)

        db.set_progress_handler(bounded, 1000)
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("SQLite integrity check failed")
        schema = db.execute("SELECT name,type,sql FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%' LIMIT 4").fetchall()
        if (len(schema) != 2 or {row[0] for row in schema} != {"meta", "bars"}
                or any(kind != "table" or not sql or not sql.upper().startswith("CREATE TABLE ")
                       for _, kind, sql in schema)):
            raise ValueError("unexpected pilot SQLite schema")
        for table, names, types, keys in (
            ("meta", ("key", "value"), ("TEXT", "TEXT"), (1, 0)),
            ("bars", FIELDS, ("TEXT",)*5+("REAL",)*4+("INTEGER",)*3+("TEXT",),
             (1, 2, 3)+(0,)*10),
        ):
            cols = db.execute("PRAGMA table_xinfo(" + table + ")").fetchall()
            if (tuple(row[1] for row in cols) != names or tuple(row[2] for row in cols) != types
                    or tuple(row[5] for row in cols) != keys or any(row[6] for row in cols)):
                raise ValueError("unexpected pilot SQLite columns")
        meta_rows = db.execute("SELECT key,value FROM meta LIMIT 3").fetchall()
        meta = dict(meta_rows)
        if len(meta_rows) != 2 or set(meta) != {"config", "start"}:
            raise ValueError("unexpected pilot metadata")
        config = json.loads(meta["config"], object_pairs_hook=tf.strict_object)
        tf.exact(config, ("symbols", "server", "account_pin", "offset_seconds", "target", "mode"))
        account_pin = tf.pin(config["account_pin"])
        if (config["symbols"] != list(symbols) or config["server"] != expected_server
                or type(config["offset_seconds"]) is not int or config["offset_seconds"] != expected_offset
                or type(config["target"]) is not int or config["target"] != target
                or config["mode"] != "prospective_m1_v1"
                or (expected_account_pin is not None and account_pin != expected_account_pin)):
            raise ValueError("pilot metadata policy mismatch")
        if not isinstance(meta["start"], str) or not meta["start"].isascii() or not meta["start"].isdigit():
            raise ValueError("invalid pilot start")
        start = tf.integer(int(meta["start"]), 1, tf.MAX_TIMESTAMP-1)
        rows = db.execute("SELECT " + ",".join(FIELDS) +
                          " FROM bars ORDER BY open_utc,symbol LIMIT ?", (target*len(symbols)+1,)).fetchall()
        if len(rows) > target*len(symbols):
            raise ValueError("pilot SQLite row budget exceeded")
        for row in rows:
            if (any(type(row[i]) is not str for i in (*range(5), 12))
                    or any(type(row[i]) not in (float, int) for i in range(5,9))
                    or any(type(row[i]) is not int for i in range(9,12))
                    or row[12] != expected_server or utc_seconds(row[3]) <= start):
                raise ValueError("SQLite row type, source or prospective timing mismatch")
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(FIELDS)
        writer.writerows(rows)
        if output.getvalue().encode("utf-8") != csv_raw:
            raise ValueError("SQLite and CSV export mismatch")
    return dict(report, sqlite_sha256=hashlib.sha256(database_raw).hexdigest(),
                sqlite_rows=len(rows), sqlite_csv_exact_match=True,
                expected_server_matched=True, expected_offset_matched=True,
                independent_account_pin_matched=expected_account_pin is not None,
                prospective_start_utc=start, original_files_modified=False,
                acquisition_authorized=False, new_order_authorized=False)



def audit_continuity(csv_raw, database_raw, *, symbols, expected_server,
                     expected_offset, expected_account_pin=None, expected_target=TARGET):
    """Describe contiguous observed M1 runs after exact paired verification.

    No implied market coverage, imputation, labels, training or data merge.
    A flat price or zero tick volume is a review indicator, not proof of
    a fabricated observation.
    """
    from scripts import agent_timeframe_registry as tf

    paired = audit_pair(csv_raw, database_raw, symbols=symbols,
                        expected_server=expected_server,
                        expected_offset=expected_offset,
                        expected_account_pin=expected_account_pin,
                        expected_target=expected_target)
    grouped = {symbol: [] for symbol in symbols}
    for row in csv.DictReader(io.StringIO(csv_raw.decode("utf-8"), newline=""), strict=True):
        grouped[row["symbol"]].append(row)
    duration = nominal_seconds("M1")
    coverage = {}
    for symbol, rows in sorted(grouped.items()):
        rows.sort(key=lambda row: row["open_utc"])
        runs, gaps, delays = [], [], []
        zero_tick_volume = flat_ohlc = zero_real_volume = 0
        previous = None
        for row in rows:
            opened = utc_seconds(row["open_utc"])
            closed = utc_seconds(row["close_utc"])
            received = utc_seconds(row["received_utc"])
            delays.append(received-closed)
            zero_tick_volume += int(int(row["tick_volume"]) == 0)
            zero_real_volume += int(int(row["real_volume"]) == 0)
            flat_ohlc += int(len({float(row[key]) for key in FIELDS[5:9]}) == 1)
            if previous is None or opened != previous + duration:
                if previous is not None:
                    gaps.append({"start_utc": previous+duration, "end_utc": opened,
                                 "unobserved_grid_minutes": (opened-previous)//duration-1})
                runs.append({"first_open_utc": opened, "last_close_utc": closed, "bars": 1})
            else:
                runs[-1]["last_close_utc"] = closed
                runs[-1]["bars"] += 1
            previous = opened
        missing = sum(gap["unobserved_grid_minutes"] for gap in gaps)
        if missing != paired["symbols"][symbol]["unobserved_grid_minutes_between_bars"]:
            raise ValueError("continuity reconciliation mismatch")
        coverage[symbol] = {
            "observed_bars": len(rows), "contiguous_runs": runs,
            "longest_contiguous_run_bars": max((run["bars"] for run in runs), default=0),
            "internal_gaps": gaps, "unobserved_grid_minutes": missing,
            "zero_tick_volume_bars": zero_tick_volume, "zero_real_volume_bars": zero_real_volume,
            "flat_ohlc_bars": flat_ohlc,
            "receipt_delay_seconds": {"min": min(delays, default=None),
                                      "max": max(delays, default=None),
                                      "sum": sum(delays), "count": len(delays)},
        }
    report = {"schema": 1, "model": "GTX_M1_EVIDENCE_CONTINUITY_V1",
              "paired_audit": paired, "symbols": coverage,
              "market_completeness_verified": False,
              "source_authentication_verified": False, "historical_availability_verified": False,
              "dataset_accepted": False, "training_authorized": False,
              "new_order_authorized": False}
    report["report_sha256"] = tf.digest(tf.encoded(report))
    return report



MAX_SESSION_PAIRS = 16
MAX_SESSION_INPUT_BYTES = 32 * 1024 * 1024
MAX_SESSION_OUTPUT_BYTES = 8 * 1024 * 1024


def inventory_sessions(sessions, *, symbols, expected_server, expected_offset,
                       expected_account_pin, as_of_utc):
    """Compare pinned original stopped M1 pairs; never combine with native MTF.

    An origin is symbol and minute within one explicit account/server/offset
    policy. Different recorded payloads are review conflicts, including
    spread changes. Receipt times are witnesses, not part of the payload.
    """
    from scripts import agent_timeframe_registry as tf

    tf.pin(expected_account_pin)
    cutoff = tf.integer(as_of_utc, 1, tf.MAX_TIMESTAMP-1)
    if type(sessions) is not list or not 1 <= len(sessions) <= MAX_SESSION_PAIRS:
        raise ValueError("M1 session inventory outside budget")
    total = 0
    unique = {}
    for entry in sessions:
        if type(entry) is not dict:
            raise ValueError("invalid M1 session entry")
        keys = ("csv", "sqlite", "csv_sha256", "sqlite_sha256")
        tf.exact(entry, keys+("expected_target",) if "expected_target" in entry else keys)
        target = campaign_target(entry.get("expected_target", TARGET))
        for field, limit in (("csv", MAX_BYTES), ("sqlite", MAX_SQLITE_BYTES)):
            data = entry[field]
            if type(data) is not bytes or not 0 < len(data) <= limit:
                raise ValueError("M1 session input byte budget exceeded")
            total += len(data)
            if total > MAX_SESSION_INPUT_BYTES:
                raise ValueError("M1 aggregate input byte budget exceeded")
            if tf.digest(data) != tf.pin(entry[field+"_sha256"]):
                raise ValueError("M1 session digest mismatch")
        key = (entry["csv_sha256"], entry["sqlite_sha256"])
        if key in unique and unique[key].get("expected_target", TARGET) != target:
            raise ValueError("conflicting expected targets for identical M1 evidence")
        unique.setdefault(key, entry)

    retained, origins = [], {}
    for (csv_pin, sqlite_pin), entry in sorted(unique.items()):
        audit_result = audit_pair(entry["csv"], entry["sqlite"], symbols=symbols,
                                  expected_server=expected_server,
                                  expected_offset=expected_offset,
                                  expected_account_pin=expected_account_pin,
                                  expected_target=entry.get("expected_target", TARGET))
        if audit_result["prospective_start_utc"] > cutoff:
            raise ValueError("M1 session starts after inventory cutoff")
        retained.append({"csv_sha256": csv_pin, "sqlite_sha256": sqlite_pin,
                         "audit": audit_result})
        reader = csv.DictReader(io.StringIO(entry["csv"].decode("utf-8"), newline=""),
                                strict=True)
        for row in reader:
            opened = utc_seconds(row["open_utc"])
            received = utc_seconds(row["received_utc"])
            if received > cutoff:
                raise ValueError("M1 receipt after inventory cutoff")
            key = (row["symbol"], opened)
            payload = {"close_utc": utc_seconds(row["close_utc"]),
                       **{name: float(row[name]) for name in FIELDS[5:9]},
                       **{name: int(row[name]) for name in FIELDS[9:12]}}
            digest = tf.digest(tf.encoded(payload))
            origins.setdefault(key, {}).setdefault(digest, []).append(
                {"csv_sha256": csv_pin, "sqlite_sha256": sqlite_pin,
                 "claimed_received_utc": received})
    rows = []
    counts = {symbol: {"distinct_origins": 0, "consistent_origins": 0,
                       "conflicted_origins": 0, "witnesses": 0}
              for symbol in symbols}
    for (symbol, opened), variants in sorted(origins.items()):
        conflict = len(variants) > 1
        items = [{"payload_sha256": pin,
                  "witnesses": sorted(witnesses, key=lambda w: (
                      w["claimed_received_utc"], w["csv_sha256"], w["sqlite_sha256"]))}
                 for pin, witnesses in sorted(variants.items())]
        count = counts[symbol]
        count["distinct_origins"] += 1
        count["conflicted_origins" if conflict else "consistent_origins"] += 1
        count["witnesses"] += sum(len(item["witnesses"]) for item in items)
        rows.append({"symbol": symbol, "open_utc": opened,
                     "status": "CONFLICT_REVIEW_REQUIRED" if conflict else "CONSISTENT_PAYLOAD",
                     "variants": items})
    report = {"schema": 1, "model": "GTX_M1_SESSION_EVIDENCE_INVENTORY_V1",
              "as_of_utc": cutoff, "server": expected_server,
              "offset_seconds": expected_offset,
              "account_policy_sha256": tf.digest(tf.encoded({
                  "account_pin": expected_account_pin, "server": expected_server,
                  "offset_seconds": expected_offset, "symbols": list(symbols)})),
              "distinct_pairs": len(retained), "duplicate_pairs": len(sessions)-len(retained),
              "input_bytes": total, "sessions": retained, "counts": counts, "origins": rows,
              "status": ("CONFLICT_REVIEW_REQUIRED" if any(
                  item["conflicted_origins"] for item in counts.values())
                  else "INVENTORY_REVIEW_REQUIRED"),
              "source_authentication_verified": False, "historical_availability_verified": False,
              "independent_sessions_verified": False, "native_mtf_compatibility_verified": False,
              "market_completeness_verified": False, "dataset_accepted": False,
              "training_authorized": False, "acquisition_authorized": False,
              "new_order_authorized": False}
    report["report_sha256"] = tf.digest(tf.encoded(report))
    if len(tf.encoded(report)) > MAX_SESSION_OUTPUT_BYTES:
        raise ValueError("M1 session inventory output budget exceeded")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv", type=Path)
    p.add_argument("--symbols", nargs="+", default=["GOLD", "BTCUSD"])
    p.add_argument("--sqlite", type=Path, help="Stopped standalone database copy")
    p.add_argument("--expected-server")
    p.add_argument("--expected-offset", type=int)
    p.add_argument("--expected-account-pin")
    p.add_argument("--expected-target", type=int, choices=SUPPORTED_TARGETS, default=TARGET,
                   help="Explicit planned bars per symbol; default preserves 300-bar campaigns")
    p.add_argument("--continuity", action="store_true", help="Describe contiguous runs in paired evidence")
    args = p.parse_args()
    try:
        with args.csv.open("rb") as stream:
            raw = stream.read(MAX_BYTES+1)
        if args.continuity and args.sqlite is None:
            raise ValueError("continuity requires paired SQLite evidence")
        if args.sqlite is not None:
            if args.expected_server is None or args.expected_offset is None:
                raise ValueError("paired audit requires explicit server and offset")
            with args.sqlite.open("rb") as stream:
                database = stream.read(MAX_SQLITE_BYTES+1)
            action = audit_continuity if args.continuity else audit_pair
            report = action(raw, database, symbols=tuple(args.symbols),
                                expected_server=args.expected_server, expected_offset=args.expected_offset,
                                expected_account_pin=args.expected_account_pin,
                                expected_target=args.expected_target)
        else:
            report = audit(raw, tuple(args.symbols), expected_target=args.expected_target)
    except (OSError, ValueError, OverflowError, csv.Error, sqlite3.Error) as exc:
        p.exit(2, f"Rejected: {exc}\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    status = report["paired_audit"]["status"] if args.continuity else report["status"]
    return 0 if status == "STRUCTURALLY_COMPLETE" else 1


if __name__ == "__main__":
    raise SystemExit(main())

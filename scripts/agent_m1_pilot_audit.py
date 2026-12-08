"""Offline structural review of an independent M1 pilot CSV; never training approval."""
import argparse
import csv
import hashlib
import io
import json
import math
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
MAX_BYTES = 2_000_000


def utc_seconds(value):
    if not isinstance(value, str) or len(value) != 20 or not value.endswith("Z"):
        raise ValueError("expected canonical UTC second")
    dt = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if dt.strftime("%Y-%m-%dT%H:%M:%SZ") != value:
        raise ValueError("noncanonical UTC second")
    return int(dt.timestamp())


def audit(raw, symbols=("GOLD", "BTCUSD")):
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
        if len(timestamps[symbol]) >= TARGET:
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
        report[symbol] = {"rows": len(ordered), "target": TARGET,
                          "unobserved_grid_minutes_between_bars": gaps}
    return {"schema": 1, "profile": PROFILE_ID,
            "source_sha256": hashlib.sha256(raw).hexdigest(),
            "broker_server": server, "symbols": report,
            "status": "STRUCTURALLY_COMPLETE" if all(len(v) == TARGET for v in timestamps.values()) else "INCOMPLETE",
            "source_authenticity": "UNVERIFIED",
            "training_authorized": False,
            "gap_interpretation": "Unobserved grid minutes, not proven market outages"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv", type=Path)
    p.add_argument("--symbols", nargs="+", default=["GOLD", "BTCUSD"])
    args = p.parse_args()
    try:
        with args.csv.open("rb") as stream:
            report = audit(stream.read(MAX_BYTES+1), tuple(args.symbols))
    except (OSError, ValueError, OverflowError, csv.Error) as exc:
        p.exit(2, f"Rejected: {exc}\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] == "STRUCTURALLY_COMPLETE" else 1


if __name__ == "__main__":
    raise SystemExit(main())

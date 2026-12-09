"""Foreground coordinator for independent R1 capture sessions."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path

from scripts import agent_capture_session as r1
from scripts.agent_memory import Journal, canonical, strict_json
from scripts.agent_runtime import validate_config

MODEL = "GTX_CONTINUOUS_CAPTURE_D1_V1"
DAY = r1.PERIOD * r1.MAX_SLOTS
MAX_DAYS = 30
MAX_PLAN = 16384


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def validate(plan):
    r1.shape(plan, "model start_utc days server account_binding offset runtime_config")
    if plan["model"] != MODEL:
        raise ValueError("invalid campaign model")
    r1.integer(plan["days"], 1, MAX_DAYS)
    r1.config_check(expected(plan, 1))
    r1.config_check(expected(plan, plan["days"]))
    validate_config(plan["runtime_config"])
    return plan


def expected(plan, day):
    return {"model": r1.MODEL, "start_at": plan["start_utc"] + (day-1)*DAY,
            "slots": r1.MAX_SLOTS, "server": plan["server"],
            "account_binding": plan["account_binding"], "symbol": "BTCUSD",
            "offset": plan["offset"]}


def initialize(directory, runtime_config, *, start, days, server, login, offset, now):
    plan = validate({"model": MODEL, "start_utc": start, "days": days,
                     "server": server, "account_binding": r1.binding(server, login),
                     "offset": offset, "runtime_config": runtime_config})
    if type(now) is not int or not now < start <= now+DAY:
        raise ValueError("start must be within the next 24 hours")
    raw = (canonical(plan) + "\n").encode("utf-8")
    if len(raw) > MAX_PLAN:
        raise ValueError("plan exceeds byte limit")
    directory = Path(directory)
    directory.mkdir(exist_ok=False)
    with (directory/"plan.json").open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    return digest(raw)


def load(directory, retained):
    directory = Path(directory)
    path = directory/"plan.json"
    if directory.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError("ordinary campaign directory and plan required")
    with path.open("rb") as stream:
        raw = stream.read(MAX_PLAN+1)
    if not 0 < len(raw) <= MAX_PLAN or digest(raw) != retained:
        raise ValueError("retained plan digest mismatch or oversized plan")
    return validate(strict_json(raw.decode("utf-8")))


def journal_path(directory, day):
    return Path(directory)/f"session-{day:02d}.sqlite"


def check_predecessor(events, previous_end):
    """A consecutive session cannot be initialized before its predecessor closes."""
    if previous_end is not None and events[0]["event_time"] < previous_end:
        raise ValueError("session opened before predecessor closed")


def inspect(directory, plan, now):
    paths = [journal_path(directory, day) for day in range(1, plan["days"]+1)]
    allowed = {p.name for p in paths}
    for path in Path(directory).glob("*.sqlite"):
        if path.name not in allowed:
            raise ValueError("unexpected campaign journal")
    totals = dict(recorded=0, missed=0, ipc_exhausted=0, blocked=0)
    rows = []
    first = None
    previous_end = None
    for day, path in enumerate(paths, 1):
        if path.is_symlink():
            raise ValueError("symlink journal refused")
        if not path.exists():
            if first is None:
                first = (day, "NOT_INITIALIZED")
            continue
        if first is not None:
            raise ValueError("journal exists beyond unfinished or absent predecessor")
        if not path.is_file():
            raise ValueError("ordinary journal required")
        events = Journal(path).history()
        cfg, counts, blocked = r1.validate_history(events)
        if cfg != expected(plan, day) or events[0]["input"] != plan["runtime_config"]:
            raise ValueError("journal differs from retained campaign plan")
        if events[-1]["event_time"] > now:
            raise ValueError("clock regression against retained journal")
        check_predecessor(events, previous_end)
        previous_end = events[-1]["event_time"]
        consumed = len(events)-2
        state = "BLOCKED" if blocked else "COMPLETE" if consumed == r1.MAX_SLOTS else "PENDING"
        rows.append({"day": day, "state": state, "consumed_slots": consumed,
                     "counts": counts, "checkpoint": {"seq": events[-1]["seq"],
                     "event_hash": events[-1]["event_hash"]}})
        for key in totals:
            totals[key] += counts[key]
        if state != "COMPLETE":
            first = (day, state)
    day, state = first or (None, "COMPLETE")
    if state == "NOT_INITIALIZED" and now >= expected(plan, day)["start_at"]:
        state = "MISSED_SESSION_START_REVIEW_REQUIRED"
    return {"model": MODEL, "state": state, "current_day": day,
            "scheduled_slots": plan["days"]*r1.MAX_SLOTS,
            "consumed_slots": sum(totals.values()), "counts": totals,
            "sessions": rows, "new_order_authorized": False,
            "resource_acquisition_authorized": False}


def run(directory, retained, login, terminal, *, clock=time.time, runner=r1.run):
    directory = Path(directory)
    plan = load(directory, retained)
    if r1.binding(plan["server"], login) != plan["account_binding"]:
        raise ValueError("account binding mismatch")
    if not Path(terminal).is_file():
        raise ValueError("explicit terminal executable required")
    lock = directory/"operator.lock"
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="ascii") as stream:
            stream.write(str(os.getpid()) + "\n")
        while True:
            plan = load(directory, retained)
            now = int(clock())
            report = inspect(directory, plan, now)
            print(json.dumps(report, allow_nan=False), flush=True)
            if report["state"] not in ("NOT_INITIALIZED", "PENDING"):
                return report
            day = report["current_day"]
            path = journal_path(directory, day)
            if report["state"] == "NOT_INITIALIZED":
                start = expected(plan, day)["start_at"]
                r1.initialize(path, plan["runtime_config"], now=int(clock()), start=start,
                              slots=r1.MAX_SLOTS, server=plan["server"], login=login,
                              offset=plan["offset"])
            runner(path, login, terminal)
            # The child result is not trusted; reconstruct journal state.
            after = inspect(directory, load(directory, retained), int(clock()))
            if after["current_day"] == day and after["state"] == "PENDING":
                raise ValueError("R1 returned without completing or blocking; review required")
    finally:
        lock.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    sub = parser.add_subparsers(dest="action", required=True)
    create = sub.add_parser("init")
    create.add_argument("--config", type=Path, required=True)
    create.add_argument("--start-utc", type=int, required=True)
    create.add_argument("--days", type=int, required=True)
    create.add_argument("--server", required=True)
    create.add_argument("--login", type=int, required=True)
    create.add_argument("--offset", type=int, required=True)
    for command in ("status", "run"):
        p = sub.add_parser(command)
        p.add_argument("--expected-plan-sha256", required=True)
        if command == "run":
            p.add_argument("--login", type=int, required=True)
            p.add_argument("--terminal", type=Path, required=True)
            p.add_argument("--acknowledge-read-only", action="store_true")
    args = parser.parse_args()
    try:
        if args.action == "init":
            sha = initialize(args.directory, r1.read(args.config), start=args.start_utc,
                             days=args.days, server=args.server, login=args.login,
                             offset=args.offset, now=int(time.time()))
            print(json.dumps({"plan_sha256": sha, "new_order_authorized": False}))
        elif args.action == "status":
            result = inspect(args.directory, load(args.directory, args.expected_plan_sha256), int(time.time()))
            print(json.dumps(result, allow_nan=False))
        else:
            if not args.acknowledge_read_only:
                raise ValueError("explicit read-only acknowledgement required")
            from scripts.agent_native_mtf_operator import legacy_cli_lease
            with legacy_cli_lease("legacy-d1-orchestrator"):
                result = run(args.directory, args.expected_plan_sha256, args.login, args.terminal)
            if result["state"] != "COMPLETE":
                parser.exit(2, "Campaign stopped; operator review required.\n")
    except KeyboardInterrupt:
        parser.exit(130, "Campaign stopped by operator. Review and resume explicitly.\n")
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Campaign rejected: " + str(exc) + "\n")


if __name__ == "__main__":
    main()

"""Operator-run acquisition integration and offline per-session evidence catalog."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import time
from pathlib import Path

from scripts import agent_capture_orchestrator as d1
from scripts import agent_capture_session as r1
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_prospective_demo_validation as forward
from scripts.agent_memory import Journal

MODEL = "GTX_ACQUISITION_RUNTIME_CATALOG_V1"
MAX_CATALOG = 128*1024
PLAN = "plan.json"
CATALOG = "catalog.json"


def hash_check(value):
    if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError("retained SHA-256 required")


def row_for(events, plan, day, now):
    config, counts, blocked = r1.validate_history(events)
    if config != d1.expected(plan, day) or events[0]["input"] != plan["runtime_config"]:
        raise ValueError("session differs from pinned campaign")
    if events[-1]["event_time"] > now:
        raise ValueError("clock regression")
    consumed = len(events)-2
    state = "BLOCKED" if blocked else "COMPLETE" if consumed == r1.MAX_SLOTS else "PENDING"
    return {"day": day, "state": state, "consumed_slots": consumed, "counts": counts,
            "checkpoint": {"seq": events[-1]["seq"], "event_hash": events[-1]["event_hash"]}}


def summary(plan, rows, now):
    counts = dict(recorded=0, missed=0, ipc_exhausted=0, blocked=0)
    for row in rows:
        for key in counts:
            counts[key] += row["counts"][key]
    complete = len(rows) == plan["days"] and all(r["state"] == "COMPLETE" for r in rows)
    state = ("COMPLETE" if complete else "BLOCKED" if rows and rows[-1]["state"] == "BLOCKED"
             else "PENDING" if rows and rows[-1]["state"] == "PENDING"
             else "MISSED_SESSION_START_REVIEW_REQUIRED"
             if now >= d1.expected(plan, len(rows)+1)["start_at"] else "NOT_INITIALIZED")
    scheduled = plan["days"]*r1.MAX_SLOTS
    return {"state": state, "scheduled_slots": scheduled, "consumed_slots": sum(counts.values()),
            "unconsumed_slots": scheduled-sum(counts.values()), "counts": counts}


def publish(path, raw):
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def build(campaign, retained, destination, now):
    """Explicit offline handoff; caller must stop all collectors first."""
    hash_check(retained)
    campaign, destination = Path(campaign), Path(destination)
    if campaign.resolve() == destination.resolve() or campaign.resolve() in destination.resolve().parents:
        raise ValueError("catalog must be outside campaign")
    plan = d1.load(campaign, retained)
    lock = campaign/"operator.lock"
    # Same exclusive lock as D1. It protects cooperating D1 processes,
    # not arbitrary external writers or direct standalone R1 invocations.
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="ascii") as stream:
            stream.write("catalog "+str(os.getpid())+"\n")
        view = d1.inspect(campaign, plan, now)
        if view["state"] not in ("COMPLETE", "BLOCKED", "MISSED_SESSION_START_REVIEW_REQUIRED"):
            raise ValueError("campaign is not terminal; preserve after operator review")
        if not view["sessions"]:
            raise ValueError("no initialized sessions to preserve")
        destination.mkdir(exist_ok=False)
        plan_raw = preserve.read(campaign/PLAN, d1.MAX_PLAN)
        if preserve.digest(plan_raw) != retained:
            raise ValueError("plan changed during catalog")
        publish(destination/PLAN, plan_raw)
        rows = []
        request = preserve.encoded({"schema": 1, "source": None,
                                    "previous_checkpoint": None, "legacy_schedule": None})
        for row in view["sessions"]:
            day = row["day"]
            folder = f"session-{day:02d}"
            manifest, digest = preserve.create(d1.journal_path(campaign, day),
                                               destination/folder, request, now)
            if manifest["snapshot"]["checkpoint"] != row["checkpoint"]:
                raise ValueError("source checkpoint changed during preservation")
            reproduced = preserve.verify(destination/folder, digest)
            if reproduced != manifest:
                raise ValueError("preservation manifest changed")
            rows.append({**row, "folder": folder, "manifest_sha256": digest,
                         "preservation_status": manifest["status"]})
        # Recheck source inventory and hashes before final publication.
        if d1.load(campaign, retained) != plan or d1.inspect(campaign, plan, now) != view:
            raise ValueError("campaign changed during catalog")
        result = document(plan, retained, rows, now)
        raw = preserve.encoded(result)
        if len(raw) > MAX_CATALOG:
            raise ValueError("catalog exceeds size budget")
        publish(destination/CATALOG, raw)
        return result, preserve.digest(raw)
    finally:
        lock.unlink()


def document(plan, retained, rows, now):
    return {"schema": 1, "model": MODEL, "plan_sha256": retained,
            "created_at_utc_local_clock": now, "summary": summary(plan, rows, now),
            "sessions": rows, "journal_chains_merged": False,
            "capture_completeness_verified": False, "independent_source_verified": False,
            "windows_demo_runtime_verified": False, "statistical_sufficiency_verified": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False}


def verify(directory, retained):
    hash_check(retained)
    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir() or (directory/CATALOG).is_symlink():
        raise ValueError("ordinary catalog directory required")
    raw = preserve.read(directory/CATALOG, MAX_CATALOG)
    if preserve.digest(raw) != retained:
        raise ValueError("catalog digest mismatch")
    declared = forward.parse(raw, MAX_CATALOG)
    plan = d1.load(directory, declared["plan_sha256"])
    now = r1.integer(declared["created_at_utc_local_clock"], 1, 2**40)
    supplied = declared["sessions"]
    if not isinstance(supplied, list) or not 1 <= len(supplied) <= plan["days"]:
        raise ValueError("invalid catalog session inventory")
    expected = {PLAN, CATALOG} | {f"session-{i:02d}" for i in range(1, len(supplied)+1)}
    if {p.name for p in directory.iterdir()} != expected:
        raise ValueError("unexpected catalog inventory")
    rows = []
    previous_end = None
    for day, row in enumerate(supplied, 1):
        name = f"session-{day:02d}"
        if row["day"] != day or row["folder"] != name:
            raise ValueError("session sequence mismatch")
        manifest = preserve.verify(directory/name, row["manifest_sha256"])
        events = Journal(directory/name/preserve.DB).history()
        current = row_for(events, plan, day, now)
        d1.check_predecessor(events, previous_end)
        previous_end = events[-1]["event_time"]
        if manifest["created_at_utc_local_clock"] != now:
            raise ValueError("bundle creation time differs from catalog")
        if current["checkpoint"] != manifest["snapshot"]["checkpoint"]:
            raise ValueError("bundle checkpoint mismatch")
        if rows and rows[-1]["state"] != "COMPLETE":
            raise ValueError("session after unfinished predecessor")
        rows.append({**current, "folder": name, "manifest_sha256": row["manifest_sha256"],
                     "preservation_status": manifest["status"]})
    result = document(plan, declared["plan_sha256"], rows, now)
    if result["summary"]["state"] not in ("COMPLETE", "BLOCKED", "MISSED_SESSION_START_REVIEW_REQUIRED"):
        raise ValueError("nonterminal catalog")
    if preserve.encoded(result) != raw:
        raise ValueError("catalog does not reproduce")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    launch = sub.add_parser("run")
    launch.add_argument("--campaign", type=Path, required=True)
    launch.add_argument("--expected-plan-sha256", required=True)
    launch.add_argument("--login", type=int, required=True)
    launch.add_argument("--terminal", type=Path, required=True)
    launch.add_argument("--acknowledge-read-only", action="store_true")
    create = sub.add_parser("catalog")
    create.add_argument("--campaign", type=Path, required=True)
    create.add_argument("--expected-plan-sha256", required=True)
    create.add_argument("--destination", type=Path, required=True)
    create.add_argument("--acknowledge-collectors-stopped", action="store_true")
    check = sub.add_parser("verify")
    check.add_argument("--catalog", type=Path, required=True)
    check.add_argument("--expected-catalog-sha256", required=True)
    args = parser.parse_args()
    try:
        if args.action == "run":
            if not args.acknowledge_read_only:
                raise ValueError("explicit read-only acknowledgment required")
            from scripts.agent_native_mtf_operator import legacy_cli_lease
            with legacy_cli_lease("legacy-acquisition-runtime"):
                result = d1.run(args.campaign, args.expected_plan_sha256, args.login, args.terminal)
            if result["state"] != "COMPLETE":
                parser.exit(2, "Campaign stopped; operator review required.\n")
        elif args.action == "catalog":
            if not args.acknowledge_collectors_stopped:
                raise ValueError("confirm all collectors stopped before cataloging")
            result, sha = build(args.campaign, args.expected_plan_sha256, args.destination, int(time.time()))
            print(json.dumps({"catalog_sha256": sha, **result["summary"], "new_order_authorized": False}))
        else:
            result = verify(args.catalog, args.expected_catalog_sha256)
            print(json.dumps({"catalog_sha256": args.expected_catalog_sha256,
                              **result["summary"], "new_order_authorized": False}))
    except KeyboardInterrupt:
        parser.exit(130, "Operator stopped; review artifacts before restart.\n")
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Acquisition runtime rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

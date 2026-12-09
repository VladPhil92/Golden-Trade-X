"""CMI-02.1: explicit, bounded foreground RSS observation campaign.

Reuses the fixed official-source adapter. No broker, orders, daemon, training
or automatic recovery. Local hashes are integrity claims, not attestations.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from scripts.agent_memory import strict_json
from scripts import agent_native_mtf_runtime as clock_store
from scripts.agent_official_context import (
    SOURCES, capture_snapshot, capture_snapshot_isolated, load_snapshot, epoch, read_bounded,
)

PERIOD = 300
MAX_SLOTS = 144
MAX_RUNTIME = 120
PLAN_KEYS = {"schema", "start_utc", "slots", "period_seconds", "sources"}


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _bytes(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"),
                       allow_nan=False) + "\n").encode("utf-8")


def _write(path, value):
    with path.open("xb") as handle:
        handle.write(_bytes(value))


def _read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("expected regular evidence file")
    raw = read_bounded(path)
    return strict_json(raw.decode("utf-8")), _sha(raw)


def _now(clock):
    return epoch(int(clock()))


def _plan(start, slots, schema=2):
    if type(schema) is not int or schema not in (1, 2):
        raise ValueError("unsupported campaign plan schema")
    epoch(start)
    if start % PERIOD or type(slots) is not int or not 1 <= slots <= MAX_SLOTS:
        raise ValueError("invalid aligned start or slot count")
    epoch(start + slots * PERIOD)
    return {"schema": schema, "start_utc": start, "slots": slots,
            "period_seconds": PERIOD, "sources": list(SOURCES)}


def initialize(directory, start, slots, *, clock=time.time):
    directory = Path(directory)
    plan = _plan(start, slots)
    now = _now(clock)
    if not now < start <= now + 86400:
        raise ValueError("start must be in the next 24 hours")
    directory.mkdir(mode=0o700, parents=False, exist_ok=False)
    _write(directory / "plan.json", plan)
    pin = _sha(_bytes(plan))
    clock_store.put(directory / "clock.json", clock_store.clock_record(pin, now))
    return pin


def _load_plan(directory, expected_pin):
    plan, pin = _read(directory / "plan.json")
    if pin != expected_pin or not isinstance(plan, dict) or set(plan) != PLAN_KEYS:
        raise ValueError("plan identity mismatch")
    if _bytes(plan) != _bytes(_plan(plan["start_utc"], plan["slots"], plan["schema"])):
        raise ValueError("unsupported campaign plan")
    return plan


def _slot_start(plan, index):
    return plan["start_utc"] + index * PERIOD


def _verify(directory, plan, now):
    """Reconstruct all committed observations; any partial attempt blocks."""
    seen = {}
    for child in directory.iterdir():
        if child.name in {"plan.json", "campaign.lock"}:
            continue
        if child.name == "clock.json" and plan["schema"] == 2:
            continue
        if (child.is_symlink() or not child.is_dir()
                or len(child.name) != 9 or not child.name.startswith("slot-")
                or not child.name[5:].isascii() or not child.name[5:].isdigit()):
            raise ValueError("unexpected campaign entry")
        index = int(child.name[5:])
        if index >= plan["slots"] or child.name != f"slot-{index:04d}":
            raise ValueError("unexpected slot")
        if {p.name for p in child.iterdir()} != {"attempt.json", "snapshot", "receipt.json"}:
            raise ValueError("incomplete or unexpected slot; review required")
        attempt, attempt_pin = _read(child / "attempt.json")
        receipt, _ = _read(child / "receipt.json")
        start = _slot_start(plan, index)
        if (not isinstance(attempt, dict)
                or set(attempt) != {"slot", "attempted_at"}
                or type(attempt["slot"]) is not int or attempt["slot"] != index
                or not isinstance(receipt, dict)
                or set(receipt) != {"slot", "attempt_sha256", "manifest_sha256", "completed_at"}
                or type(receipt["slot"]) is not int or receipt["slot"] != index
                or receipt["attempt_sha256"] != attempt_pin):
            raise ValueError("slot identity mismatch")
        attempted, completed = epoch(attempt["attempted_at"]), epoch(receipt["completed_at"])
        if not start <= attempted <= completed < start + PERIOD or completed > now:
            raise ValueError("slot chronology or clock regression")
        if attempted > start + PERIOD - MAX_RUNTIME or completed - attempted > MAX_RUNTIME:
            raise ValueError("retained capture exceeded observation window or start budget")
        snapshot = child / "snapshot"
        if snapshot.is_symlink() or not snapshot.is_dir():
            raise ValueError("invalid snapshot directory")
        manifest, manifest_pin = _read(snapshot / "manifest.json")
        if manifest_pin != receipt["manifest_sha256"]:
            raise ValueError("snapshot manifest pin mismatch")
        if not attempted <= epoch(manifest["started_at"]) <= epoch(manifest["completed_at"]) <= completed:
            raise ValueError("snapshot chronology mismatch")
        expected = {"manifest.json"}
        for row in manifest["sources"]:
            if row["status"] == "CAPTURED" and row["source_id"] in SOURCES:
                expected.add(row["source_id"] + ".rss")
        if {p.name for p in snapshot.iterdir()} != expected or any(
                p.is_symlink() or not p.is_file() for p in snapshot.iterdir()):
            raise ValueError("snapshot inventory mismatch")
        report = load_snapshot(snapshot, completed)
        seen[index] = {"slot": index, "completed_at": completed,
                       "source_status": report["source_status"],
                       "manifest_sha256": manifest_pin}
    return seen


def _check_clock(directory, plan, pin, now):
    """Read an existing schema-2 checkpoint without repairing or backfilling it."""
    if plan["schema"] == 1:
        return None
    retained = clock_store.clock_high_water(directory, pin, 1)
    if now < retained:
        raise ValueError("campaign chronology: clock regression against retained high-water mark")
    return retained


def _observe_clock(directory, plan, pin, now, retained):
    if plan["schema"] == 2 and now > retained:
        clock_store.advance_clock(directory, pin, now)
        return now
    return retained


def _report(plan, seen, now):
    slots = []
    for index in range(plan["slots"]):
        start = _slot_start(plan, index)
        row = seen.get(index)
        if row is not None:
            state = "OBSERVED"
        elif now >= start + PERIOD:
            state = "MISSED"
        elif now >= start:
            state = "OPEN"
        else:
            state = "FUTURE"
        slots.append({"slot": index, "start_utc": start, "status": state,
                      "evidence": row})
    return {"as_of": now, "slots": slots, "coverage_complete": False,
            "new_order_authorized": False, "training_authorized": False}


def step(directory, expected_pin, *, clock=time.time, capture=capture_snapshot,
         isolated=False, isolated_capture=capture_snapshot_isolated):
    """At most one currently open slot, never fill an elapsed slot.

    A partial attempt is deliberately unrecoverable by automatic retry.
    The lock excludes cooperative callers only. Isolated mode bounds the child,
    not process creation or filesystem stalls.
    """
    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("invalid campaign directory")
    plan = _load_plan(directory, expected_pin)
    if type(isolated) is not bool or (isolated and plan["schema"] != 2):
        raise ValueError("isolated acquisition requires a schema-2 plan")
    lock = directory / "campaign.lock"
    with lock.open("x", encoding="ascii") as handle:
        handle.write("operator-run\n")
    try:
        now = _now(clock)
        retained = _check_clock(directory, plan, expected_pin, now)
        seen = _verify(directory, plan, now)
        if retained is not None and any(row["completed_at"] > retained for row in seen.values()):
            raise ValueError("retained clock precedes committed evidence")
        retained = _observe_clock(directory, plan, expected_pin, now, retained)
        index = (now - plan["start_utc"]) // PERIOD
        if 0 <= index < plan["slots"] and index not in seen:
            start = _slot_start(plan, index)
            # Leave time for bounded I/O; late launches explicitly miss the slot.
            if now <= start + PERIOD - MAX_RUNTIME:
                slot = directory / f"slot-{index:04d}"
                slot.mkdir(mode=0o700, exist_ok=False)
                attempt = {"slot": index, "attempted_at": now}
                _write(slot / "attempt.json", attempt)
                deadline = min(start + PERIOD, now + MAX_RUNTIME + 1)
                if isolated:
                    isolated_capture(slot / "snapshot", deadline_utc=deadline, clock=clock)
                else:
                    capture(slot / "snapshot", clock=clock)
                end = _now(clock)
                if not now <= end < start + PERIOD or end - now > MAX_RUNTIME:
                    raise ValueError("capture exceeded observation window; review required")
                manifest, pin = _read(slot / "snapshot" / "manifest.json")
                if not now <= epoch(manifest["started_at"]) <= epoch(manifest["completed_at"]) <= end:
                    raise ValueError("snapshot chronology mismatch")
                load_snapshot(slot / "snapshot", end)
                if isolated:
                    verified = _now(clock)
                    if not end <= verified < deadline:
                        raise ValueError("isolated capture exceeded verification budget")
                    end = verified
                _observe_clock(directory, plan, expected_pin, end, retained)
                _write(slot / "receipt.json", {"slot": index, "attempt_sha256": _sha(_bytes(attempt)),
                       "manifest_sha256": pin, "completed_at": end})
                now = end
                seen = _verify(directory, plan, now)
        return _report(plan, seen, now)
    finally:
        lock.unlink()


def run_foreground(directory, expected_pin, *, clock=time.time, sleep=time.sleep,
                   capture=capture_snapshot, isolated=False,
                   isolated_capture=capture_snapshot_isolated):
    """Explicit finite campaign; no unattended service or automatic restart."""
    directory = Path(directory)
    plan = _load_plan(directory, expected_pin)
    now = _now(clock)
    if now < plan["start_utc"] - PERIOD:
        raise ValueError("launch within one period of campaign start")
    for _ in range(plan["slots"] + 2):
        report = step(directory, expected_pin, clock=clock, capture=capture,
                      isolated=isolated, isolated_capture=isolated_capture)
        pending = [s for s in report["slots"] if s["status"] in {"OPEN", "FUTURE"}]
        if not pending:
            return report
        now = _now(clock)
        if now < report["as_of"]:
            raise ValueError("host clock regressed")
        next_boundary = next((s["start_utc"] for s in pending
                              if s["start_utc"] > now),
                             plan["start_utc"] + plan["slots"] * PERIOD)
        if now >= next_boundary:
            continue
        sleep(min(PERIOD, next_boundary - now))
        if _now(clock) < next_boundary:
            raise ValueError("early wake or clock regression")
    raise ValueError("foreground iteration budget exhausted")



def audit_campaign(directory, expected_pin, as_of):
    """Offline structural screen of a stopped, preserved RSS campaign.

    Reuse scheduler verification and the stricter original-publication ledger.
    The explicit cutoff is a caller claim, not an independently attested clock.
    """
    from scripts import agent_official_publication_ledger as ledger

    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("invalid campaign directory")
    as_of = epoch(as_of)
    expected_pin = ledger._pin(expected_pin)
    plan = _load_plan(directory, expected_pin)
    if as_of < plan["start_utc"] + plan["slots"] * PERIOD:
        raise ValueError("terminal campaign cutoff required")
    lock = directory / "campaign.lock"
    with lock.open("x", encoding="ascii") as handle:
        handle.write("offline-audit\n")
    try:
        retained = _check_clock(directory, plan, expected_pin, as_of)
        seen = _verify(directory, plan, as_of)
        if retained is not None and any(row["completed_at"] > retained for row in seen.values()):
            raise ValueError("retained clock precedes committed evidence")
        schedule = _report(plan, seen, as_of)
        inputs = [(directory / f"slot-{index:04d}" / "snapshot", row["manifest_sha256"])
                  for index, row in sorted(seen.items())]
        publications = ledger.build_ledger(inputs, as_of) if inputs else None
        counts = {sid: {"CAPTURED": 0, "NO_ITEMS": 0, "PARTIAL_PARSE": 0,
                        "UNAVAILABLE": 0, "MISSED_SLOT": plan["slots"] - len(seen),
                        "parsed_items": 0, "rejected_items": 0}
                  for sid in SOURCES}
        if publications is not None:
            for snapshot in publications["snapshots"]:
                for source in snapshot["source_status"]:
                    row = counts[source["source_id"]]
                    row[source["status"]] += 1
                    row["parsed_items"] += source["parsed_items"] or 0
                    row["rejected_items"] += source["rejected_items"] or 0
        needs_review = any(v["UNAVAILABLE"] or v["PARTIAL_PARSE"] or v["MISSED_SLOT"]
                           for v in counts.values())
        # Bind the exact complete publication report without returning titles
        # or multiplying the existing bounded ledger output.
        ledger_pin = None
        if publications is not None:
            raw = (json.dumps(publications, sort_keys=True, separators=(",", ":"),
                              allow_nan=False, ensure_ascii=True) + "\n").encode("utf-8")
            if len(raw) > ledger.MAX_REPORT_BYTES:
                raise ValueError("publication ledger byte budget exceeded")
            ledger_pin = _sha(raw)
        result = {
            "schema": 1, "model": "GTX_OFFICIAL_RSS_CAMPAIGN_AUDIT_V1",
            "status": ("TERMINAL_REVIEW_REQUIRED" if needs_review
                       else "TERMINAL_STRUCTURAL_SCREEN_COMPLETE"),
            "plan_sha256": expected_pin, "as_of": as_of,
            "plan_schema": plan["schema"], "retained_clock_utc": retained,
            "persisted_clock_supported": plan["schema"] == 2,
            "planned_slots": plan["slots"], "observed_slots": len(seen),
            "missed_slots": plan["slots"] - len(seen),
            "source_counts": counts, "schedule": schedule,
            "publication_ledger_sha256": ledger_pin,
            "unique_publications": publications["unique_publication_count"] if publications else 0,
            "repeat_observations": publications["repeat_observation_count"] if publications else 0,
            "possible_url_variant_groups": len(publications["possible_url_variants"]) if publications else 0,
            "operator_process_exit_verified": False,
            "provider_terms_verified": False, "quota_compliance_verified": False,
            "source_authentication_verified": False, "historical_availability_verified": False,
            "news_coverage_complete": False, "absence_of_news_verified": False,
            "independent_acceptance_verified": False, "network_requests_performed": False,
            "training_authorized": False, "new_order_authorized": False,
        }
        result["audit_sha256"] = _sha(_bytes(result))
        return result
    finally:
        lock.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("--directory", required=True, type=Path)
    init.add_argument("--start-utc", required=True, type=int)
    init.add_argument("--slots", required=True, type=int)
    for name in ("step", "run"):
        command = sub.add_parser(name)
        command.add_argument("--directory", required=True, type=Path)
        command.add_argument("--expected-plan-sha256", required=True)
        command.add_argument("--acknowledge-public-rss", required=True, action="store_true")
        command.add_argument("--isolated-worker", action="store_true")
    audit = sub.add_parser("audit")
    audit.add_argument("--directory", required=True, type=Path)
    audit.add_argument("--expected-plan-sha256", required=True)
    audit.add_argument("--as-of", required=True, type=int)
    args = parser.parse_args()
    try:
        if args.command == "init":
            result = {"plan_sha256": initialize(args.directory, args.start_utc, args.slots)}
        elif args.command == "audit":
            result = audit_campaign(args.directory, args.expected_plan_sha256, args.as_of)
        else:
            action = step if args.command == "step" else run_foreground
            result = action(args.directory, args.expected_plan_sha256,
                            isolated=args.isolated_worker)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, KeyError, OverflowError, ET.ParseError) as exc:
        parser.exit(2, f"GTX RSS campaign rejected: {exc}\n")


if __name__ == "__main__":
    main()

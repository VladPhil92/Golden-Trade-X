"""Operator-run, read-only consolidated research diagnostics; never a watchdog."""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
from pathlib import Path

try:
    from scripts.agent_memory import Journal
    from scripts import agent_system_health as health
    from scripts import agent_incident_intelligence as incidents
    from scripts import agent_backup_integrity as backup
except ModuleNotFoundError:
    from agent_memory import Journal
    import agent_system_health as health
    import agent_incident_intelligence as incidents
    import agent_backup_integrity as backup

MODEL = "LOCAL_OPERATIONAL_SUPERVISOR_V1"
EXPECTED_ERRORS = (ValueError, TypeError, KeyError, AttributeError, OSError, sqlite3.Error, OverflowError)
CRITICAL = {"JOURNAL_UNVERIFIED", "JOURNAL_NOT_IN_RESEARCH", "ARCHIVE_REJECTIONS",
            "SESSION_BLOCKED", "LOW_DISK_HEADROOM", "INCIDENT_REPORT_UNVERIFIED",
            "COMPONENT_CHECKPOINT_MISMATCH", "BACKUP_INVALID", "BACKUP_DIVERGENT",
            "BACKUP_FUTURE_TIMESTAMP"}
ACTIONS = {
    "JOURNAL_UNVERIFIED": "Preserve the original journal; inspect integrity before any recovery.",
    "JOURNAL_NOT_IN_RESEARCH": "Respect the recorded protective state; do not restart automatically.",
    "ARCHIVE_REJECTIONS": "Inspect rejected archive evidence before relying on results.",
    "SESSION_BLOCKED": "Review the recorded blocking incident; do not bypass the session latch.",
    "LOW_DISK_HEADROOM": "Review storage capacity without deleting research evidence.",
    "INCIDENT_REPORT_UNVERIFIED": "Inspect the session contract and journal integrity.",
    "COMPONENT_CHECKPOINT_MISMATCH": "Do not combine inconsistent diagnostic snapshots.",
    "BACKUP_INVALID": "Preserve the bundle; verify a different trusted backup.",
    "BACKUP_DIVERGENT": "Do not replace the journal with a divergent backup.",
    "BACKUP_FUTURE_TIMESTAMP": "Review clock and backup provenance.",
    "BACKUP_NOT_PROVIDED": "Verify a separately retained backup when available.",
    "BACKUP_BEHIND": "Consider a new verified backup after collection.",
    "BACKUP_AHEAD": "Compare against a later verified journal snapshot before drawing conclusions.",
    "BACKUP_RELATION_UNKNOWN": "Verify the source journal before comparing checkpoints.",
    "SCHEDULE_NOT_VERIFIABLE": "Do not infer capture coverage from legacy archive counts.",
    "SLOT_OVERDUE": "Review power settings, process status and the original schedule manually.",
    "EXPIRED_SLOTS_WITHOUT_FINAL_OUTCOME": "Review unfinalized windows without fabricating outcomes.",
    "OBSERVATION_OLDER_THAN_20_MINUTES": "Inspect freshness and the collector manually.",
    "PID_REQUIRES_REVIEW": "Confirm collector identity and responsiveness manually.",
}


def backup_report(bundle, events, now):
    if bundle is None:
        return {"status": "NOT_PROVIDED", "checkpoint": None, "relation": None,
                "missing_events_relative_to_snapshot": None}, ["BACKUP_NOT_PROVIDED"]
    try:
        m = backup.verify(bundle)
    except EXPECTED_ERRORS:
        return {"status": "INVALID", "checkpoint": None, "relation": None,
                "missing_events_relative_to_snapshot": None}, ["BACKUP_INVALID"]
    cp = m["checkpoint"]
    row = {"status": "VERIFIED_LOCAL_BUNDLE", "checkpoint": cp, "relation": None,
           "created_at_utc": m["created_at_utc"], "journal_kind": m["journal_kind"],
           "db_sha256": m["db_sha256"], "missing_events_relative_to_snapshot": None}
    flags = []
    if m["created_at_utc"] > now:
        flags.append("BACKUP_FUTURE_TIMESTAMP")
    if events is None:
        row["relation"] = "UNKNOWN"
        flags.append("BACKUP_RELATION_UNKNOWN")
    elif cp["seq"] > len(events):
        row["relation"] = "AHEAD_OF_PINNED_SNAPSHOT_UNCOMPARED"
        flags.append("BACKUP_AHEAD")
    elif events[cp["seq"]-1]["event_hash"] != cp["event_hash"]:
        row["relation"] = "DIVERGENT"
        flags.append("BACKUP_DIVERGENT")
    else:
        lag = len(events)-cp["seq"]
        row["missing_events_relative_to_snapshot"] = lag
        row["relation"] = "VERIFIED_PREFIX" if lag else "SAME_CHECKPOINT"
        if lag:
            flags.append("BACKUP_BEHIND")
    return row, flags


def build(db, now, *, host, bundle=None):
    """Pin exactly one research snapshot; independently verify the optional backup."""
    if type(now) is not int or now <= 0:
        raise ValueError("invalid supervisor timestamp")
    try:
        events = Journal(db).history()
    except EXPECTED_ERRORS:
        events = None
    return from_verified_events(events, now, host=host, bundle=bundle)


def from_verified_events(events, now, *, host, bundle=None):
    """Internal adapter for a verified snapshot, or None on verification failure."""
    if type(now) is not int or now <= 0:
        raise ValueError("invalid supervisor timestamp")
    try:
        journal = health.inspect_verified_events(events, now) if events else health.unverified_journal()
    except EXPECTED_ERRORS:
        journal = health.unverified_journal()
    hr = health.assess(host, journal, now)
    flags = set(hr["review_flags"])
    ir = None
    if journal["verification"] == "HASH_CHAIN_VERIFIED":
        try:
            ir = incidents.from_verified_events(events, now)
            if ir["checkpoint"] != journal["checkpoint"]:
                flags.add("COMPONENT_CHECKPOINT_MISMATCH")
                ir = None
            else:
                flags.update(ir["review_flags"])
        except EXPECTED_ERRORS:
            flags.add("INCIDENT_REPORT_UNVERIFIED")
    else:
        events = None
    br, backup_flags = backup_report(bundle, events, now)
    flags.update(backup_flags)
    state = ("STOP_AND_REVIEW" if flags & CRITICAL else
             "REVIEW_REQUIRED" if flags else "OBSERVED_CHECKS_CONSISTENT")
    return {"schema": 1, "model": MODEL, "observed_at_utc": now,
            "status": state, "checkpoint": journal["checkpoint"],
            "review_flags": sorted(flags),
            "operator_guidance": [{"flag": f, "message": ACTIONS.get(f, "Review the recorded diagnostic evidence.")}
                                  for f in sorted(flags)],
            "health": hr, "incidents": ir, "backup": br,
            "snapshot_consistency_verified": ir is not None and ir["checkpoint"] == journal["checkpoint"],
            "live_connection_verified": False, "collector_identity_verified": False,
            "uptime_verified": False, "root_cause_verified": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False,
            "automatic_recovery_authorized": False, "automatic_shutdown_authorized": False,
            "limitations": ["Advisory local snapshot, not continuous supervision.",
                            "STOP_AND_REVIEW is guidance, not a process action.",
                            "A matching backup checkpoint is not external authentication.",
                            "Host samples and backup checks are not simultaneous with journal capture."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--pid", type=int)
    parser.add_argument("--backup-bundle", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        host = health.probe(args.db, args.pid)
        result = build(args.db, int(time.time()), host=host, bundle=args.backup_bundle)
        raw = json.dumps(result, indent=2, allow_nan=False)
        if args.output is not None:
            if args.output.suffix.lower() != ".json":
                raise ValueError("new JSON output required")
            with args.output.open("x", encoding="utf-8") as f:
                f.write(raw+"\n")
        print(raw)
    except (ValueError, TypeError, OSError, OverflowError) as exc:
        parser.exit(2, "Supervisor diagnostic rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

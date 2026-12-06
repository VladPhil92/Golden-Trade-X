"""Read-only incident analysis of a verified R1 research capture session."""
from __future__ import annotations

import argparse
import json
import sqlite3
import statistics
import time
from pathlib import Path

try:
    from scripts.agent_memory import Journal
    from scripts.agent_runtime import validate_config
    from scripts.agent_capture_session import validate_history, target, PERIOD, GRACE, MODEL as SESSION_MODEL
    from scripts.agent_semantic_memory import archived_observations
except ModuleNotFoundError:
    from agent_memory import Journal
    from agent_runtime import validate_config
    from agent_capture_session import validate_history, target, PERIOD, GRACE, MODEL as SESSION_MODEL
    from agent_semantic_memory import archived_observations

MODEL = "CAPTURE_INCIDENT_INTELLIGENCE_V1"
RECORDED = "MARKET_OBSERVATION_ARCHIVED"
CLASSIFICATION = {
    "WINDOW_EXPIRED": "SCHEDULE_WINDOW_EXPIRED",
    "IPC_INITIALIZATION": "IPC_INITIALIZATION_FAILURE",
    "CONNECTOR_REJECTED": "CONNECTOR_REJECTION_UNSPECIFIED",
    "CONNECTOR_TIMEOUT": "CONNECTOR_TIMEOUT",
    "INVALID_ARTIFACT": "CAPTURE_ARTIFACT_INVALID",
    "WINDOW_EXPIRED_DURING_CAPTURE": "CAPTURE_COMPLETION_LATE",
    "CLOCK_REGRESSION": "CLOCK_REGRESSION_REPORTED",
}


def ratio(n, d):
    return round(100*n/d, 4) if d else None


def ref(e):
    return {k: e[k] for k in ("seq", "event_id", "event_hash", "event_time")}


def gap_run(rows, recovery=None):
    first, last = rows[0], rows[-1]
    result = {"first_failed_slot": first["slot"], "last_failed_slot": last["slot"],
              "failed_slots": len(rows), "first_scheduled_at": first["scheduled_at"],
              "last_scheduled_at": last["scheduled_at"], "incident_classes":
              sorted({r["classification"] for r in rows}), "recovery": None}
    if recovery is not None:
        result["recovery"] = {
            "slot": recovery["slot"], "event": recovery["event"],
            "scheduled_at": recovery["scheduled_at"],
            "scheduled_seconds_to_next_recorded_slot": recovery["scheduled_at"]-first["scheduled_at"],
            "seconds_from_first_failed_target_to_next_archive": (
                recovery["event"]["event_time"]-first["scheduled_at"]),
        }
    return result


def timing(values):
    return {"count": len(values), "minimum_seconds": min(values) if values else None,
            "median_seconds": statistics.median(values) if values else None,
            "maximum_seconds": max(values) if values else None}


def from_verified_events(events, now):
    """Internal adapter for an already hash-verified research history."""
    if type(now) is not int or now <= 0 or now < events[-1]["event_time"]:
        raise ValueError("invalid or regressed report time")
    validate_config(events[0]["input"])
    last = events[-1]
    base = {"schema": 1, "model": MODEL, "observed_at_utc": now,
            "checkpoint": {"seq": last["seq"], "event_hash": last["event_hash"]},
            "live_connection_verified": False, "uptime_verified": False,
            "root_cause_verified": False, "session_gaps_verified": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False,
            "automatic_recovery_authorized": False}
    # Never infer the old PowerShell session schedule from archive counts.
    marker = any(e["event_id"] == "session-open" or (
        isinstance(e["input"], dict) and e["input"].get("model") == SESSION_MODEL)
                 for e in events[1:])
    if not marker:
        observations, rejected = archived_observations(events)
        return dict(base, status="NO_PERSISTENT_SCHEDULE", schedule=None, metrics=None,
                    incidents=[], gap_runs=[], review_flags=["SCHEDULE_NOT_VERIFIABLE"],
                    legacy={"accepted_symbol_observations": len(observations),
                            "rejected_archives": [{"event": ref(events[r["seq"]-1]),
                                                  "reason": r["reason"]}
                                                 for r in rejected]
                            if all("seq" in r for r in rejected) else rejected})
    config, counts, blocked = validate_history(events)
    total = config["slots"]
    consumed = len(events)-2
    expired = sum(now > target(config, i)+GRACE for i in range(1, total+1))
    # A successful slot may already be finalized before its window expires.
    due_or_finalized = max(consumed, expired)
    unknown_due = due_or_finalized-consumed
    rows, incidents, gaps, run = [], [], [], []
    delays, recovered = [], []
    retry_slots, extra_attempts, attempts = 0, 0, 0
    by_class = {}
    for e in events[2:]:
        inp, reason = e["input"], e["output"]["reason"]
        recorded = reason == RECORDED
        classification = "RECORDED" if recorded else CLASSIFICATION[inp["incident"]]
        row = {"slot": inp["slot"], "scheduled_at": inp["scheduled_at"], "event": ref(e),
               "outcome": reason, "classification": classification,
               "attempts": inp["attempts"],
               "recording_delay_seconds": e["event_time"]-inp["scheduled_at"]}
        rows.append(row)
        attempts += inp["attempts"]
        extra_attempts += max(0, inp["attempts"]-1)
        if recorded:
            delays.append(row["recording_delay_seconds"])
            if inp["attempts"] > 1:
                retry_slots += 1
            if run:
                gap = gap_run(run, row)
                gaps.append(gap)
                recovered.append(gap["recovery"]["seconds_from_first_failed_target_to_next_archive"])
                run = []
        else:
            incidents.append(row)
            run.append(row)
            by_class[classification] = by_class.get(classification, 0)+1
    if run:
        gaps.append(gap_run(run))
    flags = []
    if incidents:
        flags.append("RECORDED_INCIDENTS")
    if unknown_due:
        flags.append("EXPIRED_SLOTS_WITHOUT_FINAL_OUTCOME")
    if blocked:
        flags.append("SESSION_BLOCKED")
    if run:
        flags.append("NO_LATER_RECORDED_RECOVERY")
    if retry_slots:
        flags.append("RECORDED_AFTER_MULTIPLE_ATTEMPTS")
    if not consumed:
        flags.append("NO_FINALIZED_SLOTS")
    state = "BLOCKED" if blocked else "COMPLETE" if consumed == total else "PENDING"
    return dict(base, status="REVIEW_REQUIRED" if flags else "RECORDED_OUTCOMES_CONSISTENT",
                schedule={"state": state, "first_target_utc": config["start_at"],
                          "last_target_utc": target(config, total), "period_seconds": PERIOD,
                          "grace_seconds": GRACE, "scheduled_slots": total,
                          "finalized_slots": consumed, "expired_slots": expired,
                          "due_or_finalized_slots": due_or_finalized,
                          "expired_without_outcome": unknown_due,
                          "not_yet_due_or_finalized": total-due_or_finalized,
                          "unfinalized_slots": total-consumed,
                          "next_target_utc": target(config, consumed+1)
                          if state == "PENDING" else None},
                metrics={"counts": counts, "incident_class_counts": by_class,
                         "recorded_of_finalized_percent": ratio(counts["recorded"], consumed),
                         "recorded_of_due_or_finalized_percent": ratio(counts["recorded"], due_or_finalized),
                         "recorded_of_full_schedule_percent": ratio(counts["recorded"], total),
                         "recorded_attempts": attempts, "recorded_extra_attempts": extra_attempts,
                         "successful_slots_after_multiple_attempts": retry_slots,
                         "recording_delay": timing(delays),
                         "observed_gap_recovery_proxy": timing(recovered),
                         "longest_recorded_failure_run_slots": max((g["failed_slots"] for g in gaps), default=0)},
                incidents=incidents, gap_runs=gaps, slot_rows=rows, review_flags=sorted(flags),
                limitations=["Slot coverage is not continuous uptime or broker availability.",
                             "Attempt counts are finalized records, not a complete connection log.",
                             "Gap recovery timing is from a scheduled target to a later archive, not actual MTTR.",
                             "Unfinalized expired slots have no inferred cause or fabricated outcome.",
                             "Connector rejection and missed windows do not establish root cause."])


def report(db, now):
    return from_verified_events(Journal(db).history(), now)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = report(args.db, int(time.time()))
        raw = json.dumps(result, indent=2, allow_nan=False)
        if args.output is not None:
            if args.output.suffix.lower() != ".json":
                raise ValueError("new JSON output required")
            with args.output.open("x", encoding="utf-8") as f:
                f.write(raw+"\n")
        print(raw)
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError) as exc:
        parser.exit(2, "Incident diagnostic rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

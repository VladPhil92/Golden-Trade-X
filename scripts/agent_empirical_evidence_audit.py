"""Pinned empirical evidence audit: distinguish archive quality from sample sufficiency."""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from scripts import agent_capture_session as session
from scripts import agent_evidence_gateway as gateway
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_cohort as cohort
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from scripts.agent_semantic_memory import archived_observations

MODEL = "GTX_EMPIRICAL_EVIDENCE_AUDIT_V1"
MAX_REQUEST = 16384
MAX_OUTPUT = 8 * 1024 * 1024
PERIOD = 900


def request(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_REQUEST:
        raise ValueError("invalid audit request size")
    obj = gateway.parse(raw)
    if (not isinstance(obj, dict) or set(obj) != {"schema", "checkpoint", "source", "legacy_schedule"}
            or type(obj["schema"]) is not int or obj["schema"] != 1):
        raise ValueError("invalid audit request")
    pin = obj["checkpoint"]
    if (not isinstance(pin, dict) or set(pin) != {"seq", "event_hash"}
            or type(pin["seq"]) is not int or not 1 <= pin["seq"] <= cohort.MAX_EVENTS
            or not isinstance(pin["event_hash"], str) or not gateway.HASH.fullmatch(pin["event_hash"])):
        raise ValueError("invalid audit checkpoint")
    prob.source_contract(obj["source"])
    schedule = obj["legacy_schedule"]
    if schedule is not None:
        if (not isinstance(schedule, dict) or set(schedule) != {"start_at_utc", "slots"}
                or type(schedule["start_at_utc"]) is not int
                or not 10 <= schedule["start_at_utc"] <= 2**40
                or schedule["start_at_utc"] % PERIOD != 10
                or type(schedule["slots"]) is not int or not 1 <= schedule["slots"] <= 96):
            raise ValueError("invalid declared legacy schedule")
    return obj


def selected(row, source):
    return (row["server"], row["symbol"], row["offset"]) == (
        source["server"], source["symbol"], source["offset_seconds"])


def schedule_report(events, rows, req):
    cutoff = events[-1]["event_time"]
    declared = req["legacy_schedule"]
    if len(events) >= 2 and events[1]["input"].get("model") == session.MODEL:
        if declared is not None:
            raise ValueError("legacy schedule cannot override durable session")
        config, counts, blocked = session.validate_history(events)
        if (config["server"], config["symbol"], config["offset"]) != (
                req["source"]["server"], req["source"]["symbol"], req["source"]["offset_seconds"]):
            raise ValueError("durable session source mismatch")
        consumed = len(events)-2
        slots = [{"slot": i, "scheduled_at_utc": session.target(config, i),
                  "status": events[i+1]["output"]["reason"] if i <= consumed else
                  "UNRECORDED_AFTER_BLOCK" if blocked else
                  "UNRECORDED_AT_CHECKPOINT" if cutoff > session.target(config, i)+session.GRACE else "NOT_DUE_OR_OPEN"}
                 for i in range(1, config["slots"]+1)]
        return {"mode": "DURABLE_SESSION", "scheduled_slots": config["slots"],
                "consumed_slots": consumed, "counts": counts, "blocked": blocked,
                "slots": slots, "schedule_semantically_verified": True}
    if declared is None:
        return {"mode": "LEGACY_NO_DECLARED_SCHEDULE", "scheduled_slots": None,
                "consumed_slots": None, "counts": None, "slots": [],
                "schedule_semantically_verified": False}
    start, n = declared["start_at_utc"], declared["slots"]
    slots = []
    assigned = set()
    for i in range(n):
        t = start+i*PERIOD
        # Association only, not a replayed record of attempts or failures.
        matches = [r for r in rows if t <= r["as_of"] <= r["archived_at"] <= t+session.GRACE
                   and r["frame"]["last_closed_at"] == t//PERIOD*PERIOD]
        assigned.update(r["seq"] for r in matches)
        status = ("OBSERVED_MULTIPLE_ARCHIVES" if len(matches)>1 else "OBSERVED_ARCHIVE"
                  if matches else "NO_MATCHING_ARCHIVE_AT_CHECKPOINT" if cutoff>t+session.GRACE
                  else "NOT_DUE_OR_OPEN")
        slots.append({"slot": i+1, "scheduled_at_utc": t, "status": status,
                      "matching_event_sequences": sorted(r["seq"] for r in matches)})
    return {"mode": "OPERATOR_DECLARED_LEGACY_ASSOCIATION", "scheduled_slots": n,
            "consumed_slots": None, "counts": dict(sorted(Counter(s["status"] for s in slots).items())),
            "slots": slots, "unassociated_selected_archive_count": len({r["seq"] for r in rows}-assigned),
            "schedule_semantically_verified": False}


def audit(events, req):
    """Internal adapter receives only a verified and sliced journal prefix."""
    if not events or len(events) != req["checkpoint"]["seq"] or len(events)>cohort.MAX_EVENTS:
        raise ValueError("invalid audit prefix")
    if events[-1]["event_hash"] != req["checkpoint"]["event_hash"]:
        raise ValueError("audit checkpoint mismatch")
    for event in events:
        gateway.require_no_authority(event["output"])
    source = req["source"]
    rows, rejected = [], []
    archive_count = 0
    accepted_events = set()
    blocked = []
    repeated = 0
    values = {}
    conflicts = {}
    for event in events:
        if event["kind"] != "CYCLE" or event["output"].get("reason") != "MARKET_OBSERVATION_ARCHIVED":
            continue
        archive_count += 1
        obs, bad = archived_observations([event])
        if bad:
            rejected.extend({"seq": event["seq"], **b} for b in bad)
            manifest = event["input"].get("capture_manifest", {})
            if not isinstance(manifest, dict) or manifest.get("server") in (None, source["server"]):
                blocked.append(event["seq"])
            continue
        accepted_events.add(event["seq"])
        matches = [row for row in obs if selected(row, source)]
        if not matches:
            continue
        if len(matches)!=1:
            raise ValueError("ambiguous selected archive")
        row = matches[0]
        rows.append(row)
        gateway.require_no_authority(event["input"]["original_report"])
        for series in event["input"]["perception"]["series"]:
            if series["symbol"] != source["symbol"]:
                continue
            for bar in series["bars"]:
                key = gateway.bar_key(series, bar)
                value = gateway.bar_value(bar)
                if key in values:
                    repeated += 1
                    if values[key][0] != value:
                        conflicts.setdefault(key, {"first_seq": values[key][1], "conflicting_seq": event["seq"]})
                else:
                    values[key] = (value, event["seq"])
    unique = {}
    for row in sorted(rows, key=lambda r: (r["as_of"], r["seq"])):
        unique.setdefault(row["frame"]["last_closed_at"], row)
    times = sorted(unique)
    gaps = [{"previous_close_utc": a, "next_close_utc": b, "unobserved_close_slots": (b-a)//PERIOD-1}
            for a,b in zip(times,times[1:]) if b-a>PERIOD]
    lag = [r["archived_at"]-r["as_of"] for r in rows]
    regimes = {tf: dict(sorted(Counter(r["regimes"][tf] for r in unique.values()).items()))
               for tf in ("M15", "H1", "H4")}
    schedule = schedule_report(events, rows, req)
    flags = []
    if blocked:
        flags.append("INVALID_POTENTIALLY_RELEVANT_ARCHIVES")
    if conflicts:
        flags.append("CONFLICTING_CLOSED_BAR_VALUES")
    if gaps:
        flags.append("UNOBSERVED_M15_DECISION_INTERVALS")
    if len(rows)>len(unique):
        flags.append("DUPLICATE_DECISION_OBSERVATIONS")
    if any(x>gateway.MAX_ARCHIVE_AGE for x in lag):
        flags.append("LATE_ARCHIVES")
    if schedule["mode"] != "DURABLE_SESSION":
        flags.append("LEGACY_ATTEMPTS_NOT_VERIFIED")
    if any(s["status"] in ("CAPTURE_SLOT_MISSED", "CAPTURE_IPC_EXHAUSTED", "CAPTURE_SESSION_BLOCKED",
                           "UNRECORDED_AFTER_BLOCK", "UNRECORDED_AT_CHECKPOINT",
                           "NO_MATCHING_ARCHIVE_AT_CHECKPOINT") for s in schedule["slots"]):
        flags.append("SCHEDULE_INTERVALS_REQUIRE_REVIEW")
    if not rows:
        flags.append("NO_SELECTED_ARCHIVES")
    readiness = None
    if not blocked and not conflicts:
        data = cohort.collect(events, source)
        resolved = prob.resolved(data)
        stats = prob.summary(resolved, prob.MIN_TRAIN, prob.MIN_TRAIN_CLASS)
        readiness = {"scope": "ALL_RESOLVED_ORIGINS_NOT_A_TRAIN_TEST_SPLIT",
                     "nonoverlapping_origins": len(data["rows"]), "resolved": len(resolved),
                     "unresolved": len(data["rows"])-len(resolved), "exclusions": data["exclusions"],
                     "training_floor_screen": stats,
                     "additional_resolved_to_count_floor": max(0, prob.MIN_TRAIN-len(resolved)),
                     "additional_span_seconds_to_floor": max(0, prob.MIN_SPAN-stats["span_seconds"]),
                     "class_count_deficits": {k: max(0, prob.MIN_TRAIN_CLASS-v)
                                              for k,v in stats["class_counts"].items()},
                     "expansion_count_deficits": {"expanded": max(0, prob.MIN_TRAIN_CLASS-stats["expansion_count"]),
                         "not_expanded": max(0, prob.MIN_TRAIN_CLASS-(len(resolved)-stats["expansion_count"]))},
                     "holdout_verified": False, "cohort_sha256": scenario.sha(data)}
        if not stats["passes_minimum"]:
            flags.append("INSUFFICIENT_SCENARIO_TRAINING_SCREEN")
    status = ("EVIDENCE_REVIEW_REQUIRED" if blocked or conflicts or rejected
              else "AUDIT_COMPLETE_SCREEN_ONLY")
    return {"schema": 1, "model": MODEL, "status": status,
            "checkpoint": req["checkpoint"], "cutoff_utc": events[-1]["event_time"],
            "source": source, "journal_event_count": len(events),
            "event_kind_counts": dict(sorted(Counter(e["kind"] for e in events).items())),
            "event_reason_counts": dict(sorted(Counter(e["output"]["reason"] for e in events).items())),
            "archive_events_total": archive_count, "accepted_archive_events_all_sources": len(accepted_events),
            "rejected_archive_events": rejected, "selected_archive_events": len(rows),
            "unique_m15_decision_observations": len(unique), "duplicates_excluded": len(rows)-len(unique),
            "decision_observation_span_seconds": times[-1]-times[0] if times else None,
            "first_observed_close_utc": times[0] if times else None,
            "last_observed_close_utc": times[-1] if times else None,
            "observed_decision_gaps": gaps, "regime_counts_unique_decisions": regimes,
            "archive_lag_seconds": {"minimum": min(lag) if lag else None, "maximum": max(lag) if lag else None,
                                    "over_gateway_ceiling": sum(x>gateway.MAX_ARCHIVE_AGE for x in lag)},
            "closed_bar_audit": {"distinct_keys": len(values), "repeated_comparisons": repeated,
                                 "conflicting_keys": len(conflicts),
                                 "conflict_examples": [{"key": list(k), **v} for k,v in sorted(conflicts.items())[:100]]},
            "schedule": schedule, "scenario_readiness": readiness, "review_flags": sorted(flags),
            "local_chain_verified": True, "source_authentication_verified": False,
            "durable_slot_history_verified": schedule["schedule_semantically_verified"],
            "actual_capture_attempt_history_verified": False,
            "historical_clock_independently_verified": False, "economic_viability_verified": False,
            "profitability_verified": False, "calibration_verified": False, "official_oos": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False,
            "journal_mutation_authorized": False, "strategy_promotion_authorized": False,
            "limitations": ["Decision gaps are not proof of missing market candles or failed attempts.",
                            "Legacy schedule is operator-declared; checkpoint time is not wall-clock now.",
                            "Repeated historical bars are not independent observations; receipt time may vary.",
                            "Training screen uses all resolved origins, not a chronological split or significance test.",
                            "No bid/ask execution or economic validation from candle evidence."]}


def report(db, raw):
    req = request(raw)
    pin = req["checkpoint"]
    events = Journal(db).history((pin["seq"], pin["event_hash"]))[:pin["seq"]]
    result = audit(events, req)
    result["request_sha256"] = hashlib.sha256(raw).hexdigest()
    result["report_sha256"] = scenario.sha(result)
    if len(scenario.encoded(result)) > MAX_OUTPUT:
        raise ValueError("audit report exceeds output budget")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("db", "request", "output"):
        parser.add_argument("--"+key, type=Path, required=True)
    args = parser.parse_args()
    try:
        with args.request.open("rb") as stream:
            result = report(args.db, stream.read(MAX_REQUEST+1))
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        with args.output.open("xb") as stream:
            stream.write(scenario.encoded(result)+b"\n")
        print(json.dumps({"status": result["status"], "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Empirical evidence audit rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

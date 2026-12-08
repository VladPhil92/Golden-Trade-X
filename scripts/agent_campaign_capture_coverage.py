"""Offline coverage of a declared, signed campaign capture schedule.

No scheduler, capture, account access, or proof of complete market evidence.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import tempfile
from collections import Counter
from pathlib import Path

from scripts import agent_causal_data_intelligence as causal
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_capture_session as session
from scripts import agent_evidence_gateway as gateway
from scripts import agent_independent_evidence_attestation as attest
from scripts import agent_integrated_campaign_registration as campaign
from scripts import agent_integrated_campaign_reconciliation as reconcile
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal

MODEL = "GTX_CAMPAIGN_CAPTURE_COVERAGE_V1"
MAX_PLAN = 64*1024
MAX_INDEX = 64*1024
MAX_SESSIONS = 90
MAX_OUTPUT = 8*1024**2
MAX_EVIDENCE_BYTES = causal.MAX_BYTES


def pin(value):
    if not isinstance(value, str) or not gateway.HASH.fullmatch(value):
        raise ValueError("invalid retained digest")
    return value


def pinned(raw, expected, limit):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= limit or preserve.digest(raw) != pin(expected):
        raise ValueError("retained artifact digest or size mismatch")
    return forward.parse(raw, limit)


def plan(raw, expected, req, campaign_sha):
    obj = pinned(raw, expected, MAX_PLAN)
    if (not isinstance(obj, dict) or set(obj) != {
            "schema", "campaign_request_sha256", "account_binding", "sessions"}
            or type(obj["schema"]) is not int or obj["schema"] != 1
            or obj["campaign_request_sha256"] != campaign_sha):
        raise ValueError("invalid capture schedule binding")
    pin(obj["account_binding"])
    if req["source"]["symbol"] != "BTCUSD":
        raise ValueError("durable capture schedule supports BTCUSD only")
    sessions = obj["sessions"]
    if not isinstance(sessions, list) or not 1 <= len(sessions) <= MAX_SESSIONS:
        raise ValueError("capture session budget exceeded")
    previous_end = req["window_start_utc"]-1
    for row in sessions:
        if not isinstance(row, dict) or set(row) != {"start_at_utc", "slots"}:
            raise ValueError("invalid scheduled session")
        start = attest.timestamp(row["start_at_utc"])
        slots = row["slots"]
        if (start % session.PERIOD != 10 or type(slots) is not int
                or not 1 <= slots <= session.MAX_SLOTS):
            raise ValueError("invalid scheduled slot geometry")
        end = start+(slots-1)*session.PERIOD+session.GRACE
        if not (req["window_start_utc"] <= start <= end <= req["window_end_utc"]
                and start > previous_end):
            raise ValueError("overlapping, unordered or out-of-window session")
        previous_end = end
    return obj


def index(raw, expected, schedule, schedule_sha):
    obj = pinned(raw, expected, MAX_INDEX)
    if (not isinstance(obj, dict) or set(obj) != {"schema", "schedule_sha256", "sessions"}
            or type(obj["schema"]) is not int or obj["schema"] != 1
            or obj["schedule_sha256"] != schedule_sha or not isinstance(obj["sessions"], list)
            or len(obj["sessions"]) > len(schedule["sessions"])):
        raise ValueError("invalid capture coverage index")
    starts = {r["start_at_utc"] for r in schedule["sessions"]}
    result, seen = {}, set()
    previous = 0
    for row in obj["sessions"]:
        if not isinstance(row, dict) or set(row) != {"start_at_utc", "preservation_manifest_sha256"}:
            raise ValueError("invalid indexed session")
        start = attest.timestamp(row["start_at_utc"])
        digest = pin(row["preservation_manifest_sha256"])
        if start not in starts or start <= previous or digest in seen:
            raise ValueError("unexpected, unordered or duplicate indexed session")
        result[start] = digest
        seen.add(digest)
        previous = start
    return result


def slot_rows(config, events, end):
    """Use only durable records at or before the fixed campaign cutoff."""
    recorded = {e["input"]["slot"]: e for e in events[2:] if e["event_time"] <= end}
    late = {e["input"]["slot"] for e in events[2:] if e["event_time"] > end}
    blocked = False
    rows = []
    for i in range(1, config["slots"]+1):
        e = recorded.get(i)
        reason = e["output"]["reason"] if e is not None else (
            "UNRECORDED_AFTER_BLOCK" if blocked else
            "RECORDED_AFTER_WINDOW_END" if i in late else "UNRECORDED_AT_WINDOW_END")
        rows.append({"slot": i, "scheduled_at_utc": session.target(config, i), "status": reason,
                     "event_sha256": e["event_hash"] if e is not None else None,
                     "event_time_utc": e["event_time"] if e is not None else None})
        if reason == "CAPTURE_SESSION_BLOCKED":
            blocked = True
    return rows


def verified_session(directory, expected, declared, schedule, req, remaining):
    with tempfile.TemporaryDirectory(prefix="gtx-campaign-coverage-") as folder:
        private = Path(folder)/"bundle"
        actual, size = causal.private_bundle(directory, private, remaining)
        if actual != expected:
            raise ValueError("indexed preservation manifest mismatch")
        manifest = preserve.verify(private, expected)
        events = Journal(private/preserve.DB).history()
        if (manifest["source"] != req["source"]
                or manifest["summary"]["schedule_mode"] != "DURABLE_SESSION"
                or manifest["snapshot"]["checkpoint"] !=
                {"seq": events[-1]["seq"], "event_hash": events[-1]["event_hash"]}):
            raise ValueError("indexed evidence is not the required durable session")
        config, _, _ = session.validate_history(events)
        if (config["start_at"] != declared["start_at_utc"] or config["slots"] != declared["slots"]
                or config["account_binding"] != schedule["account_binding"]
                or (config["server"], config["symbol"], config["offset"]) !=
                (req["source"]["server"], req["source"]["symbol"], req["source"]["offset_seconds"])):
            raise ValueError("durable session differs from signed schedule")
        cutoff = attest.timestamp(manifest["summary"]["cutoff_utc"])
        if cutoff != events[-1]["event_time"] or attest.timestamp(manifest["created_at_utc_local_clock"]) < cutoff:
            raise ValueError("invalid preservation chronology")
        return {"start_at_utc": declared["start_at_utc"], "slots": declared["slots"],
                "manifest_sha256": expected, "checkpoint": manifest["snapshot"]["checkpoint"],
                "checkpoint_utc": cutoff, "preservation_status": manifest["status"],
                "slot_ledger": slot_rows(config, events, req["window_end_utc"])}, size


def report(catalog, campaign_raw, campaign_sha, schedule_raw, schedule_sha,
           policy_raw, receipts_raw, index_raw, index_sha):
    req = campaign.request(campaign_raw, campaign_sha)
    schedule = plan(schedule_raw, schedule_sha, req, campaign_sha)
    entries = index(index_raw, index_sha, schedule, schedule_sha)
    signature_screen = campaign.signed_window(schedule_raw, policy_raw, req["trust_policy_sha256"],
                                               receipts_raw, req["training_cutoff_utc"], req["window_start_utc"])
    used = 0
    sessions = []
    for declared in schedule["sessions"]:
        start, count = declared["start_at_utc"], declared["slots"]
        if start not in entries:
            sessions.append({**declared, "manifest_sha256": None, "checkpoint": None,
                             "checkpoint_utc": None, "preservation_status": None,
                             "slot_ledger": [{"slot": i+1, "scheduled_at_utc": start+i*session.PERIOD,
                                              "status": "MISSING_SESSION_EVIDENCE", "event_sha256": None,
                                              "event_time_utc": None} for i in range(count)]})
            continue
        expected = entries[start]
        row, size = verified_session(catalog[expected], expected, declared, schedule, req,
                                     MAX_EVIDENCE_BYTES-used)
        used += size
        if used > MAX_EVIDENCE_BYTES:
            raise ValueError("capture evidence byte budget exceeded")
        sessions.append(row)
    counts = Counter(r["status"] for s in sessions for r in s["slot_ledger"])
    planned = sum(r["slots"] for r in sessions)
    captured = counts["MARKET_OBSERVATION_ARCHIVED"]
    flags = []
    if not signature_screen["declared_quorum_met"]:
        flags.append("PRE_WINDOW_SCHEDULE_SIGNATURE_QUORUM_MISSING")
    if any(s["preservation_status"] == "PRESERVED_REVIEW_REQUIRED" for s in sessions):
        flags.append("PRESERVED_SESSION_REVIEW_REQUIRED")
    if captured != planned:
        flags.append("PLANNED_SLOTS_WITHOUT_VALID_CAPTURE_RECORD")
    # Number of aligned slots whose full grace window fits in the campaign.
    first = ((req["window_start_utc"]-10+session.PERIOD-1)//session.PERIOD)*session.PERIOD+10
    possible = max(0, (req["window_end_utc"]-session.GRACE-first)//session.PERIOD+1)
    result = {"schema": 1, "model": MODEL,
              "status": "DECLARED_SCHEDULE_CAPTURE_SCREEN_PASS" if not flags else "CAPTURE_COVERAGE_REVIEW_REQUIRED",
              "campaign_request_sha256": campaign_sha, "schedule_sha256": schedule_sha,
              "index_sha256": index_sha, "source": req["source"],
              "window_start_utc": req["window_start_utc"], "window_end_utc": req["window_end_utc"],
              "signature_screen": signature_screen,
              "declared_sessions": len(sessions), "indexed_sessions": len(entries),
              "planned_slots": planned, "recorded_capture_slots": captured,
              "planned_slot_capture_fraction": captured/planned,
              "aligned_slots_with_full_grace": possible, "aligned_slots_not_scheduled": possible-planned,
              "slot_status_counts": dict(sorted(counts.items())), "sessions": sessions,
              "review_flags": sorted(flags), "registration_verified": False,
              "preregistration_verified": False, "capture_completeness_verified": False,
              "campaign_completeness_verified": False, "witness_independence_verified": False,
              "actual_capture_attempt_history_verified": False, "unobserved_market_opportunities": None,
              "campaign_start_authorized": False, **forward.authority(),
              "limitations": ["Accounts only for declared sessions, not all market opportunities.",
                              "A signed schedule binds the campaign request, not a verified model registration.",
                              "Claimed receipt and journal times are not independently certified.",
                              "Missing records do not prove a missed attempt; late records do not enter the cutoff.",
                              "No capture, orders, model promotion, economic assessment or gate acceptance."]}
    result["report_sha256"] = scenario.sha(result)
    if len(preserve.encoded(result)) > MAX_OUTPUT:
        raise ValueError("coverage report exceeds output budget")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bundle-root", "campaign", "schedule", "trust-policy", "schedule-receipts", "index", "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    for name in ("campaign", "schedule", "index"):
        parser.add_argument("--expected-"+name+"-sha256", required=True)
    args = parser.parse_args()
    try:
        out = args.output.resolve()
        if any(p.resolve() == out or p.resolve() in out.parents for p in
               (args.bundle_root, args.campaign, args.schedule, args.trust_policy, args.schedule_receipts, args.index)):
            raise ValueError("output must be outside retained inputs")
        result = report(reconcile.DirectoryCatalog(args.bundle_root),
                        preserve.read(args.campaign, causal.MAX_REQUEST), args.expected_campaign_sha256,
                        preserve.read(args.schedule, MAX_PLAN), args.expected_schedule_sha256,
                        preserve.read(args.trust_policy, attest.MAX_POLICY),
                        preserve.read(args.schedule_receipts, attest.MAX_RECEIPTS),
                        preserve.read(args.index, MAX_INDEX), args.expected_index_sha256)
        reconcile.publish_report(args.output, result)
        print(json.dumps({"status": result["status"], "report_sha256": result["report_sha256"],
                          "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Campaign capture coverage rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

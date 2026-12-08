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
from scripts import agent_integrated_decision_engine as decision
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_independent_evidence_attestation as attest
from scripts import agent_integrated_campaign_registration as campaign
from scripts import agent_integrated_campaign_reconciliation as reconcile
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario
from scripts import agent_report_publication as publication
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


def schedule_capacity(req, declared_sessions):
    """Necessary lower bound for complete declared-session evaluation.

    Registered training manifests precede the campaign; successful session
    checkpoints are later and distinct. The coverage index also requires
    a unique manifest per session. Additional outcome witnesses may consume
    further capacity. This cannot establish byte, event or sample sufficiency.
    """
    training = len(req["preservation_manifest_sha256"])
    minimum = training + declared_sessions
    return {"registered_training_manifests": training,
            "declared_session_manifests_required": declared_sessions,
            "minimum_evaluation_manifests": minimum,
            "maximum_evaluation_manifests": causal.MAX_BUNDLES,
            "available_session_manifest_slots": max(0, causal.MAX_BUNDLES-training),
            "manifest_capacity_feasible": minimum <= causal.MAX_BUNDLES,
            "byte_event_or_sample_sufficiency_guaranteed": False}


def preflight_schedule(campaign_raw, campaign_sha, schedule_raw, schedule_sha):
    """Necessary geometry and manifest capacity, without evidence or signatures.

    Each successful durable slot must be archived within its grace period.
    All times in that interval share the same strict next-M15 horizon.
    Equal-duration interval scheduling gives an exact optimistic maximum
    number of nonoverlapping scheduled horizons. Actual causal exclusions,
    training overlap, class balance and missing outcomes can reduce it.
    """
    req = campaign.request(campaign_raw, campaign_sha)
    declared = plan(schedule_raw, schedule_sha, req, campaign_sha)
    capacity = schedule_capacity(req, len(declared["sessions"]))
    eligible = []
    planned = 0
    for row in declared["sessions"]:
        for i in range(row["slots"]):
            target = row["start_at_utc"]+i*session.PERIOD
            planned += 1
            latest = target+session.GRACE
            start = (target//scenario.PERIOD+1)*scenario.PERIOD
            if latest >= start:
                raise ValueError("slot grace crosses scenario boundary")
            end = start+scenario.HORIZON_BARS*scenario.PERIOD
            if end <= req["window_end_utc"]:
                eligible.append((target, latest, start, end))
    reserved = 0
    maximum = 0
    for _, _, start, end in eligible:
        if start >= reserved:
            maximum += 1
            reserved = end
    # Span is an independent optimistic bound; it need not be achievable
    # simultaneously with the maximum count or any class distribution.
    span = max(0, eligible[-1][1]-eligible[0][0]) if eligible else 0
    flags = []
    if not capacity["manifest_capacity_feasible"]:
        flags.append("DECLARED_SCHEDULE_EXCEEDS_EVALUATION_MANIFEST_CAPACITY")
    if maximum < prob.MIN_TEST:
        flags.append("DECLARED_SCHEDULE_CANNOT_MEET_MINIMUM_ORIGINS")
    if span < prob.MIN_SPAN:
        flags.append("DECLARED_SCHEDULE_CANNOT_MEET_MINIMUM_DECISION_SPAN")
    result = {"schema": 1, "model": "GTX_DECLARED_SCHEDULE_PREFLIGHT_V1",
              "status": "DECLARED_SCHEDULE_GEOMETRY_FEASIBLE" if not flags
              else "DECLARED_SCHEDULE_GEOMETRY_BLOCKED",
              "campaign_request_sha256": campaign_sha, "schedule_sha256": schedule_sha,
              "source": req["source"], "schedule_capacity": capacity,
              "planned_slots": planned, "slots_with_full_horizon_inside_window": len(eligible),
              "slots_without_full_horizon_inside_window": planned-len(eligible),
              "maximum_nonoverlapping_scheduled_origins": maximum,
              "maximum_possible_decision_span_seconds": span,
              "required_test_origins": prob.MIN_TEST, "required_decision_span_seconds": prob.MIN_SPAN,
              "required_test_per_class": prob.MIN_TEST_CLASS,
              "review_flags": sorted(flags), "sample_sufficiency_guaranteed": False,
              "schedule_signature_verified": False, "campaign_start_authorized": False,
              **forward.authority(),
              "limitations": ["Unsigned proposal geometry only; no evidence or receipt verification.",
                              "Count and span are separate optimistic bounds, not sufficient for acceptance.",
                              "No inference of market availability, outcomes, costs or resource sufficiency.",
                              "Additional evaluation evidence may consume manifest capacity."]}
    result["report_sha256"] = scenario.sha(result)
    return result


def link_observed(coverage, predictive, events, eval_pins):
    """Internal join of independently reconstructed schedule, archives and decisions.

    Successful capture is not automatically an eligible decision origin:
    nonoverlapping horizons and causal eligibility are retained unchanged.
    """
    if (coverage["campaign_request_sha256"] != predictive["campaign_request_sha256"]
            or coverage["source"] != predictive["source"]
            or coverage["window_end_utc"] != predictive["evaluation_cutoff_utc"]):
        raise ValueError("schedule and campaign reconciliation scope differs")
    eligible = {r["origin_event_sha256"]: r for r in predictive["ledger"]}
    if len(eligible) != len(predictive["ledger"]):
        raise ValueError("duplicate observed decision origin")
    slots, captured, missing_pins = [], set(), set()
    for session_row in coverage["sessions"]:
        manifest = session_row["manifest_sha256"]
        if manifest is not None and manifest not in eval_pins:
            missing_pins.add(manifest)
        for slot in session_row["slot_ledger"]:
            identity = slot["event_sha256"]
            linked = None
            state = "NO_SUCCESSFUL_CAPTURE_RECORD"
            if slot["status"] == "MARKET_OBSERVATION_ARCHIVED":
                if identity in captured:
                    raise ValueError("duplicate scheduled archive identity")
                captured.add(identity)
                item = events.get(identity)
                if item is None or manifest not in item[1]:
                    state = "CAPTURE_ABSENT_FROM_EVALUATION_EVIDENCE"
                elif item[0]["event_time"] != slot["event_time_utc"]:
                    raise ValueError("scheduled archive time differs from evaluation evidence")
                elif identity in eligible:
                    origin = eligible[identity]
                    if origin["decision_at_utc"] != slot["event_time_utc"]:
                        raise ValueError("scheduled archive time differs from decision origin")
                    state = "MATCHED_OBSERVED_ORIGIN"
                    linked = origin["commitment_status"]
                else:
                    state = "EVALUATION_ARCHIVE_NOT_ELIGIBLE_ORIGIN"
            slots.append({**slot, "session_start_at_utc": session_row["start_at_utc"],
                          "manifest_sha256": manifest, "lineage_status": state,
                          "commitment_status": linked})
    # Distinguish unscheduled observations from unscheduled *eligible* origins.
    # Training events and post-window records are not in this denominator.
    window_archives = {key for key, (event, _) in events.items()
                       if coverage["window_start_utc"] <= event["event_time"] <= coverage["window_end_utc"]}
    if not set(eligible) <= window_archives:
        raise ValueError("observed origin absent from reconstructed archive inventory")
    outside = sorted(window_archives-captured)
    unmatched = sorted(set(eligible)-captured)
    counts = Counter(r["lineage_status"] for r in slots)
    flags = set(coverage["review_flags"])
    flags.update(predictive["summary"]["review_flags"])
    if missing_pins:
        flags.add("SCHEDULE_MANIFEST_NOT_IN_EVALUATION")
    if counts["CAPTURE_ABSENT_FROM_EVALUATION_EVIDENCE"]:
        flags.add("SCHEDULED_ARCHIVE_NOT_IN_EVALUATION")
    if outside:
        flags.add("EVALUATION_ARCHIVES_OUTSIDE_DECLARED_SCHEDULE")
    if unmatched:
        flags.add("OBSERVED_ORIGINS_OUTSIDE_DECLARED_SCHEDULE")
    return {"slots": slots, "lineage_status_counts": dict(sorted(counts.items())),
            "missing_schedule_manifest_sha256": sorted(missing_pins),
            "unscheduled_archive_sha256": outside, "unscheduled_observed_origin_sha256": unmatched,
            "observed_eligible_origins": len(eligible),
            "matched_observed_origins": counts["MATCHED_OBSERVED_ORIGIN"],
            "review_flags": sorted(flags)}


def linked_report(catalog, root, campaign_raw, campaign_sha, registration_raw, policy_raw,
                  registration_receipts, evaluation_raw, evaluation_sha, commitment_index,
                  schedule_raw, schedule_sha, schedule_receipts, schedule_index, schedule_index_sha):
    """Reconstruct originals; never accept an external PASS or report as input."""
    req = campaign.request(campaign_raw, campaign_sha)
    eval_req = reconcile.evaluation_request(evaluation_raw, evaluation_sha, req,
                                            campaign_sha, registration_raw, commitment_index)
    schedule = report(catalog, campaign_raw, campaign_sha, schedule_raw, schedule_sha,
                      policy_raw, schedule_receipts, schedule_index, schedule_index_sha)
    predictive = reconcile.report(catalog, root, campaign_raw, campaign_sha, registration_raw,
                                  policy_raw, registration_receipts, evaluation_raw, evaluation_sha,
                                  commitment_index)
    return _linked_from_verified(catalog, req, eval_req, campaign_sha, evaluation_sha,
                                 schedule, predictive)


def _linked_from_verified(catalog, req, eval_req, campaign_sha, evaluation_sha, schedule, predictive):
    """Internal continuation of original-evidence verification in one invocation."""
    if (predictive["campaign_request_sha256"] != campaign_sha
            or predictive["evaluation_request_sha256"] != evaluation_sha
            or schedule["campaign_request_sha256"] != campaign_sha):
        raise ValueError("verified schedule or predictive scope differs")
    pins = eval_req["preservation_manifest_sha256"]
    directories = [reconcile.bundle(catalog, digest) for digest in pins]
    events, summaries = causal.collect(directories, causal.request(
        decision.cohort_request(eval_req, req["window_end_utc"])))
    if {s["manifest_sha256"] for s in summaries} != set(pins):
        raise ValueError("evaluation archive inventory differs from pinned manifests")
    lineage = link_observed(schedule, predictive, events, set(pins))
    capacity = schedule_capacity(req, schedule["declared_sessions"])
    if not capacity["manifest_capacity_feasible"]:
        lineage["review_flags"] = sorted(set(lineage["review_flags"]) |
                                         {"DECLARED_SCHEDULE_EXCEEDS_EVALUATION_MANIFEST_CAPACITY"})
    result = {"schema": 1, "model": "GTX_DECLARED_SCHEDULE_ORIGIN_LINEAGE_V1",
              "status": "DECLARED_SCHEDULE_ORIGIN_SCREEN_PASS" if not lineage["review_flags"]
              else "DECLARED_SCHEDULE_ORIGIN_REVIEW_REQUIRED",
              "campaign_request_sha256": campaign_sha, "evaluation_request_sha256": evaluation_sha,
              "capture_coverage_report_sha256": schedule["report_sha256"],
              "predictive_report_sha256": predictive["report_sha256"],
              "source": req["source"], "evaluation_cutoff_utc": req["window_end_utc"],
              "schedule_capacity": capacity,
              "planned_slots": schedule["planned_slots"], "recorded_capture_slots": schedule["recorded_capture_slots"],
              "aligned_slots_not_scheduled": schedule["aligned_slots_not_scheduled"],
              **lineage, "capture_completeness_verified": False, "campaign_completeness_verified": False,
              "economic_parity_verified": False, "preregistration_verified": False,
              "unobserved_market_opportunities": None, "campaign_start_authorized": False,
              **forward.authority(),
              "limitations": ["Declared schedule only, not complete market opportunities.",
                              "Non-eligible captured archives are retained without inventing exclusion reasons.",
                              "Signed time claims are not independent timestamp certification.",
                              "No economic or operational gate approval."]}
    result["report_sha256"] = scenario.sha(result)
    if len(preserve.encoded(result)) > MAX_OUTPUT:
        raise ValueError("schedule lineage report exceeds output budget")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", action="store_true",
                        help="check unsigned proposal geometry without opening evidence")
    for name in ("campaign", "schedule", "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    for name in ("bundle-root", "trust-policy", "schedule-receipts", "index"):
        parser.add_argument("--"+name, type=Path)
    for name in ("campaign", "schedule"):
        parser.add_argument("--expected-"+name+"-sha256", required=True)
    parser.add_argument("--expected-index-sha256")
    linked = ("commitment-root", "registration", "registration-receipts", "evaluation", "commitment-index")
    for name in linked:
        parser.add_argument("--"+name, type=Path)
    parser.add_argument("--expected-evaluation-sha256")
    args = parser.parse_args()
    try:
        optional = [getattr(args, n.replace("-", "_")) for n in linked]
        enabled = any(p is not None for p in optional) or args.expected_evaluation_sha256 is not None
        evidence_inputs = [args.bundle_root, args.trust_policy, args.schedule_receipts, args.index]
        if args.preflight:
            if enabled or any(p is not None for p in evidence_inputs) or args.expected_index_sha256 is not None:
                raise ValueError("preflight cannot accept retained evaluation inputs")
            out = publication.output_path(args.output, [args.campaign, args.schedule])
            result = preflight_schedule(preserve.read(args.campaign, causal.MAX_REQUEST),
                                        args.expected_campaign_sha256,
                                        preserve.read(args.schedule, MAX_PLAN), args.expected_schedule_sha256)
            publication.publish_bytes(out, preserve.encoded(result), MAX_OUTPUT)
            print(json.dumps({"status": result["status"], "report_sha256": result["report_sha256"],
                              "new_order_authorized": False}))
            return
        if any(p is None for p in evidence_inputs) or args.expected_index_sha256 is None:
            raise ValueError("coverage requires all retained schedule evidence inputs")
        if enabled and (any(p is None for p in optional) or args.expected_evaluation_sha256 is None):
            raise ValueError("all linked evaluation inputs are required together")
        out = publication.output_path(args.output, [
            args.bundle_root, args.campaign, args.schedule, args.trust_policy,
            args.schedule_receipts, args.index, *[p for p in optional if p is not None]])
        catalog = reconcile.DirectoryCatalog(args.bundle_root)
        campaign_raw = preserve.read(args.campaign, causal.MAX_REQUEST)
        policy_raw = preserve.read(args.trust_policy, attest.MAX_POLICY)
        schedule_raw = preserve.read(args.schedule, MAX_PLAN)
        receipts_raw = preserve.read(args.schedule_receipts, attest.MAX_RECEIPTS)
        index_raw = preserve.read(args.index, MAX_INDEX)
        if enabled:
            result = linked_report(catalog, args.commitment_root, campaign_raw, args.expected_campaign_sha256,
                                   preserve.read(args.registration, campaign.MAX_OUTPUT), policy_raw,
                                   preserve.read(args.registration_receipts, attest.MAX_RECEIPTS),
                                   preserve.read(args.evaluation, causal.MAX_REQUEST), args.expected_evaluation_sha256,
                                   preserve.read(args.commitment_index, reconcile.MAX_INDEX),
                                   schedule_raw, args.expected_schedule_sha256, receipts_raw,
                                   index_raw, args.expected_index_sha256)
        else:
            result = report(catalog, campaign_raw, args.expected_campaign_sha256, schedule_raw,
                            args.expected_schedule_sha256, policy_raw, receipts_raw,
                            index_raw, args.expected_index_sha256)
        publication.publish_bytes(out, preserve.encoded(result), MAX_OUTPUT)
        print(json.dumps({"status": result["status"], "report_sha256": result["report_sha256"],
                          "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Campaign capture coverage rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

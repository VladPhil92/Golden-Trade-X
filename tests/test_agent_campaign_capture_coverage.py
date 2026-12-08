"""Synthetic signed schedules and durable capture journals; no terminal."""
import pytest

from scripts import agent_campaign_capture_coverage as coverage
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_capture_session as session
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_intelligence as scenario
from tests import test_agent_integrated_campaign_registration as fixtures
from tests.test_agent_capture_evidence_preservation import req
from tests.test_agent_capture_session import CONFIG, START, advance, sample_capture

witnesses = fixtures.witnesses
SOURCE = {"server": "TEST", "symbol": "BTCUSD", "offset_seconds": 0}


def inputs(witnesses, sessions):
    cutoff = START-prob.EMBARGO
    end = START+8*86400
    keys_policy = fixtures.policy_for(witnesses, cutoff, end)
    raw = preserve.encoded({"schema": 1, "source": SOURCE, "declared_source_type": "SYNTHETIC",
                            "training_cutoff_utc": cutoff, "window_start_utc": START, "window_end_utc": end,
                            "preservation_manifest_sha256": ["a"*64],
                            "trust_policy_sha256": preserve.digest(scenario.encoded(keys_policy[1]))})
    schedule = preserve.encoded({"schema": 1, "campaign_request_sha256": preserve.digest(raw),
                                 "account_binding": session.binding("TEST", 123), "sessions": sessions})
    policy, signed = fixtures.sign(keys_policy, schedule, [START-2, START-1])
    return [raw, preserve.digest(raw), schedule, preserve.digest(schedule), policy, signed], keys_policy


def evaluate(args, catalog, rows):
    idx = preserve.encoded({"schema": 1, "schedule_sha256": args[3], "sessions": rows})
    return coverage.report(catalog, *args, idx, preserve.digest(idx))


def retained(tmp_path, slots, actions, *, login=123):
    db = tmp_path/"capture.sqlite"
    session.initialize(db, CONFIG, now=START-10, start=START, slots=slots,
                       server="TEST", login=login, offset=0)
    for when, capture in actions:
        advance(db, when, capture, login=login)
    path = tmp_path/"retained"
    from scripts.agent_memory import Journal
    cutoff = Journal(db).history()[-1]["event_time"]
    _, digest = preserve.create(db, path, req(SOURCE), cutoff+1)
    return path, digest


def row(digest):
    return {"start_at_utc": START, "preservation_manifest_sha256": digest}


def test_signed_schedule_all_recorded_and_read_only(tmp_path, witnesses):
    args, _ = inputs(witnesses, [{"start_at_utc": START, "slots": 1}])
    path, digest = retained(tmp_path, 1, [(START, lambda *a: ("OK", sample_capture(START)))])
    before = (path/preserve.DB).read_bytes()
    result = evaluate(args, {digest: path}, [row(digest)])
    assert result["status"] == "DECLARED_SCHEDULE_CAPTURE_SCREEN_PASS"
    assert result["planned_slots"] == result["recorded_capture_slots"] == 1
    assert result["planned_slot_capture_fraction"] == 1
    assert result["aligned_slots_not_scheduled"] > 0
    assert not result["capture_completeness_verified"] and not result["registration_verified"]
    assert not result["new_order_authorized"] and not result["preregistration_verified"]
    assert result == evaluate(args, {digest: path}, [row(digest)])
    assert (path/preserve.DB).read_bytes() == before


def test_missing_missed_and_blocked_sessions_remain_in_denominator(tmp_path, witnesses):
    args, _ = inputs(witnesses, [{"start_at_utc": START, "slots": 4},
                                 {"start_at_utc": START+86400, "slots": 2}])
    path, digest = retained(tmp_path, 4, [
        (START, lambda *a: ("OK", sample_capture(START))),
        (START+900+121, None),
        (START+1800, lambda *a: ("CONNECTOR_TIMEOUT", None))])
    result = evaluate(args, {digest: path}, [row(digest)])
    assert result["status"] == "CAPTURE_COVERAGE_REVIEW_REQUIRED"
    assert result["planned_slots"] == 6 and result["recorded_capture_slots"] == 1
    assert result["slot_status_counts"] == {"CAPTURE_SESSION_BLOCKED": 1, "CAPTURE_SLOT_MISSED": 1,
        "MARKET_OBSERVATION_ARCHIVED": 1, "MISSING_SESSION_EVIDENCE": 2, "UNRECORDED_AFTER_BLOCK": 1}
    assert result["sessions"][1]["slot_ledger"][0]["event_sha256"] is None


def test_late_records_not_backfilled(tmp_path, witnesses):
    args, _ = inputs(witnesses, [{"start_at_utc": START, "slots": 1}])
    path, digest = retained(tmp_path, 1, [(START+8*86400+1, None)])
    result = evaluate(args, {digest: path}, [row(digest)])
    assert result["slot_status_counts"] == {"RECORDED_AFTER_WINDOW_END": 1}
    assert result["sessions"][0]["slot_ledger"][0]["event_time_utc"] is None


def test_wrong_account_and_tampered_index_rejected(tmp_path, witnesses):
    args, _ = inputs(witnesses, [{"start_at_utc": START, "slots": 1}])
    path, digest = retained(tmp_path, 1, [(START+121, None)], login=456)
    with pytest.raises(ValueError, match="differs from signed schedule"):
        evaluate(args, {digest: path}, [row(digest)])
    idx = preserve.encoded({"schema": 1, "schedule_sha256": args[3], "sessions": []})
    with pytest.raises(ValueError, match="digest or size"):
        coverage.report({}, *args, idx, "0"*64)


def test_overlap_and_late_signatures_rejected(witnesses):
    args, _ = inputs(witnesses, [{"start_at_utc": START, "slots": 2},
                                 {"start_at_utc": START+900, "slots": 1}])
    with pytest.raises(ValueError, match="overlapping"):
        evaluate(args, {}, [])
    args, keys = inputs(witnesses, [{"start_at_utc": START, "slots": 1}])
    args[4], args[5] = fixtures.sign(keys, args[2], [START-1, START])
    result = evaluate(args, {}, [])
    assert not result["signature_screen"]["declared_quorum_met"]
    assert "PRE_WINDOW_SCHEDULE_SIGNATURE_QUORUM_MISSING" in result["review_flags"]
    assert result["slot_status_counts"] == {"MISSING_SESSION_EVIDENCE": 1}

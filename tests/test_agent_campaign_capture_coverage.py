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


def test_linked_original_schedule_and_blocked_campaign(tmp_path, witnesses):
    from tests.test_agent_integrated_campaign_reconciliation import evaluation

    args, keys = inputs(witnesses, [{"start_at_utc": START, "slots": 2}])
    # Preserve an actual initialized, complete, same-source training session.
    # Keep it well before the campaign to avoid overlapping synthetic bars.
    early = tmp_path/"training"
    training_db = tmp_path/"training.sqlite"
    training_start = START-10*86400
    session.initialize(training_db, CONFIG, now=training_start-10, start=training_start,
                       slots=1, server="TEST", login=123, offset=0)
    recorded = advance(training_db, training_start,
                       lambda *a: ("OK", sample_capture(training_start)))
    assert recorded["counts"]["recorded"] == 1
    _, training_pin = preserve.create(training_db, early, req(SOURCE), START-prob.EMBARGO+1)
    obj = coverage.campaign.request(args[0], args[1])
    obj["preservation_manifest_sha256"] = [training_pin]
    raw = preserve.encoded(obj)
    sha = preserve.digest(raw)
    schedule_obj = coverage.plan(args[2], args[3],
                                 coverage.campaign.request(args[0], args[1]), args[1])
    schedule_obj["campaign_request_sha256"] = sha
    schedule = preserve.encoded(schedule_obj)
    trust, schedule_receipts = fixtures.sign(keys, schedule, [START-2, START-1])
    registration = preserve.encoded(coverage.campaign.registration([early], raw, sha))
    _, reg_receipts = fixtures.sign(keys, registration, [START-2, START-1])
    path, digest = retained(tmp_path, 2, [(START, lambda *a: ("OK", sample_capture(START))),
                                          (START+900+121, None)])
    catalog = {training_pin: early, digest: path}
    schedule_index = preserve.encoded({"schema": 1, "schedule_sha256": preserve.digest(schedule),
                                       "sessions": [row(digest)]})
    root = tmp_path/"commitments"
    root.mkdir()
    index = b"[]"
    ev = evaluation(raw, registration, list(catalog), index)
    call = [catalog, root, raw, sha, registration, trust, reg_receipts,
            ev, preserve.digest(ev), index, schedule, preserve.digest(schedule), schedule_receipts,
            schedule_index, preserve.digest(schedule_index)]
    result = coverage.linked_report(*call)
    assert result["status"] == "DECLARED_SCHEDULE_ORIGIN_REVIEW_REQUIRED"
    assert result["planned_slots"] == 2 and result["recorded_capture_slots"] == 1
    assert result["schedule_capacity"]["minimum_evaluation_manifests"] == 2
    assert result["schedule_capacity"]["manifest_capacity_feasible"]
    assert result["slots"][0]["lineage_status"] in (
        "MATCHED_OBSERVED_ORIGIN", "EVALUATION_ARCHIVE_NOT_ELIGIBLE_ORIGIN")
    assert result["slots"][1]["lineage_status"] == "NO_SUCCESSFUL_CAPTURE_RECORD"
    assert not result["unscheduled_archive_sha256"]
    assert not result["capture_completeness_verified"] and not result["new_order_authorized"]
    omitted = evaluation(raw, registration, [training_pin], index)
    call[7:9] = [omitted, preserve.digest(omitted)]
    result = coverage.linked_report(*call)
    assert result["slots"][0]["lineage_status"] == "CAPTURE_ABSENT_FROM_EVALUATION_EVIDENCE"
    assert result["missing_schedule_manifest_sha256"] == [digest]
    assert "SCHEDULED_ARCHIVE_NOT_IN_EVALUATION" in result["review_flags"]


def test_lineage_keeps_unscheduled_eligible_and_noneligible_distinct():
    digest = "a"*64
    scheduled, outside, other = ("b"*64, "c"*64, "d"*64)
    cov = {"campaign_request_sha256": "e"*64, "source": SOURCE,
           "window_start_utc": START, "window_end_utc": START+7200, "review_flags": [],
           "sessions": [{"start_at_utc": START, "manifest_sha256": digest,
                         "slot_ledger": [{"status": "MARKET_OBSERVATION_ARCHIVED",
                                          "event_sha256": scheduled, "event_time_utc": START,
                                          "slot": 1, "scheduled_at_utc": START}]}]}
    pred = {"campaign_request_sha256": cov["campaign_request_sha256"], "source": SOURCE,
            "evaluation_cutoff_utc": cov["window_end_utc"], "summary": {"review_flags": []},
            "ledger": [{"origin_event_sha256": outside, "decision_at_utc": START+900,
                        "commitment_status": "MISSING_COMMITMENT"}]}
    events = {scheduled: ({"event_time": START}, {digest}),
              outside: ({"event_time": START+900}, {digest}),
              other: ({"event_time": START+1800}, {digest})}
    linked = coverage.link_observed(cov, pred, events, {digest})
    assert linked["slots"][0]["lineage_status"] == "EVALUATION_ARCHIVE_NOT_ELIGIBLE_ORIGIN"
    assert linked["unscheduled_archive_sha256"] == [outside, other]
    assert linked["unscheduled_observed_origin_sha256"] == [outside]
    assert linked["observed_eligible_origins"] == 1
    assert "OBSERVED_ORIGINS_OUTSIDE_DECLARED_SCHEDULE" in linked["review_flags"]


def test_coverage_cli_rejects_partial_linked_inputs(tmp_path, monkeypatch):
    argv = ["coverage"]
    for name in ("bundle-root", "campaign", "schedule", "trust-policy", "schedule-receipts", "index", "output"):
        argv.extend(["--"+name, str(tmp_path/name)])
    for name in ("campaign", "schedule", "index"):
        argv.extend(["--expected-"+name+"-sha256", "a"*64])
    argv.extend(["--evaluation", str(tmp_path/"evaluation")])
    monkeypatch.setattr("sys.argv", argv)
    with pytest.raises(SystemExit) as exc:
        coverage.main()
    assert exc.value.code == 2
    assert not (tmp_path/"output").exists()


@pytest.mark.parametrize("training,sessions,feasible", [(20, 12, True), (20, 13, False),
                                                         (20, 52, False), (32, 1, False)])
def test_schedule_manifest_capacity_is_a_lower_bound(training, sessions, feasible):
    req_obj = {"preservation_manifest_sha256": [f"{i+1:064x}" for i in range(training)]}
    result = coverage.schedule_capacity(req_obj, sessions)
    assert result["minimum_evaluation_manifests"] == training+sessions
    assert result["maximum_evaluation_manifests"] == coverage.causal.MAX_BUNDLES
    assert result["available_session_manifest_slots"] == 32-training
    assert result["manifest_capacity_feasible"] is feasible
    assert not result["byte_event_or_sample_sufficiency_guaranteed"]


def test_preflight_counts_nonoverlapping_horizons_not_raw_captures(witnesses):
    # 96 captures cover at most 24 nonoverlapping four-bar horizons.
    args, _ = inputs(witnesses, [{"start_at_utc": START, "slots": 96}])
    result = coverage.preflight_schedule(*args[:4])
    assert result["planned_slots"] == 96
    assert result["maximum_nonoverlapping_scheduled_origins"] == 24
    assert "DECLARED_SCHEDULE_CANNOT_MEET_MINIMUM_ORIGINS" in result["review_flags"]
    assert "DECLARED_SCHEDULE_CANNOT_MEET_MINIMUM_DECISION_SPAN" in result["review_flags"]
    assert not result["sample_sufficiency_guaranteed"]
    assert not result["schedule_signature_verified"] and not result["new_order_authorized"]


def test_preflight_feasible_count_span_and_capacity_are_only_bounds(witnesses):
    args, _ = inputs(witnesses, [{"start_at_utc": START+i*86400, "slots": 96}
                                 for i in range(8)])
    result = coverage.preflight_schedule(*args[:4])
    assert result["status"] == "DECLARED_SCHEDULE_GEOMETRY_FEASIBLE"
    assert result["maximum_nonoverlapping_scheduled_origins"] >= prob.MIN_TEST
    assert result["maximum_possible_decision_span_seconds"] >= prob.MIN_SPAN
    assert not result["sample_sufficiency_guaranteed"]
    assert not result["campaign_start_authorized"]
    assert result == coverage.preflight_schedule(*args[:4])


def test_preflight_excludes_slots_with_horizon_beyond_cutoff(witnesses):
    args, _ = inputs(witnesses, [{"start_at_utc": START+8*86400-900, "slots": 1}])
    result = coverage.preflight_schedule(*args[:4])
    assert result["planned_slots"] == 1
    assert result["slots_without_full_horizon_inside_window"] == 1
    assert result["maximum_nonoverlapping_scheduled_origins"] == 0
    assert result["maximum_possible_decision_span_seconds"] == 0
    with pytest.raises(ValueError, match="digest"):
        coverage.preflight_schedule(*args[:3], "0"*64)


def test_preflight_cli_publishes_without_evidence(tmp_path, monkeypatch, witnesses):
    args, _ = inputs(witnesses, [{"start_at_utc": START, "slots": 1}])
    campaign_path, schedule_path, output = (tmp_path/name for name in
                                            ("campaign.json", "schedule.json", "preflight.json"))
    campaign_path.write_bytes(args[0])
    schedule_path.write_bytes(args[2])
    argv = ["coverage", "--preflight", "--campaign", str(campaign_path),
            "--expected-campaign-sha256", args[1], "--schedule", str(schedule_path),
            "--expected-schedule-sha256", args[3], "--output", str(output)]
    monkeypatch.setattr("sys.argv", argv)
    coverage.main()
    assert output.read_bytes() == preserve.encoded(coverage.preflight_schedule(*args[:4]))
    monkeypatch.setattr("sys.argv", argv[:-1]+[str(tmp_path/"bad.json"),
                                              "--bundle-root", str(tmp_path)])
    with pytest.raises(SystemExit) as exc:
        coverage.main()
    assert exc.value.code == 2
    assert not (tmp_path/"bad.json").exists()

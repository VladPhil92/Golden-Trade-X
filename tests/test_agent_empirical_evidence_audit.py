"""Empirical audit regressions; all market archives are synthetic."""
import copy

import pytest

from scripts import agent_empirical_evidence_audit as audit
from scripts import agent_capture_session as session
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from scripts.agent_perception import build_world
from tests.test_agent_semantic_memory import NOW, archive, payload
from tests.test_agent_capture_session import CONFIG, advance, sample_capture


@pytest.fixture
def journal(tmp_path):
    j = Journal(tmp_path/"memory.sqlite")
    j.initialize({"agent_id": "test"}, NOW-100)
    return j


def req(j, schedule=None, server="TEST-DEMO"):
    last = j.history()[-1]
    return {"schema": 1, "checkpoint": {"seq": last["seq"], "event_hash": last["event_hash"]},
            "source": {"server": server, "symbol": "BTCUSD", "offset_seconds": 0},
            "legacy_schedule": schedule}


def run(j, **kwargs):
    return audit.report(j.path, scenario.encoded(req(j, **kwargs)))


def test_legacy_counts_duplicates_gaps_and_read_only(journal):
    archive(journal, "a", payload(NOW))
    archive(journal, "duplicate", payload(NOW+1))
    archive(journal, "b", payload(NOW+1800))
    archive(journal, "other", payload(NOW+1801, server="OTHER"))
    before = journal.history()
    result = run(journal)
    assert result["journal_event_count"] == 5
    assert result["archive_events_total"] == 4
    assert result["selected_archive_events"] == 3
    assert result["unique_m15_decision_observations"] == 2
    assert result["duplicates_excluded"] == 1
    assert result["observed_decision_gaps"][0]["unobserved_close_slots"] == 1
    assert result["schedule"]["scheduled_slots"] is None
    assert not result["actual_capture_attempt_history_verified"]
    assert result["closed_bar_audit"]["repeated_comparisons"] > 0
    assert result["closed_bar_audit"]["conflicting_keys"] == 0
    assert not result["scenario_readiness"]["training_floor_screen"]["passes_minimum"]
    assert not result["new_order_authorized"]
    assert journal.history() == before
    assert result == run(journal)
    digest = result.pop("report_sha256")
    assert digest == scenario.sha(result)


def test_declared_schedule_never_claims_actual_attempts(journal):
    archive(journal, "a", payload(NOW))
    archive(journal, "b", payload(NOW+1800))
    result = run(journal, schedule={"start_at_utc": NOW, "slots": 4})
    s = result["schedule"]
    assert [r["status"] for r in s["slots"]] == ["OBSERVED_ARCHIVE",
        "NO_MATCHING_ARCHIVE_AT_CHECKPOINT", "OBSERVED_ARCHIVE", "NOT_DUE_OR_OPEN"]
    assert s["consumed_slots"] is None
    assert not s["schedule_semantically_verified"]


def test_conflicting_bars_block_cohort(journal):
    archive(journal, "a", payload(NOW))
    bad = payload(NOW+900)
    bad["perception"]["series"][0]["bars"][-2]["tick_volume"] += 1
    bad["original_report"] = build_world(bad["perception"], NOW+900)
    bad["capture_manifest"]["bundle_sha256"] = bad["original_report"]["input_sha256"]
    archive(journal, "b", bad)
    result = run(journal)
    assert result["status"] == "EVIDENCE_REVIEW_REQUIRED"
    assert result["closed_bar_audit"]["conflicting_keys"] == 1
    assert result["scenario_readiness"] is None


def test_rejected_archive_blocks_selected_source(journal):
    archive(journal, "a", payload(NOW))
    bad = payload(NOW+900)
    bad["capture_manifest"]["clock_check_after"]["corrected_tick_age_seconds"] = 12
    archive(journal, "bad", bad)
    result = run(journal)
    assert result["accepted_archive_events_all_sources"] == 1
    assert len(result["rejected_archive_events"]) == 1
    assert result["scenario_readiness"] is None


def test_late_archive_and_pinned_prefix(journal):
    archive(journal, "a", payload(NOW), archived_at=NOW+121)
    raw = scenario.encoded(req(journal))
    first = audit.report(journal.path, raw)
    assert first["archive_lag_seconds"]["over_gateway_ceiling"] == 1
    assert first["scenario_readiness"]["exclusions"]["LATE_ARCHIVE"] == 1
    archive(journal, "b", payload(NOW+4500))
    assert audit.report(journal.path, raw) == first


def test_durable_session_distinguishes_finalized_slots(tmp_path):
    path = tmp_path/"session.sqlite"
    session.initialize(path, CONFIG, now=NOW-10, start=NOW, slots=3,
                       server="TEST", login=123, offset=0)
    advance(path, NOW, lambda *args: ("OK", sample_capture(NOW)))
    advance(path, NOW+900+121)
    result = run(Journal(path), server="TEST")
    s = result["schedule"]
    assert s["mode"] == "DURABLE_SESSION"
    assert s["consumed_slots"] == 2
    assert s["counts"]["recorded"] == 1
    assert s["counts"]["missed"] == 1
    assert s["slots"][-1]["status"] == "NOT_DUE_OR_OPEN"
    assert result["durable_slot_history_verified"]
    assert not result["actual_capture_attempt_history_verified"]
    with pytest.raises(ValueError, match="cannot override"):
        run(Journal(path), server="TEST", schedule={"start_at_utc": NOW, "slots": 3})


def test_empty_selected_evidence_is_not_validated(journal):
    result = run(journal)
    assert result["unique_m15_decision_observations"] == 0
    assert result["first_observed_close_utc"] is None
    assert result["scenario_readiness"]["resolved"] == 0
    assert not result["economic_viability_verified"]


def test_bad_request_and_exclusive_output(journal, tmp_path, monkeypatch):
    raw = req(journal)
    bad = copy.deepcopy(raw)
    bad["legacy_schedule"] = {"start_at_utc": NOW+1, "slots": 96}
    with pytest.raises(ValueError, match="legacy schedule"):
        audit.request(scenario.encoded(bad))
    bad = copy.deepcopy(raw)
    bad["checkpoint"]["event_hash"] = "0"*64
    with pytest.raises(ValueError, match="checkpoint"):
        audit.report(journal.path, scenario.encoded(bad))
    request_path = tmp_path/"audit-request.json"
    request_path.write_bytes(scenario.encoded(raw))
    output = tmp_path/"audit.json"
    monkeypatch.setattr("sys.argv", ["audit", "--db", str(journal.path), "--request",
                                   str(request_path), "--output", str(output)])
    audit.main()
    before = output.read_bytes()
    with pytest.raises(SystemExit) as err:
        audit.main()
    assert err.value.code == 2
    assert output.read_bytes() == before

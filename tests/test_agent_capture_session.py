"""Bounded session scheduler tests, no broker access."""
import json
import subprocess
from pathlib import Path

import pytest

from scripts import agent_capture_session as session
from scripts.agent_memory import Journal

START = 1440010
CONFIG = json.loads((Path(__file__).resolve().parents[1] /
                     "config/research/agent_runtime.example.json").read_text(encoding="utf-8"))


@pytest.fixture
def db(tmp_path):
    path = tmp_path/"session.sqlite"
    session.initialize(path, CONFIG, now=START-10, start=START, slots=3,
                       server="TEST", login=123, offset=0)
    return path


def advance(db, now, collect=None, login=123, sleep=lambda _: None):
    def forbidden(*args):
        raise AssertionError("connector must not run")
    return session.step(db, login, Path("unused"), clock=lambda: now,
                        collect=collect or forbidden, sleep=sleep)


def test_future_slot_waits_without_mutation(db):
    before = Journal(db).history()
    assert advance(db, START-1)["next_target_utc"] == START
    assert Journal(db).history() == before


def test_missed_slots_resume_without_backfill(db):
    r = advance(db, START+121)
    assert r["counts"]["missed"] == 1
    assert r["next_target_utc"] == START+900
    assert advance(db, START+122) == r
    r = advance(db, START+1800+121)
    assert r["counts"]["missed"] == 2
    r = advance(db, START+1800+121)
    assert r["state"] == "COMPLETE" and r["counts"]["missed"] == 3
    assert advance(db, START+2000) == r


def test_only_ipc_is_retried_and_exhaustion_continues(db):
    calls, waits = [], []
    def ipc(*args):
        calls.append(1)
        return "IPC_INITIALIZATION", None
    r = advance(db, START+20, ipc, sleep=waits.append)
    assert len(calls) == 3 and waits == [5, 5]
    assert r["counts"]["ipc_exhausted"] == 1 and r["state"] == "PENDING"
    assert r["next_target_utc"] == START+900


@pytest.mark.parametrize("incident", ["CONNECTOR_REJECTED", "CONNECTOR_TIMEOUT", "INVALID_ARTIFACT"])
def test_non_ipc_blocks_and_does_not_retry(db, incident):
    calls = []
    def failure(*args):
        calls.append(1)
        return incident, None
    r = advance(db, START, failure)
    assert calls == [1] and r["state"] == "BLOCKED"
    assert r["counts"]["blocked"] == 1
    assert advance(db, START+900) == r


def test_wrong_identity_and_clock_regression(db):
    before = Journal(db).history()
    with pytest.raises(ValueError, match="binding"):
        advance(db, START, login=456)
    with pytest.raises(ValueError, match="regression"):
        advance(db, START-11)
    assert Journal(db).history() == before


def test_existing_journal_never_replaced(db):
    before = Journal(db).history()
    with pytest.raises(FileExistsError):
        session.initialize(db, CONFIG, now=START-10, start=START, slots=3,
                           server="TEST", login=123, offset=0)
    assert Journal(db).history() == before


def test_late_but_within_grace_is_not_missed(db):
    def ipc(*args):
        return "IPC_INITIALIZATION", None
    r = advance(db, START+119, ipc)
    assert r["counts"]["ipc_exhausted"] == 1
    assert r["counts"]["missed"] == 0


def test_invalid_capture_is_not_archived(db):
    def corrupt(*args):
        return "OK", {"perception": {}, "original_report": {}, "capture_manifest": {}}
    r = advance(db, START, corrupt)
    assert r["state"] == "BLOCKED"
    assert not r["new_order_authorized"]
    assert Journal(db).history()[-1]["input"]["incident"] == "INVALID_ARTIFACT"


def test_hash_valid_but_wrong_slot_sequence_rejected(db):
    Journal(db).transact("wrong", "CYCLE", START, {}, lambda c, p: session.output("CAPTURE_SLOT_MISSED"))
    with pytest.raises(ValueError, match="slot sequence"):
        session.status(db)


def sample_capture(now):
    from scripts.agent_perception import build_world, TIMEFRAMES
    series = []
    for tf, period in TIMEFRAMES.items():
        end = now//period*period
        bars = []
        for i in range(32):
            start = end-(32-i)*period
            close = 1000+i*.4
            bars.append({"start": start, "end": start+period, "received_at": now,
                         "open": close-.1, "high": close+.1, "low": close-.2,
                         "close": close, "tick_volume": 100})
        series.append({"symbol": "BTCUSD", "timeframe": tf, "source": "MT5:TEST", "bars": bars})
    bundle = {"schema": 2, "clock_id": "UTC_UNIX_SECONDS", "series": series, "context": []}
    report = build_world(bundle, now)
    check = {"reference": "BTCUSD", "raw_tick_time": now-1, "host_utc": now,
             "corrected_tick_utc": now-1, "corrected_tick_age_seconds": 1}
    manifest = {"source": "MT5", "server": "TEST", "server_offset_seconds": 0,
                "captured_at": now, "status": "COMPLETE_DESCRIPTIVE_CAPTURE",
                "capture_errors": [], "missing_or_rejected_series": [], "new_order_authorized": False,
                "clock_check_before": check, "clock_check_after": check,
                "bundle_sha256": report["input_sha256"]}
    return {"perception": bundle, "original_report": report, "capture_manifest": manifest}


def test_success_after_ipc_is_atomic_and_semantic_compatible(db):
    from scripts.agent_semantic_memory import archived_observations
    responses = iter([("IPC_INITIALIZATION", None), ("OK", sample_capture(START+20))])
    r = advance(db, START+20, lambda *args: next(responses))
    assert r["counts"]["recorded"] == 1
    events = Journal(db).history()
    assert events[-1]["input"]["attempts"] == 2
    observations, rejected = archived_observations(events)
    assert len(observations) == 1 and not rejected
    assert observations[0]["frame"]["last_closed_at"] == START//900*900
    assert advance(db, START+21) == r


def test_previous_slot_data_cannot_be_assigned_to_current_slot(db):
    r = advance(db, START, lambda *args: ("OK", sample_capture(START-900)))
    assert r["state"] == "BLOCKED"
    assert r["counts"]["recorded"] == 0


def test_forward_clock_jump_before_first_read_marks_slot_missed(db):
    times = iter([START, START+121])
    def forbidden(*args):
        raise AssertionError("connector must not run")
    r = session.step(db, 123, Path("unused"), clock=lambda: next(times), collect=forbidden)
    assert r["counts"]["missed"] == 1


def test_incident_report_empty_schedule_not_zero_success_rate(db):
    from scripts.agent_incident_intelligence import report
    r = report(db, START-1)
    assert r["metrics"]["recorded_of_finalized_percent"] is None
    assert r["metrics"]["recorded_of_due_or_finalized_percent"] is None
    assert r["schedule"]["not_yet_due_or_finalized"] == 3
    assert r["metrics"]["recording_delay"]["median_seconds"] is None
    assert not r["uptime_verified"]


def test_incident_report_missed_and_unknown_due_separate(db):
    from scripts.agent_incident_intelligence import report
    advance(db, START+121)
    before = Journal(db).history()
    r = report(db, START+900+121)
    assert r["metrics"]["counts"]["missed"] == 1
    assert r["schedule"]["expired_without_outcome"] == 1
    assert r["schedule"]["not_yet_due_or_finalized"] == 1
    assert len(r["incidents"]) == 1
    assert r["gap_runs"][0]["recovery"] is None
    assert r["metrics"]["recorded_of_due_or_finalized_percent"] == 0.
    assert r["checkpoint"]["event_hash"] == before[-1]["event_hash"]
    assert Journal(db).history() == before


def test_incident_report_recovery_and_attempt_counts(db):
    from scripts.agent_incident_intelligence import report
    advance(db, START+121)
    advance(db, START+900, lambda *args: ("IPC_INITIALIZATION", None))
    now = START+1800+20
    responses = iter([("IPC_INITIALIZATION", None), ("OK", sample_capture(now))])
    advance(db, now, lambda *args: next(responses))
    r = report(db, now)
    assert r["schedule"]["state"] == "COMPLETE"
    assert r["metrics"]["recorded_of_finalized_percent"] == 33.3333
    assert r["metrics"]["recorded_attempts"] == 5
    assert r["metrics"]["recorded_extra_attempts"] == 3
    assert r["metrics"]["successful_slots_after_multiple_attempts"] == 1
    assert r["metrics"]["longest_recorded_failure_run_slots"] == 2
    assert r["gap_runs"][0]["recovery"]["scheduled_seconds_to_next_recorded_slot"] == 1800
    assert r["metrics"]["observed_gap_recovery_proxy"]["median_seconds"] == 1820
    assert r["metrics"]["recording_delay"]["median_seconds"] == 20
    assert not r["root_cause_verified"] and not r["automatic_recovery_authorized"]


def test_incident_report_blocked_not_completed(db):
    from scripts.agent_incident_intelligence import report
    advance(db, START, lambda *args: ("CONNECTOR_REJECTED", None))
    r = report(db, START+2000)
    assert r["schedule"]["state"] == "BLOCKED"
    assert r["schedule"]["next_target_utc"] is None
    assert r["schedule"]["expired_without_outcome"] == 2
    assert r["incidents"][0]["classification"] == "CONNECTOR_REJECTION_UNSPECIFIED"
    assert r["gap_runs"][0]["recovery"] is None


def test_incident_report_finalized_before_deadline(db):
    from scripts.agent_incident_intelligence import report
    advance(db, START, lambda *args: ("OK", sample_capture(START)))
    r = report(db, START)
    assert r["schedule"]["expired_slots"] == 0
    assert r["schedule"]["due_or_finalized_slots"] == 1
    assert r["metrics"]["recorded_of_due_or_finalized_percent"] == 100.
    assert r["metrics"]["recorded_of_full_schedule_percent"] == 33.3333


def test_incident_report_legacy_no_inferred_schedule(tmp_path):
    from scripts.agent_incident_intelligence import report
    legacy = tmp_path/"legacy.sqlite"
    Journal(legacy).initialize(CONFIG, START)
    r = report(legacy, START)
    assert r["status"] == "NO_PERSISTENT_SCHEDULE"
    assert r["metrics"] is None and r["schedule"] is None


def test_incident_report_rejects_bad_history_and_future_checkpoint(db):
    from scripts.agent_incident_intelligence import report
    with pytest.raises(ValueError, match="regressed"):
        report(db, START-11)
    Journal(db).transact("wrong", "CYCLE", START, {}, lambda c, p: session.output("CAPTURE_SLOT_MISSED"))
    with pytest.raises(ValueError, match="slot sequence"):
        report(db, START)


@pytest.mark.parametrize("message,incident,classification", [
    ("clock reference ahead by one second after bounded retries",
     "CLOCK_REFERENCE_EXHAUSTED", "CLOCK_REFERENCE_RETRY_EXHAUSTED_REPORTED"),
    ("clock reference stale or offset incorrect; verify fresh BTCUSD tick and PC clock",
     "CLOCK_REFERENCE_AGE_REJECTED", "CLOCK_REFERENCE_AGE_OR_OFFSET_REJECTED_REPORTED"),
    ("clock reference quote unavailable",
     "CLOCK_REFERENCE_UNAVAILABLE", "CLOCK_REFERENCE_QUOTE_UNAVAILABLE_REPORTED"),
    ("host clock regressed during reference retry", "CLOCK_REGRESSION", "CLOCK_REGRESSION_REPORTED"),
    ("host clock regressed during capture", "CLOCK_REGRESSION", "CLOCK_REGRESSION_REPORTED"),
])
def test_clock_connector_incident_blocks_and_preserves(db, tmp_path, monkeypatch, message, incident, classification):
    from scripts.agent_incident_intelligence import report
    from scripts import agent_capture_evidence_preservation as preserve
    from tests.test_agent_capture_evidence_preservation import req

    calls = []
    def fail(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 2, "", "private diagnostic\nGTX connection rejected: "+message+"\n")

    monkeypatch.setattr(session.subprocess, "run", fail)
    state = advance(db, START, session.connector)
    assert len(calls) == 1 and state["state"] == "BLOCKED"
    assert not state["new_order_authorized"]
    event = Journal(db).history()[-1]
    assert event["input"]["attempts"] == 1
    assert event["input"]["incident"] == incident
    assert event["output"]["reason"] == "CAPTURE_SESSION_BLOCKED"
    assert "private diagnostic" not in json.dumps(event)
    assert advance(db, START+900) == state
    diagnostic = report(db, START)
    assert diagnostic["incidents"][0]["classification"] == classification
    assert not diagnostic["root_cause_verified"]
    assert not diagnostic["automatic_recovery_authorized"]
    dest = tmp_path/"preserved"
    manifest, pin = preserve.create(db, dest, req(), START+1)
    assert preserve.verify(dest, pin) == manifest
    assert manifest["summary"]["unique_decisions"] == 0


@pytest.mark.parametrize("returncode,stderr,partial", [
    (1, "GTX connection rejected: clock reference quote unavailable", False),
    (2, "GTX connection rejected: clock reference quote unavailable: additional detail", False),
    (2, "GTX connection rejected: clock reference quote unavailable\nother failure", False),
    (2, "GTX connection rejected: clock reference quote unavailable", True),
    (2, "", False),
])
def test_unknown_or_partial_connector_failures_remain_generic(db, monkeypatch, returncode, stderr, partial):
    def fail(cmd, **kwargs):
        if partial:
            Path(cmd[cmd.index("--output-dir")+1]).mkdir()
        return subprocess.CompletedProcess(cmd, returncode, "", stderr)

    monkeypatch.setattr(session.subprocess, "run", fail)
    state = advance(db, START, session.connector)
    assert state["state"] == "BLOCKED"
    assert Journal(db).history()[-1]["input"]["incident"] == "CONNECTOR_REJECTED"


def test_exact_ipc_connector_diagnostic_keeps_original_retry_contract(db, monkeypatch):
    calls = []
    def fail(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 2, "", session.IPC_ERROR+"\n")

    monkeypatch.setattr(session.subprocess, "run", fail)
    state = advance(db, START, session.connector)
    assert len(calls) == 3
    assert state["state"] == "PENDING"
    assert state["counts"]["ipc_exhausted"] == 1


@pytest.mark.parametrize("failure", ["launch", "decode", "absent_stderr"])
def test_connector_boundary_failure_is_durably_blocked(db, monkeypatch, failure):
    from scripts.agent_incident_intelligence import report

    calls = []
    def fail(cmd, **kwargs):
        calls.append(cmd)
        if failure == "launch":
            raise OSError("private executable path")
        if failure == "decode":
            raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "private diagnostic")
        return subprocess.CompletedProcess(cmd, 2, "", None)

    monkeypatch.setattr(session.subprocess, "run", fail)
    result = advance(db, START, session.connector)
    assert len(calls) == 1
    assert result["state"] == "BLOCKED"
    assert result["counts"]["blocked"] == 1
    assert result["counts"]["ipc_exhausted"] == 0
    event = Journal(db).history()[-1]
    assert event["input"]["incident"] == "CONNECTOR_REJECTED"
    assert event["input"]["attempts"] == 1
    assert event["output"]["reason"] == "CAPTURE_SESSION_BLOCKED"
    assert not event["output"]["new_order_authorized"]
    assert "private" not in json.dumps(event)
    assert report(db, START)["incidents"][0]["classification"] == "CONNECTOR_REJECTION_UNSPECIFIED"
    assert advance(db, START+900) == result

@pytest.mark.parametrize("response,incident", [
    (None, "CONNECTOR_REJECTED"),
    (("OK",), "CONNECTOR_REJECTED"),
    (([], None), "CONNECTOR_REJECTED"),
    (("UNKNOWN_OUTCOME", None), "CONNECTOR_REJECTED"),
    (("IPC_INITIALIZATION", {}), "CONNECTOR_REJECTED"),
    (("CLOCK_REFERENCE_EXHAUSTED", {}), "CONNECTOR_REJECTED"),
    (("OK", None), "INVALID_ARTIFACT"),
    (("OK", {"perception": {}, "capture_manifest": {}}), "INVALID_ARTIFACT"),
    (("OK", {"perception": [], "capture_manifest": {}, "original_report": {}}),
     "INVALID_ARTIFACT"),
    (("OK", {"perception": {}, "capture_manifest": {}, "original_report": {}, "attempts": 3}),
     "INVALID_ARTIFACT"),
])
def test_malformed_connector_contract_blocks_durably(db, response, incident):
    from scripts.agent_incident_intelligence import report

    calls = []
    def collect(*args):
        calls.append(1)
        return response

    result = advance(db, START, collect)
    assert calls == [1]
    assert result["state"] == "BLOCKED"
    assert result["counts"] == {"recorded": 0, "missed": 0, "ipc_exhausted": 0, "blocked": 1}
    event = Journal(db).history()[-1]
    assert event["input"] == {"slot": 1, "scheduled_at": START, "attempts": 1, "incident": incident}
    assert event["output"] == session.output("CAPTURE_SESSION_BLOCKED")
    assert len(report(db, START)["incidents"]) == 1
    assert advance(db, START+900) == result


def test_temporary_workspace_failure_is_durably_blocked(db, monkeypatch):
    def fail(*args, **kwargs):
        raise OSError("private temporary path")

    monkeypatch.setattr(session.tempfile, "TemporaryDirectory", fail)
    result = advance(db, START, session.connector)
    assert result["state"] == "BLOCKED"
    event = Journal(db).history()[-1]
    assert event["input"]["incident"] == "CONNECTOR_REJECTED"
    assert "private" not in json.dumps(event)


def test_success_cannot_override_slot_attempts(db):
    data = dict(sample_capture(START), attempts=3)
    result = advance(db, START, lambda *args: ("OK", data))
    assert result["counts"]["blocked"] == 1
    assert Journal(db).history()[-1]["input"]["attempts"] == 1


def test_nonserializable_capture_is_blocked_before_append(db):
    data = sample_capture(START)
    data["capture_manifest"]["unexpected"] = float("nan")
    result = advance(db, START, lambda *args: ("OK", data))
    assert result["counts"]["blocked"] == 1
    assert Journal(db).history()[-1]["input"]["incident"] == "INVALID_ARTIFACT"


def test_operator_interrupt_not_converted_to_incident(db):
    before = Journal(db).history()

    def interrupted(*args):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        advance(db, START, interrupted)
    assert Journal(db).history() == before

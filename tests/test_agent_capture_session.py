"""Bounded session scheduler tests, no broker access."""
import json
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

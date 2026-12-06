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

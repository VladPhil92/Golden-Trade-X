"""Supervisor integration tests using synthetic local journals."""
import json
from pathlib import Path

import pytest

from scripts import agent_backup_integrity as backup
from scripts import agent_capture_session as session
from scripts import agent_operational_supervisor as supervisor
from scripts import agent_system_health as health
from scripts.agent_memory import Journal

START = 1440010
CONFIG = json.loads((Path(__file__).resolve().parents[1] /
                     "config/research/agent_runtime.example.json").read_text(encoding="utf-8"))


@pytest.fixture
def db(tmp_path):
    p = tmp_path/"session.sqlite"
    session.initialize(p, CONFIG, now=START-10, start=START, slots=3,
                       server="TEST", login=123, offset=0)
    return p


def host():
    return {"platform": "test", "cpu_used_percent": 10.,
            "memory": health.capacity(100, 70),
            "journal_volume": health.capacity(10*1024**3, 8*1024**3),
            "pid_status": "NOT_REQUESTED", "process_identity_verified": False}


def inspect(db, now=START, bundle=None):
    return supervisor.build(db, now, host=host(), bundle=bundle)


def test_one_pinned_snapshot_even_if_writer_appends(db, monkeypatch):
    original = Journal.history
    pinned = original(Journal(db))
    calls = []
    def append_after_read(journal, *args, **kwargs):
        calls.append(1)
        result = original(journal, *args, **kwargs)
        if len(calls) == 1:
            # A second connection commits after the read has closed.
            slot = {"slot": 1, "scheduled_at": START, "attempts": 0,
                    "incident": "WINDOW_EXPIRED"}
            Journal(db).transact("session-slot-001", "CYCLE", START+121, slot,
                                 lambda c, p: session.output("CAPTURE_SLOT_MISSED"))
        return result
    monkeypatch.setattr(Journal, "history", append_after_read)
    r = inspect(db, START+121)
    assert calls == [1]
    assert r["snapshot_consistency_verified"]
    assert r["checkpoint"]["event_hash"] == pinned[-1]["event_hash"]
    assert r["incidents"]["schedule"]["finalized_slots"] == 0
    assert len(original(Journal(db))) == len(pinned)+1


def test_backup_same_checkpoint(db, tmp_path):
    bundle = tmp_path/"backup"
    backup.create(db, bundle, START)
    r = inspect(db, bundle=bundle)
    assert r["backup"]["relation"] == "SAME_CHECKPOINT"
    assert r["backup"]["missing_events_relative_to_snapshot"] == 0
    assert r["snapshot_consistency_verified"]
    assert not r["automatic_recovery_authorized"]


def test_backup_verified_prefix_and_lag(db, tmp_path):
    bundle = tmp_path/"backup"
    backup.create(db, bundle, START)
    session.step(db, 123, Path("unused"), clock=lambda: START+121)
    r = inspect(db, START+121, bundle)
    assert r["backup"]["relation"] == "VERIFIED_PREFIX"
    assert r["backup"]["missing_events_relative_to_snapshot"] == 1
    assert "BACKUP_BEHIND" in r["review_flags"]


def test_backup_ahead_not_claimed_to_match(db, tmp_path):
    earlier = tmp_path/"earlier"
    backup.create(db, earlier, START)
    session.step(db, 123, Path("unused"), clock=lambda: START+121)
    later = tmp_path/"later"
    backup.create(db, later, START+122)
    r = inspect(earlier/backup.DB_NAME, START+122, later)
    assert r["backup"]["relation"] == "AHEAD_OF_PINNED_SNAPSHOT_UNCOMPARED"
    assert "BACKUP_AHEAD" in r["review_flags"]


def test_divergent_backup_critical(db, tmp_path):
    other = tmp_path/"other.sqlite"
    session.initialize(other, CONFIG, now=START-11, start=START, slots=3,
                       server="TEST", login=456, offset=0)
    bundle = tmp_path/"other-backup"
    backup.create(other, bundle, START)
    r = inspect(db, bundle=bundle)
    assert r["status"] == "STOP_AND_REVIEW"
    assert r["backup"]["relation"] == "DIVERGENT"
    assert not r["automatic_shutdown_authorized"]


def test_invalid_backup_and_missing_journal(tmp_path):
    missing = tmp_path/"missing.sqlite"
    r = inspect(missing, bundle=tmp_path/"missing-bundle")
    assert {"JOURNAL_UNVERIFIED", "BACKUP_INVALID"} <= set(r["review_flags"])
    assert r["status"] == "STOP_AND_REVIEW" and r["checkpoint"] is None
    assert r["incidents"] is None and not missing.exists()


def test_future_backup_time_flag(db, tmp_path):
    bundle = tmp_path/"future"
    backup.create(db, bundle, START+1)
    r = inspect(db, START, bundle)
    assert "BACKUP_FUTURE_TIMESTAMP" in r["review_flags"]
    assert r["status"] == "STOP_AND_REVIEW"


def test_blocked_session_preserved(db):
    session.step(db, 123, Path("unused"), clock=lambda: START,
                 collect=lambda *args: ("CONNECTOR_REJECTED", None))
    before = Journal(db).history()
    r = inspect(db)
    assert r["status"] == "STOP_AND_REVIEW"
    assert r["incidents"]["schedule"]["state"] == "BLOCKED"
    assert "SESSION_BLOCKED" in r["review_flags"]
    assert Journal(db).history() == before
    assert not r["new_order_authorized"]


def test_component_mismatch_fails_closed(db, monkeypatch):
    from scripts import agent_incident_intelligence as incidents
    monkeypatch.setattr(incidents, "from_verified_events", lambda *args: {"checkpoint": {}})
    r = inspect(db)
    assert "COMPONENT_CHECKPOINT_MISMATCH" in r["review_flags"]
    assert r["incidents"] is None and not r["snapshot_consistency_verified"]
    assert r["status"] == "STOP_AND_REVIEW"


def test_legacy_no_schedule(tmp_path):
    p = tmp_path/"legacy.sqlite"
    Journal(p).initialize(CONFIG, START)
    r = inspect(p)
    assert r["incidents"]["status"] == "NO_PERSISTENT_SCHEDULE"
    assert r["backup"]["status"] == "NOT_PROVIDED"
    assert r["status"] == "REVIEW_REQUIRED"
    assert not r["live_connection_verified"] and not r["uptime_verified"]


def test_future_journal_rejected(db):
    r = inspect(db, START-11)
    assert "JOURNAL_UNVERIFIED" in r["review_flags"]
    assert r["checkpoint"] is None

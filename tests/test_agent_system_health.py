"""Local health diagnostics, no MT5 or financial actions."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import agent_system_health as health
from scripts import agent_capture_session as session
from scripts.agent_memory import Journal

START = 1440010
CONFIG = json.loads((Path(__file__).resolve().parents[1] /
                     "config/research/agent_runtime.example.json").read_text(encoding="utf-8"))


@pytest.fixture
def db(tmp_path):
    p = tmp_path/"session.sqlite"
    session.initialize(p, CONFIG, now=START-10, start=START, slots=2,
                       server="TEST", login=123, offset=0)
    return p


def host():
    return {"platform": "test", "cpu_used_percent": 10.,
            "memory": health.capacity(100, 70),
            "journal_volume": health.capacity(10*1024**3, 8*1024**3),
            "pid_status": "NOT_REQUESTED", "process_identity_verified": False}


def report(db, now):
    return health.assess(host(), health.inspect_journal(db, now), now)


@pytest.mark.parametrize("first,second,expected", [
    ((10, 100), (30, 200), 80.),
    ((10, 100), (10, 100), None),
    ((10, 100), (9, 200), None),
    ((10, 100), (111, 200), None),
])
def test_cpu_delta(first, second, expected):
    assert health.utilization(first, second) == expected


@pytest.mark.parametrize("total,available", [(0, 0), (10, 11), (True, 0), (10, -1)])
def test_invalid_capacity(total, available):
    with pytest.raises(ValueError):
        health.capacity(total, available)


def test_windows_probe_with_mock_counters(db, monkeypatch):
    counters = iter([(10, 100), (30, 200)])
    monkeypatch.setattr(health, "windows_cpu", lambda: next(counters))
    monkeypatch.setattr(health, "windows_memory", lambda: (100, 70))
    monkeypatch.setattr(health, "windows_pid", lambda pid: "PID_OBSERVED")
    monkeypatch.setattr(health.shutil, "disk_usage",
                        lambda p: SimpleNamespace(total=1000, free=900))
    pauses = []
    r = health.probe(db, 42, system="Windows", sleep=pauses.append)
    assert r["cpu_used_percent"] == 80. and pauses == [.25]
    assert r["memory"]["used_percent"] == 30.
    assert r["pid_status"] == "PID_OBSERVED"
    assert not r["process_identity_verified"]


def test_unavailable_metrics_not_zero(db, monkeypatch):
    def unavailable(*args):
        raise OSError("unavailable")
    monkeypatch.setattr(health, "linux_cpu", unavailable)
    monkeypatch.setattr(health, "linux_memory", unavailable)
    monkeypatch.setattr(health, "linux_pid", unavailable)
    monkeypatch.setattr(health.shutil, "disk_usage", unavailable)
    h = health.probe(db, 42, system="Linux", sleep=lambda _: None)
    assert h["cpu_used_percent"] is None and h["memory"] is None and h["journal_volume"] is None
    r = health.assess(h, health.inspect_journal(db, START), START)
    assert {"CPU_UNAVAILABLE", "MEMORY_UNAVAILABLE", "DISK_UNAVAILABLE",
            "PID_REQUIRES_REVIEW"} <= set(r["review_flags"])


def test_resource_thresholds_and_no_authorization(db):
    h = host()
    h.update(cpu_used_percent=90., memory=health.capacity(100, 10),
             journal_volume=health.capacity(1000, 500))
    r = health.assess(h, health.inspect_journal(db, START), START)
    assert {"HIGH_CPU_SAMPLE", "HIGH_MEMORY_USAGE", "LOW_DISK_HEADROOM"} <= set(r["review_flags"])
    assert not r["new_order_authorized"] and not r["automatic_recovery_authorized"]


def test_overdue_and_read_only(db):
    before = Journal(db).history()
    r = report(db, START+121)
    assert r["journal"]["session"]["next_slot_overdue"]
    assert "SLOT_OVERDUE" in r["review_flags"]
    assert r["journal"]["checkpoint"]["event_hash"] == before[-1]["event_hash"]
    assert Journal(db).history() == before


def test_completed_session_discloses_gaps_without_live_staleness(db):
    for _ in range(2):
        session.step(db, 123, Path("unused"), clock=lambda: START+2000)
    r = report(db, START+5000)
    assert r["journal"]["session"]["state"] == "COMPLETE"
    assert r["journal"]["session"]["recorded_coverage_percent"] == 0.
    assert "RECORDED_COVERAGE_GAPS" in r["review_flags"]
    assert "NO_VALID_OBSERVATION" not in r["review_flags"]


def test_legacy_journal_does_not_infer_schedule(tmp_path):
    p = tmp_path/"legacy.sqlite"
    Journal(p).initialize(CONFIG, START)
    r = report(p, START)
    assert r["journal"]["session"] is None
    assert r["journal"]["event_count"] == 1
    assert not r["live_connection_verified"]


def test_invalid_future_or_missing_journal_never_created(db, tmp_path):
    missing = tmp_path/"missing.sqlite"
    for path, now in ((missing, START), (db, START-11)):
        r = report(path, now)
        assert "JOURNAL_UNVERIFIED" in r["review_flags"]
        assert r["journal"]["checkpoint"] is None
    assert not missing.exists()


def test_hash_valid_invalid_session_is_unverified(db):
    Journal(db).transact("wrong-slot", "CYCLE", START, {},
                         lambda c, p: session.output("CAPTURE_SLOT_MISSED"))
    assert health.inspect_journal(db, START)["verification"] == "UNVERIFIED"


def test_invalid_pid_rejected_before_sampling(db):
    for pid in (0, -1, True, 2**31):
        with pytest.raises(ValueError, match="PID"):
            health.probe(db, pid)

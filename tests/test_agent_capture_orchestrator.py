"""Synthetic D1 coordinator tests; never connect to MT5."""
import json
from pathlib import Path

import pytest

from scripts import agent_capture_orchestrator as d1
from scripts import agent_capture_session as r1

START = 1440010
CONFIG = json.loads((Path(__file__).resolve().parents[1] /
                     "config/research/agent_runtime.example.json").read_text(encoding="utf-8"))


@pytest.fixture
def campaign(tmp_path):
    folder = tmp_path/"campaign"
    sha = d1.initialize(folder, CONFIG, start=START, days=2, server="TEST",
                        login=123, offset=0, now=START-60)
    terminal = tmp_path/"terminal.exe"
    terminal.touch()
    return folder, sha, terminal


def test_plan_pinned_and_exclusive(campaign):
    folder, sha, _ = campaign
    plan = d1.load(folder, sha)
    assert d1.expected(plan, 2)["start_at"] == START+d1.DAY
    assert d1.inspect(folder, plan, START-1)["scheduled_slots"] == 192
    with pytest.raises(FileExistsError):
        d1.initialize(folder, CONFIG, start=START, days=2, server="TEST",
                      login=123, offset=0, now=START-60)
    with pytest.raises(ValueError, match="digest"):
        d1.load(folder, "0"*64)


def test_no_backdated_session(campaign):
    folder, sha, terminal = campaign
    state = d1.run(folder, sha, 123, terminal, clock=lambda: START,
                   runner=lambda *a: pytest.fail("must not run"))
    assert state["state"] == "MISSED_SESSION_START_REVIEW_REQUIRED"
    assert not list(folder.glob("*.sqlite"))


def test_binding_and_concurrent_lock(campaign):
    folder, sha, terminal = campaign
    with pytest.raises(ValueError, match="binding"):
        d1.run(folder, sha, 456, terminal)
    lock = folder/"operator.lock"
    lock.write_text("existing")
    with pytest.raises(FileExistsError):
        d1.run(folder, sha, 123, terminal)
    assert lock.read_text() == "existing"


def test_blocked_session_never_rolls_over(campaign):
    folder, sha, terminal = campaign
    now = [START-30]

    def blocked(db, login, exe):
        now[0] = START
        r1.step(db, login, exe, clock=lambda: now[0],
                collect=lambda *a: ("CONNECTOR_REJECTED", None))

    result = d1.run(folder, sha, 123, terminal, clock=lambda: now[0], runner=blocked)
    assert result["state"] == "BLOCKED" and result["counts"]["blocked"] == 1
    assert not d1.journal_path(folder, 2).exists()
    assert not (folder/"operator.lock").exists()
    assert d1.run(folder, sha, 123, terminal, clock=lambda: now[0],
                  runner=lambda *a: pytest.fail("must not run")) == result


def test_rollover_and_resume(campaign):
    folder, sha, terminal = campaign
    now = [START-30]
    visited = []

    def finish(db, login, exe):
        visited.append(db.name)
        plan = d1.load(folder, sha)
        day = len(visited)
        start = d1.expected(plan, day)["start_at"]
        now[0] = start+95*r1.PERIOD+r1.GRACE+1
        for _ in range(96):
            r1.step(db, login, exe, clock=lambda: now[0],
                    collect=lambda *a: pytest.fail("expired slot"))
    result = d1.run(folder, sha, 123, terminal, clock=lambda: now[0], runner=finish)
    assert visited == ["session-01.sqlite", "session-02.sqlite"]
    assert result["state"] == "COMPLETE" and result["counts"]["missed"] == 192
    assert not result["new_order_authorized"]
    assert d1.run(folder, sha, 123, terminal, clock=lambda: now[0],
                  runner=lambda *a: pytest.fail("complete")) == result


def test_wrong_journal_and_gap_rejected(campaign):
    folder, sha, _ = campaign
    plan = d1.load(folder, sha)
    path = d1.journal_path(folder, 2)
    r1.initialize(path, CONFIG, now=START-60, start=START, slots=96,
                  server="TEST", login=123, offset=0)
    with pytest.raises(ValueError, match="predecessor"):
        d1.inspect(folder, plan, START-1)
    path.rename(d1.journal_path(folder, 1))
    plan = dict(plan, offset=3600)
    with pytest.raises(ValueError, match="differs"):
        d1.inspect(folder, plan, START-1)

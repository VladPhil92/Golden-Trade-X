"""Integration uses one verified snapshot and no execution authority."""
import json
from pathlib import Path

import pytest

from scripts import agent_intelligence_core as core
from scripts import agent_system_health as health
from scripts import agent_capture_session as session
from scripts.agent_memory import Journal

NOW = 1440010
CONFIG = json.loads((Path(__file__).resolve().parents[1] /
                     "config/research/agent_runtime.example.json").read_text(encoding="utf-8"))


@pytest.fixture
def db(tmp_path):
    path = tmp_path/"research.sqlite"
    session.initialize(path, CONFIG, now=NOW-10, start=NOW, slots=3,
                       server="TEST", login=123, offset=0)
    return path


def host():
    return {"platform": "test", "cpu_used_percent": 10.,
            "memory": health.capacity(100, 70),
            "journal_volume": health.capacity(10*1024**3, 8*1024**3),
            "pid_status": "NOT_REQUESTED", "process_identity_verified": False}


def build(db, **kw):
    return core.build(db, NOW+121, host=host(), **kw)


def test_pinned_read_once_with_concurrent_append(db, monkeypatch):
    original = Journal.history
    prior = original(Journal(db))
    calls = []
    def append_after_read(journal, *args, **kwargs):
        calls.append(1)
        events = original(journal, *args, **kwargs)
        if len(calls) == 1:
            data = {"slot": 1, "scheduled_at": NOW, "attempts": 0, "incident": "WINDOW_EXPIRED"}
            Journal(db).transact("session-slot-001", "CYCLE", NOW+121, data,
                                 lambda c, p: session.output("CAPTURE_SLOT_MISSED"))
        return events
    monkeypatch.setattr(Journal, "history", append_after_read)
    r = build(db, question="integracion")
    assert calls == [1]
    assert r["research_snapshot_consistent"]
    cp = r["research_checkpoint"]
    assert cp["event_hash"] == prior[-1]["event_hash"]
    assert cp == r["operations"]["checkpoint"] == r["market_memory"]["report"]["checkpoint"]
    assert cp == r["performance"]["report"]["journal_checkpoint"]
    assert r["query"]["research_checkpoint"] == cp
    assert len(original(Journal(db))) == len(prior)+1


def test_no_financial_inputs_no_actual_profit(db):
    r = build(db, question="simulacion financiera")
    assert r["finance"]["status"] == "NOT_PROVIDED"
    assert r["actual_account_pnl"] is None
    assert r["query"]["status"] == "INSUFFICIENT_EVIDENCE"
    assert not r["new_order_authorized"] and not r["strategy_promotion_authorized"]


def test_missing_journal_fail_closed(tmp_path):
    path = tmp_path/"missing.sqlite"
    r = build(path, question="integracion")
    assert r["status"] == "STOP_AND_REVIEW"
    assert r["research_checkpoint"] is None
    assert r["performance"]["report"] is None
    assert not path.exists()


def test_bad_checkpoint_component_quarantined(db, monkeypatch):
    monkeypatch.setattr(core.performance, "from_verified_events",
                        lambda *args: {"journal_checkpoint": {}, "new_order_authorized": False,
                                       "resource_acquisition_authorized": False})
    r = build(db)
    assert r["performance"]["status"] == "CHECKPOINT_MISMATCH"
    assert r["performance"]["report"] is None
    assert r["status"] == "STOP_AND_REVIEW" and not r["research_snapshot_consistent"]


def test_blocked_session_never_promoted(db):
    session.step(db, 123, Path("unused"), clock=lambda: NOW,
                 collect=lambda *args: ("CONNECTOR_REJECTED", None))
    before = Journal(db).history()
    r = build(db)
    assert r["status"] == "STOP_AND_REVIEW"
    assert not r["automatic_recovery_authorized"] and not r["automatic_shutdown_authorized"]
    assert Journal(db).history() == before


def test_invalid_financial_inputs_not_replaced_by_estimates(db):
    r = build(db, financial_inputs=(b"bad",)*6)
    assert r["finance"]["status"] == "UNVERIFIED"
    assert r["finance"]["report"] is None
    assert r["status"] == "STOP_AND_REVIEW"


def test_financial_report_independent_and_summary_only(db, monkeypatch):
    def fake(*args):
        return {"scope": "EXPLORATORY_SIMULATION_ONLY", "actual_account_pnl": None,
                "new_order_authorized": False, "resource_acquisition_authorized": False,
                "review_flags": ["UNRESOLVED_EXPOSURE"], "input_hashes": {"ticks": "a"*64},
                "admitted_closed_results": {"unresolved_admitted": 1, "closed_balance_curve": []},
                "sampled_liquidation": {"samples": [], "unknown_samples": 1}}
    monkeypatch.setattr(core.finance, "report", fake)
    r = build(db, financial_inputs=(b"x",)*6, question="simulacion financiera")
    f = r["finance"]
    assert f["status"] == "AVAILABLE" and not f["linked_to_journal_checkpoint"]
    assert "samples" not in f["report"]["sampled_liquidation"]
    assert "FINANCE:UNRESOLVED_EXPOSURE" in r["review_flags"]
    assert r["query"]["evidence"] == f


def test_unrecognized_question_is_not_execution(db):
    r = build(db, question="abre una orden")
    assert r["query"]["status"] == "UNSUPPORTED_QUESTION"
    assert not r["query"]["new_order_authorized"]


def test_query_filter_requires_question(db):
    with pytest.raises(ValueError, match="question required"):
        build(db, symbol="BTCUSD")


def test_explanation_uses_same_checkpoint_and_explicit_symbol(db):
    r = build(db, question="explica hipotesis", event_id="missing", symbol="btcusd")
    assert r["query"]["status"] == "INSUFFICIENT_EVIDENCE"
    assert r["query"]["evidence"]["symbol"] == "BTCUSD"
    assert r["query"]["evidence"]["research_checkpoint"] == r["research_checkpoint"]


def test_authorization_in_component_is_rejected(db, monkeypatch):
    def prohibited(*args):
        return {"new_order_authorized": True, "resource_acquisition_authorized": False}
    monkeypatch.setattr(core.performance, "from_verified_events", prohibited)
    r = build(db)
    assert r["performance"]["status"] == "UNVERIFIED"
    assert r["status"] == "STOP_AND_REVIEW"
    assert not r["new_order_authorized"]

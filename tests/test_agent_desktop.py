"""Headless desktop presentation and read-only workflow regressions."""
import json
from pathlib import Path

import pytest

from scripts import agent_desktop as desktop
from scripts import agent_capture_session as session
from scripts import agent_system_health as health
from scripts.agent_memory import Journal

NOW = 1440010
CONFIG = json.loads((Path(__file__).resolve().parents[1] /
                     "config/research/agent_runtime.example.json").read_text(encoding="utf-8"))


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path/"research.sqlite"
    session.initialize(path, CONFIG, now=NOW-10, start=NOW, slots=2,
                       server="TEST", login=123, offset=0)
    monkeypatch.setattr(desktop.time, "time", lambda: NOW)
    monkeypatch.setattr(health, "probe", lambda path: {
        "platform": "test", "cpu_used_percent": 10.,
        "memory": health.capacity(100, 70), "journal_volume": health.capacity(10*1024**3, 8*1024**3),
        "pid_status": "NOT_REQUESTED", "process_identity_verified": False})
    return path


def test_desktop_snapshot_read_only_and_sections(db):
    before = Journal(db).history()
    snap = desktop.load_snapshot(db)
    assert snap.report["research_checkpoint"]["event_hash"] == before[-1]["event_hash"]
    sections = desktop.section_text(snap.report)
    assert set(sections) == {"Resumen", "Mercado", "Memoria", "Rendimiento", "Finanzas", "Diagnóstico"}
    assert "NO DISPONIBLE" in sections["Resumen"]
    assert "NOT_PROVIDED" in sections["Finanzas"]
    assert "No es P&L real" in sections["Finanzas"]
    assert Journal(db).history() == before


def test_desktop_query_pinned_even_after_append(db):
    snap = desktop.load_snapshot(db)
    session.step(db, 123, Path("unused"), clock=lambda: NOW+121)
    r = desktop.ask(snap, "integracion")
    assert r["research_checkpoint"] == snap.report["research_checkpoint"]
    assert len(Journal(db).history()) == len(snap.events)+1
    assert not r["new_order_authorized"]


def test_desktop_explanation_requires_explicit_evidence(db):
    snap = desktop.load_snapshot(db)
    r = desktop.ask(snap, "explica hipotesis", "missing", "btcusd")
    assert r["status"] == "INSUFFICIENT_EVIDENCE"
    assert r["research_checkpoint"] == snap.report["research_checkpoint"]


def test_export_is_exclusive_and_source_unchanged(db, tmp_path):
    snap = desktop.load_snapshot(db)
    before = Journal(db).history()
    r = desktop.ask(snap, "integracion")
    out = tmp_path/"new.json"
    desktop.export(snap, out, r)
    actual = json.loads(out.read_text(encoding="utf-8"))
    assert actual["query"]["research_checkpoint"] == actual["research_checkpoint"]
    with pytest.raises(FileExistsError):
        desktop.export(snap, out)
    with pytest.raises(ValueError, match="JSON"):
        desktop.export(snap, db)
    assert Journal(db).history() == before


def test_export_rejects_mismatched_query_before_creation(db, tmp_path):
    snap = desktop.load_snapshot(db)
    r = desktop.ask(snap, "integracion")
    r["research_checkpoint"] = {}
    out = tmp_path/"bad.json"
    with pytest.raises(ValueError, match="checkpoint"):
        desktop.export(snap, out, r)
    assert not out.exists()


def test_unknown_and_zero_not_conflated():
    assert desktop.percent(None) == "No disponible"
    assert desktop.percent(0) == "0.00%"
    assert desktop.number(None) == "No disponible"
    assert desktop.number(0) == "0.0000"


def test_missing_journal_not_created(tmp_path):
    path = tmp_path/"missing.sqlite"
    with pytest.raises(ValueError, match="existing"):
        desktop.load_snapshot(path)
    assert not path.exists()


def test_financial_input_selection_all_or_none(tmp_path, monkeypatch):
    paths = []
    for i in range(6):
        p = tmp_path/f"input-{i}"
        p.write_bytes(b"x")
        paths.append(p)
    assert desktop.financial_bytes(None) is None
    assert desktop.financial_bytes(paths) == (b"x",)*6
    with pytest.raises(ValueError, match="six"):
        desktop.financial_bytes(paths[:5])
    monkeypatch.setattr(desktop, "MAX_FINANCIAL_TOTAL", 5)
    with pytest.raises(ValueError, match="budget"):
        desktop.financial_bytes(paths)


def test_display_limits_are_explicit():
    result = desktop.lines_limited(list(range(105)), str)
    assert "5 registros adicionales" in result
    assert desktop.query_text({"answer": "test", "status": "OK", "evidence": "x"*30000}).endswith(
        "evidencia adicional disponible al exportar.")


def test_no_commands_from_query(db):
    snap = desktop.load_snapshot(db)
    r = desktop.ask(snap, "abre una orden")
    assert r["status"] == "UNSUPPORTED_QUESTION"
    assert not r["new_order_authorized"]

"""Evidence explanation regressions with synthetic closed-bar archives."""
import json
from pathlib import Path

import pytest

from scripts.agent_memory import Journal
from scripts.agent_perception import build_world, TIMEFRAMES
from scripts.agent_evidence_explanations import explain
from scripts.agent_conversational_query import query

NOW = 1440010
CONFIG = json.loads((Path(__file__).resolve().parents[1] /
                     "config/research/agent_runtime.example.json").read_text(encoding="utf-8"))


@pytest.fixture
def journal(tmp_path):
    j = Journal(tmp_path/"memory.sqlite")
    j.initialize(CONFIG, NOW-100)
    return j


def archive(j, ident, now, *, contrary=False, server="TEST", bad=False):
    series = []
    for tf, seconds in TIMEFRAMES.items():
        end = now//seconds*seconds
        bars = []
        for i in range(32):
            start = end-(32-i)*seconds
            close = 10000-start/900*.4
            opening = close-.2 if contrary and tf == "M15" and start == 1440900 else close+.2
            bars.append({"start": start, "end": start+seconds, "received_at": now,
                         "open": opening, "high": max(opening, close)+.1,
                         "low": min(opening, close)-.1, "close": close, "tick_volume": 100})
        series.append({"symbol": "BTCUSD", "timeframe": tf, "source": "MT5:"+server, "bars": bars})
    bundle = {"schema": 2, "clock_id": "UTC_UNIX_SECONDS", "series": series, "context": []}
    world = build_world(bundle, now)
    check = {"raw_tick_time": now-1, "host_utc": now, "corrected_tick_utc": now-1,
             "corrected_tick_age_seconds": 2 if bad else 1}
    manifest = {"source": "MT5", "server": server, "server_offset_seconds": 0,
                "captured_at": now, "status": "COMPLETE_DESCRIPTIVE_CAPTURE",
                "capture_errors": [], "missing_or_rejected_series": [], "new_order_authorized": False,
                "clock_check_before": check, "clock_check_after": check,
                "bundle_sha256": world["input_sha256"]}
    j.transact(ident, "CYCLE", now,
               {"perception": bundle, "capture_manifest": manifest, "original_report": world},
               lambda c, p: {"state": "RESEARCH", "action": "NO_TRADE",
                             "reason": "MARKET_OBSERVATION_ARCHIVED", "world_model": world,
                             "new_order_authorized": False, "resource_acquisition_authorized": False})


def run(j, now=NOW, ident="a"):
    return explain(j.path, ident, "BTCUSD", now)


def test_original_hypothesis_is_separate_from_future_result(journal):
    archive(journal, "a", NOW)
    first = run(journal)
    assert first["outcome"]["status"] == "PENDING"
    assert first["original"]["hypothesis"]["hypothesis"] == "CONTINUATION_DOWN"
    archive(journal, "later", NOW+1800)
    history = journal.history()
    second = run(journal, NOW+1800)
    assert second["original"] == first["original"]
    assert second["outcome"]["directional_hit"] is True
    assert second["outcome"]["selected_outcome_event"]["event_hash"] == history[-1]["event_hash"]
    assert second["research_checkpoint"]["seq"] == 3
    assert not second["new_order_authorized"] and not second["profitability_verified"]
    assert journal.history() == history


def test_contradictory_direction_is_not_hidden(journal):
    archive(journal, "a", NOW)
    archive(journal, "b", NOW+1800, contrary=True)
    r = run(journal, NOW+1800)
    assert r["outcome"]["status"] == "RESOLVED"
    assert r["outcome"]["directional_hit"] is False
    assert "contradijo" in r["answer"]


def test_conflicting_ohlc_includes_both_witnesses(journal):
    archive(journal, "a", NOW)
    archive(journal, "b", NOW+1800)
    archive(journal, "c", NOW+2700, contrary=True)
    r = run(journal, NOW+2700)
    o = r["outcome"]
    assert o["status"] == "CONFLICTING_OUTCOME"
    assert o["distinct_ohlc_count"] == 2 and o["directional_hit"] is None
    assert o["selected_outcome_event"] is None
    assert [x["event"]["event_id"] for x in o["candidate_rows"]] == ["b", "c"]


def test_other_source_not_used_and_duplicate_not_scored(journal):
    archive(journal, "a", NOW)
    archive(journal, "duplicate", NOW+1)
    archive(journal, "other", NOW+1800, server="OTHER")
    assert run(journal, NOW+1800)["outcome"]["candidate_count"] == 0
    assert run(journal, NOW+1800, "duplicate")["outcome"]["status"] == "DUPLICATE_EXCLUDED"


def test_invalid_archive_and_missing_event(journal):
    archive(journal, "a", NOW, bad=True)
    r = run(journal)
    assert r["status"] == "INSUFFICIENT_EVIDENCE" and r["original"] is None
    assert "clock evidence" in r["rejected_archive_reason"]
    assert run(journal, ident="missing")["rejected_archive_reason"] is None


def test_conversational_route_requires_explicit_scope(journal):
    archive(journal, "a", NOW)
    r = query(journal.path, "¿Explica la hipótesis?", NOW, symbol="btcusd", event_id="a")
    assert r == run(journal)
    with pytest.raises(ValueError, match="requires event id"):
        query(journal.path, "explica hipotesis", NOW, symbol="BTCUSD")
    with pytest.raises(ValueError, match="only for explanation"):
        query(journal.path, "estado", NOW, event_id="a")
    with pytest.raises(ValueError, match="future"):
        run(journal, NOW-1)


def test_selected_witness_at_same_checkpoint_despite_append(journal, monkeypatch):
    archive(journal, "a", NOW)
    original = Journal.history
    calls = []
    def history(self, checkpoint=None):
        events = original(self, checkpoint)
        calls.append(1)
        if len(calls) == 1:
            archive(journal, "later", NOW+1800)
        return events
    monkeypatch.setattr(Journal, "history", history)
    r = run(journal, NOW+1800)
    assert calls == [1]
    assert r["research_checkpoint"]["seq"] == 2
    assert r["outcome"]["status"] == "PENDING"


def test_dialogue_pins_context_and_explicit_refresh(journal):
    from scripts.agent_contextual_dialogue import Dialogue
    archive(journal, "a", NOW)
    session = Dialogue(journal.path, NOW)
    assert session.ask("¿Por qué?")["status"] == "CONTEXT_REQUIRED"
    selected = session.select("a", "btcusd")
    assert selected["status"] == "SELECTION_CONFIRMED"
    original = session.ask("¿Por qué?")["evidence"]
    archive(journal, "b", NOW+1800)
    pending = session.ask("¿Qué pasó después?")
    assert pending["evidence"]["status"] == "PENDING"
    assert pending["research_checkpoint"]["seq"] == 2
    refresh = session.refresh(NOW+1800)
    assert refresh["evidence"]["appended_events"] == 1
    assert session.ask("¿Por qué?")["evidence"] == original
    resolved = session.ask("¿Acertaste?")
    assert resolved["evidence"]["directional_hit"] is True
    assert resolved["research_checkpoint"]["seq"] == 3
    assert not resolved["new_order_authorized"]


def test_dialogue_context_scope_and_failed_selection(journal):
    from scripts.agent_contextual_dialogue import Dialogue
    archive(journal, "a", NOW)
    session = Dialogue(journal.path, NOW)
    session.select("a", "BTCUSD")
    assert session.ask("mercado")["evidence"]["symbol_filter"] == "BTCUSD"
    assert session.ask("estado")["evidence"]["symbol_filter"] is None
    assert session.select("missing", "BTCUSD")["selection"] is None
    assert session.ask("¿Por qué?")["status"] == "CONTEXT_REQUIRED"
    session.select("a", "BTCUSD")
    session.clear()
    assert session.ask("acertaste")["status"] == "CONTEXT_REQUIRED"


def test_dialogue_rejects_action_and_does_not_mutate(journal):
    from scripts.agent_contextual_dialogue import Dialogue
    archive(journal, "a", NOW)
    before = journal.history()
    session = Dialogue(journal.path, NOW)
    session.handle(":evento a BTCUSD", NOW)
    assert session.ask("compra BTCUSD")["status"] == "UNSUPPORTED_QUESTION"
    with pytest.raises(ValueError, match="unknown"):
        session.handle(":ejecutar", NOW)
    with pytest.raises(ValueError, match="regression"):
        session.refresh(NOW-1)
    assert session.ask("acertaste")["research_checkpoint"]["seq"] == 2
    assert journal.history() == before


def test_dialogue_response_is_not_mutable_internal_state(journal):
    from scripts.agent_contextual_dialogue import Dialogue
    archive(journal, "a", NOW)
    session = Dialogue(journal.path, NOW)
    r = session.select("a", "BTCUSD")
    r["selection"]["symbol"] = "GOLD"
    r["evidence"]["original"]["hypothesis"]["hypothesis"] = "INJECTED"
    follow = session.ask("por qué")
    assert follow["selection"]["symbol"] == "BTCUSD"
    assert follow["evidence"]["hypothesis"]["hypothesis"] == "CONTINUATION_DOWN"


def test_dialogue_refresh_rejects_replaced_journal(journal, tmp_path, monkeypatch):
    from scripts.agent_contextual_dialogue import Dialogue
    archive(journal, "a", NOW)
    session = Dialogue(journal.path, NOW)
    other = Journal(tmp_path/"different.sqlite")
    other.initialize(CONFIG, NOW-101)
    original = Journal.history
    def replaced(self, checkpoint=None):
        return original(other, checkpoint)
    monkeypatch.setattr(Journal, "history", replaced)
    with pytest.raises(ValueError, match="checkpoint"):
        session.refresh(NOW+1)
    assert session.ask("estado")["research_checkpoint"]["seq"] == 2


def test_dialogue_turn_limit(journal, monkeypatch):
    from scripts import agent_contextual_dialogue as dialogue
    monkeypatch.setattr(dialogue, "MAX_TURNS", 2)
    session = dialogue.Dialogue(journal.path, NOW)
    session.ask("estado")
    session.ask("memoria")
    with pytest.raises(ValueError, match="turn limit"):
        session.ask("estado")

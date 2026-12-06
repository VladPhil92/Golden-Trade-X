"""Integrated research runtime: persistence, integrity and stop precedence."""
import concurrent.futures
import copy
import json
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

from scripts.agent_memory import Journal, JournalError, strict_json
from scripts.agent_runtime import run_cycle, status, stop, summary, validate_config


def config():
    return {"schema": 1, "agent_id": "GTX-RESEARCH-01", "clock_id": "UTC_UNIX_SECONDS",
            "policy": {"max_drawdown_pct": 10, "caution_drawdown_pct": 5,
                       "min_runway_days": 15, "max_snapshot_age_seconds": 60,
                       "demo_authorized": False}}


def inputs():
    return {"schema": 1, "clock_id": "UTC_UNIX_SECONDS",
            "financial": {"currency": "USD", "period_days": 30, "initial_capital": 1000,
                          "equity": 1000, "net_trading_pnl": 100, "infrastructure_cost": 20,
                          "authorized_operating_reserve": 100, "high_water_equity": 1000,
                          "observed_at": 1000},
            "facts": [{"fact_id": "f1", "source": "synthetic", "symbol": "GOLD",
                       "published_at": 990, "received_at": 995, "expires_at": 1100,
                       "value": 2000, "unit": "USD"}],
            "candidates": [{"candidate_id": "c1", "strategy_id": "BREAKOUT", "symbol": "GOLD",
                            "direction": 1, "decision_at": 1000, "expires_at": 1080,
                            "evidence_id": "synthetic", "fact_ids": ["f1"],
                            "scenarios": [{"scenario_id": "gain", "probability": .6, "gross_r": 2},
                                          {"scenario_id": "loss", "probability": .4, "gross_r": -1}],
                            "expected_cost_r": .1, "uncertainty_penalty_r": .2,
                            "tail_penalty_r": .1}]}


@pytest.fixture
def journal(tmp_path):
    j = Journal(tmp_path / "agent.sqlite")
    j.initialize(config(), 1000)
    return j


def test_full_cycle_and_restart(journal):
    x = run_cycle(journal, "cycle-1", inputs(), 1010)
    out = x["event"]["output"]
    assert out["state"] == "RESEARCH" and out["action"] == "NO_TRADE"
    assert out["research_results"][0]["research_utility_r"] == pytest.approx(.4)
    assert out["financial_metrics"]["net_operating_profit"] == 80
    assert not out["new_order_authorized"] and not out["resource_acquisition_authorized"]
    reopened = Journal(journal.path)
    assert status(reopened)["event_count"] == 2
    assert reopened.history()[1]["input"] == inputs()


def test_idempotent_and_conflicting_event(journal):
    first = run_cycle(journal, "cycle-1", inputs(), 1010)
    second = run_cycle(journal, "cycle-1", inputs(), 1011)
    assert second["idempotent"] and second["historical_event"] == first["event"]
    bad = inputs()
    bad["financial"]["equity"] = 999
    with pytest.raises(JournalError, match="conflicting"):
        run_cycle(journal, "cycle-1", bad, 1012)
    assert status(journal)["event_count"] == 2


def test_stop_survives_restart_and_historical_replay(journal):
    run_cycle(journal, "cycle-1", inputs(), 1010)
    stop(journal, "stop-1", 1011)
    reopened = Journal(journal.path)
    result = run_cycle(reopened, "cycle-2", inputs(), 1012)["event"]["output"]
    assert result["state"] == "SHUTDOWN" and not result["research_results"]
    old = run_cycle(reopened, "cycle-1", inputs(), 1013)
    assert old["current_state"] == "SHUTDOWN" and old["idempotent"]
    assert not old["new_order_authorized"]


def test_emergency_and_clock_regression(journal):
    run_cycle(journal, "cycle-1", inputs(), 1010)
    with pytest.raises(JournalError, match="clock regression"):
        run_cycle(journal, "old", inputs(), 1009)
    event = stop(journal, "emergency", 1009, emergency=True)["event"]
    assert event["event_time"] == 1010 and event["output"]["requested_stop_time"] == 1009
    assert status(journal)["state"] == "EMERGENCY_STOP"
    stop(journal, "shutdown", 1011)
    assert status(journal)["state"] == "SHUTDOWN"


def test_protective_state_latched_and_stops_evaluation(journal):
    payload = inputs()
    payload["financial"]["equity"] = 900
    x = run_cycle(journal, "drawdown", payload, 1010)["event"]["output"]
    assert x["state"] == "CAPITAL_PRESERVATION" and not x["research_results"]
    assert run_cycle(journal, "recovered", inputs(), 1011)["current_state"] == "CAPITAL_PRESERVATION"


def test_stale_and_invalid_candidates(journal):
    x = run_cycle(journal, "stale", inputs(), 1100)["event"]["output"]
    assert x["reason"] == "INVALID_OR_STALE_EVIDENCE" and not x["research_results"]
    # New journal for independent candidate evaluation.
    j = Journal(journal.path.with_name("other.sqlite"))
    j.initialize(config(), 1000)
    payload = inputs()
    expired = copy.deepcopy(payload["candidates"][0])
    expired["candidate_id"] = "c2"
    expired["expires_at"] = 1005
    payload["candidates"].append(expired)
    x = run_cycle(j, "mixed", payload, 1010)["event"]["output"]
    assert len(x["research_results"]) == 1 and x["rejected"][0]["candidate_id"] == "c2"


def test_owner_policy_is_frozen_and_cannot_grant_demo(journal):
    payload = inputs()
    payload["policy"] = config()["policy"]
    with pytest.raises(ValueError, match="object fields"):
        run_cycle(journal, "override", payload, 1010)
    c = config()
    c["policy"]["demo_authorized"] = True
    with pytest.raises(ValueError, match="research-only"):
        validate_config(c)
    with pytest.raises(FileExistsError):
        journal.initialize(config(), 1010)
    assert status(journal)["event_count"] == 1


def test_integrity_checkpoint_and_tampering(journal):
    run_cycle(journal, "cycle-1", inputs(), 1010)
    cp = status(journal)["checkpoint"]
    assert status(journal, (cp["seq"], cp["event_hash"]))["event_count"] == 2
    with pytest.raises(JournalError, match="checkpoint"):
        status(journal, (3, "bad"))
    conn = sqlite3.connect(journal.path)
    try:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("DELETE FROM events WHERE seq=2")
        conn.rollback()
        conn.execute("DROP TRIGGER events_no_update")
        conn.execute("UPDATE events SET output_json=? WHERE seq=2",
                     (json.dumps(dict(journal.history()[1]["output"], reason="modified")),))
        conn.commit()
    finally:
        conn.close()
    with pytest.raises(JournalError, match="hash mismatch"):
        journal.history()


def test_duplicate_json_and_missing_db(tmp_path):
    with pytest.raises(JournalError, match="duplicate"):
        strict_json('{"schema":1,"schema":2}')
    with pytest.raises(JournalError, match="nonfinite"):
        strict_json('{"value":NaN}')
    path = Path(tmp_path / "missing.sqlite")
    with pytest.raises(sqlite3.OperationalError):
        Journal(path).history()
    assert not path.exists()


def test_concurrent_idempotency(journal):
    def invoke(_):
        return run_cycle(Journal(journal.path), "same", inputs(), 1010)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(invoke, range(2)))
    assert sorted(x["idempotent"] for x in outcomes) == [False, True]
    assert status(journal)["event_count"] == 2


def test_summary_does_not_report_synthetic_profit_as_performance(journal):
    run_cycle(journal, "cycle", inputs(), 1010)
    stop(journal, "stop", 1011)
    report = summary(journal)
    assert report["state"] == "SHUTDOWN"
    assert report["cycle_count"] == 1 and report["research_candidates_evaluated"] == 1
    assert report["scope"] == "RESEARCH_ONLY_NOT_BROKER_PERFORMANCE"
    assert report["last_cycle"]["event_id"] == "cycle"
    assert not report["new_order_authorized"]


def test_cli_end_to_end(tmp_path):
    db = tmp_path / "runtime.sqlite"
    config_file = tmp_path / "config.json"
    payload_file = tmp_path / "input.json"
    config_file.write_text(json.dumps(config()), encoding="utf-8")
    script = Path(__file__).resolve().parents[1] / "scripts" / "agent_runtime.py"

    def invoke(*args):
        result = subprocess.run([sys.executable, str(script), "--db", str(db), *args],
                                capture_output=True, text=True, check=True, timeout=20)
        return json.loads(result.stdout)

    invoke("init", "--config", str(config_file))
    now = int(time.time())
    payload = inputs()
    payload["financial"]["observed_at"] = now
    payload["facts"][0].update(published_at=now-20, received_at=now-10, expires_at=now+60)
    payload["candidates"][0].update(decision_at=now, expires_at=now+60)
    payload_file.write_text(json.dumps(payload), encoding="utf-8")
    result = invoke("cycle", "--event-id", "sample", "--input", str(payload_file))
    assert result["event"]["output"]["reason"] == "RESEARCH_EVALUATED"
    invoke("stop", "--event-id", "operator-stop")
    assert invoke("status")["state"] == "SHUTDOWN"
    assert invoke("summary")["research_candidates_evaluated"] == 1


def test_malformed_candidate_does_not_discard_valid_sibling(journal):
    payload = inputs()
    malformed = copy.deepcopy(payload["candidates"][0])
    malformed["candidate_id"] = "c2"
    malformed["scenarios"][0]["scenario_id"] = 42
    payload["candidates"].append(malformed)
    out = run_cycle(journal, "mixed-parse", payload, 1010)["event"]["output"]
    assert [r["candidate_id"] for r in out["research_results"]] == ["c1"]
    assert [r["candidate_id"] for r in out["rejected"]] == ["c2"]


def test_duplicate_raw_candidate_identity_rejects_batch(journal):
    payload = inputs()
    malformed = copy.deepcopy(payload["candidates"][0])
    malformed["scenarios"] = None
    payload["candidates"].append(malformed)
    out = run_cycle(journal, "duplicate-raw", payload, 1010)["event"]["output"]
    assert out["reason"] == "INVALID_COGNITION_INPUT"
    assert not out["research_results"]

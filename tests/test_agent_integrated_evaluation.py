"""Integrated synthetic diagnostics: no market or execution claim."""
import json

import pytest

from scripts import agent_integrated_evaluation as qrl
from scripts.strategy_shadow_replay import STRATEGIES, digest
from tests.test_agent_strategy_ensemble import dataset, SPLIT, DAY


def plan():
    start = SPLIT+DAY
    return {"schema": 1, "split_broker_epoch": SPLIT, "block_days": 1,
            "allocation": {"schema": 1, "profiles": [{"name": "CAPS",
                "symbol_caps_bps": {"BTCUSD": 50}, "strategy_caps_bps": dict.fromkeys(STRATEGIES, 50)}]},
            "stress_window": {"start": start, "end": start+3600},
            "stress": {"schema": 1, "capital": {"schema": 1, "risk_profiles_bps": [25, 50],
                "review_drawdown_bps": 20, "max_mark_age_seconds": 5},
                "shock": {"schema": 1, "shock_start": start+902, "shock_end": start+904}}}


def run(**kwargs):
    return qrl.report(*dataset(**kwargs)[:5], qrl.encoded(plan()))


def test_all_components_and_scope():
    r = run()
    assert set(r["component_reports"]) == {"statistical", "ensemble", "comparative", "allocation", "stress"}
    assert all(r["component_reports"].values())
    assert r["scope"]["holdout_projection"]["raw_observation_rows"] == 8
    assert r["scope"]["stress_projection"]["raw_observation_rows"] == 8
    assert r["scope"]["statistical_holdout_start"] == SPLIT+DAY
    assert r["component_reports"]["stress"]["simulation_cells"] == 64
    assert r["verdict"]["status"] == "INSUFFICIENT_EXPLORATORY_EVIDENCE"
    assert "SYNTHETIC_SOURCE_NOT_MARKET_EVIDENCE" in r["verdict"]["insufficient_evidence_flags"]
    assert not r["new_order_authorized"] and not r["verdict"]["promotion_gate_passed"]


def test_derived_hashes_and_reproducibility():
    r = run()
    assert r == run()
    assert r["input_hashes"]["observations"] == digest(dataset()[0])
    projection = r["scope"]["holdout_projection"]["derived_input_hashes"]
    assert projection["observations"] != r["input_hashes"]["observations"]
    assert r["component_reports"]["allocation"]["input_hashes"]["observations"] == projection["observations"]
    assert not r["derived_provenance_independently_attested"]


def test_adverse_flags_not_erased_by_insufficiency():
    r = run(holdout_exit=97)
    assert r["verdict"]["status"] == "INSUFFICIENT_EXPLORATORY_EVIDENCE"
    assert any("NEGATIVE_FINAL_INDEX_CHANGE" in f for f in r["verdict"]["adverse_diagnostic_flags"])


def test_empty_stress_window_not_zero_return():
    p = plan()
    start = SPLIT+DAY+7200
    p["stress_window"] = {"start": start, "end": start+900}
    p["stress"]["shock"] = {"schema": 1, "shock_start": start, "shock_end": start+10}
    r = qrl.report(*dataset()[:5], qrl.encoded(p))
    assert r["component_reports"]["stress"] is None
    assert "STRESS_WINDOW_UNAVAILABLE" in r["verdict"]["insufficient_evidence_flags"]


def test_invalid_plan_and_global_budget(monkeypatch):
    p = plan()
    p["stress_window"]["start"] = SPLIT
    with pytest.raises(ValueError, match="within holdout"):
        qrl.report(*dataset()[:5], qrl.encoded(p))
    monkeypatch.setattr(qrl, "MAX_GLOBAL_REPLAY_WORK", 1)
    with pytest.raises(ValueError, match="work budget"):
        run()


def test_original_manifest_tampering_rejected():
    obs, ticks, policy, provenance, limits, _ = dataset()
    with pytest.raises(ValueError, match="digest mismatch"):
        qrl.report(obs, ticks+b"\n", policy, provenance, limits, qrl.encoded(plan()))


def test_component_binding_and_authority_reject():
    component = dict(run()["component_reports"]["comparative"])
    expected = {"observations": component["input_hashes"]["observations"]}
    qrl.check_bindings(component, expected)
    with pytest.raises(ValueError, match="hash mismatch"):
        qrl.check_bindings(component, {"observations":"wrong"})
    component["new_order_authorized"] = True
    with pytest.raises(ValueError, match="authority"):
        qrl.check_bindings(component, expected)


def test_duplicate_plan_fields_rejected():
    p = json.dumps(plan())
    raw = p.replace('"schema": 1', '"schema": 1, "schema": 1', 1).encode()
    with pytest.raises(ValueError):
        qrl.report(*dataset()[:5], raw)

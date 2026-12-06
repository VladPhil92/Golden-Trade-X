"""Synthetic gross allocation, concentration and correlation regressions."""
import json

import pytest

from scripts import agent_portfolio_allocation as qrl
from scripts.agent_portfolio_risk import simulation
from scripts.strategy_shadow_replay import STRATEGIES, digest
from tests.test_agent_portfolio_risk import row, LIMITS, inputs
from tests.test_agent_dynamic_equity import P


def caps(symbols=("BTCUSD", "GOLD"), strategy_cap=50):
    return {"symbol_caps_bps": dict.fromkeys(symbols, 50),
            "strategy_caps_bps": dict.fromkeys(STRATEGIES, strategy_cap)}


def raw(x):
    return json.dumps(x).encode()


def test_strategy_cap_across_assets_and_backward_compatibility():
    rows = [row(), row(symbol="GOLD")]
    profile = {"symbol_caps_bps": {"BTCUSD":50, "GOLD":50}, "strategy_caps_bps": {STRATEGIES[0]:50}}
    a = simulation(rows, LIMITS)
    b = simulation(rows, LIMITS, allocation=profile)
    assert a["admitted"] == 2 and b["admitted"] == 1
    assert b["skipped_counts"] == {"ALLOCATION_STRATEGY_CAP":1}
    assert b["peak_reserved_bps"] == 50
    assert a == simulation(rows, LIMITS, allocation=None)


def test_symbol_cap_and_zero_disable():
    rows = [row(), row(symbol="GOLD")]
    profile = {"symbol_caps_bps": {"BTCUSD":0,"GOLD":50}, "strategy_caps_bps": {STRATEGIES[0]:100}}
    r = simulation(rows, LIMITS, allocation=profile)
    assert r["admitted"] == 1 and r["skipped_counts"] == {"ALLOCATION_SYMBOL_CAP":1}


def test_caps_cannot_exceed_base_or_omit_sleeves():
    rows = [row()]
    for p in ({"symbol_caps_bps":{"BTCUSD":51},"strategy_caps_bps":{STRATEGIES[0]:50}},
              {"symbol_caps_bps":{},"strategy_caps_bps":{STRATEGIES[0]:50}},
              {"symbol_caps_bps":{"BTCUSD":True},"strategy_caps_bps":{STRATEGIES[0]:50}}):
        with pytest.raises(ValueError, match="allocation caps"):
            simulation(rows, LIMITS, allocation=p)


def test_censored_reservation_and_concentration_reconcile():
    rows = [row(exit_at=None, net=None, status="CENSORED_END_OF_DATA"), row(symbol="GOLD")]
    r = simulation(rows, LIMITS)
    c = qrl.concentration(r, P, 50)
    assert c["aggregate"]["reserved_bps_hours"] == pytest.approx(50*(5000-1802+1)/3600)
    assert c["symbol"]["terminal_reserved_bps"] == {"BTCUSD":50,"GOLD":0}
    assert c["strategy"]["risk_time_hhi"] == pytest.approx(1)
    assert sum(c["symbol"]["risk_time_shares"].values()) == pytest.approx(1)
    assert r["final_reference_balance_index"] is None


def test_no_exposure_concentration_undefined():
    r = simulation([], LIMITS)
    c = qrl.concentration(r, P, 50)
    assert c["symbol"]["risk_time_hhi"] is None
    assert c["aggregate"]["reserved_bps_hours"] == 0


def test_full_report_and_no_automatic_allocation():
    obs, ticks, policy, provenance = inputs()
    p = {"schema":1,"profiles":[{"name":"DISABLED_BTC", **caps(("BTCUSD",))}]}
    p["profiles"][0]["symbol_caps_bps"]["BTCUSD"] = 0
    r = qrl.report(obs,ticks,policy,provenance,raw(LIMITS),raw(p))
    assert r["profiles"][0]["closed_results"]["admitted"] == 1
    b = r["profiles"][1]
    assert b["closed_results"]["admitted"] == 0
    assert b["closed_results"]["final_reference_balance_index"] is None
    assert b["comparison_vs_reference"]["reference_only_admissions"] == 1
    assert b["comparison_vs_reference"]["final_index_delta"] is None
    assert all(pair["pearson"] is None for pair in r["sleeve_dependence"])
    assert not r["correlation_risk_discount_authorized"] and not r["new_order_authorized"]
    assert r == qrl.report(obs,ticks,policy,provenance,raw(LIMITS),raw(p))


def test_provenance_and_work_budget(monkeypatch):
    obs,ticks,policy,provenance = inputs()
    p = raw({"schema":1,"profiles":[{"name":"TEST", **caps(("BTCUSD",))}]})
    with pytest.raises(ValueError, match="digest mismatch"):
        qrl.report(obs,ticks+b"\n",policy,provenance,raw(LIMITS),p)
    monkeypatch.setattr(qrl,"MAX_WORK",1)
    with pytest.raises(ValueError, match="work budget"):
        qrl.report(obs,ticks,policy,provenance,raw(LIMITS),p)


def test_pair_correlation_requires_evidence_and_nonconstant_series():
    from dataclasses import replace
    from scripts.strategy_shadow_replay import parse_observations
    obs = parse_observations(inputs()[0])[0]
    a, b = [next(o for o in obs if o.strategy == arm) for arm in STRATEGIES[:2]]
    observations, indexed = [], {}
    policy = replace(P, window_end=20*86400)
    for i in range(30):
        for o in (a,b):
            candidate = replace(o, decision=1800+i*86400//2, observed=1801+i*86400//2, direction=1)
            observations.append(candidate)
            indexed[candidate.identity] = {"status":"TARGET","net_r":float(i+1)}
    pairs = qrl.pair_diagnostics(observations,indexed,policy)
    assert pairs[0]["pearson"] == pytest.approx(1)
    for o in observations:
        if o.strategy == b.strategy:
            indexed[o.identity]["net_r"] = 1.
    assert qrl.pair_diagnostics(observations,indexed,policy)[0]["status"] == "ZERO_VARIANCE"


def test_allocation_caps_release_after_exit_not_before():
    profile = {"symbol_caps_bps":{"BTCUSD":50,"GOLD":50},"strategy_caps_bps":{STRATEGIES[0]:50}}
    first = row()
    second = row(symbol="GOLD",decision=2700,entry=2702000,exit_at=2703000)
    r = simulation([first,second], LIMITS, allocation=profile)
    assert r["admitted"] == r["closed"] == 2
    assert r["peak_reserved_bps"] == 50

"""Synthetic capital validation regressions on bound quote evidence."""
import copy

import pytest

from scripts import agent_capital_efficiency_validation as cap
from scripts import agent_scenario_intelligence as scenario
from scripts import agent_strategy_selection as selection
from scripts.agent_memory import Journal
from scripts.strategy_shadow_replay import parse_ticks
from tests.test_agent_semantic_memory import NOW, archive, payload
from tests.test_agent_strategy_ensemble import dataset, START
from tests.test_agent_strategy_selection import pin, plan_for


def config():
    return {"schema":1,"limits":{"risk_per_position_bps":50,"max_portfolio_risk_bps":100,
            "max_symbol_risk_bps":100,"max_concurrent_positions":2,"max_closed_drawdown_bps":500},
            "risk_profiles_bps":[25,50,100],"review_floor_index":90}


def fixture():
    obs,ticks,policy,provenance,*_ = dataset()
    source = {"server":"XM-DEMO","symbol":"BTCUSD","offset_seconds":0}
    p,groups,_ = selection.replay_inputs(obs,ticks,policy,provenance,{"source":source,"clock_id":"TEST"})
    ledger = []
    for t in (START,START+3600):
        group = groups[t]
        vals = {arm:selection.opportunity_value(o,outcome,p)[0] for arm,(o,outcome) in group.items()}
        vals[selection.ABSTAIN] = 0.
        ledger.append({"origin_event_hash":str(t),"decision_utc":t,
                       "conditional_arm":selection.STRATEGIES[0],"marginal_arm":selection.ABSTAIN,
                       "matched_net_r":vals,"directions":{**{a:o.direction for a,(o,_) in group.items()},
                                                           selection.ABSTAIN:0}})
    return ledger,groups,parse_ticks(ticks,"XM-DEMO")["BTCUSD"],p


def test_frozen_policy_capital_and_cash_reference():
    ledger,groups,ticks,p = fixture()
    before = copy.deepcopy(ledger)
    result = cap.comparisons(ledger,groups,ticks,p,0,config())
    assert ledger == before
    assert len(result["profiles"]) == 3
    for profile in result["profiles"]:
        assert set(profile["scenarios"]) == {"BASE",*cap.adv.STRESSES}
        for cell in profile["scenarios"].values():
            assert set(cell["policies"]) == set(cap.POLICIES)
            cash = cell["policies"][selection.ABSTAIN]
            assert cash["final_reference_balance_index"] == 100
            assert cash["known_no_signal_or_abstention"] == 2
            assert cash["index_points_per_reserved_percent_hour"] is None
            assert not cash["risk_of_ruin_estimated"]
        base = profile["scenarios"]["BASE"]["policies"]["CONDITIONAL_POLICY"]
        assert base["closed_results"]["admitted"] == 2
        expected = sum(r["matched_net_r"][r["conditional_arm"]] for r in ledger)*profile["risk_per_position_bps"]/100
        assert base["reference_index_change"] == pytest.approx(expected)
        assert base["exposure"]["reserved_bps_hours"] > 0
        assert base["daily_closed_diagnostics"]["days_with_closes"] == 1
        assert base["daily_closed_diagnostics"]["unannualized_sharpe_like_zero_rate"] is None


def test_incomplete_execution_is_not_zero():
    ledger,groups,ticks,p = fixture()
    indexed = cap.opportunity_rows(ledger,groups,ticks,p,0)["BASE"]
    row = indexed[ledger[0]["origin_event_hash"]][selection.STRATEGIES[0]]
    row = dict(row,status="CENSORED_END_OF_DATA",net_r=None,exit_ms=None,exit=None)
    indexed[ledger[0]["origin_event_hash"]][selection.STRATEGIES[0]] = row
    result = cap.case(ledger,indexed,"CONDITIONAL_POLICY",p,config()["limits"],90,0)
    assert result["final_reference_balance_index"] is None
    assert result["daily_closed_diagnostics"] is None
    assert result["unavailable_execution_count"] == 1
    assert result["closed_results"]["unresolved_admitted"] == 1
    assert result["observed_closed_balance_floor_breach"] is None
    assert result["exposure"]["reserved_bps_hours"] > 0


def test_binding_rejects_altered_returns_and_duplicate_origin():
    ledger,groups,ticks,p = fixture()
    bad = copy.deepcopy(ledger)
    bad[0]["matched_net_r"][selection.STRATEGIES[0]] += 1
    with pytest.raises(ValueError,match="binding mismatch"):
        cap.opportunity_rows(bad,groups,ticks,p,0)
    with pytest.raises(ValueError,match="duplicate"):
        cap.opportunity_rows(ledger+ledger[:1],groups,ticks,p,0)


def test_daily_calendar_and_recovery():
    start = 86400
    end = start+21*86400
    curve = [{"broker_time_msc":start*1000+1000,"closed_balance_index":98.},
             {"broker_time_msc":(start+2*86400)*1000,"closed_balance_index":101.}]
    d = cap.daily_closed(curve,start,end,0,True)
    assert d["utc_calendar_days"] == 21
    assert d["days_with_closes"] == 2
    assert d["mean_daily_initial_capital_return"] == pytest.approx(.01/21)
    assert d["unannualized_sharpe_like_zero_rate"] is not None
    assert d["unannualized_sortino_like_zero_target"] is not None
    assert cap.recovery(curve,start,end)["longest_completed_closed_underwater_seconds"] == 2*86400-1
    assert not cap.recovery(curve,start,end)["terminal_underwater"]


def test_plan_requires_explicit_bounded_risk():
    assert cap.plan(scenario.encoded(config())) == config()
    bad = config()
    bad["risk_profiles_bps"] = [25,100]
    with pytest.raises(ValueError,match="risk profile grid"):
        cap.plan(scenario.encoded(bad))
    bad = config()
    bad["risk_profiles_bps"] = [25,50,200]
    with pytest.raises(ValueError,match="nominal risk limits"):
        cap.plan(scenario.encoded(bad))


def test_pinned_insufficient_and_budget(tmp_path,monkeypatch):
    j = Journal(tmp_path/"memory.sqlite")
    j.initialize({"agent_id":"test"},NOW-100)
    archive(j,"a",payload(NOW,server="XM-DEMO"))
    train = pin(j)
    archive(j,"b",payload(NOW+4500,server="XM-DEMO"))
    archive(j,"c",payload(NOW+86400+9000,server="XM-DEMO"))
    raw = scenario.encoded(plan_for(j,train))
    inputs = dataset()[:4]
    before = j.history()
    result = cap.report(before,raw,*inputs,scenario.encoded(config()))
    assert result["status"] == "INSUFFICIENT_ECONOMIC_EVIDENCE"
    assert result["comparison"] is None
    assert not result["new_order_authorized"]
    assert not result["profitability_verified"]
    assert j.history() == before
    assert result == cap.report(before,raw,*inputs,scenario.encoded(config()))
    monkeypatch.setattr(cap,"MAX_WORK",1)
    with pytest.raises(ValueError,match="aggregate replay work"):
        cap.report(before,raw,*inputs,scenario.encoded(config()))

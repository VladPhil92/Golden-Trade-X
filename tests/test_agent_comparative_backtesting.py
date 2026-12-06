"""Controlled comparative replay with genuine synthetic shadow CSV inputs."""
import json

import pytest

from scripts import agent_comparative_backtesting as qrl
from scripts.strategy_shadow_replay import digest, parse_observations, ReplayPolicy
from tests.test_agent_cost_resilience import inputs
from tests.test_agent_portfolio_risk import LIMITS


def data():
    return (*inputs(), json.dumps(LIMITS).encode())


def test_six_arms_equal_policy_and_independent_risk():
    r = qrl.report(*data())
    assert [a["arm"] for a in r["arms"]] == list(qrl.ARMS)
    first = r["arms"][0]["independent_nominal_portfolio"]
    control = r["arms"][4]["independent_nominal_portfolio"]
    assert first["admitted"] == control["admitted"] == 1
    assert first["peak_reserved_bps"] == control["peak_reserved_bps"] == LIMITS["risk_per_position_bps"]
    assert r["arms"][1]["independent_nominal_portfolio"]["final_reference_balance_index"] is None
    assert not r["full_architecture_comparison_available"]
    assert not r["profitability_verified"] and not r["new_order_authorized"]


def test_abstention_zero_but_not_a_trade():
    r = qrl.report(*data())
    common = r["symbols"][0]
    assert common["all_arm_evaluable"] == 1
    arm = qrl.STRATEGIES[1]
    assert common["per_arm_mean_r_per_opportunity"][arm] == 0.
    assert common["common_rows"][0]["status"][arm] == "NO_SIGNAL"
    assert r["arms"][1]["isolated_trade_metrics"]["mean_net_r"] is None
    contrast = next(c for c in common["contrasts"] if c["arm_a"] == qrl.ARMS[0] and c["arm_b"] == arm)
    assert contrast["both_traded_resolved"] == 0
    assert contrast["mean_a_minus_b_r_both_traded"] is None
    assert contrast["mean_a_minus_b_r_per_opportunity"] > 0


def test_missing_execution_excluded_not_zero():
    obs, ticks, policy, provenance, limits = data()
    ticks = ticks.splitlines()[0]+b"\n"+ticks.splitlines()[1]+b"\n"
    p = json.loads(provenance)
    p["tick_sha256"] = digest(ticks)
    r = qrl.report(obs, ticks, policy, json.dumps(p).encode(), limits)
    common = r["symbols"][0]
    assert common["all_arm_evaluable"] == 0
    assert common["excluded_from_all_arm_comparison"] == 1
    assert all(v is None for v in common["per_arm_mean_r_per_opportunity"].values())
    assert r["arms"][0]["independent_nominal_portfolio"]["unresolved_admitted"] == 1
    assert r["arms"][0]["independent_nominal_portfolio"]["final_reference_balance_index"] is None


def test_outside_window_abstention_not_counted():
    obs, ticks, policy, provenance, _ = data()
    candidate = parse_observations(obs)[0][0]
    p = ReplayPolicy(**json.loads(policy))
    from dataclasses import replace
    p = replace(p, window_start=2000)
    assert qrl.opportunity_value(candidate, {"status": "OUTSIDE_WINDOW"}, p) == (
        None, "OUTSIDE_COMPARABLE_WINDOW")


def test_reproducible_hash_control_and_no_outcome_input():
    obs = parse_observations(data()[0])[0][0]
    assert qrl.control_direction(obs, qrl.CONTROLS[1]) in (-1, 1)
    assert qrl.report(*data()) == qrl.report(*data())


def test_tampered_provenance_and_limits_rejected():
    obs, ticks, policy, provenance, limits = data()
    with pytest.raises(ValueError, match="digest mismatch"):
        qrl.report(obs, ticks+b"\n", policy, provenance, limits)
    with pytest.raises(ValueError, match="positive integers"):
        qrl.report(obs, ticks, policy, provenance,
                   json.dumps(dict(LIMITS, risk_per_position_bps=True)).encode())


def test_work_budget_before_replay(monkeypatch):
    monkeypatch.setattr(qrl, "MAX_WORK", 1)
    with pytest.raises(ValueError, match="work budget"):
        qrl.report(*data())

"""Synthetic regression evidence, not market performance."""
import json

import pytest

from scripts import agent_joint_adversarial_capital as qrl
from scripts.agent_capital_efficiency import report as capital_report
from scripts.agent_joint_capital_stress import report as cost_report
from tests.test_agent_dynamic_equity import inputs


def plan(start=1807, end=1813):
    return {"schema": 1, "capital": {"schema": 1, "risk_profiles_bps": [10, 25, 50],
                                     "review_drawdown_bps": 20, "max_mark_age_seconds": 5},
            "shock": {"schema": 1, "shock_start": start, "shock_end": end}}


def raw(p):
    return json.dumps(p).encode()


def run(mode="normal", start=1807, end=1813):
    return qrl.report(*inputs(mode)[:5], raw(plan(start, end)))


def cell(r, scenario, profile=-1):
    return next(c for c in r["arms"][0]["profiles"][profile]["scenarios"]
                if c["scenario"] == scenario)


def meta(r, scenario):
    return next(c for c in r["scenario_metadata"] if c["scenario"] == scenario)


def test_grid_and_base_reconciliation_with_8b8():
    r = run()
    assert r["simulation_cells"] == 96 and r["scenario_count"] == 8
    reference = capital_report(*inputs()[:5], raw(plan()["capital"]))
    for i, arm in enumerate(r["arms"]):
        for j, profile in enumerate(arm["profiles"]):
            base = profile["scenarios"][0]
            assert len(profile["scenarios"]) == 8
            expected = reference["arms"][i]["profiles"][j]
            for key in ("closed_results", "sampled_liquidation", "exposure",
                        "comparison_vs_reference", "index_points_per_reserved_percent_hour"):
                assert base[key] == expected[key]
            assert base["comparison_vs_same_risk_base"]["matched_mean_delta_net_r"] == (
                0 if base["closed_results"]["closed"] else None)
    assert not r["new_order_authorized"] and not r["profitability_verified"]
    assert not r["full_quote_cost_factorial"]


def test_cost_cases_reconcile_with_8b9a():
    r = run()
    other = cost_report(*inputs()[:5], raw(plan()["capital"]))
    for i, arm in enumerate(r["arms"]):
        for j, profile in enumerate(arm["profiles"]):
            for k, name in enumerate(("BASE", "MODERATE_COST", "SEVERE_COST")):
                current = next(c for c in profile["scenarios"] if c["scenario"] == name)
                expected = other["arms"][i]["profiles"][j]["scenarios"][k]
                for key in ("closed_results", "sampled_liquidation", "comparison_vs_same_risk_base"):
                    assert current[key] == expected[key]


def test_outage_preserves_exposure_until_window_end():
    r = run()
    c = cell(r, "QUOTE_OUTAGE")
    assert c["closed_results"]["unresolved_admitted"] == 1
    assert c["closed_results"]["remaining_reserved_bps"] == 50
    assert c["closed_results"]["final_reference_balance_index"] is None
    assert c["sampled_liquidation"]["unknown_samples"] > 0
    assert c["exposure"]["reserved_bps_hours"] == pytest.approx(50*(5000-1802)/3600)
    assert c["index_points_per_reserved_percent_hour"] is None
    assert c["comparison_vs_same_risk_base"]["shared_closed"] == 0
    assert c["comparison_vs_same_risk_base"]["matched_mean_delta_net_r"] is None
    assert meta(r, "QUOTE_OUTAGE")["quote_changes"]["BTCUSD"]["removed"] == 2
    env = r["arms"][0]["profiles"][-1]["observed_adversarial_envelope"]
    assert env["lowest_final_index_across_all_scenarios"] is None
    assert not env["all_sampled_paths_complete"]


def test_spread_rejection_has_no_exposure():
    c = cell(run(start=1802, end=1803), "SPREAD_WIDEN_10X")
    assert c["closed_results"]["admitted"] == 0
    assert c["closed_results"]["final_reference_balance_index"] is None
    assert c["exposure"]["reserved_bps_hours"] == 0


def test_price_shock_and_cost_metadata():
    r = run()
    base = cell(r, "BASE")
    down = cell(r, "PRICE_DOWN_5PCT")
    assert base["closed_results"]["closed_metrics"]["mean_net_r"] > 0
    assert down["closed_results"]["closed_metrics"]["mean_net_r"] < 0
    assert down["comparison_vs_same_risk_base"]["matched_mean_delta_net_r"] < 0
    assert meta(r, "COMBINED_DOWN_COST")["policy"] == meta(r, "SEVERE_COST")["policy"]
    assert meta(r, "BASE")["transformed_unique_tick_sha256"] != meta(
        r, "PRICE_DOWN_5PCT")["transformed_unique_tick_sha256"]


def test_shock_without_quotes_is_disclosed_and_deterministic():
    r = run(start=1900, end=1901)
    assert r == run(start=1900, end=1901)
    assert meta(r, "QUOTE_OUTAGE")["quote_changes"]["BTCUSD"]["removed"] == 0
    assert meta(r, "BASE")["transformed_unique_tick_sha256"] == meta(
        r, "QUOTE_OUTAGE")["transformed_unique_tick_sha256"]


def test_no_signal_not_return():
    c = cell(run("none"), "BASE")
    assert c["closed_results"]["final_reference_balance_index"] is None
    assert c["exposure"]["reserved_bps_hours"] == 0


def test_provenance_tampering():
    obs, ticks, policy, provenance, limits, _ = inputs()
    with pytest.raises(ValueError, match="digest mismatch"):
        qrl.report(obs, ticks+b"\n", policy, provenance, limits, raw(plan()))


@pytest.mark.parametrize("budget", ["MAX_REPLAY_WORK", "MAX_MARK_WORK", "MAX_INDEX_WORK"])
def test_global_work_budgets(monkeypatch, budget):
    monkeypatch.setattr(qrl, budget, 1)
    with pytest.raises(ValueError, match="work budget"):
        run()


def test_invalid_nested_plan():
    p = plan()
    p["shock"]["shock_end"] = 5001
    with pytest.raises(ValueError, match="outside"):
        qrl.report(*inputs()[:5], raw(p))
    p = plan()
    p["capital"]["risk_profiles_bps"] = [10, 25]
    with pytest.raises(ValueError, match="reference"):
        qrl.report(*inputs()[:5], raw(p))

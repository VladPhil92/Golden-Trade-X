"""Joint cost/capital stress regression tests using synthetic evidence only."""
import json

import pytest

from scripts import agent_joint_capital_stress as qrl
from tests.test_agent_dynamic_equity import inputs, LIMITS, P

PLAN = {"schema": 1, "risk_profiles_bps": [10, 25, 50],
        "review_drawdown_bps": 20, "max_mark_age_seconds": 5}


def run(mode="normal"):
    return qrl.report(*inputs(mode)[:5], json.dumps(PLAN).encode())


def test_factorial_grid_and_same_risk_base():
    result = run()
    assert len(result["arms"]) == 4
    for arm in result["arms"]:
        assert [p["risk_per_position_bps"] for p in arm["profiles"]] == [10, 25, 50]
        for profile in arm["profiles"]:
            assert [c["scenario"] for c in profile["scenarios"]] == list(qrl.SCENARIOS)
    a = result["arms"][0]["profiles"][-1]["scenarios"][0]
    assert a["comparison_vs_same_risk_base"]["shared_closed"] == 1
    assert a["comparison_vs_same_risk_base"]["matched_mean_delta_net_r"] == 0
    assert a["comparison_vs_same_risk_base"]["final_index_delta"] == 0
    assert not result["new_order_authorized"] and not result["optimal_risk_selected"]


def test_base_nominal_scaling_and_cost_binding():
    low, _, high = run()["arms"][0]["profiles"]
    a, b = (p["scenarios"][0]["closed_results"] for p in (low, high))
    assert (a["final_reference_balance_index"]-100)*5 == pytest.approx(
        b["final_reference_balance_index"]-100)
    assert a["closed_metrics"]["mean_net_r"] == b["closed_metrics"]["mean_net_r"]
    assert run()["scenario_inputs"]["SEVERE"]["derived"]


def test_no_signal_is_not_zero_return():
    p = run("none")["arms"][0]["profiles"][0]
    assert all(c["closed_results"]["final_reference_balance_index"] is None for c in p["scenarios"])
    env = p["observed_cost_envelope"]
    assert env["scenarios_with_no_exposure"] == 3
    assert env["lowest_final_index_across_all_cost_cases"] is None
    assert env["max_observed_sampled_drawdown_bps_partial_allowed"] is None


@pytest.mark.parametrize("mode", ["gap", "censored"])
def test_unresolved_exposure_and_unknown_path(mode):
    p = run(mode)["arms"][0]["profiles"][-1]
    a = p["scenarios"][0]
    assert a["closed_results"]["remaining_reserved_bps"] == 50
    assert a["sampled_liquidation"]["unknown_samples"] > 0
    assert a["closed_results"]["final_reference_balance_index"] is None
    assert p["observed_cost_envelope"]["lowest_final_index_across_all_cost_cases"] is None


def test_sparse_marks_not_complete_path():
    p = run("sparse")["arms"][0]["profiles"][-1]
    assert p["scenarios"][0]["closed_results"]["final_reference_balance_index"] > 100
    assert not p["observed_cost_envelope"]["all_sampled_paths_complete"]


def test_invalid_plan_and_work_limit(monkeypatch):
    for profiles in ([50, 50], [50, 25], [10, 25], [True, 50], [25, 50, 100]):
        with pytest.raises(ValueError):
            qrl.validate_plan(dict(PLAN, risk_profiles_bps=profiles), LIMITS, P)
    monkeypatch.setattr(qrl, "MAX_MARK_WORK", 1)
    with pytest.raises(ValueError, match="work budget"):
        run()


def test_provenance_and_determinism():
    assert run() == run()
    obs, ticks, policy, provenance, limits, _ = inputs()
    with pytest.raises(ValueError, match="digest mismatch"):
        qrl.report(obs, ticks+b"\n", policy, provenance, limits, json.dumps(PLAN).encode())


def test_envelope_does_not_hide_missing_cell():
    cells = run()["arms"][0]["profiles"][-1]["scenarios"]
    cells[1]["closed_results"]["final_reference_balance_index"] = None
    cells[1]["sampled_liquidation"]["sampled_path_complete"] = False
    result = qrl.envelope(cells)
    assert not result["all_final_indices_available"]
    assert result["lowest_final_index_across_all_cost_cases"] is None
    assert not result["all_sampled_paths_complete"]


def test_global_tick_index_budget(monkeypatch):
    monkeypatch.setattr(qrl, "MAX_INDEX_WORK", 1)
    with pytest.raises(ValueError, match="indexing work budget"):
        run()

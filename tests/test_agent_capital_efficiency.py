"""Fixed nominal capital sensitivity on original synthetic replay evidence."""
import json

import pytest

from scripts import agent_capital_efficiency as qrl
from scripts.agent_portfolio_risk import simulation
from tests.test_agent_dynamic_equity import inputs, LIMITS, P
from tests.test_agent_portfolio_risk import row

PLAN = {"schema": 1, "risk_profiles_bps": [10, 25, 50],
        "review_drawdown_bps": 20, "max_mark_age_seconds": 5}


def run(mode="normal"):
    return qrl.report(*inputs(mode)[:5], json.dumps(PLAN).encode())


def test_fixed_risk_sensitivity_and_identical_r():
    result = run()
    profiles = result["arms"][0]["profiles"]
    assert [p["risk_per_position_bps"] for p in profiles] == [10, 25, 50]
    low, mid, high = profiles
    assert low["final_reference_index_change"]*5 == pytest.approx(high["final_reference_index_change"])
    assert mid["final_reference_index_change"]*2 == pytest.approx(high["final_reference_index_change"])
    assert low["comparison_vs_reference"]["shared_closed_admissions"] == 1
    assert low["closed_results"]["closed_metrics"]["mean_net_r"] == high["closed_results"]["closed_metrics"]["mean_net_r"]
    assert low["index_points_per_reserved_percent_hour"] == pytest.approx(
        high["index_points_per_reserved_percent_hour"])
    assert high["sampled_liquidation"]["max_observed_drawdown_bps"] > 20
    assert low["sampled_liquidation"]["max_observed_drawdown_bps"] < 20
    assert high["closed_results"]["max_closed_drawdown_bps"] == 0
    assert not result["optimal_risk_selected"] and not result["new_order_authorized"]


def test_no_exposure_has_no_return_or_efficiency():
    p = run("none")["arms"][0]["profiles"][0]
    assert p["final_reference_index_change"] is None
    assert p["index_points_per_reserved_percent_hour"] is None
    assert p["exposure"]["reserved_bps_hours"] == 0
    assert "NO_ADMITTED_EXPOSURE" in p["review_flags"]


@pytest.mark.parametrize("mode", ["gap", "censored"])
def test_unknown_position_preserves_reserved_risk(mode):
    p = run(mode)["arms"][0]["profiles"][-1]
    assert p["closed_results"]["remaining_reserved_bps"] == 50
    assert p["sampled_liquidation"]["unknown_samples"] > 0
    assert p["final_reference_index_change"] is None
    assert p["index_points_per_reserved_percent_hour"] is None
    assert p["exposure"]["reserved_bps_hours"] == pytest.approx(50*(5000-1802)/3600)


def test_sparse_marks_not_confused_with_unknown_final_balance():
    p = run("sparse")["arms"][0]["profiles"][-1]
    assert p["final_reference_index_change"] > 0
    assert not p["sampled_liquidation"]["sampled_path_complete"]
    assert "INCOMPLETE_SAMPLED_PATH" in p["review_flags"]


def test_batch_streak_and_same_timestamp_reservations():
    limits = dict(LIMITS, max_closed_drawdown_bps=10000)
    outcomes = [row(net=-1, status="STOP"),
                row(symbol="GOLD", net=2),
                row(decision=2700, entry=2702000, exit_at=2703000, net=-1, status="STOP"),
                row(decision=3600, entry=3602000, exit_at=3603000, net=-1, status="STOP")]
    sim = simulation(outcomes, limits)
    e = qrl.exposure(sim, P)
    assert e["close_batches"] == 3 and e["negative_close_batches"] == 2
    assert e["longest_negative_close_batch_run"] == 2
    assert e["reserved_bps_hours"] == pytest.approx(200/3600)
    assert e["exposed_window_fraction"] == pytest.approx(3/4000)


def test_invalid_profiles_and_budget(monkeypatch):
    for profiles in ([25, 25, 50], [50, 25], [10, 25], [25, 50, 100], [True, 50]):
        with pytest.raises(ValueError):
            qrl.validate_plan(dict(PLAN, risk_profiles_bps=profiles), LIMITS, P)
    monkeypatch.setattr(qrl, "MAX_MARK_WORK", 1)
    with pytest.raises(ValueError, match="mark work"):
        run()


def test_original_hash_and_determinism():
    assert run() == run()
    obs, ticks, policy, provenance, limits, _ = inputs()
    with pytest.raises(ValueError, match="digest mismatch"):
        qrl.report(obs, ticks+b"\n", policy, provenance, limits, json.dumps(PLAN).encode())


def test_global_tick_index_budget(monkeypatch):
    monkeypatch.setattr(qrl, "MAX_INDEX_WORK", 1)
    with pytest.raises(ValueError, match="indexing work budget"):
        run()

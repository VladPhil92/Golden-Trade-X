"""Deterministic capital stress tests with synthetic outcomes and quote replay."""
import csv
import io
import json

import pytest

from scripts.agent_capital_stress import (
    compare_scenarios, penalize, stress_report, validate_stress, STRESS_NAMES,
)
from scripts.agent_cost_resilience import SCENARIOS
from scripts.strategy_shadow_replay import OBS_HEADER, STRATEGIES, digest

LIMITS = dict(risk_per_position_bps=50, max_portfolio_risk_bps=100,
              max_symbol_risk_bps=50, max_concurrent_positions=3,
              max_closed_drawdown_bps=100)
STRESS = dict(cluster_start=1803, cluster_end=1804)


def row(decision=1800, entry=1802000, exit_at=1803000, net=0, status="TIME"):
    return {"identity": ["TEST", 1, 1, "BTCUSD", decision, STRATEGIES[0]],
            "entry_ms": entry, "exit_ms": exit_at, "net_r": net, "status": status}


def reports(rows):
    return {name: {"outcomes": rows} for name in SCENARIOS}


def test_cluster_half_open_and_no_mutation():
    original = [row(exit_at=1803000, net=1), row(exit_at=1803999, net=1),
                row(exit_at=1804000, net=1), row(exit_at=None, net=None,
                    status="CENSORED_END_OF_DATA")]
    result, count = penalize(original, 2, (1803, 1804))
    assert count == 2
    assert [r["net_r"] for r in result] == [-1, -1, 1, None]
    assert [r["net_r"] for r in original] == [1, 1, 1, None]
    assert [r["exit_ms"] for r in result] == [r["exit_ms"] for r in original]


def test_shock_changes_later_admission_without_using_future_result():
    rows = [row(), row(decision=2700, entry=2702000, exit_at=2703000, net=1)]
    result = compare_scenarios(reports(rows), LIMITS, STRESS)
    cases = {s["scenario"]: s for s in result["scenarios"]}
    assert tuple(cases) == STRESS_NAMES
    assert cases["BASE"]["simulation"]["admitted"] == 2
    shock = cases["SEVERE_CLUSTER_PENALTY"]
    assert shock["simulation"]["admitted"] == 1
    assert shock["simulation"]["circuit_breaker_latched"]
    assert shock["simulation"]["final_reference_balance_index"] == 99
    assert shock["shared_admissions_with_base"] == 1
    assert shock["base_only_admissions"] == 1
    assert shock["penalized_admitted_opportunities"] == 1
    assert result["lowest_final_reference_balance_index"] == 99
    assert result["circuit_breaker_scenarios"] == ["SEVERE_CLUSTER_PENALTY"]


def test_censored_scenario_makes_worst_final_unavailable():
    closed = row(net=1)
    unknown = row(exit_at=None, net=None, status="CENSORED_END_OF_DATA")
    r = reports([closed])
    r["SEVERE"] = {"outcomes": [unknown]}
    result = compare_scenarios(r, LIMITS, STRESS)
    assert result["status"] == "INCOMPLETE_CENSORED_STRESS"
    assert result["lowest_final_reference_balance_index"] is None
    assert result["scenarios"][-1]["final_index_delta_vs_base"] is None
    assert result["scenarios"][-1]["simulation"]["remaining_reserved_bps"] == 50


def test_mismatched_opportunity_identity_rejected():
    r = reports([row()])
    r["MODERATE"] = {"outcomes": []}
    with pytest.raises(ValueError, match="identities differ"):
        compare_scenarios(r, LIMITS, STRESS)


def test_stress_contract_validation():
    p = {"window_start": 1000, "window_end": 5000}
    assert validate_stress(STRESS, p) == STRESS
    for bad in ({"cluster_start": True, "cluster_end": 1804},
                {"cluster_start": 900, "cluster_end": 1804},
                {"cluster_start": 1804, "cluster_end": 1804},
                dict(STRESS, penalty=5)):
        with pytest.raises(ValueError):
            validate_stress(bad, p)
    with pytest.raises(ValueError, match="seven-day"):
        validate_stress({"cluster_start": 1000, "cluster_end": 1000+8*86400},
                        {"window_start": 1000, "window_end": 1000+9*86400})


def inputs():
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(OBS_HEADER)
    for i, strategy in enumerate(STRATEGIES):
        writer.writerow([1, "TEST", 1, 1, "BTCUSD", 15, 1800, 1801, 900, strategy,
                         int(i == 0), 1, 1, "RESEARCH_CANDIDATE" if i == 0 else "NO_SIGNAL",
                         100, 1, 102, 98, 100, 99, 100, 100.01, 1801])
    obs = buf.getvalue().encode()
    ticks = b"Server,Symbol,TimeMsc,Bid,Ask\nTEST,BTCUSD,1802000,100,100.01\nTEST,BTCUSD,1803000,103.5,103.51\n"
    policy = json.dumps(dict(window_start=1000, window_end=5000, sl_atr=2, tp_atr=3,
                             hold_seconds=60, entry_timeout_seconds=5, max_tick_gap_seconds=60,
                             max_spread_bps=6, slippage_bps_per_side=1,
                             commission_bps_roundtrip=2, financing_bps_roundtrip=0)).encode()
    provenance = json.dumps(dict(schema=1, source_type="synthetic", server="TEST",
                                  clock_id="TEST", git_sha="a"*40, preset_sha256="b"*64,
                                  observation_sha256=digest(obs), tick_sha256=digest(ticks),
                                  policy_sha256=digest(policy))).encode()
    return obs, ticks, policy, provenance, json.dumps(LIMITS).encode(), json.dumps(STRESS).encode()


def test_integrated_replay_and_provenance():
    args = inputs()
    result = stress_report(*args)
    cases = {s["scenario"]: s for s in result["comparison"]["scenarios"]}
    severe = cases["SEVERE"]["simulation"]["final_reference_balance_index"]
    assert cases["SEVERE_EXIT_PENALTY"]["simulation"]["final_reference_balance_index"] == pytest.approx(severe-.25)
    assert cases["SEVERE_CLUSTER_PENALTY"]["simulation"]["final_reference_balance_index"] == pytest.approx(severe-1)
    assert result["stress_sha256"] == digest(args[-1])
    assert not result["new_order_authorized"] and not result["profitability_verified"]
    assert not result["scenario_probabilities_estimated"]
    with pytest.raises(ValueError, match="digest mismatch"):
        stress_report(args[0], args[1]+b"\n", *args[2:])


def test_no_closed_exposure_is_not_resilience_evidence():
    r = row(entry=None, exit_at=None, net=None, status="NOT_ELIGIBLE")
    result = compare_scenarios(reports([r]), LIMITS, STRESS)
    assert result["status"] == "NO_CLOSED_EXPOSURE"
    assert not result["any_closed_exposure"]
    assert result["lowest_final_reference_balance_index"] is None
    assert result["all_final_indices_available"]

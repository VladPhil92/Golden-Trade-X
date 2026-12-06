"""Counterfactual quote stresses and conservative accounting with synthetic inputs."""
import json

import pytest

from scripts import agent_adversarial_market as qrl
from scripts.strategy_shadow_replay import Tick, ReplayPolicy, digest
from tests.test_agent_comparative_backtesting import data


def plan(start=1802, end=1804):
    return {"schema": 1, "shock_start": start, "shock_end": end}


def run(start=1802, end=1804):
    return qrl.report(*data(), json.dumps(plan(start, end)).encode())


def case(report, name):
    return next(c for c in report["scenarios"] if c["scenario"] == name)


def test_spread_widening_preserves_mid_and_timestamp():
    ticks = [Tick(1801999, 100, 101), Tick(1802000, 100, 101), Tick(1804000, 100, 101)]
    result, counts = qrl.transform(ticks, "SPREAD_WIDEN_10X", plan())
    assert result == [ticks[0], Tick(1802000, 95.5, 105.5), ticks[2]]
    assert counts["changed"] == counts["in_window"] == 1
    assert ticks[1].bid == 100


def test_price_shocks_and_half_open_outage():
    ticks = [Tick(1802000, 100, 101), Tick(1804000, 100, 101)]
    down, _ = qrl.transform(ticks, "PRICE_DOWN_5PCT", plan())
    up, _ = qrl.transform(ticks, "PRICE_UP_5PCT", plan())
    assert down[0].bid == pytest.approx(95)
    assert up[0].ask == pytest.approx(106.05)
    remaining, count = qrl.transform(ticks, "QUOTE_OUTAGE", plan())
    assert remaining == [ticks[1]] and count["removed"] == 1


def test_spread_rejection_is_not_zero_return():
    report = run()
    base = case(report, "BASE")["arms"][0]
    wide = case(report, "SPREAD_WIDEN_10X")["arms"][0]
    assert base["nominal_portfolio"]["closed"] == 1
    assert wide["isolated_status_counts"] == {"SPREAD_REJECTED": 1}
    assert wide["nominal_portfolio"]["final_reference_balance_index"] is None
    segment = next(s for s in case(report, "SPREAD_WIDEN_10X")["matched_segments_vs_base"]
                   if s["strategy"] == qrl.STRATEGIES[0])
    assert segment["base_resolved_now_unresolved"] == 1
    assert segment["matched_mean_delta_r"] is None


def test_down_shock_after_entry_changes_target_into_stop():
    obs, ticks, policy, provenance, limits = data()
    ticks = ticks.replace(b"103.5,103.51", b"103.1,103.11")
    prov = json.loads(provenance)
    prov["tick_sha256"] = digest(ticks)
    risk = dict(json.loads(limits), max_closed_drawdown_bps=50)
    report = qrl.report(obs, ticks, policy, json.dumps(prov).encode(),
                        json.dumps(risk).encode(), json.dumps(plan(1803, 1804)).encode())
    base = case(report, "BASE")["arms"][0]
    down = case(report, "PRICE_DOWN_5PCT")["arms"][0]
    assert base["isolated_status_counts"] == {"TARGET": 1}
    assert down["isolated_status_counts"] == {"STOP": 1}
    assert down["isolated_metrics"]["mean_net_r"] < 0
    assert down["nominal_portfolio"]["circuit_breaker_latched"]


def test_outage_after_entry_keeps_risk_reserved():
    report = run(1803, 1804)
    sim = case(report, "QUOTE_OUTAGE")["arms"][0]["nominal_portfolio"]
    assert sim["unresolved_admitted"] == 1 and sim["remaining_reserved_bps"] > 0
    assert sim["final_reference_balance_index"] is None
    assert report["arm_stress_summary"][0]["lowest_final_reference_balance_index"] is None


def test_no_affected_quotes_is_explicit_and_reproducible():
    report = run(1900, 1901)
    assert report == run(1900, 1901)
    base = case(report, "BASE")
    other = case(report, "PRICE_UP_5PCT")
    assert other["quote_changes"]["BTCUSD"]["in_window"] == 0
    assert base["transformed_unique_tick_sha256"] == other["transformed_unique_tick_sha256"]
    assert not report["official_oos"] and not report["profitability_verified"]
    assert not report["new_order_authorized"]


def test_invalid_geometry_and_plan():
    with pytest.raises(ValueError, match="geometry"):
        qrl.transform([Tick(1802000, 1, 100)], "SPREAD_WIDEN_10X", plan())
    policy = ReplayPolicy(**json.loads(data()[2]))
    with pytest.raises(ValueError, match="outside"):
        qrl.validate_plan(plan(999, 1800), policy)
    with pytest.raises(ValueError, match="integers"):
        qrl.validate_plan(dict(plan(), schema=True), policy)


def test_original_provenance_and_work_bound(monkeypatch):
    obs, ticks, policy, provenance, limits = data()
    with pytest.raises(ValueError, match="digest mismatch"):
        qrl.report(obs, ticks+b"\n", policy, provenance, limits, json.dumps(plan()).encode())
    monkeypatch.setattr(qrl, "MAX_WORK", 1)
    with pytest.raises(ValueError, match="work budget"):
        run()

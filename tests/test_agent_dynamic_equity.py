"""Synthetic sampled valuation tests; no live broker data."""
import csv
import io
import json
from dataclasses import asdict, replace

import pytest

from scripts.agent_dynamic_equity import equity_report, liquidation_r, sampled_path
from scripts.agent_portfolio_risk import simulation
from scripts.strategy_shadow_replay import OBS_HEADER, STRATEGIES, Tick, digest, parse_observations, ReplayPolicy, replay

LIMITS = dict(risk_per_position_bps=50, max_portfolio_risk_bps=100,
              max_symbol_risk_bps=50, max_concurrent_positions=3,
              max_closed_drawdown_bps=100)
P = ReplayPolicy(1000, 5000, 2, 3, 60, 5, 60, 6, 1, 2, 0)


def inputs(mode="normal"):
    f = io.StringIO()
    writer = csv.writer(f)
    writer.writerow(OBS_HEADER)
    for i, strategy in enumerate(STRATEGIES):
        writer.writerow([1, "XM-DEMO", 1, 1, "BTCUSD", 15, 1800, 1801, 900, strategy,
                         int(i == 0 and mode != "none"), 1, 1,
                         "RESEARCH_CANDIDATE" if i == 0 and mode != "none" else "NO_SIGNAL",
                         100, 1, 102, 98, 100, 99, 100, 100.01, 1801])
    obs = f.getvalue().encode()
    rows = ["XM-DEMO,BTCUSD,1802000,100,100.01",
            "XM-DEMO,BTCUSD,1807000,99,99.01"]
    if mode == "gap":
        rows.append("XM-DEMO,BTCUSD,1900000,103.5,103.51")
    elif mode == "sparse":
        rows.append("XM-DEMO,BTCUSD,1822000,103.5,103.51")
    elif mode != "censored":
        rows.append("XM-DEMO,BTCUSD,1812000,103.5,103.51")
    ticks = ("Server,Symbol,TimeMsc,Bid,Ask\n"+"\n".join(rows)+"\n").encode()
    policy = json.dumps(P.__dict__).encode()
    provenance = json.dumps(dict(schema=1, source_type="synthetic", server="XM-DEMO",
                                  clock_id="TEST", git_sha="a"*40, preset_sha256="b"*64,
                                  observation_sha256=digest(obs), tick_sha256=digest(ticks),
                                  policy_sha256=digest(policy))).encode()
    return obs, ticks, policy, provenance, json.dumps(LIMITS).encode(), b'{"review_drawdown_bps":20}'


def test_open_loss_detected_before_profitable_close():
    result = equity_report(*inputs())
    path = result["path"]
    assert path["status"] == "DESCRIPTIVE_SAMPLED_PATH"
    assert path["sampled_path_complete"]
    assert path["first_observed_threshold_breach_ms"] == 1807000
    assert path["max_observed_drawdown_bps"] > 20
    assert result["admission"]["max_closed_drawdown_bps"] == 0
    assert path["final_reference_index"] > 100
    assert not result["equity_based_admission_enabled"]
    assert not result["new_order_authorized"]
    assert path["samples"][-1]["liquidation_value_index"] == path["final_reference_index"]


@pytest.mark.parametrize("mode", ["gap", "censored"])
def test_unknown_quotes_do_not_fabricate_equity(mode):
    result = equity_report(*inputs(mode))
    path = result["path"]
    assert path["status"] == "INCOMPLETE_SAMPLED_PATH"
    assert path["unknown_samples"] > 0
    assert path["samples"][-1]["liquidation_value_index"] is None
    assert path["final_reference_index"] is None
    assert result["admission"]["remaining_reserved_bps"] == 50
    if mode == "gap":
        assert any("POST_ENTRY_QUOTE_GAP" in s["issues"] for s in path["samples"])


def test_no_exposure_and_hash_validation():
    assert equity_report(*inputs("none"))["path"]["status"] == "NO_ADMITTED_EXPOSURE"
    a = inputs()
    with pytest.raises(ValueError, match="digest mismatch"):
        equity_report(a[0], a[1]+b"\n", *a[2:])


def test_cost_formula_long_and_short():
    o = next(o for o in parse_observations(inputs()[0])[0] if o.direction)
    t = Tick(1807000, 99, 99.01)
    assert liquidation_r(o, 100, t, P) == pytest.approx((99*.9999-100-.02)/2)
    assert liquidation_r(replace(o, direction=-1), 100, t, P) == pytest.approx(
        (100-99.01*1.0001-.02)/2)


def test_cross_symbol_asof_does_not_use_future_quote():
    o = next(o for o in parse_observations(inputs()[0])[0] if o.direction)
    b = replace(o, symbol="GOLD")
    tick_data = {"BTCUSD": [Tick(1802000, 100, 100.01), Tick(1807000, 99, 99.01),
                            Tick(1812000, 103, 103.01)],
                 "GOLD": [Tick(1803000, 100, 100.01), Tick(1808000, 110, 110.01),
                          Tick(1813000, 110, 110.01)]}
    rows = []
    for x in (o, b):
        seq = tick_data[x.symbol]
        rows.append({"identity": list(x.identity), **asdict(replay(x, seq, [q.time_ms for q in seq], P))})
    admission = simulation(rows, LIMITS)
    path = sampled_path([o, b], tick_data, rows, admission, P, LIMITS, 20)
    s = next(x for x in path["samples"] if x["time_msc"] == 1807000)
    expected = 100+.5*(liquidation_r(o, rows[0]["entry"], tick_data["BTCUSD"][1], P)
                        +liquidation_r(b, rows[1]["entry"], tick_data["GOLD"][0], P))
    assert s["liquidation_value_index"] == pytest.approx(expected)


def test_invalid_review_threshold():
    with pytest.raises(ValueError, match="threshold"):
        equity_report(*inputs()[:-1], b'{"review_drawdown_bps":true}')


def test_mark_freshness_independent_of_replay_gap():
    args = inputs("sparse")
    report = equity_report(*args)
    assert report["admission"]["closed"] == 1
    assert report["max_mark_age_seconds"] == 5
    assert report["path"]["unknown_samples"] > 0
    assert not report["path"]["sampled_path_complete"]
    assert report["path"]["final_reference_index"] > 100
    relaxed = equity_report(*args[:-1], b'{"review_drawdown_bps":20,"max_mark_age_seconds":30}')
    assert relaxed["path"]["sampled_path_complete"]
    assert relaxed["admission"] == report["admission"]


@pytest.mark.parametrize("value", [True, None, 0, 61, 1.5])
def test_invalid_mark_age(value):
    policy = json.dumps({"review_drawdown_bps": 20, "max_mark_age_seconds": value}).encode()
    with pytest.raises(ValueError, match="mark age"):
        equity_report(*inputs()[:-1], policy)


@pytest.mark.parametrize("field", ["entry", "exit", "net_r"])
def test_individual_outcome_reconciliation(field):
    o = next(o for o in parse_observations(inputs()[0])[0] if o.direction)
    seq = [Tick(1802000, 100, 100.01), Tick(1812000, 103.5, 103.51)]
    row = {"identity": list(o.identity), **asdict(replay(o, seq, [q.time_ms for q in seq], P))}
    row[field] += .1
    rows = [row]
    with pytest.raises(ValueError, match="reconciliation failed"):
        sampled_path([o], {"BTCUSD": seq}, rows, simulation(rows, LIMITS), P, LIMITS, 20)


def test_financial_report_reuses_actual_replay_and_separates_drawdowns():
    from scripts.agent_financial_reporting import report
    args = inputs()
    r = report(*args)
    a, s = r["admitted_closed_results"], r["sampled_liquidation"]
    original = equity_report(*args)
    assert a["closed"] == 1 and a["closed_metrics"]["wins"] == 1
    assert a["closed_metrics"]["profit_factor_r"] is None
    assert a["closed_metrics"]["profit_factor_status"] == "NO_LOSSES_OBSERVED"
    assert a["max_closed_drawdown_bps"] == 0
    assert s["max_observed_drawdown_bps"] > 20
    assert a["final_reference_balance_index"] == pytest.approx(s["final_reference_index"])
    assert a["closed_metrics"]["mean_net_r"] == pytest.approx(
        next(x["net_r"] for x in original["admission"]["audit"] if x["event"] == "CLOSED_SIMULATION"))
    assert r["cost_assumptions"]["net_r_already_includes_modeled_costs"]
    assert r["input_hashes"]["ticks"] == digest(args[1])
    assert r["actual_account_pnl"] is None and not r["new_order_authorized"]


@pytest.mark.parametrize("mode", ["gap", "censored"])
def test_financial_report_preserves_unresolved_exposure(mode):
    from scripts.agent_financial_reporting import report
    r = report(*inputs(mode))
    a = r["admitted_closed_results"]
    assert a["unresolved_admitted"] == 1 and a["remaining_reserved_bps"] == 50
    assert a["final_reference_balance_index"] is None
    assert a["closed_metrics"]["mean_net_r"] is None
    assert "UNRESOLVED_EXPOSURE" in r["review_flags"]
    assert r["sampled_liquidation"]["unknown_samples"] > 0


def test_financial_report_no_signal_not_profit():
    from scripts.agent_financial_reporting import report
    r = report(*inputs("none"))
    a = r["admitted_closed_results"]
    assert a["admitted"] == 0 and a["closed_metrics"]["sum_net_r"] is None
    assert a["final_reference_balance_index"] is None
    assert a["max_closed_drawdown_bps"] is None
    assert "NO_ADMITTED_EXPOSURE" in r["review_flags"]


def test_financial_distribution_flats_and_undefined_ratio():
    from scripts.agent_financial_reporting import distribution
    m = distribution([2, -1, 0, -1])
    assert m["mean_net_r"] == 0 and m["profit_factor_r"] == 1
    assert m["realized_payoff_ratio"] == 2 and m["flats"] == 1
    assert m["median_net_r"] == -.5
    assert distribution([])["profit_factor_status"] == "NO_RESOLVED_OUTCOMES"
    with pytest.raises(ValueError, match="net R"):
        distribution([float("nan")])


def test_financial_report_invalid_provenance_rejected():
    from scripts.agent_financial_reporting import report
    args = inputs()
    with pytest.raises(ValueError, match="digest mismatch"):
        report(args[0], args[1]+b"\n", *args[2:])


def test_financial_report_simultaneous_exit_accounting():
    from scripts.agent_financial_reporting import summarize_admission
    first = ["XM", 1, 1, "BTCUSD", 1800, STRATEGIES[0]]
    second = ["XM", 1, 1, "GOLD", 1800, STRATEGIES[0]]
    rows = [{"identity": first, "entry_ms": 1802000, "exit_ms": 1812000,
             "status": "TARGET", "net_r": 2.},
            {"identity": second, "entry_ms": 1802000, "exit_ms": 1812000,
             "status": "STOP", "net_r": -2.}]
    r = summarize_admission(simulation(rows, LIMITS), LIMITS)
    assert r["closed"] == 2 and len(r["closed_balance_curve"]) == 1
    assert r["closed_balance_curve"][0]["closed_positions"] == 2
    assert r["max_closed_drawdown_bps"] == 0
    assert r["final_reference_balance_index"] == 100.


def test_financial_report_detects_inconsistent_audit():
    from scripts.agent_financial_reporting import summarize_admission
    original = equity_report(*inputs())
    admission = original["admission"]
    closing = next(a for a in admission["audit"] if a["event"] == "CLOSED_SIMULATION")
    closing["reference_balance_change"] += 1
    with pytest.raises(ValueError, match="reconciliation"):
        summarize_admission(admission, LIMITS)

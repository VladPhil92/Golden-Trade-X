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

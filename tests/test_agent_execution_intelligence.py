"""Synthetic sizing and execution drills; no broker connection."""
import copy

import pytest

from scripts import agent_execution_intelligence as ex
from scripts import agent_risk_reservation as risk
from scripts import agent_scenario_intelligence as scenario


def request():
    return {"schema": 1, "source_type": "SYNTHETIC",
            "account": {"equity_cents": 1000000, "free_margin_cents": 500000},
            "contract": {"symbol": "BTCUSD", "tick_value_cents_per_unit": 2,
                         "margin_cents_per_unit": 1000, "roundtrip_cost_cents_per_unit": 5,
                         "min_units": 5, "max_units": 100, "step_units": 5},
            "intent": {"intent_id": "test-intent", "symbol": "BTCUSD", "side": "BUY",
                       "requested_units": 20, "entry_ticks": 1000, "stop_ticks": 950,
                       "adverse_gap_ticks": 10},
            "risk_config": {"model": risk.VERSION, "scope_id": "synthetic",
                            "limits": {"risk_per_position_bps": 50, "max_symbol_risk_bps": 50,
                                       "max_portfolio_risk_bps": 100, "max_concurrent_positions": 2}}}


def run(obj):
    return ex.report(scenario.encoded(obj))


def test_integer_sizing_and_all_drills():
    obj = request()
    before = copy.deepcopy(obj)
    result = run(obj)
    s = result["sizing"]
    assert s["loss_cents_under_declared_gap"] == 2500
    assert s["nominal_risk_bps_rounded_up"] == 25
    assert s["standalone_margin_cents"] == 20000
    assert s["max_grid_units_under_declared_model"] == 40
    assert s["sizing_recommendation"] is None
    rows = {x["drill"]: x for x in result["drills"]}
    assert set(rows) == set(ex.DRILLS)
    assert rows["FULL_FILL"]["reconciliation"]["status"] == "OBSERVED_FIELDS_CONSISTENT"
    assert rows["PARTIAL_FILL"]["final_intent"]["filled_units"] == 10
    assert rows["PARTIAL_FILL"]["reconciliation"]["status"] == "REVIEW_REQUIRED"
    assert rows["UNKNOWN_RECEIPT"]["final_intent"]["status"] == "UNKNOWN"
    assert rows["REJECTED"]["final_intent"]["status"] == "REJECTED"
    for name in ex.DRILLS[:-1]:
        assert rows[name]["retained_nominal_bps"] == 25
        assert not rows[name]["retry_authorized"]
        assert not rows[name]["reconciliation"]["reservation_release_authorized"]
    halted = rows["HALT_BEFORE_ATTEMPT"]
    assert halted["retained_nominal_bps"] == 0
    assert halted["final_intent"]["attempt_count"] == 0
    assert all(x["halted"] for x in rows.values())
    assert not result["new_order_authorized"]
    assert not result["execution_authorized"]
    assert not result["actual_order_sent"]
    assert obj == before
    assert result == run(obj)
    digest = result.pop("report_sha256")
    assert digest == scenario.sha(result)


def test_risk_and_margin_rejection_no_drills():
    obj = request()
    obj["intent"]["requested_units"] = 45
    obj["account"]["free_margin_cents"] = 10000
    result = run(obj)
    assert result["status"] == "SYNTHETIC_INPUT_REJECTED"
    assert result["drills"] == []
    assert set(result["sizing"]["flags"]) == {"SYNTHETIC_POSITION_RISK_EXCEEDED",
                                              "SYNTHETIC_FREE_MARGIN_EXCEEDED"}
    assert result["sizing"]["max_grid_units_under_declared_model"] == 10


def test_round_up_and_sell_geometry():
    obj = request()
    obj["intent"].update(side="SELL", stop_ticks=1051)
    assert run(obj)["sizing"]["nominal_risk_bps_rounded_up"] == 26


@pytest.mark.parametrize("field,value", [("requested_units", 21), ("requested_units", True),
    ("stop_ticks", 1000), ("adverse_gap_ticks", -1), ("side", "LONG")])
def test_invalid_proposal(field, value):
    obj = request()
    obj["intent"][field] = value
    with pytest.raises(ValueError):
        run(obj)


def test_single_step_partial_not_applicable():
    obj = request()
    obj["intent"]["requested_units"] = 5
    row = next(r for r in run(obj)["drills"] if r["drill"] == "PARTIAL_FILL")
    assert row["status"] == "NOT_APPLICABLE_SINGLE_STEP_VOLUME"
    assert row["reconciliation"] is None


def test_live_source_rejected():
    obj = request()
    obj["source_type"] = "DEMO"
    with pytest.raises(ValueError, match="synthetic rehearsal only"):
        run(obj)


def test_exclusive_cli(tmp_path, monkeypatch):
    req = tmp_path / "request.json"
    req.write_bytes(scenario.encoded(request()))
    out = tmp_path / "report.json"
    monkeypatch.setattr("sys.argv", ["execution", "--request", str(req), "--output", str(out)])
    ex.main()
    before = out.read_bytes()
    with pytest.raises(SystemExit) as err:
        ex.main()
    assert err.value.code == 2
    assert out.read_bytes() == before

"""Synthetic strategy research: exact matching, frozen utility and no authority."""
import copy
import json

import pytest

from scripts import agent_strategy_selection as selection
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from tests.test_agent_probabilistic_intelligence import synthetic_rows
from tests.test_agent_semantic_memory import NOW, archive, payload
from tests.test_agent_strategy_ensemble import dataset, START


def plan_for(j, train):
    last = j.history()[-1]
    return {"schema": 1, "source": {"server": "XM-DEMO", "symbol": "BTCUSD", "offset_seconds": 0},
            "clock_id": "TEST", "training_checkpoint": train,
            "evaluation_checkpoint": {"seq": last["seq"], "event_hash": last["event_hash"]}}


def pin(j):
    last = j.history()[-1]
    return {"seq": last["seq"], "event_hash": last["event_hash"]}


def test_real_replay_bridge_and_no_trade_is_zero():
    obs, ticks, policy, provenance, *_ = dataset()
    plan = {"source": {"server": "XM-DEMO", "symbol": "BTCUSD", "offset_seconds": 0}, "clock_id": "TEST"}
    p, groups, _ = selection.replay_inputs(obs, ticks, policy, provenance, plan)
    row = {"status": "RESOLVED", "decision_at": START-1, "label": scenario.OUTCOMES[0],
           "contract": {"horizon": {"start_utc": START, "end_utc": START+3600},
                        "momentum_direction": "UP", "alignment": "ALIGNED_UP"}}
    result = selection.match({"rows": [row], "cutoff": START+3600}, groups, p, 0)
    assert result["matched"] == 1
    assert result["rows"][0]["values"][selection.ABSTAIN] == 0
    assert result["rows"][0]["values"][selection.STRATEGIES[0]] > 0
    assert result["rows"][0]["values"][selection.STRATEGIES[-1]] < 0
    assert selection.match({"rows": [row], "cutoff": START+3600}, groups, p, -900)["matched"] == 0


def test_unresolved_or_missing_evidence_not_zero():
    obs, ticks, policy, provenance, *_ = dataset()
    plan = {"source": {"server": "XM-DEMO", "symbol": "BTCUSD", "offset_seconds": 0}, "clock_id": "TEST"}
    p, groups, _ = selection.replay_inputs(obs, ticks, policy, provenance, plan)
    row = {"status": "UNRESOLVED", "decision_at": START-1,
           "contract": {"horizon": {"start_utc": START, "end_utc": START+3600}}}
    result = selection.match({"rows": [row], "cutoff": START+3600}, groups, p, 0)
    assert result["matched"] == 0
    assert result["exclusions"] == {"UNRESOLVED_SCENARIO": 1}
    row["status"] = "RESOLVED"
    result = selection.match({"rows": [row], "cutoff": START+10}, groups, p, 0)
    assert result["exclusions"] == {"REPLAY_OUTSIDE_SCENARIO_OR_PREFIX": 1}


def matched_training():
    rows = []
    for origin in synthetic_rows(200):
        label = origin["label"]
        values = {a: (2. if label in scenario.OUTCOMES[:2] else -1.) for a in selection.STRATEGIES}
        values[selection.STRATEGIES[1]] = .2
        rows.append({"origin": origin, "label": label, "values": values,
                     "statuses": dict.fromkeys(selection.STRATEGIES, "RESOLVED_TRADE")})
    return {"rows": rows, "coverage": 1.}


def test_frozen_payoffs_and_causal_selection():
    train = matched_training()
    fitted = prob.fit([r["origin"] for r in train["rows"]])
    table = selection.payoff_fit(train)
    assert table["status"] == "FROZEN_PAYOFF_TABLE"
    arm, scores = selection.choose("UP:ALIGNED_UP", fitted, table)
    assert arm in selection.STRATEGIES
    assert scores[selection.ABSTAIN] == 0.
    assert selection.choose("UP:ALIGNED_UP", fitted, table) == (arm, scores)
    bad = copy.deepcopy(table)
    for entries in bad["payoffs"].values():
        for e in entries.values():
            e["mean_net_r"] = -1.
    assert selection.choose("UP:ALIGNED_UP", fitted, bad)[0] == selection.ABSTAIN


def test_training_coverage_and_trade_floor():
    train = matched_training()
    train["coverage"] = .79
    assert selection.payoff_fit(train)["status"] == "INSUFFICIENT_MATCHED_TRAINING"
    train["coverage"] = 1.
    for row in train["rows"]:
        row["statuses"] = dict.fromkeys(selection.STRATEGIES, "NO_SIGNAL")
    assert selection.payoff_fit(train)["payoffs"] == {}


def test_drawdown_is_closed_cumulative_r_not_account_equity():
    result = selection.path_metrics([2., -1., -2., 4.])
    assert result["sum_net_r"] == 3.
    assert result["max_closed_cumulative_drawdown_r"] == 3.
    assert result["mean_net_r"] == .75


def test_end_to_end_insufficient_and_exact_input_hashes(tmp_path):
    j = Journal(tmp_path / "memory.sqlite")
    j.initialize({"agent_id": "test"}, NOW-100)
    archive(j, "a", payload(NOW, server="XM-DEMO"))
    archive(j, "b", payload(NOW+4500, server="XM-DEMO"))
    train = pin(j)
    archive(j, "c", payload(NOW+86400+9000, server="XM-DEMO"))
    plan = scenario.encoded(plan_for(j, train))
    obs, ticks, policy, provenance, *_ = dataset()
    before = j.history()
    result = selection.report(before, plan, obs, ticks, policy, provenance)
    assert result["status"] == "INSUFFICIENT_EVIDENCE"
    assert result["holdout_metrics"] is None
    assert result["strategy_selected"] is None
    assert result["synthetic_source"]
    assert result["input_hashes"]["plan"] == selection.digest(plan)
    assert not result["new_order_authorized"]
    assert not result["profitability_verified"]
    assert j.history() == before
    assert result == selection.report(before, plan, obs, ticks, policy, provenance)


def test_clock_identity_and_provenance_rejected():
    obs, ticks, policy, provenance, *_ = dataset()
    plan = {"source": {"server": "XM-DEMO", "symbol": "BTCUSD", "offset_seconds": 0}, "clock_id": "WRONG"}
    with pytest.raises(ValueError, match="clock identity"):
        selection.replay_inputs(obs, ticks, policy, provenance, plan)
    plan["clock_id"] = "TEST"
    with pytest.raises(ValueError, match="digest mismatch"):
        selection.replay_inputs(obs, ticks+b"\n", policy, provenance, plan)
    bad = json.loads(provenance)
    bad["source_type"] = "strategy_tester"
    with pytest.raises(ValueError, match="DEMO or synthetic"):
        selection.replay_inputs(obs, ticks, policy, json.dumps(bad).encode(), plan)

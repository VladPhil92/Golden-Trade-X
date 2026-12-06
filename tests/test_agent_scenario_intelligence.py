"""Synthetic scenario contract and outcome-partition regressions."""
import copy

import pytest

from scripts import agent_intelligence_orchestrator as orch
from scripts import agent_scenario_intelligence as scenarios
from scripts.agent_memory import Journal
from tests.test_agent_dynamic_world import update_payload
from tests.test_agent_evidence_gateway import req
from tests.test_agent_intelligence_orchestrator import assumption_data
from tests.test_agent_semantic_memory import NOW, archive, payload


@pytest.fixture
def journal(tmp_path):
    j = Journal(tmp_path / "memory.sqlite")
    j.initialize({"agent_id": "test"}, NOW-100)
    return j


def cycle(j):
    return orch.run(j.path, req(j), scenarios=True)


def contract(j):
    return cycle(j)["stages"][-1]["result"]["symbols"][0]


def bars_for(row, closes):
    start = row["horizon"]["start_utc"]
    return [{"start": start+i*900, "end": start+(i+1)*900,
             "received_at": start+(i+1)*900, "open": c,
             "high": c+.1, "low": c-.1, "close": c, "tick_volume": 1}
            for i, c in enumerate(closes)]


def test_scenarios_are_unweighted_falsifiable_and_bound(journal):
    archive(journal, "a", payload(NOW))
    result = cycle(journal)
    assert result["metadata_plan"]["prerequisite_order"] == ["perception", "dynamic_world", "scenario_intelligence"]
    assert [s["stage"] for s in result["stages"]] == result["metadata_plan"]["prerequisite_order"]
    stage = result["stages"][-1]["result"]
    row = stage["symbols"][0]
    assert row["status"] == "SCENARIO_CONTRACT_AVAILABLE"
    assert row["horizon"]["start_utc"] > NOW
    assert row["horizon"]["end_utc"] - row["horizon"]["start_utc"] == 3600
    assert [s["id"] for s in row["primary_scenarios"]] == list(scenarios.OUTCOMES)
    assert row["primary_scenarios"][0]["description"] == "REVERSAL"
    assert row["primary_scenarios"][1]["description"] == "CONTINUATION"
    assert all(s["probability"] is None for s in row["primary_scenarios"] + row["orthogonal_scenarios"])
    assert stage["dynamic_state_sha256"] == scenarios.sha(result["stages"][-2]["result"])
    assert result["trace"][-1]["result_sha256"] == orch.sha(orch.encoded(stage))
    assert stage["strategy_selected"] is None
    assert all(result[key] is False for key in orch.AUTHORITY)
    digest = stage.pop("scenario_sha256")
    assert digest == scenarios.sha(stage)


@pytest.mark.parametrize("pattern,expected", [
    (["mid", "mid", "mid", "above"], "UP_BREAKOUT"),
    (["mid", "mid", "mid", "below"], "DOWN_BREAKOUT"),
    (["above", "mid", "below", "mid"], "FAILED_BREAKOUT"),
    (["lower", "upper", "mid", "lower"], "INSIDE_RANGE"),
])
def test_exclusive_complete_path_partition(journal, pattern, expected):
    archive(journal, "a", payload(NOW))
    row = contract(journal)
    low, high = row["levels"]["lower"], row["levels"]["upper"]
    values = {"mid": (low+high)/2, "lower": low, "upper": high, "above": high+1, "below": low-1}
    bars = bars_for(row, [values[k] for k in pattern])
    result = scenarios.classify_complete_path(row, bars, row["horizon"]["end_utc"])
    assert result["primary_outcome"] == expected
    assert not result["source_provenance_verified"]
    assert not result["economic_outcome_verified"]


def test_volatility_expansion_can_overlap_inside_range(journal):
    archive(journal, "a", payload(NOW))
    row = contract(journal)
    low, high = row["levels"]["lower"], row["levels"]["upper"]
    bars = bars_for(row, [(low+high)/2]*4)
    bars[0]["high"] = high+1
    bars[0]["low"] = low-1
    label = scenarios.classify_complete_path(row, bars, row["horizon"]["end_utc"])
    assert label["primary_outcome"] == "INSIDE_RANGE"
    assert label["volatility_expansion"] is True


def test_no_labels_for_incomplete_or_future_path(journal):
    archive(journal, "a", payload(NOW))
    row = contract(journal)
    bars = bars_for(row, [row["levels"]["anchor_close"]]*4)
    end = row["horizon"]["end_utc"]
    with pytest.raises(ValueError, match="complete exact"):
        scenarios.classify_complete_path(row, bars[:-1], end)
    with pytest.raises(ValueError, match="complete exact"):
        scenarios.classify_complete_path(row, bars, end-1)
    bars[1]["start"] += 900
    bars[1]["end"] += 900
    bars[1]["received_at"] += 900
    with pytest.raises(ValueError, match="noncontiguous"):
        scenarios.classify_complete_path(row, bars, end)


def test_gap_blocks_scenario_contract_not_entire_cycle(journal):
    data = payload(NOW)
    for bar in data["perception"]["series"][0]["bars"][:-8]:
        bar["start"] -= 900
        bar["end"] -= 900
    archive(journal, "a", update_payload(data))
    row = contract(journal)
    assert row["status"] == "INSUFFICIENT_CONTIGUOUS_EVIDENCE"
    assert row["primary_scenarios"] == []
    assert row["levels"] is None


def test_future_appends_do_not_change_scenarios(journal):
    archive(journal, "a", payload(NOW))
    raw = req(journal)
    before = orch.run(journal.path, raw, scenarios=True)
    archive(journal, "later", payload(NOW+1800))
    assert before == orch.run(journal.path, raw, scenarios=True)


def test_state_binding_and_authority_rejection(journal):
    archive(journal, "a", payload(NOW))
    result = cycle(journal)
    state = copy.deepcopy(result["stages"][-2]["result"])
    state["evidence_sha256"] = "0"*64
    with pytest.raises(ValueError, match="state evidence mismatch"):
        scenarios.from_dynamic_state(result["evidence"], state)
    state = copy.deepcopy(result["stages"][-2]["result"])
    state["new_order_authorized"] = True
    with pytest.raises(ValueError, match="authority"):
        scenarios.from_dynamic_state(result["evidence"], state)


def test_scenario_optional_with_existing_cognition(journal):
    archive(journal, "a", payload(NOW))
    raw = req(journal)
    result = orch.run(journal.path, raw, orch.encoded(assumption_data()), scenarios=True)
    assert [s["stage"] for s in result["stages"]] == [
        "perception", "cognition", "dynamic_world", "scenario_intelligence"]
    assert result["stages"][-1]["result"]["probabilities"] is None
    assert "scenario_intelligence" in result["source_fingerprints"]
    with pytest.raises(ValueError, match="explicit research switches"):
        orch.run(journal.path, raw, scenarios=1)

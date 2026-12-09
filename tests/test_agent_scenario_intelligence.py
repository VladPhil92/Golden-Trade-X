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


def native_horizon_inputs(extra_sessions=False):
    from scripts import agent_timeframe_registry as tf
    from tests.test_agent_daily_session_calendar import fixture, inputs, DAY, START

    p, c = fixture()
    if extra_sessions:
        c["sessions"].extend([
            {"start_utc": START+8*DAY, "end_utc": START+9*DAY},
            {"start_utc": START+10*DAY, "end_utc": START+11*DAY},
        ])
        c["coverage_end_utc"] = START+12*DAY
    # A nonzero phase is deliberately used for every fixed frame.
    for row in p["frames"][:-1]:
        row["phase_seconds"] = row["nominal_seconds"]//2
    raw, profile_raw, pin = inputs(p, c)
    return (profile_raw, pin, raw, tf.digest(raw)), c


@pytest.mark.parametrize("name,seconds", [
    ("M1", 60), ("M5", 300), ("M15", 900), ("M30", 1800),
    ("H1", 3600), ("H4", 14400),
])
def test_native_fixed_horizon_strict_next_boundary(name, seconds):
    from tests.test_agent_daily_session_calendar import START

    args, _ = native_horizon_inputs()
    phase = seconds//2
    decision = START + phase
    for now in (decision-1, decision, decision+1):
        r = scenarios.plan_native_horizon(*args, name, now)
        expected = decision if now < decision else decision+seconds
        assert r["status"] == "HORIZON_AVAILABLE"
        assert r["horizon_start_utc"] == expected > now
        assert r["horizon_end_utc"] == expected+4*seconds
        assert r["intervals"] == [
            {"start_utc": expected+i*seconds, "end_utc": expected+(i+1)*seconds}
            for i in range(4)]
        assert r == scenarios.plan_native_horizon(*args, name, now)
        assert not r["label_available"] and not r["new_order_authorized"]


def test_native_daily_horizon_uses_four_declared_future_sessions():
    from tests.test_agent_daily_session_calendar import START
    from scripts import agent_timeframe_registry as tf

    args, c = native_horizon_inputs(extra_sessions=True)
    r = scenarios.plan_native_horizon(*args, "D1", START)
    assert r["status"] == "HORIZON_AVAILABLE"
    assert r["intervals"] == c["sessions"][1:5]
    assert r["phase_seconds"] is None
    assert r["horizon_start_utc"] == c["sessions"][1]["start_utc"]
    assert r["horizon_end_utc"] == c["sessions"][4]["end_utc"]
    assert r["intervals"][0]["end_utc"]-r["intervals"][0]["start_utc"] == 25*3600
    assert r["intervals"][1]["start_utc"] > r["intervals"][0]["end_utc"]
    assert r["horizon_sha256"] == tf.digest(tf.encoded(
        {k:v for k,v in r.items() if k != "horizon_sha256"}))
    assert not r["calendar_completeness_verified"]
    assert not r["historical_artifact_availability_verified"]


def test_native_horizon_does_not_invent_missing_sessions_or_extend_coverage():
    from tests.test_agent_daily_session_calendar import START

    args, c = native_horizon_inputs()
    for frame, decision, status in (
        ("D1", START, "INSUFFICIENT_DECLARED_SESSIONS"),
        ("M1", c["coverage_end_utc"]-1, "HORIZON_OUTSIDE_DECLARED_COVERAGE"),
        ("H4", c["coverage_end_utc"], "DECISION_OUTSIDE_DECLARED_COVERAGE"),
        ("D1", START-1, "DECISION_OUTSIDE_DECLARED_COVERAGE"),
    ):
        r = scenarios.plan_native_horizon(*args, frame, decision)
        assert r["status"] == status
        assert r["intervals"] == []
        assert r["horizon_start_utc"] is r["horizon_end_utc"] is None
        assert not r["training_authorized"]


def test_native_horizon_rejects_pins_and_future_declaration():
    from scripts import agent_timeframe_registry as tf
    from tests.test_agent_daily_session_calendar import fixture, inputs, START

    args, _ = native_horizon_inputs()
    pr, pin, raw, cpin = args
    for bad in ((pr+b" ", pin, raw, cpin),
                (pr, pin, raw+b" ", cpin),
                (pr, pin, raw, "d"*64)):
        with pytest.raises(ValueError):
            scenarios.plan_native_horizon(*bad, "M1", START)
    with pytest.raises(ValueError):
        scenarios.plan_native_horizon(*args, "M2", START)
    p, c = fixture()
    c["declared_at_utc"] = START+1
    raw, pr, pin = inputs(p, c)
    with pytest.raises(ValueError, match="calendar declared after decision"):
        scenarios.plan_native_horizon(pr, pin, raw, tf.digest(raw), "D1", START)

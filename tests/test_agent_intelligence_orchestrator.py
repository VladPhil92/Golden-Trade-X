"""Static intelligence cycle regression tests using synthetic archives only."""
import json

import pytest

from scripts import agent_intelligence_orchestrator as orch
from scripts.agent_memory import Journal
from scripts.agent_runtime import stop
from tests.test_agent_evidence_gateway import req
from tests.test_agent_semantic_memory import NOW, archive, payload


@pytest.fixture
def journal(tmp_path):
    j = Journal(tmp_path / "memory.sqlite")
    j.initialize({"agent_id": "test"}, NOW-100)
    archive(j, "a", payload(NOW))
    return j


def assumption_data():
    return {"schema": 1, "candidates": [
        {"id": "long_case", "symbol": "BTCUSD", "strategy": "trend", "direction": 1,
         "scenarios": [{"id": "gain", "probability": .6, "gross_r": 2},
                       {"id": "loss", "probability": .4, "gross_r": -1}],
         "cost_r": .1, "uncertainty_r": .2, "tail_r": .1},
        {"id": "short_case", "symbol": "BTCUSD", "strategy": "reversal", "direction": -1,
         "scenarios": [{"id": "gain", "probability": .4, "gross_r": 1},
                       {"id": "loss", "probability": .6, "gross_r": -1}],
         "cost_r": .1, "uncertainty_r": .1, "tail_r": .1},
    ]}


def test_perception_only_never_calls_cognition(journal, monkeypatch):
    def forbidden(*args):
        pytest.fail("unexpected cognition invocation")
    monkeypatch.setattr(orch, "cognition", forbidden)
    r = orch.run(journal.path, req(journal))
    assert r["metadata_plan"]["prerequisite_order"] == ["perception"]
    assert [s["stage"] for s in r["stages"]] == ["perception"]
    assert r["strategy_selected"] is None
    assert all(r[key] is False for key in orch.AUTHORITY)


def test_cognition_supplied_assumptions_and_hash_trace(journal):
    raw = orch.encoded(assumption_data())
    request = req(journal)
    before = journal.history()
    r = orch.run(journal.path, request, raw)
    assert r == orch.run(journal.path, request, raw)
    assert journal.history() == before
    assert r["metadata_plan"]["prerequisite_order"] == ["perception", "cognition"]
    result = r["stages"][1]["result"]
    assert result["status"] == "SUPPLIED_ASSUMPTIONS_ONLY"
    group = result["groups"][0]
    assert group["selected_strategy"] is None
    assert group["ranked_assumptions"][0]["candidate_id"] == "long_case"
    assert group["ranked_assumptions"][0]["research_utility_r"] == pytest.approx(.4)
    assert group["ranked_assumptions"][1]["research_utility_r"] == pytest.approx(-.5)
    assert not r["calibration_verified"] and not r["profitability_verified"]
    for entry, stage in zip(r["trace"], r["stages"], strict=True):
        assert entry["result_sha256"] == orch.sha(orch.encoded(stage["result"]))
    assert r["input_hashes"]["assumptions"] == orch.sha(raw)
    assert r["source_fingerprints"]["evidence_gateway"]
    digest = r.pop("cycle_sha256")
    assert digest == orch.sha(orch.encoded(r))


@pytest.mark.parametrize("field,value", [
    ("symbol", "GOLD"), ("direction", True), ("cost_r", -1),
    ("uncertainty_r", 101), ("id", "../unsafe"),
    ("scenarios", [{"id": "a", "probability": .2, "gross_r": 2},
                   {"id": "b", "probability": .2, "gross_r": -1}]),
])
def test_bad_assumptions_rejected(journal, field, value):
    data = assumption_data()
    data["candidates"][0][field] = value
    with pytest.raises(ValueError):
        orch.run(journal.path, req(journal), orch.encoded(data))


def test_unknown_fields_and_duplicate_candidate_rejected(journal):
    data = assumption_data()
    data["candidates"][0]["callable"] = "os.system"
    with pytest.raises(ValueError, match="invalid candidate fields"):
        orch.run(journal.path, req(journal), orch.encoded(data))
    data = assumption_data()
    data["candidates"][1]["id"] = data["candidates"][0]["id"]
    with pytest.raises(ValueError, match="duplicate candidate"):
        orch.run(journal.path, req(journal), orch.encoded(data))


def test_registry_denial_prevents_gateway(journal, monkeypatch):
    original = orch.registry.report
    def blocked(*args):
        r = original(*args)
        r["plan"]["status"] = "PLAN_BLOCKED"
        return r
    monkeypatch.setattr(orch.registry, "report", blocked)
    monkeypatch.setattr(orch.gateway, "build", lambda *args: pytest.fail("unexpected gateway"))
    with pytest.raises(ValueError, match="not permitted"):
        orch.run(journal.path, req(journal))


def test_gateway_failure_prevents_downstream(journal, monkeypatch):
    stop(journal, "stop", NOW+1)
    monkeypatch.setattr(orch, "perception", lambda *args: pytest.fail("unexpected perception"))
    with pytest.raises(ValueError, match="not RESEARCH"):
        orch.run(journal.path, req(journal, decision=NOW+1))


def test_no_later_outcome_leakage(journal):
    request = req(journal)
    raw = orch.encoded(assumption_data())
    before = orch.run(journal.path, request, raw)
    archive(journal, "later", payload(NOW+1800))
    assert before == orch.run(journal.path, request, raw)


def test_exclusive_cli_report(journal, tmp_path, monkeypatch):
    request = tmp_path / "request.json"
    request.write_bytes(req(journal))
    output = tmp_path / "cycle.json"
    monkeypatch.setattr("sys.argv", ["orchestrator", "--db", str(journal.path),
                        "--request", str(request), "--output", str(output)])
    orch.main()
    before = output.read_bytes()
    assert json.loads(before)["status"] == "OFFLINE_RESEARCH_CYCLE_COMPLETE"
    with pytest.raises(SystemExit) as exc:
        orch.main()
    assert exc.value.code == 2
    assert output.read_bytes() == before

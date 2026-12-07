"""GTX 14.3 research regressions: preserved fixtures and synthetic model rows."""
import copy

import pytest

from scripts import agent_integrated_decision_engine as decision
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_intelligence as scenario
from tests.test_agent_capture_evidence_preservation import req
from tests.test_agent_causal_data_intelligence import SOURCE, journal
from tests.test_agent_semantic_memory import NOW, archive, payload


@pytest.fixture
def evidence(tmp_path):
    first, later = journal(tmp_path, "early"), journal(tmp_path, "later")
    when = NOW+prob.EMBARGO
    archive(first, "a", payload(NOW))
    archive(later, "b", payload(when))
    items = []
    for name, j in (("one", first), ("two", later)):
        dest = tmp_path/name
        _, pin = preserve.create(j.path, dest, req(SOURCE), when+1)
        items.append((dest, pin))
    obj = {"schema": 1, "source": SOURCE, "training_cutoff_utc": NOW,
           "decision_at_utc": when, "origin_event_sha256": later.history()[-1]["event_hash"],
           "preservation_manifest_sha256": sorted(pin for _, pin in items)}
    return [p for p, _ in items], obj


def run(paths, obj):
    raw = preserve.encoded(obj)
    return decision.build(paths, raw, preserve.digest(raw))


def test_real_preserved_input_insufficient_and_reproducible(evidence):
    paths, obj = evidence
    result = run(paths, obj)
    assert run(paths[::-1], obj) == result
    assert result["origin"]["row_id"] == obj["origin_event_sha256"]
    assert result["training_sample"]["count"] == 0
    assert result["status"] == "RESEARCH_ABSTENTION"
    assert "INSUFFICIENT_TRAINING_EVIDENCE" in result["reason_codes"]
    assert result["shadow_action"] == "NO_TRADE"
    assert result["cost_adjusted_expectancy_r"] is None
    assert not result["new_order_authorized"] and not result["training_performed"]
    assert result["report_sha256"] == scenario.sha({k: v for k, v in result.items()
                                                    if k != "report_sha256"})


def test_exact_decision_origin_not_reused_later(evidence):
    paths, obj = evidence
    result = run(paths, dict(obj, decision_at_utc=obj["decision_at_utc"]+1))
    assert result["origin"] is None
    assert "NO_ELIGIBLE_ORIGIN_AT_EXACT_DECISION_TIME" in result["reason_codes"]


def test_request_pin_and_embargo(evidence):
    paths, obj = evidence
    raw = preserve.encoded(obj)
    with pytest.raises(ValueError, match="digest mismatch"):
        decision.build(paths, raw, "0"*64)
    with pytest.raises(ValueError, match="embargo"):
        run(paths, dict(obj, decision_at_utc=obj["decision_at_utc"]-1))
    with pytest.raises(ValueError, match="origin event"):
        run(paths, dict(obj, origin_event_sha256="invalid"))


def test_late_training_label_revision_detected():
    feature = {"row_id": "a"}
    label = {"row_id": "a", "status": "RESOLVED", "primary_class": "UP_BREAKOUT"}
    early = {"features": [feature], "labels": [label]}
    later = copy.deepcopy(early)
    later["labels"][0]["status"] = "CONFLICTING_OUTCOME"
    assert decision.reconciliation_flags(early, later) == ["RESOLVED_TRAINING_LABEL_REVISION"]
    later["features"] = []
    assert "TRAINING_ORIGIN_REVISION" in decision.reconciliation_flags(early, later)
    assert decision.reconciliation_flags(early, early) == []


def test_actual_probability_fit_and_directional_alternatives():
    # Balanced, explicitly synthetic rows exceed the existing sample floor.
    # This exercises the existing fit, not a mocked probability response.
    rows = []
    contexts = [("UP", "ALIGNED_UP"), ("DOWN", "ALIGNED_DOWN"),
                ("UP", "DIVERGENT"), ("FLAT", "MIXED_OR_RANGE")]
    for i, label in enumerate(scenario.OUTCOMES):
        momentum, alignment = contexts[i]
        for n in range(50):
            rows.append({"decision_at": NOW+(i*50+n)*3600,
                         "contract": {"momentum_direction": momentum, "alignment": alignment},
                         "label": label, "volatility_expansion": n % 2 == 0})
    fitted = prob.fit(rows)
    assert fitted["status"] == "FROZEN_RESEARCH_MODEL"
    feature = {"features": {"momentum_direction": "UP", "timeframe_alignment": "ALIGNED_UP"}}
    before = decision.candidates(feature, fitted)
    assert before["research_hypothesis"] == "LONG"
    assert before["conditional_bucket_training_count"] == 50
    assert before["alternatives"][0]["hypothesis"] == "NO_TRADE"
    assert before["cost_adjusted_expectancy_r"] is None
    feature["future_outcome"] = "DOWN_BREAKOUT"
    assert decision.candidates(feature, fitted) == before
    down = decision.candidates({"features": {"momentum_direction": "DOWN",
                                              "timeframe_alignment": "ALIGNED_DOWN"}}, fitted)
    assert down["research_hypothesis"] == "SHORT"


def test_ties_and_nondirectional_outcomes_abstain():
    tied = dict.fromkeys(scenario.OUTCOMES, .25)
    assert decision.direction({"primary": tied}) == "NO_TRADE"
    non_directional = dict(tied, INSIDE_RANGE=.7, UP_BREAKOUT=.1,
                           DOWN_BREAKOUT=.1, FAILED_BREAKOUT=.1)
    assert decision.direction({"primary": non_directional}) == "NO_TRADE"


def test_cli_no_overwrite_or_input_mutation(evidence, tmp_path, monkeypatch):
    paths, obj = evidence
    before = [(p/preserve.DB).read_bytes() for p in paths]
    raw = preserve.encoded(obj)
    path, output = tmp_path/"request.json", tmp_path/"report.json"
    path.write_bytes(raw)
    args = ["decision", "--request", str(path), "--expected-request-sha256", preserve.digest(raw),
            "--output", str(output)]
    for p in paths:
        args.extend(("--bundle", str(p)))
    monkeypatch.setattr("sys.argv", args)
    decision.main()
    saved = output.read_bytes()
    with pytest.raises(SystemExit) as exc:
        decision.main()
    assert exc.value.code == 2 and output.read_bytes() == saved
    assert [(p/preserve.DB).read_bytes() for p in paths] == before

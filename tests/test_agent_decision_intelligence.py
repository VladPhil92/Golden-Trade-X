"""Synthetic decision-review contracts; never trading authorization."""
import copy

import pytest

from scripts import agent_decision_intelligence as decision
from scripts import agent_adversarial_intelligence as adv
from scripts import agent_strategy_selection as selection
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from tests.test_agent_semantic_memory import NOW, archive, payload
from tests.test_agent_strategy_ensemble import dataset
from tests.test_agent_strategy_selection import pin, plan_for


def reports():
    authority = dict.fromkeys(decision.DENIED, False)
    base = {**authority, "report_sha256": "a"*64, "input_hashes": {"plan": "b"*64},
            "status": "HISTORICAL_POLICY_COMPARISON", "synthetic_source": False,
            "probability_holdout": {"status": "HISTORICAL_HOLDOUT_SCORED",
                "conditional": {"multiclass_brier": .6, "multiclass_log_loss": 1.},
                "baseline": {"multiclass_brier": .8, "multiclass_log_loss": 1.3}},
            "holdout_metrics": {**{a: {"mean_net_r": .1} for a in selection.STRATEGIES},
                                "CONDITIONAL_POLICY": {"mean_net_r": .4},
                                "MARGINAL_POLICY": {"mean_net_r": .2}}}
    stress = {**authority, "selection_report_sha256": base["report_sha256"],
              "input_hashes": base["input_hashes"], "selection_status": base["status"],
              "synthetic_source": False, "policy_reselected": False, "stress_probabilities_known": False,
              "status": "DESCRIPTIVE_ADVERSARIAL_DIAGNOSTICS",
              "diagnostics": {"review_flags": [], "execution_stress": {
                  n: {"policies": {"CONDITIONAL_POLICY": {"coverage": 1.,
                      "complete_path": True, "paired_stressed": {"mean_net_r": .1}}}}
                  for n in adv.STRESSES}}}
    return base, stress


def test_descriptive_pass_never_grants_authority():
    base, stress = reports()
    before = copy.deepcopy((base, stress))
    result = decision.evaluate_review(base, stress)
    assert result["status"] == "DESCRIPTIVE_RESEARCH_CRITERIA_MET"
    assert not result["review_reasons"]
    assert len(result["independent_requirements_outstanding"]) == 4
    assert result["decision"] == "RESEARCH_ONLY"
    assert result["strategy_selected"] is None
    assert not result["execution_authorized"]
    assert all(result[k] is False for k in decision.DENIED)
    assert (base, stress) == before


def test_incomplete_stress_and_negative_expectancy_are_visible():
    base, stress = reports()
    base["holdout_metrics"]["CONDITIONAL_POLICY"]["mean_net_r"] = -.1
    stress["diagnostics"]["review_flags"] = ["INCOMPLETE_STRESS_PATH"]
    stress["diagnostics"]["execution_stress"][adv.STRESSES[0]]["policies"]["CONDITIONAL_POLICY"]["coverage"] = .9
    result = decision.evaluate_review(base, stress)
    assert result["status"] == "HISTORICAL_REVIEW_REQUIRED"
    assert {"POSITIVE_MATCHED_EXPECTANCY", "ADVERSARIAL_REVIEW_FLAGS",
            "STRESS_"+adv.STRESSES[0]} <= set(result["review_reasons"])


def test_no_increment_or_probability_gain_blocks_review():
    base, stress = reports()
    base["holdout_metrics"]["CONDITIONAL_POLICY"]["mean_net_r"] = .2
    base["probability_holdout"]["conditional"]["multiclass_brier"] = .8
    result = decision.evaluate_review(base, stress)
    assert {"CONTEXTUAL_INCREMENT", "CONDITIONAL_MULTICLASS_BRIER"} <= set(result["review_reasons"])


def test_synthetic_evidence_always_insufficient():
    base, stress = reports()
    base["synthetic_source"] = stress["synthetic_source"] = True
    assert decision.evaluate_review(base, stress)["status"] == "INSUFFICIENT_RESEARCH_EVIDENCE"


@pytest.mark.parametrize("key", decision.DENIED)
def test_upstream_authority_rejected(key):
    base, stress = reports()
    stress[key] = True
    with pytest.raises(ValueError, match="authority"):
        decision.evaluate_review(base, stress)


def test_binding_and_missing_stress_rejected():
    base, stress = reports()
    stress["selection_report_sha256"] = "0"*64
    with pytest.raises(ValueError, match="binding mismatch"):
        decision.evaluate_review(base, stress)
    base, stress = reports()
    stress["diagnostics"]["execution_stress"].pop(adv.STRESSES[0])
    with pytest.raises(ValueError, match="incomplete execution stress"):
        decision.evaluate_review(base, stress)


def test_full_recomputation_insufficient(tmp_path):
    j = Journal(tmp_path / "memory.sqlite")
    j.initialize({"agent_id": "test"}, NOW-100)
    archive(j, "a", payload(NOW, server="XM-DEMO"))
    archive(j, "b", payload(NOW+4500, server="XM-DEMO"))
    train = pin(j)
    archive(j, "c", payload(NOW+86400+9000, server="XM-DEMO"))
    plan = scenario.encoded(plan_for(j, train))
    obs, ticks, policy, provenance, *_ = dataset()
    before = j.history()
    result = decision.report(before, plan, obs, ticks, policy, provenance)
    assert result["status"] == "INSUFFICIENT_RESEARCH_EVIDENCE"
    assert result["decision"] == "RESEARCH_ONLY"
    assert result["strategy_selected"] is None
    assert not result["new_order_authorized"]
    assert result == decision.report(before, plan, obs, ticks, policy, provenance)
    assert j.history() == before
    digest = result.pop("decision_report_sha256")
    assert digest == scenario.sha(result)

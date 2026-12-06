"""Synthetic feedback, drift and challenger chronology regressions."""
import copy

import pytest

from scripts import agent_experience_learning as exp
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_intelligence as scenario
from scripts import agent_strategy_selection as selection
from scripts.agent_memory import Journal
from tests.test_agent_probabilistic_intelligence import synthetic_rows
from tests.test_agent_semantic_memory import NOW, archive, payload
from tests.test_agent_strategy_ensemble import dataset
from tests.test_agent_strategy_selection import pin, plan_for


def rows(count, start, prefix, reverse=False):
    result = []
    for i, row in enumerate(synthetic_rows(count)):
        item = dict(row, status="RESOLVED", event_hash=f"{prefix}-{i}",
                    decision_at=start+i*7200)
        if reverse:
            item["label"] = scenario.OUTCOMES[(i+1)%4]
        result.append(item)
    return result


def windows(reverse=False):
    a = rows(200, NOW, "train")
    train = {"rows": a, "cutoff": a[-1]["decision_at"]+7200}
    b = rows(100, train["cutoff"]+prob.EMBARGO, "reference")
    reference = {"rows": a+b, "cutoff": b[-1]["decision_at"]+7200}
    c = rows(100, reference["cutoff"]+exp.SEPARATION, "monitor", reverse)
    monitor = {"rows": a+b+c, "cutoff": c[-1]["decision_at"]+7200}
    frozen = {"fit": prob.fit(a), "training_cutoff": train["cutoff"]}
    return train, reference, monitor, frozen


def test_challenger_fixed_original_training_and_normalized():
    train, ref, monitor, frozen = windows()
    before = copy.deepcopy(frozen)
    result = exp.compare_windows(train, ref, monitor, frozen)
    assert result["status"] == "DESCRIPTIVE_WINDOW_COMPARISON"
    comparison = result["challenger_comparison"]
    candidate = exp.challenger(train["rows"], frozen["fit"])
    assert comparison["candidate_model_sha256"] == scenario.sha(candidate)
    assert comparison["candidate_training_sha256"] == scenario.sha(train)
    assert all(sum(v["primary"].values()) == pytest.approx(1)
               for v in candidate["conditional"].values())
    assert not comparison["candidate_promoted"]
    assert frozen == before


def test_later_labels_change_scores_not_candidate():
    a = exp.compare_windows(*windows())
    b = exp.compare_windows(*windows(reverse=True))
    assert a["challenger_comparison"]["candidate_model_sha256"] == b["challenger_comparison"]["candidate_model_sha256"]
    assert a["monitor_metrics"] != b["monitor_metrics"]
    assert "BRIER_DETERIORATION" in b["alerts"]
    assert "LOG_LOSS_DETERIORATION" in b["alerts"]


def test_unseen_bucket_and_small_groups():
    train, _, _, frozen = windows()
    row = copy.deepcopy(train["rows"][0])
    row["contract"] = {"momentum_direction": "FLAT", "alignment": "INCOMPLETE"}
    result = exp.prediction_errors([row], frozen["fit"])
    assert result["fallback_rate"] == 1
    assert result["feature_buckets"][0]["mean_log_loss"] is None
    assert sum(sum(v.values()) for v in result["confusion_actual_by_predicted"].values()) == 1


def test_embargo_and_missing_monitor_do_not_score():
    train, ref, monitor, frozen = windows()
    for row in monitor["rows"][300:]:
        row["decision_at"] = ref["cutoff"]+exp.SEPARATION-1
    result = exp.compare_windows(train, ref, monitor, frozen)
    assert result["reference_metrics"] is not None
    assert result["monitor_metrics"] is None
    assert result["challenger_comparison"] is None
    assert result["status"] == "INSUFFICIENT_WINDOW_EVIDENCE"


def test_revised_reference_rejected():
    train, ref, monitor, frozen = windows()
    monitor = copy.deepcopy(monitor)
    monitor["rows"][250]["label"] = "FAILED_BREAKOUT" if monitor["rows"][250]["label"] != "FAILED_BREAKOUT" else "INSIDE_RANGE"
    with pytest.raises(ValueError, match="reference outcome changed"):
        exp.compare_windows(train, ref, monitor, frozen)


def test_champion_tamper_rejected():
    train, _, _, frozen = windows()
    champion = copy.deepcopy(frozen["fit"])
    champion["baseline"]["expansion"] = .123
    with pytest.raises(ValueError, match="does not reproduce"):
        exp.challenger(train["rows"], champion)


def test_economic_diagnostics_do_not_claim_realizable_hindsight():
    arm = selection.STRATEGIES[0]
    row = {"conditional_arm": arm, "observed_label": scenario.OUTCOMES[0],
           "matched_net_r": {arm: -1., selection.ABSTAIN: 0., selection.STRATEGIES[1]: 2.}}
    result = exp.economic_errors([row]*20)
    assert result["groups"][0]["mean_net_r"] == -1.
    assert result["groups"][0]["mean_hindsight_gap_r"] == 3.
    assert not result["hindsight_is_executable"]


def test_proposals_are_review_only():
    review = {"review_reasons": ["CONTEXTUAL_INCREMENT", "STRESS_MODERATE_COST"]}
    result = exp.proposals(review, {"status": "DESCRIPTIVE_WINDOW_COMPARISON",
                                    "alerts": ["HIGH_UNSEEN_FEATURE_FALLBACK"]})
    assert {x["proposal"] for x in result} == {"REVIEW_FEATURE_BUCKET_COVERAGE",
        "REVIEW_ECONOMIC_PAYOFF_TRANSPORTABILITY", "REVIEW_COST_AND_ADVERSARIAL_ASSUMPTIONS"}
    assert all(x["requires_new_untouched_validation"] and not x["applied"] for x in result)


def test_end_to_end_insufficient(tmp_path):
    j = Journal(tmp_path / "memory.sqlite")
    j.initialize({"agent_id": "test"}, NOW-100)
    archive(j, "a", payload(NOW, server="XM-DEMO"))
    archive(j, "b", payload(NOW+4500, server="XM-DEMO"))
    train = pin(j)
    archive(j, "c", payload(NOW+86400+9000, server="XM-DEMO"))
    plan = scenario.encoded(plan_for(j, train))
    reference = pin(j)
    archive(j, "d", payload(NOW+3*86400+9000, server="XM-DEMO"))
    obs, ticks, policy, provenance, *_ = dataset()
    events = j.history()
    result = exp.report(events, plan, pin(j), obs, ticks, policy, provenance)
    assert result["status"] == "INSUFFICIENT_WINDOW_EVIDENCE"
    assert not result["automatic_retraining_performed"]
    assert not result["candidate_promoted"]
    assert not result["new_order_authorized"]
    assert result["windows"]["challenger_comparison"] is None
    assert j.history() == events
    assert result == exp.report(events, plan, pin(j), obs, ticks, policy, provenance)
    with pytest.raises(ValueError, match="must follow reference"):
        exp.report(events, plan, reference, obs, ticks, policy, provenance)

"""Retrospective experience review and a separately held-out probability challenger."""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
from collections import defaultdict
from pathlib import Path
from statistics import mean

from scripts import agent_adversarial_intelligence as adv
from scripts import agent_decision_intelligence as decision
from scripts import agent_evidence_gateway as gateway
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_cohort as cohort
from scripts import agent_scenario_intelligence as scenario
from scripts import agent_strategy_selection as selection
from scripts.agent_memory import Journal

MODEL = "GTX_EXPERIENCE_LEARNING_V1"
CHALLENGER_WEIGHT = 40
SEPARATION = 86400
BRIER_DELTA = .05
LOG_LOSS_DELTA = .10
FALLBACK_LIMIT = .20
MIN_BUCKET = 20
MAX_OUTPUT = 4 * 1024 * 1024


def prediction_errors(rows, fitted):
    groups = defaultdict(list)
    confusion = {label: dict.fromkeys(scenario.OUTCOMES, 0) for label in scenario.OUTCOMES}
    fallback = 0
    for row in rows:
        key = prob.features(row)
        fallback += key not in fitted["conditional"]
        p = fitted["conditional"].get(key, fitted["baseline"])["primary"]
        top = max(scenario.OUTCOMES, key=lambda k: p[k])
        actual = row["label"]
        confusion[actual][top] += 1
        groups[key].append((top != actual, -math.log(p[actual])))
    return {"count": len(rows), "confusion_actual_by_predicted": confusion,
            "fallback_rate": fallback/len(rows) if rows else None,
            "feature_buckets": [{"feature": k, "count": len(v),
                                 "top_label_error_rate": mean(x[0] for x in v) if len(v) >= MIN_BUCKET else None,
                                 "mean_log_loss": mean(x[1] for x in v) if len(v) >= MIN_BUCKET else None}
                                for k,v in sorted(groups.items())]}


def economic_errors(ledger):
    """Ex-post diagnostic, not a realizable policy or a training target."""
    groups = defaultdict(list)
    for row in ledger:
        arm = row["conditional_arm"]
        values = row["matched_net_r"]
        selected = values[arm]
        regret = max(values.values())-selected
        groups[(arm, row["observed_label"])].append((selected, regret))
    return {"count": len(ledger),
            "groups": [{"arm": k[0], "observed_label": k[1], "count": len(v),
                        "negative_count": sum(x[0] < 0 for x in v),
                        "mean_net_r": mean(x[0] for x in v) if len(v) >= MIN_BUCKET else None,
                        "mean_hindsight_gap_r": mean(x[1] for x in v) if len(v) >= MIN_BUCKET else None}
                       for k,v in sorted(groups.items())],
            "hindsight_is_executable": False}


def challenger(rows, champion):
    """Fixed shrinkage alternative; use only original training outcomes."""
    expected = prob.fit(rows)
    if scenario.encoded(expected) != scenario.encoded(champion):
        raise ValueError("champion does not reproduce from original training")
    if expected["status"] != "FROZEN_RESEARCH_MODEL":
        return None
    base = expected["baseline"]
    groups = defaultdict(list)
    for row in rows:
        groups[prob.features(row)].append(row)
    return {**expected, "conditional": {
        key: {"count": len(group),
              "primary": {k: (sum(r["label"] == k for r in group)+CHALLENGER_WEIGHT*base["primary"][k])
                          /(len(group)+CHALLENGER_WEIGHT) for k in scenario.OUTCOMES},
              "expansion": (sum(r["volatility_expansion"] is True for r in group)
                            +CHALLENGER_WEIGHT*base["expansion"])/(len(group)+CHALLENGER_WEIGHT)}
        for key,group in sorted(groups.items())}}


def reconcile(reference, monitor):
    indexed = {r["event_hash"]: r for r in monitor["rows"]}
    for row in prob.resolved(reference):
        if scenario.encoded(row) != scenario.encoded(indexed.get(row["event_hash"])):
            raise ValueError("resolved reference outcome changed")


def compare_windows(train, reference, monitor, frozen):
    reconcile(train, reference)
    reconcile(reference, monitor)
    champion = frozen["fit"]
    start = frozen["training_cutoff"]+prob.EMBARGO
    ref = [r for r in prob.resolved(reference) if r["decision_at"] >= start]
    later_start = reference["cutoff"]+SEPARATION
    later = [r for r in prob.resolved(monitor) if r["decision_at"] >= later_start]
    a = prob.summary(ref, prob.MIN_TEST, prob.MIN_TEST_CLASS)
    b = prob.summary(later, prob.MIN_TEST, prob.MIN_TEST_CLASS)
    result = {"status": "INSUFFICIENT_WINDOW_EVIDENCE", "reference_sample": a,
              "monitor_sample": b, "earliest_monitor_decision": later_start,
              "reference_errors": None, "monitor_errors": None, "reference_metrics": None,
              "monitor_metrics": None, "deltas": None, "alerts": [],
              "challenger_comparison": None}
    if champion["status"] != "FROZEN_RESEARCH_MODEL" or not a["passes_minimum"]:
        return result
    result["reference_errors"] = prediction_errors(ref, champion)
    result["reference_metrics"] = prob.metrics(ref, champion, True)
    if not b["passes_minimum"]:
        return result
    result["monitor_errors"] = prediction_errors(later, champion)
    m = prob.metrics(later, champion, True)
    baseline = prob.metrics(later, champion, False)
    result["monitor_metrics"] = m
    delta = {k: m[k]-result["reference_metrics"][k] for k in ("multiclass_brier", "multiclass_log_loss")}
    alerts = []
    if delta["multiclass_brier"] >= BRIER_DELTA-1e-12:
        alerts.append("BRIER_DETERIORATION")
    if delta["multiclass_log_loss"] >= LOG_LOSS_DELTA-1e-12:
        alerts.append("LOG_LOSS_DETERIORATION")
    if result["monitor_errors"]["fallback_rate"] >= FALLBACK_LIMIT:
        alerts.append("HIGH_UNSEEN_FEATURE_FALLBACK")
    if m["multiclass_brier"] >= baseline["multiclass_brier"]:
        alerts.append("NO_BRIER_ADVANTAGE_OVER_MARGINAL")
    candidate = challenger(prob.resolved(train), champion)
    scores = prob.metrics(later, candidate, True)
    improvement = all(scores[k] < m[k] for k in ("multiclass_brier", "multiclass_log_loss"))
    result.update(status="DESCRIPTIVE_WINDOW_COMPARISON", deltas=delta, alerts=alerts,
                  challenger_comparison={"candidate_id": "SHRINKAGE_40_V1",
                      "candidate_training_sha256": scenario.sha(train),
                      "candidate_model_sha256": scenario.sha(candidate),
                      "champion": m, "challenger": scores, "marginal": baseline,
                      "challenger_lower_both_primary_scores": improvement,
                      "candidate_promoted": False, "independent_prospective_test_verified": False})
    return result


def proposals(review, windows):
    """Fixed review suggestions, never automatically applied or tuned."""
    result = []
    reasons = set(review["review_reasons"])
    alerts = set(windows["alerts"])
    if reasons & {"MATCHED_HISTORICAL_EVIDENCE", "PROBABILITY_HOLDOUT_AVAILABLE", "NON_SYNTHETIC_SOURCE"} or windows["status"] == "INSUFFICIENT_WINDOW_EVIDENCE":
        result.append("COLLECT_MORE_MATCHED_CHRONOLOGICAL_EVIDENCE")
    if alerts & {"BRIER_DETERIORATION", "LOG_LOSS_DETERIORATION", "NO_BRIER_ADVANTAGE_OVER_MARGINAL"} or reasons & {"CONDITIONAL_MULTICLASS_BRIER", "CONDITIONAL_MULTICLASS_LOG_LOSS"}:
        result.append("REVIEW_PROBABILITY_FEATURES_AND_CALIBRATION")
    if "HIGH_UNSEEN_FEATURE_FALLBACK" in alerts:
        result.append("REVIEW_FEATURE_BUCKET_COVERAGE")
    if reasons & {"POSITIVE_MATCHED_EXPECTANCY", "CONTEXTUAL_INCREMENT", "FIXED_ARM_COMPARISON"}:
        result.append("REVIEW_ECONOMIC_PAYOFF_TRANSPORTABILITY")
    if any(x.startswith("STRESS_") or x == "ADVERSARIAL_REVIEW_FLAGS" for x in reasons):
        result.append("REVIEW_COST_AND_ADVERSARIAL_ASSUMPTIONS")
    return [{"proposal": p, "status": "OPERATOR_REVIEW_ONLY",
             "requires_new_untouched_validation": True, "applied": False} for p in result]


def report_with_evidence(events, plan_raw, monitor_pin, obs_raw, tick_raw, policy_raw, provenance_raw):
    """Share the exact recomputed reference reports with the command center."""
    if not isinstance(plan_raw, bytes) or not 0 < len(plan_raw) <= 16384:
        raise ValueError("selection plan byte budget exceeded")
    plan = selection.parse_plan(plan_raw)
    if (not isinstance(monitor_pin, dict) or type(monitor_pin.get("seq")) is not int
            or monitor_pin["seq"] <= plan["evaluation_checkpoint"]["seq"]):
        raise ValueError("monitor checkpoint must follow reference")
    monitor_events = prob.pinned(events, monitor_pin)
    ref_events = prob.pinned(monitor_events, plan["evaluation_checkpoint"])
    train_events = prob.pinned(ref_events, plan["training_checkpoint"])
    if monitor_events[-1]["event_time"] < ref_events[-1]["event_time"]+SEPARATION:
        raise ValueError("monitor checkpoint must follow separation interval")
    stress, base = adv.report_with_selection(ref_events, plan_raw, obs_raw, tick_raw, policy_raw, provenance_raw)
    review = decision.evaluate_review(base, stress)
    source = plan["source"]
    train = cohort.collect(train_events, source)
    ref = cohort.collect(ref_events, source)
    monitor = cohort.collect(monitor_events, source)
    frozen = base["frozen_probability_model"]
    if frozen["training_cohort_sha256"] != scenario.sha(train):
        raise ValueError("training cohort binding mismatch")
    windows = compare_windows(train, ref, monitor, frozen)
    result = {"schema": 1, "model": MODEL, "status": windows["status"],
              "source": source, "input_hashes": base["input_hashes"],
              "training_checkpoint": plan["training_checkpoint"],
              "reference_checkpoint": plan["evaluation_checkpoint"], "monitor_checkpoint": monitor_pin,
              "monitor_cohort_sha256": scenario.sha(monitor), "champion_sha256": frozen["model_sha256"],
              "selection_report_sha256": base["report_sha256"], "adversarial_report_sha256": stress["report_sha256"],
              "decision_review": review, "windows": windows,
              "reference_economic_errors": economic_errors(base["holdout_ledger"]),
              "proposals": proposals(review, windows), "automatic_retraining_performed": False,
              "candidate_promoted": False, "synthetic_source": base["synthetic_source"],
              "strategy_selected": None, "actual_account_pnl": None,
              **dict.fromkeys(decision.DENIED, False),
              "limitations": ["Candidate fixed at weight 40, fitted to original training only.",
                              "Later monitoring is retrospective, not independently registered forward evidence.",
                              "Economic error groups are reference-only and hindsight gaps are not achievable returns.",
                              "No automated retraining, model promotion, broker access or trading."]}
    result["experience_report_sha256"] = scenario.sha(result)
    if len(scenario.encoded(result)) > MAX_OUTPUT:
        raise ValueError("experience report exceeds output budget")
    return result, base, stress


def report(events, plan_raw, monitor_pin, obs_raw, tick_raw, policy_raw, provenance_raw):
    return report_with_evidence(events, plan_raw, monitor_pin, obs_raw, tick_raw,
                                policy_raw, provenance_raw)[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    for key in ("plan", "monitor-checkpoint", "observations", "ticks", "policy", "provenance", "output"):
        parser.add_argument("--"+key, type=Path, required=True)
    args = parser.parse_args()
    try:
        with args.plan.open("rb") as stream:
            raw = stream.read(16385)
        if len(raw) > 16384:
            raise ValueError("selection plan byte budget exceeded")
        pin = prob.read(args.monitor_checkpoint)
        if (set(pin) != {"seq", "event_hash"} or type(pin["seq"]) is not int
                or not 1 <= pin["seq"] <= cohort.MAX_EVENTS
                or not isinstance(pin["event_hash"], str) or not gateway.HASH.fullmatch(pin["event_hash"])):
            raise ValueError("invalid monitor checkpoint")
        events = Journal(args.db).history((pin["seq"], pin["event_hash"]))[:pin["seq"]]
        result = report(events, raw, pin, *(selection.read(getattr(args,k)) for k in
                                        ("observations", "ticks", "policy", "provenance")))
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        with args.output.open("xb") as stream:
            stream.write(scenario.encoded(result)+b"\n")
        print(json.dumps({"model": MODEL, "status": result["status"], "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Experience research rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

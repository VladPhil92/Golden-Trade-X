"""Explainable review of frozen historical policy evidence; never a trading decision."""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
from pathlib import Path

from scripts import agent_adversarial_intelligence as adversarial
from scripts import agent_strategy_selection as selection
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal

MODEL = "GTX_DECISION_INTELLIGENCE_V1"
MAX_OUTPUT = 2 * 1024 * 1024
DENIED = ("new_order_authorized", "resource_acquisition_authorized",
          "strategy_promotion_authorized", "profitability_verified", "official_oos",
          "prospective_commitment_verified", "source_authentication_verified",
          "calibration_verified")


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def criterion(code, status, observed, requirement):
    return {"code": code, "status": status, "observed": observed, "requirement": requirement}


def evaluate_review(base, stress):
    """Internal review adapter for freshly recomputed, bound reports."""
    if any(base[k] is not False or stress[k] is not False for k in DENIED):
        raise ValueError("unexpected upstream authority")
    if (stress["selection_report_sha256"] != base["report_sha256"]
            or stress["input_hashes"] != base["input_hashes"]
            or stress["selection_status"] != base["status"]
            or stress["synthetic_source"] != base["synthetic_source"]):
        raise ValueError("upstream report binding mismatch")
    if stress["policy_reselected"] is not False or stress["stress_probabilities_known"] is not False:
        raise ValueError("unexpected adversarial policy semantics")
    checks = []
    def add(code, observed, passed, requirement):
        checks.append(criterion(code, "PASS" if passed else "REVIEW_REQUIRED", observed, requirement))
    ready = base["status"] == "HISTORICAL_POLICY_COMPARISON"
    add("MATCHED_HISTORICAL_EVIDENCE", base["status"], ready, "9.7 matched sample floors")
    add("NON_SYNTHETIC_SOURCE", base["synthetic_source"], base["synthetic_source"] is False,
        "non-synthetic declared DEMO provenance")
    p = base["probability_holdout"]
    scored = p["status"] == "HISTORICAL_HOLDOUT_SCORED"
    add("PROBABILITY_HOLDOUT_AVAILABLE", p["status"], scored, "9.6 historical sample floors")
    if scored:
        metrics = ("multiclass_brier", "multiclass_log_loss")
        for metric in metrics:
            cond, ref = p["conditional"][metric], p["baseline"][metric]
            if not finite(cond) or not finite(ref):
                raise ValueError("invalid probability score")
            add("CONDITIONAL_"+metric.upper(), {"conditional": cond, "marginal": ref},
                cond < ref, "strictly lower than marginal baseline on original holdout")
    if ready:
        values = base["holdout_metrics"]
        cond = values["CONDITIONAL_POLICY"]["mean_net_r"]
        marg = values["MARGINAL_POLICY"]["mean_net_r"]
        fixed = {a: values[a]["mean_net_r"] for a in selection.STRATEGIES}
        if not all(finite(v) for v in (cond, marg, *fixed.values())):
            raise ValueError("invalid historical policy metric")
        add("POSITIVE_MATCHED_EXPECTANCY", cond, cond > 0, "mean net R above abstention")
        add("CONTEXTUAL_INCREMENT", {"conditional": cond, "marginal": marg},
            cond > marg, "conditional mean net R strictly above marginal policy")
        add("FIXED_ARM_COMPARISON", {"conditional": cond, "fixed": fixed},
            cond > max(fixed.values()), "strictly exceeds each fixed-arm mean on same opportunities")
        if stress["status"] != "DESCRIPTIVE_ADVERSARIAL_DIAGNOSTICS" or not stress["diagnostics"]:
            raise ValueError("adversarial evidence missing for ready selection report")
        d = stress["diagnostics"]
        if set(d["execution_stress"]) != set(adversarial.STRESSES):
            raise ValueError("incomplete execution stress families")
        add("ADVERSARIAL_REVIEW_FLAGS", d["review_flags"], not d["review_flags"],
            "no upstream adversarial review flags")
        for name in adversarial.STRESSES:
            q = d["execution_stress"][name]["policies"]["CONDITIONAL_POLICY"]
            value = q["paired_stressed"]["mean_net_r"]
            add("STRESS_"+name, {"coverage": q["coverage"], "mean_net_r": value},
                q["complete_path"] is True and q["coverage"] == 1 and finite(value) and value > 0,
                "complete paired stress path with positive mean net R")
    elif stress["status"] != "INSUFFICIENT_EVIDENCE" or stress["diagnostics"] is not None:
        raise ValueError("inconsistent insufficient-evidence state")
    # These independent requirements are never established by the upstream
    # retrospective modules. They cannot be satisfied through a JSON override.
    outstanding = ["INDEPENDENT_SOURCE_AND_CLOCK_ATTESTATION",
                   "PROSPECTIVE_FROZEN_POLICY_AND_FORWARD_EVIDENCE",
                   "OFFICIAL_EA_OOS_AND_STATISTICAL_VALIDATION",
                   "CURRENT_ACCOUNT_RISK_AND_EXECUTION_AUTHORIZATION"]
    failures = [c["code"] for c in checks if c["status"] != "PASS"]
    if not ready or not scored or base["synthetic_source"]:
        verdict = "INSUFFICIENT_RESEARCH_EVIDENCE"
    elif failures:
        verdict = "HISTORICAL_REVIEW_REQUIRED"
    else:
        verdict = "DESCRIPTIVE_RESEARCH_CRITERIA_MET"
    return {"status": verdict, "criteria": checks, "review_reasons": failures,
            "independent_requirements_outstanding": outstanding,
            "decision": "RESEARCH_ONLY", "strategy_selected": None,
            "execution_authorized": False,
            **dict.fromkeys(DENIED, False)}


def report(events, plan_raw, obs_raw, tick_raw, policy_raw, provenance_raw):
    # Reuse adversarial recomputation and its aggregate budget. No imported
    # reports are accepted; the internal adapter shares the same selection.
    stress, base = adversarial.report_with_selection(events, plan_raw, obs_raw, tick_raw,
                                                      policy_raw, provenance_raw)
    review = evaluate_review(base, stress)
    result = {"schema": 1, "model": MODEL, **review,
              "input_hashes": base["input_hashes"], "selection_report_sha256": base["report_sha256"],
              "adversarial_report_sha256": stress["report_sha256"],
              "training_checkpoint": base["plan"]["training_checkpoint"],
              "evaluation_checkpoint": base["plan"]["evaluation_checkpoint"],
              "probability_model_sha256": base["frozen_probability_model"]["model_sha256"],
              "policy_reselected": False, "actual_account_pnl": None,
              "limitations": ["Fixed descriptive review criteria, not optimized or significance-tested.",
                              "No claim of predictive calibration or future economic advantage.",
                              "No live account state, broker orders, capital allocation or promotion.",
                              "A descriptive pass never authorizes execution."]}
    result["decision_report_sha256"] = scenario.sha(result)
    if len(scenario.encoded(result)) > MAX_OUTPUT:
        raise ValueError("decision report exceeds output budget")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    for key in ("plan", "observations", "ticks", "policy", "provenance", "output"):
        parser.add_argument("--"+key, type=Path, required=True)
    args = parser.parse_args()
    try:
        with args.plan.open("rb") as stream:
            raw = stream.read(16385)
        if len(raw) > 16384:
            raise ValueError("selection plan byte budget exceeded")
        pin = selection.parse_plan(raw)["evaluation_checkpoint"]
        events = Journal(args.db).history((pin["seq"], pin["event_hash"]))[:pin["seq"]]
        result = report(events, raw, *(selection.read(getattr(args, k)) for k in
                                       ("observations", "ticks", "policy", "provenance")))
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        with args.output.open("xb") as stream:
            stream.write(scenario.encoded(result)+b"\n")
        print(json.dumps({"model": MODEL, "status": result["status"], "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Decision research rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

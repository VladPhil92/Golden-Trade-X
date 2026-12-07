"""GTX 14.3: deterministic offline research decisions from retained causal evidence."""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from scripts import agent_causal_data_intelligence as causal
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_evidence_gateway as gateway
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario

MODEL = "GTX_INTEGRATED_RESEARCH_DECISION_V1"
MAX_REQUEST = causal.MAX_REQUEST
MAX_OUTPUT = 2 * 1024**2
POLICY = {
    "version": 1,
    "model": prob.MODEL,
    "sampling": "EXISTING_MULTI_CAMPAIGN_NONOVERLAPPING_COHORT",
    "embargo_seconds": prob.EMBARGO,
    "direction_rule": "UNIQUE_TOP_BREAKOUT_CLASS_ONLY",
    "ties_and_nondirectional_classes": "NO_TRADE",
    "economic_evidence": "REQUIRED_BEFORE_DIRECTIONAL_SHADOW_ACTION",
}


def request(raw, retained):
    if (not isinstance(retained, str) or not gateway.HASH.fullmatch(retained)
            or not isinstance(raw, bytes) or preserve.digest(raw) != retained):
        raise ValueError("retained decision request digest mismatch")
    obj = forward.parse(raw, MAX_REQUEST)
    if (not isinstance(obj, dict) or set(obj) != {
            "schema", "source", "training_cutoff_utc", "decision_at_utc",
            "origin_event_sha256", "preservation_manifest_sha256"}
            or type(obj["schema"]) is not int or obj["schema"] != 1):
        raise ValueError("invalid integrated decision request")
    prob.source_contract(obj["source"])
    train, decision = obj["training_cutoff_utc"], obj["decision_at_utc"]
    if (type(train) is not int or type(decision) is not int
            or not 0 < train < decision < 2**40 or decision < train+prob.EMBARGO):
        raise ValueError("decision must follow training and fixed embargo")
    pin = obj["origin_event_sha256"]
    if not isinstance(pin, str) or not gateway.HASH.fullmatch(pin):
        raise ValueError("invalid origin event digest")
    causal.request(cohort_request(obj, train))
    return obj


def cohort_request(req, cutoff):
    return preserve.encoded({
        "schema": 1, "source": req["source"], "cutoff_utc": cutoff,
        "preservation_manifest_sha256": req["preservation_manifest_sha256"],
        "historical_expansion_sha256": None})


def training_rows(data):
    """Only resolved labels that were available inside the training cutoff."""
    by_id = {row["row_id"]: row for row in data["labels"]}
    features = data["features"]
    if (len(by_id) != len(data["labels"]) or len(features) != len(by_id)
            or len({f["row_id"] for f in features}) != len(features)
            or set(by_id) != {f["row_id"] for f in features}):
        raise ValueError("training feature and label identity mismatch")
    rows = []
    for feature in features:
        label = by_id[feature["row_id"]]
        if label["status"] != "RESOLVED":
            continue
        if (label["primary_class"] not in scenario.OUTCOMES
                or type(label["volatility_expansion"]) is not bool
                or not feature["decision_at_utc"] < feature["horizon_start_utc"]
                < feature["horizon_end_utc"] <= label["label_available_at_utc"]
                <= data["cutoff_utc"]):
            raise ValueError("invalid resolved training chronology")
        values = feature["features"]
        rows.append({
            "event_hash": feature["row_id"], "decision_at": feature["decision_at_utc"],
            "contract": {"momentum_direction": values["momentum_direction"],
                         "alignment": values["timeframe_alignment"]},
            "label": label["primary_class"], "volatility_expansion": label["volatility_expansion"]})
    return rows


def reconciliation_flags(training, current):
    """A late revision cannot silently change the frozen training population."""
    feature_index = {f["row_id"]: f for f in current["features"]}
    label_index = {label["row_id"]: label for label in current["labels"]}
    flags = []
    if any(feature_index.get(f["row_id"]) != f for f in training["features"]):
        flags.append("TRAINING_ORIGIN_REVISION")
    if any(label_index.get(label["row_id"]) != label for label in training["labels"]
           if label["status"] == "RESOLVED"):
        flags.append("RESOLVED_TRAINING_LABEL_REVISION")
    return flags


def direction(distribution):
    """Directional hypothesis, not a probability of trade profitability."""
    probabilities = distribution["primary"]
    highest = max(probabilities.values())
    winners = [k for k in scenario.OUTCOMES if probabilities[k] == highest]
    if winners == ["UP_BREAKOUT"]:
        return "LONG"
    if winners == ["DOWN_BREAKOUT"]:
        return "SHORT"
    return "NO_TRADE"


def candidates(feature, fitted):
    """Pure origin-only adapter; receives no current label, future prices or fills."""
    values = feature["features"]
    momentum = values["momentum_direction"]
    bucket = momentum + ":" + values["timeframe_alignment"]
    marginal = fitted["baseline"]
    conditional = fitted["conditional"].get(bucket, marginal)
    def describe(name, distribution):
        return {"name": name, "hypothesis": direction(distribution),
                "scenario_probabilities": distribution["primary"],
                "expansion_probability": distribution["expansion"],
                "probability_margin": distribution["primary"]["UP_BREAKOUT"]
                - distribution["primary"]["DOWN_BREAKOUT"]}
    return {
        "feature_bucket": bucket, "conditional_bucket_supported": bucket in fitted["conditional"],
        "conditional_bucket_training_count": fitted["conditional"].get(bucket, {}).get("count", 0),
        "alternatives": [
            describe("MARGINAL", marginal), describe("CONDITIONAL", conditional),
            {"name": "MOMENTUM_BASELINE", "hypothesis": {"UP": "LONG", "DOWN": "SHORT"}.get(
                momentum, "NO_TRADE")},
            {"name": "ABSTENTION_BASELINE", "hypothesis": "NO_TRADE"}],
        "research_hypothesis": direction(conditional),
        "uncertainty": "UNCALIBRATED_HISTORICAL_SCENARIO_DISTRIBUTION",
        "cost_adjusted_expectancy_r": None,
    }


def freeze_training(train, req):
    """Identical frozen model for single decisions and matched economic replay."""
    rows = training_rows(train)
    sample = prob.summary(rows, prob.MIN_TRAIN, prob.MIN_TRAIN_CLASS)
    fit = None
    if sample["passes_minimum"] and train["status"] != "REVIEW_REQUIRED":
        fit = prob.fit(rows)
        if fit["status"] != "FROZEN_RESEARCH_MODEL":
            raise ValueError("inconsistent training screen")
    return {"training_cutoff_utc": req["training_cutoff_utc"],
            "source": req["source"], "training_feature_sha256": train["features_sha256"],
            "training_label_sha256": train["labels_sha256"], "fit": fit,
            "sample": sample, "probability_policy": prob.policy()}


def build(directories, raw, retained):
    req = request(raw, retained)
    # Reconstruct both cutoffs from original retained bytes; do not import
    # arbitrary model reports or let the evaluation prefix fit the model.
    train = causal.scenario_dataset(directories, cohort_request(req, req["training_cutoff_utc"]))
    current = causal.scenario_dataset(directories, cohort_request(req, req["decision_at_utc"]))
    frozen = freeze_training(train, req)
    sample, fit = frozen["sample"], frozen["fit"]
    flags = reconciliation_flags(train, current)
    if train["status"] == "REVIEW_REQUIRED":
        flags.append("TRAINING_EVIDENCE_CONFLICT")
    if current["status"] == "REVIEW_REQUIRED":
        flags.append("DECISION_EVIDENCE_CONFLICT")
    origins = [f for f in current["features"] if f["row_id"] == req["origin_event_sha256"]
               and f["decision_at_utc"] == req["decision_at_utc"]]
    origin = origins[0] if len(origins) == 1 else None
    if origin is None:
        flags.append("NO_ELIGIBLE_ORIGIN_AT_EXACT_DECISION_TIME")
    if not sample["passes_minimum"]:
        flags.append("INSUFFICIENT_TRAINING_EVIDENCE")
    alternatives = candidates(origin, fit) if not flags and fit is not None else None
    result = {
        "schema": 1, "model": MODEL, "request_sha256": retained,
        "policy": POLICY, "policy_sha256": scenario.sha(POLICY),
        "source": req["source"], "decision_at_utc": req["decision_at_utc"],
        "training_cohort_sha256": train["report_sha256"],
        "decision_cohort_sha256": current["report_sha256"],
        "training_sample": sample, "frozen_research_model": frozen,
        "frozen_model_sha256": scenario.sha(frozen),
        "origin": origin, "candidate_analysis": alternatives,
        "status": "RESEARCH_HYPOTHESIS_AVAILABLE" if alternatives else "RESEARCH_ABSTENTION",
        "research_hypothesis": alternatives["research_hypothesis"] if alternatives else "NO_TRADE",
        "shadow_action": "NO_TRADE",
        "reason_codes": sorted(set(flags + ["MATCHED_SAME_POLICY_EXECUTION_COST_EVIDENCE_NOT_PROVIDED"])),
        "cost_adjusted_expectancy_r": None, "execution_evidence_verified": False,
        "training_performed": fit is not None, "model_promotion_authorized": False,
        "scope": "OFFLINE_RECONSTRUCTION_NOT_PROSPECTIVE_COMMITMENT",
        **forward.authority(),
        "limitations": [
            "No economic comparison or executable quote inputs; hypotheses are not orders.",
            "Historical scenario probabilities are not calibrated trade-success probabilities.",
            "Original journal and local archive timestamps are not independent source or time attestation.",
            "No formal holdout, external commitment, live data, account risk or promotion in this task."]}
    result["report_sha256"] = scenario.sha(result)
    if len(preserve.encoded(result)) > MAX_OUTPUT:
        raise ValueError("integrated decision report exceeds output budget")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", action="append", required=True, type=Path)
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--expected-request-sha256", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        out = args.output.resolve()
        if any(Path(p).resolve() == out or Path(p).resolve() in out.parents
               for p in [*args.bundle, args.request]):
            raise ValueError("output must be outside retained inputs")
        result = build(args.bundle, preserve.read(args.request, MAX_REQUEST),
                       args.expected_request_sha256)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status": result["status"], "report_sha256": result["report_sha256"],
                          "shadow_action": result["shadow_action"], "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Integrated research decision rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

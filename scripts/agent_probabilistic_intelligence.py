"""Frozen multiclass scenario benchmark; no trade or model-promotion authority."""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from scripts import agent_capability_contracts as contracts
from scripts import agent_evidence_gateway as gateway
from scripts import agent_scenario_cohort as cohort
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_frozen_learning import prefix
from scripts.agent_memory import Journal

MODEL = "GTX_SCENARIO_PROBABILITY_V1"
MIN_TRAIN = 200
MIN_TEST = 100
MIN_TRAIN_CLASS = 30
MIN_TEST_CLASS = 20
MIN_SPAN = 7 * 86400
EMBARGO = 86400
SHRINKAGE = 20
MAX_ARTIFACT = contracts.MAX_CONFIG_BYTES


def source_contract(source):
    if not isinstance(source, dict) or set(source) != {"server", "symbol", "offset_seconds"}:
        raise ValueError("invalid source contract")
    server, symbol, offset = source["server"], source["symbol"], source["offset_seconds"]
    if not isinstance(server, str) or not 0 < len(server) <= 128 or server != server.strip():
        raise ValueError("invalid server")
    if not isinstance(symbol, str) or not gateway.SYMBOL.fullmatch(symbol):
        raise ValueError("invalid symbol")
    if type(offset) is not int or abs(offset) > 50400 or offset % 900:
        raise ValueError("invalid clock offset")
    return source


def pinned(events, pin):
    if (not isinstance(pin, dict) or type(pin.get("seq")) is not int
            or not 1 <= pin["seq"] <= cohort.MAX_EVENTS
            or not isinstance(pin.get("event_hash"), str)
            or not gateway.HASH.fullmatch(pin["event_hash"])):
        raise ValueError("invalid cohort checkpoint")
    return prefix(events, pin)


def features(row):
    c = row["contract"]
    return c["momentum_direction"] + ":" + c["alignment"]


def resolved(dataset):
    return [r for r in dataset["rows"] if r["status"] == "RESOLVED"]


def summary(rows, minimum, per_class):
    counts = Counter(r["label"] for r in rows)
    expanded = sum(r["volatility_expansion"] is True for r in rows)
    times = [r["decision_at"] for r in rows]
    span = max(times) - min(times) if times else 0
    return {"count": len(rows), "class_counts": {k: counts[k] for k in scenario.OUTCOMES},
            "expansion_count": expanded, "span_seconds": span,
            "passes_minimum": len(rows) >= minimum and span >= MIN_SPAN
            and all(counts[k] >= per_class for k in scenario.OUTCOMES)
            and min(expanded, len(rows)-expanded) >= per_class}


def policy():
    return {"train_minimum": MIN_TRAIN, "test_minimum": MIN_TEST,
            "train_per_class": MIN_TRAIN_CLASS, "test_per_class": MIN_TEST_CLASS,
            "minimum_span_seconds": MIN_SPAN, "embargo_seconds": EMBARGO,
            "shrinkage": SHRINKAGE, "horizon_bars": scenario.HORIZON_BARS,
            "features": ["m15_momentum_direction", "timeframe_alignment"],
            "sampling": "GREEDY_NONOVERLAPPING_EVEN_IF_UNRESOLVED"}


def fit(rows):
    stats = summary(rows, MIN_TRAIN, MIN_TRAIN_CLASS)
    result = {"sample": stats, "status": "INSUFFICIENT_TRAINING_EVIDENCE",
              "baseline": None, "conditional": {}}
    if not stats["passes_minimum"]:
        return result
    n = len(rows)
    prior = {k: (stats["class_counts"][k]+1)/(n+len(scenario.OUTCOMES))
             for k in scenario.OUTCOMES}
    expansion = (stats["expansion_count"]+1)/(n+2)
    groups = defaultdict(list)
    for row in rows:
        groups[features(row)].append(row)
    result.update(status="FROZEN_RESEARCH_MODEL",
                  baseline={"primary": prior, "expansion": expansion},
                  conditional={key: {"count": len(group),
                      "primary": {k: (sum(r["label"] == k for r in group)+SHRINKAGE*prior[k])
                                  /(len(group)+SHRINKAGE) for k in scenario.OUTCOMES},
                      "expansion": (sum(r["volatility_expansion"] is True for r in group)
                                    +SHRINKAGE*expansion)/(len(group)+SHRINKAGE)}
                               for key, group in sorted(groups.items())})
    return result


def freeze(events, training_checkpoint, source):
    source_contract(source)
    train = pinned(events, training_checkpoint)
    dataset = cohort.collect(train, source)
    fitted = fit(resolved(dataset))
    result = {"schema": 1, "model": MODEL, "training_checkpoint": training_checkpoint,
              "source": source, "training_cutoff": dataset["cutoff"],
              "training_cohort_sha256": scenario.sha(dataset), "policy": policy(),
              "training_exclusions": dataset["exclusions"],
              "unresolved_training": len(dataset["rows"])-len(resolved(dataset)),
              "fit": fitted, "calibration_verified": False,
              "prospective_commitment_verified": False, "profitability_verified": False,
              "official_oos": False, "new_order_authorized": False,
              "resource_acquisition_authorized": False}
    result["model_sha256"] = scenario.sha(result)
    return result


def metrics(rows, fitted, conditional):
    if not rows:
        return None
    brier, loss, exp_brier, exp_loss = [], [], [], []
    bins = [{"count": 0, "confidence_sum": 0., "correct": 0} for _ in range(5)]
    for row in rows:
        p = fitted["conditional"].get(features(row), fitted["baseline"]) if conditional else fitted["baseline"]
        probs, pe = p["primary"], p["expansion"]
        y = row["label"]
        brier.append(sum((probs[k]-(k == y))**2 for k in scenario.OUTCOMES))
        loss.append(-math.log(probs[y]))
        e = int(row["volatility_expansion"])
        exp_brier.append((pe-e)**2)
        exp_loss.append(-math.log(pe if e else 1-pe))
        top = max(scenario.OUTCOMES, key=lambda k: probs[k])
        confidence = probs[top]
        bucket = bins[min(4, int(confidence*5))]
        bucket["count"] += 1
        bucket["confidence_sum"] += confidence
        bucket["correct"] += top == y
    n = len(rows)
    reliability = [{"lower": i/5, "upper": (i+1)/5, "count": b["count"],
                    "mean_confidence": b["confidence_sum"]/b["count"] if b["count"] else None,
                    "accuracy": b["correct"]/b["count"] if b["count"] else None}
                   for i, b in enumerate(bins)]
    return {"count": n, "multiclass_brier": sum(brier)/n, "multiclass_log_loss": sum(loss)/n,
            "expansion_brier": sum(exp_brier)/n, "expansion_log_loss": sum(exp_loss)/n,
            "top_label_reliability": reliability,
            "top_label_ece": sum(b["count"]*abs(b["mean_confidence"]-b["accuracy"])
                                 for b in reliability if b["count"])/n}


def evaluate(events, frozen, evaluation_checkpoint):
    expected = freeze(events, frozen["training_checkpoint"], frozen["source"])
    if scenario.encoded(expected) != scenario.encoded(frozen):
        raise ValueError("frozen model does not reproduce from training prefix")
    later = pinned(events, evaluation_checkpoint)
    if evaluation_checkpoint["seq"] <= frozen["training_checkpoint"]["seq"]:
        raise ValueError("evaluation checkpoint must follow training")
    train = cohort.collect(pinned(events, frozen["training_checkpoint"]), frozen["source"])
    test = cohort.collect(later, frozen["source"])
    current = {r["event_hash"]: r for r in test["rows"]}
    for row in resolved(train):
        if scenario.encoded(current.get(row["event_hash"])) != scenario.encoded(row):
            raise ValueError("resolved training evidence changed")
    cutoff = frozen["training_cutoff"] + EMBARGO
    rows = [r for r in resolved(test) if r["decision_at"] >= cutoff]
    stats = summary(rows, MIN_TEST, MIN_TEST_CLASS)
    fitted = frozen["fit"]
    ready = fitted["status"] == "FROZEN_RESEARCH_MODEL" and stats["passes_minimum"]
    result = {"schema": 1, "model": MODEL, "status": "HISTORICAL_HOLDOUT_SCORED" if ready
              else "INSUFFICIENT_EVIDENCE", "model_sha256": frozen["model_sha256"],
              "evaluation_checkpoint": evaluation_checkpoint, "earliest_test_decision": cutoff,
              "evaluation_cohort_sha256": scenario.sha(test), "sample": stats,
              "evaluation_exclusions": test["exclusions"],
              "unresolved_post_embargo": sum(r["status"] != "RESOLVED" and r["decision_at"] >= cutoff
                                             for r in test["rows"]),
              "baseline": metrics(rows, fitted, False) if ready else None,
              "conditional": metrics(rows, fitted, True) if ready else None,
              "calibration_verified": False, "prospective_commitment_verified": False,
              "source_authentication_verified": False, "profitability_verified": False,
              "official_oos": False, "new_order_authorized": False,
              "resource_acquisition_authorized": False,
              "limitations": ["Historical reconstruction; no independent prospective timestamp.",
                              "Reliability and ECE are descriptive; no calibration fit on holdout.",
                              "Price-path labels are not executable P&L."]}
    result["evaluation_sha256"] = scenario.sha(result)
    return result


def read(path):
    with path.open("rb") as stream:
        raw = stream.read(MAX_ARTIFACT+1)
    if len(raw) > MAX_ARTIFACT:
        raise ValueError("artifact byte budget exceeded")
    obj = contracts.parse(raw)
    if not isinstance(obj, dict):
        raise ValueError("artifact must be a JSON object")
    return obj


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--frozen", type=Path)
    parser.add_argument("action", choices=("freeze", "evaluate"))
    args = parser.parse_args()
    try:
        req = read(args.request)
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        if args.action == "freeze":
            if set(req) != {"source", "training_checkpoint"} or args.frozen is not None:
                raise ValueError("invalid freeze request")
            pin = req["training_checkpoint"]
        else:
            if set(req) != {"evaluation_checkpoint"} or args.frozen is None:
                raise ValueError("invalid evaluation request")
            pin = req["evaluation_checkpoint"]
        if (not isinstance(pin, dict) or set(pin) != {"seq", "event_hash"}
                or type(pin["seq"]) is not int or not 1 <= pin["seq"] <= cohort.MAX_EVENTS
                or not isinstance(pin["event_hash"], str) or not gateway.HASH.fullmatch(pin["event_hash"])):
            raise ValueError("invalid checkpoint")
        events = Journal(args.db).history((pin["seq"], pin["event_hash"]))[:pin["seq"]]
        result = freeze(events, pin, req["source"]) if args.action == "freeze" else evaluate(
            events, read(args.frozen), pin)
        data = scenario.encoded(result)
        if len(data) + 1 > MAX_ARTIFACT:
            raise ValueError("artifact byte budget exceeded")
        with args.output.open("xb") as stream:
            stream.write(data + b"\n")
        print(json.dumps({"model": MODEL, "status": result.get("status", result.get("fit", {}).get("status")),
                          "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Probabilistic research rejected: " + str(exc) + "\n")


if __name__ == "__main__":
    main()

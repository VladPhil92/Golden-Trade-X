"""Pinned, partitioned scenario datasets with separate causal features and labels."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sqlite3
from pathlib import Path

from scripts import agent_capture_session as session
from scripts import agent_capability_contracts as contracts
from scripts import agent_evidence_gateway as gateway
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_cohort as cohort
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal

MODEL = "GTX_HISTORICAL_SCENARIO_DATASET_V1"
MAX_REQUEST = 16384
MAX_OUTPUT = 32 * 1024**2
FEATURES = ("momentum_direction", "timeframe_alignment", "range_width_bps",
            "distance_to_upper_bps", "distance_from_lower_bps")
PARTITIONS = ("training", "evaluation", "monitor")


def request(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_REQUEST:
        raise ValueError("invalid dataset request size")
    obj = contracts.parse(raw)
    if (not isinstance(obj, dict) or set(obj) != {"schema", "source", "training_checkpoint",
                                                "evaluation_checkpoint", "monitor_checkpoint"}
            or type(obj["schema"]) is not int or obj["schema"] != 1):
        raise ValueError("invalid dataset request")
    prob.source_contract(obj["source"])
    pins = [obj[k+"_checkpoint"] for k in PARTITIONS]
    if pins[2] is None:
        pins.pop()
    for pin in pins:
        if (not isinstance(pin, dict) or set(pin) != {"seq", "event_hash"}
                or type(pin["seq"]) is not int or not 1 <= pin["seq"] <= cohort.MAX_EVENTS
                or not isinstance(pin["event_hash"], str) or not gateway.HASH.fullmatch(pin["event_hash"])):
            raise ValueError("invalid dataset checkpoint")
    if any(a["seq"] >= b["seq"] for a,b in zip(pins,pins[1:])):
        raise ValueError("dataset checkpoints must be strictly increasing")
    return obj


def checked_cohort(events, source):
    # Reuse durable slot validation where that contract exists. Never
    # infer a legacy schedule. Reject an archive with unknown source identity.
    if any(e["event_id"] == "session-open" or e["input"].get("model") == session.MODEL
           for e in events[1:]):
        session.validate_history(events)
    for event in events:
        gateway.require_no_authority(event["output"])
        if event["kind"] == "CYCLE" and event["output"].get("reason") == "MARKET_OBSERVATION_ARCHIVED":
            manifest = event["input"].get("capture_manifest")
            if not isinstance(manifest, dict) or not isinstance(manifest.get("server"), str) or not manifest["server"].strip():
                raise ValueError("archive source identity missing")
    return cohort.collect(events, source)


def feature_row(row):
    c = row["contract"]
    levels = c["levels"]
    close = levels["anchor_close"]
    lower, upper = levels["lower"], levels["upper"]
    values = {"momentum_direction": c["momentum_direction"], "timeframe_alignment": c["alignment"],
              "range_width_bps": (upper-lower)/close*10000,
              "distance_to_upper_bps": (upper-close)/close*10000,
              "distance_from_lower_bps": (close-lower)/close*10000}
    if not all(math.isfinite(values[k]) and values[k] >= 0 for k in FEATURES[2:]):
        raise ValueError("invalid normalized range feature")
    return {"row_id": row["event_hash"], "origin_seq": row["seq"],
            "observed_at_utc": row["observed_at"], "decision_at_utc": row["decision_at"],
            "horizon_start_utc": c["horizon"]["start_utc"], "horizon_end_utc": c["horizon"]["end_utc"],
            "features": values, "quality_flags": c["m15_quality_flags"],
            "origin_contract_sha256": scenario.sha(c)}


def label_row(row, pin, cutoff):
    f = feature_row(row)
    if not f["observed_at_utc"] <= f["decision_at_utc"] < f["horizon_start_utc"] < f["horizon_end_utc"]:
        raise ValueError("invalid scenario origin chronology")
    status = row["status"]
    evidence = row["outcome_evidence"]
    if status == "RESOLVED":
        if (row["label"] not in scenario.OUTCOMES or type(row["volatility_expansion"]) is not bool
                or not f["horizon_end_utc"] <= row["outcome_available_at"] <= cutoff
                or len(evidence) != scenario.HORIZON_BARS
                or any(not row["seq"] < e["seq"] <= pin["seq"] for e in evidence)):
            raise ValueError("invalid scenario label chronology")
    elif (status != "UNRESOLVED" or evidence or any(row[k] is not None for k in
                                                    ("label","volatility_expansion","outcome_available_at"))):
        raise ValueError("invalid unresolved label")
    return {"row_id": f["row_id"], "status": status, "primary_class": row["label"],
            "volatility_expansion": row["volatility_expansion"],
            "label_available_at_utc": row["outcome_available_at"], "outcome_evidence": evidence}


def reconcile(previous, later):
    indexed = {r["event_hash"]: r for r in later["rows"]}
    if len(indexed) != len(later["rows"]):
        raise ValueError("duplicate cohort identity")
    for row in previous["rows"]:
        current = indexed.get(row["event_hash"])
        if current is None or feature_row(row) != feature_row(current):
            raise ValueError("origin feature revision across checkpoints")
        if row["status"] == "RESOLVED" and scenario.encoded(row) != scenario.encoded(current):
            raise ValueError("resolved label revision across checkpoints")


def partition(name, data, pin, earliest):
    rows = [r for r in data["rows"] if r["decision_at"] >= earliest]
    features = [feature_row(r) for r in rows]
    labels = [label_row(r, pin, data["cutoff"]) for r in rows]
    if len({f["row_id"] for f in features}) != len(features):
        raise ValueError("duplicate partition identity")
    if any(a["horizon_end_utc"] > b["horizon_start_utc"] for a,b in zip(features,features[1:])):
        raise ValueError("overlapping partition horizons")
    resolved = [r for r in rows if r["status"] == "RESOLVED"]
    minimum, per_class = ((prob.MIN_TRAIN, prob.MIN_TRAIN_CLASS) if name == "training"
                          else (prob.MIN_TEST, prob.MIN_TEST_CLASS))
    result = {"checkpoint": pin, "cutoff_utc": data["cutoff"], "earliest_decision_utc": earliest,
              "features": features, "labels": labels,
              "features_sha256": scenario.sha(features), "labels_sha256": scenario.sha(labels),
              "cohort_sha256": scenario.sha(data), "cohort_prefix_exclusions": data["exclusions"],
              "origins_before_partition_start": len(data["rows"])-len(rows),
              "unresolved": len(rows)-len(resolved),
              "sample": prob.summary(resolved, minimum, per_class)}
    result["partition_sha256"] = scenario.sha(result)
    return result


def build(events, req):
    parts = {}
    previous = None
    previous_cutoff = None
    used = set()
    for name in PARTITIONS:
        pin = req[name+"_checkpoint"]
        if pin is None:
            parts[name] = None
            continue
        prefix = prob.pinned(events, pin)
        data = checked_cohort(prefix, req["source"])
        earliest = 0 if previous_cutoff is None else previous_cutoff+prob.EMBARGO
        if data["cutoff"] < earliest:
            raise ValueError("checkpoint does not satisfy chronological embargo")
        if previous is not None:
            reconcile(previous, data)
        part = partition(name, data, pin, earliest)
        ids = {r["row_id"] for r in part["features"]}
        if used & ids:
            raise ValueError("partition origin reuse")
        used.update(ids)
        parts[name] = part
        previous, previous_cutoff = data, data["cutoff"]
    ready = all(parts[k] is not None and parts[k]["sample"]["passes_minimum"]
                for k in ("training","evaluation"))
    monitor_ready = parts["monitor"] is not None and parts["monitor"]["sample"]["passes_minimum"]
    return {"schema": 1, "model": MODEL,
            "status": "HISTORICAL_SAMPLE_FLOORS_MET" if ready else "INSUFFICIENT_SAMPLE_EVIDENCE",
            "source": req["source"], "feature_schema": list(FEATURES),
            "label_schema": {"primary_classes": list(scenario.OUTCOMES), "volatility_expansion": "SEPARATE_BINARY"},
            "partition_policy": prob.policy(), "partitions": parts, "monitor_floor_met": monitor_ready,
            "training_performed": False, "economic_labels_available": False,
            "source_authentication_verified": False, "prospective_commitment_verified": False,
            "calibration_verified": False, "profitability_verified": False, "official_oos": False,
            "strategy_promotion_authorized": False, "new_order_authorized": False,
            "resource_acquisition_authorized": False, "journal_mutation_authorized": False,
            "limitations": ["Features are causal within the declared local archive clock; no external attestation.",
                            "Only resolved labels within each own pinned prefix can be used for supervised learning.",
                            "Metadata, row IDs, timestamps and quality flags are not model features.",
                            "No scaling, imputation, model fit, economic returns or independent prospective test."]}


def report(db, raw):
    req = request(raw)
    pin = req["monitor_checkpoint"] or req["evaluation_checkpoint"]
    events = Journal(db).history((pin["seq"], pin["event_hash"]))[:pin["seq"]]
    result = build(events, req)
    result["request_sha256"] = hashlib.sha256(raw).hexdigest()
    result["dataset_sha256"] = scenario.sha(result)
    if len(scenario.encoded(result))+1 > MAX_OUTPUT:
        raise ValueError("dataset output budget exceeded")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("db","request","output"):
        parser.add_argument("--"+k, type=Path, required=True)
    parser.add_argument("action", choices=("create","verify"))
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".json":
            raise ValueError("dataset JSON path required")
        with args.request.open("rb") as stream:
            result = report(args.db, stream.read(MAX_REQUEST+1))
        expected = scenario.encoded(result)+b"\n"
        if args.action == "create":
            with args.output.open("xb") as stream:
                stream.write(expected)
        else:
            with args.output.open("rb") as stream:
                actual = stream.read(MAX_OUTPUT+1)
            if actual != expected:
                raise ValueError("dataset differs from original pinned evidence")
        print(json.dumps({"status": result["status"], "action": args.action,
                          "dataset_sha256": result["dataset_sha256"], "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Historical dataset rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

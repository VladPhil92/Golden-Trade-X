"""Read-only predictive-deterioration diagnostics for a frozen GTX model.

Compare pinned holdout predictions with strictly later observations. No model
update, trading decision, live monitoring service or financial-return estimate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sqlite3
from collections import defaultdict
from pathlib import Path

try:
    from scripts.agent_memory import Journal, canonical
    from scripts.agent_frozen_learning import evaluate, read_json, key, scores
except ModuleNotFoundError:
    from agent_memory import Journal, canonical
    from agent_frozen_learning import evaluate, read_json, key, scores

VERSION = "PREDICTIVE_DRIFT_DIAGNOSTIC_V1"
MIN_ROWS = 100
MIN_CLASS = 20
MIN_SPAN = 7*86400
SEPARATION = 7*86400
BRIER_DELTA = .05
LOG_LOSS_DELTA = .10
FALLBACK_LIMIT = .20
BASE_RATE_DELTA = .20


def identity(row):
    return (*key(row), row["event_id"], row["event_hash"])


def index_predictions(rows):
    result = {}
    for r in rows:
        ident = identity(r)
        if ident in result:
            raise ValueError("duplicate prediction identity")
        if (type(r["observed_up"]) is not int or r["observed_up"] not in (0, 1)
                or not r["as_of"] < r["target_start"] < r["target_end"]
                <= r["outcome_available_at"]
                or type(r["unseen_feature_fallback"]) is not bool):
            raise ValueError("invalid prediction chronology or label")
        for name in ("probability_up", "base_probability_up"):
            p = r[name]
            if type(p) not in (int, float) or not math.isfinite(p) or not 0 < p < 1:
                raise ValueError("invalid probability")
        result[ident] = r
    return result


def window_metrics(rows):
    n = len(rows)
    up = sum(r["observed_up"] for r in rows)
    span = (max(r["as_of"] for r in rows)-min(r["as_of"] for r in rows)) if rows else 0
    adequate = n >= MIN_ROWS and min(up, n-up) >= MIN_CLASS and span >= MIN_SPAN
    result = {"resolved": n, "up": up, "down": n-up, "span_seconds": span,
              "passes_minimum": adequate, "scores": None}
    if adequate:
        result.update(scores={
            "conditional": scores([(r["probability_up"], r["observed_up"]) for r in rows]),
            "training_base_rate": scores([(r["base_probability_up"], r["observed_up"]) for r in rows]),
            "neutral": scores([(.5, r["observed_up"]) for r in rows]),
            "observed_up_rate": up/n,
            "fallback_rate": sum(r["unseen_feature_fallback"] for r in rows)/n,
        })
    return result


def reaches(value, limit):
    """Inclusive threshold despite binary floating-point representation."""
    return value >= limit or math.isclose(value, limit, rel_tol=0, abs_tol=1e-12)


def compare_windows(reference, monitor):
    earlier, later = window_metrics(reference), window_metrics(monitor)
    result = {"reference": earlier, "monitor": later,
              "status": "INSUFFICIENT_WINDOW_EVIDENCE", "deltas": None, "alerts": []}
    if not earlier["passes_minimum"] or not later["passes_minimum"]:
        return result
    a, b = earlier["scores"], later["scores"]
    delta = {"brier": b["conditional"]["brier"]-a["conditional"]["brier"],
             "log_loss": b["conditional"]["log_loss"]-a["conditional"]["log_loss"],
             "observed_up_rate": b["observed_up_rate"]-a["observed_up_rate"],
             "fallback_rate": b["fallback_rate"]-a["fallback_rate"]}
    alerts = []
    if reaches(delta["brier"], BRIER_DELTA):
        alerts.append("BRIER_DETERIORATION")
    if reaches(delta["log_loss"], LOG_LOSS_DELTA):
        alerts.append("LOG_LOSS_DETERIORATION")
    if b["conditional"]["brier"] >= min(b["training_base_rate"]["brier"], b["neutral"]["brier"]):
        alerts.append("NO_BRIER_ADVANTAGE_OVER_SIMPLE_BASELINES")
    if reaches(b["fallback_rate"], FALLBACK_LIMIT):
        alerts.append("HIGH_UNSEEN_FEATURE_FALLBACK")
    if reaches(abs(delta["observed_up_rate"]), BASE_RATE_DELTA):
        alerts.append("OBSERVED_CLASS_RATE_SHIFT")
    result.update(deltas=delta, alerts=alerts,
                  status="REVIEW_REQUIRED" if alerts else "NO_HEURISTIC_ALERT")
    return result


def diagnostic(events, model, reference_pin, monitor_pin):
    if monitor_pin["seq"] <= reference_pin["seq"]:
        raise ValueError("monitor checkpoint must follow reference checkpoint")
    reference = evaluate(events, model, reference_pin)
    current = evaluate(events, model, monitor_pin)
    reference_rows = index_predictions(reference["predictions"])
    current_rows = index_predictions(current["predictions"])
    # A later revision of the reference outcome invalidates the comparison.
    for ident, row in reference_rows.items():
        if ident not in current_rows or canonical(row) != canonical(current_rows[ident]):
            raise ValueError("reference prediction evidence changed; reconcile before monitoring")
    cutoff = reference["evaluation_cutoff"]
    eligible_from = cutoff+SEPARATION
    end = current["evaluation_cutoff"]
    groups = defaultdict(lambda: ([], []))
    for m in model["groups"]:
        groups[key(m)]
    for row in reference_rows.values():
        groups[key(row)][0].append(row)
    for ident, row in current_rows.items():
        if ident in reference_rows:
            continue
        if eligible_from <= row["as_of"] < row["target_start"] < row["target_end"] <= row["outcome_available_at"] <= end:
            groups[key(row)][1].append(row)
    segments = []
    for (server, symbol, offset), (a, b) in sorted(groups.items()):
        segments.append({"server": server, "symbol": symbol, "offset": offset,
                         **compare_windows(a, b)})
    status = ("REVIEW_REQUIRED" if any(s["status"] == "REVIEW_REQUIRED" for s in segments)
              else "INSUFFICIENT_WINDOW_EVIDENCE" if not segments or any(
                  s["status"] == "INSUFFICIENT_WINDOW_EVIDENCE" for s in segments)
              else "NO_HEURISTIC_ALERT")
    return {"schema": 1, "model": VERSION, "status": status,
            "scope": "RETROSPECTIVE_DESCRIPTIVE_MONITORING_ONLY",
            "frozen_model_sha256": hashlib.sha256(canonical(model).encode("utf-8")).hexdigest(),
            "training_checkpoint": model["training_checkpoint"],
            "reference_checkpoint": reference["evaluation_checkpoint"],
            "monitor_checkpoint": current["evaluation_checkpoint"],
            "reference_cutoff": cutoff, "monitor_eligible_from": eligible_from,
            "monitor_cutoff": end, "reference_predictions_rechecked": len(reference_rows),
            "reference_rejected_archives": reference["rejected_evaluation_archives"],
            "monitor_rejected_archives": current["rejected_evaluation_archives"],
            "policy": {"min_rows": MIN_ROWS, "min_per_class": MIN_CLASS, "min_span_seconds": MIN_SPAN,
                       "separation_seconds": SEPARATION, "brier_delta": BRIER_DELTA,
                       "log_loss_delta": LOG_LOSS_DELTA, "fallback_limit": FALLBACK_LIMIT,
                       "base_rate_delta": BASE_RATE_DELTA},
            "segments": segments, "statistical_significance_verified": False,
            "calibration_verified": False, "profitability_verified": False,
            "source_authentication_verified": False, "automatic_retraining_authorized": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("db", "model", "reference-checkpoint", "monitor-checkpoint", "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    args = parser.parse_args()
    try:
        report = diagnostic(Journal(args.db).history(), read_json(args.model),
                            read_json(args.reference_checkpoint), read_json(args.monitor_checkpoint))
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, allow_nan=False)
            handle.write("\n")
        print(json.dumps({k: report[k] for k in ("model", "status", "segments",
                                                "new_order_authorized")}, indent=2))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error) as exc:
        parser.exit(2, "GTX drift diagnostic rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

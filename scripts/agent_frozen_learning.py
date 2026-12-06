"""Frozen chronological probabilistic benchmark for GTX research observations.

No broker, network, order, scheduler or model promotion interface.
The target is the direction of the semantic engine's future full M15 bar,
conditional on resolved, nonflat directional hypotheses; it is not trade P&L.
"""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

try:
    from scripts.agent_memory import Journal, canonical, strict_json, MAX_PAYLOAD_BYTES
    from scripts.agent_semantic_memory import evidence_report, VERSION as EVIDENCE_VERSION
except ModuleNotFoundError:
    from agent_memory import Journal, canonical, strict_json, MAX_PAYLOAD_BYTES
    from agent_semantic_memory import evidence_report, VERSION as EVIDENCE_VERSION

VERSION = "FROZEN_DIRECTIONAL_BENCHMARK_V1"
MIN_TRAIN = 200
MIN_TEST = 100
MIN_TRAIN_CLASS = 30
MIN_TEST_CLASS = 20
MIN_SPAN_SECONDS = 7 * 86400
EMBARGO_SECONDS = 86400
SHRINKAGE = 20


class Prefix:
    """In-memory view of an already hash-verified immutable journal prefix."""
    def __init__(self, events):
        self.events = events

    def history(self, checkpoint=None):
        if checkpoint is not None:
            raise ValueError("prefix does not accept additional checkpoints")
        return self.events


def checkpoint(events):
    last = events[-1]
    return {"seq": last["seq"], "event_hash": last["event_hash"]}


def prefix(events, pin):
    if not isinstance(pin, dict) or set(pin) != {"seq", "event_hash"}:
        raise ValueError("invalid checkpoint fields")
    seq = pin["seq"]
    if type(seq) is not int or not 1 <= seq <= len(events):
        raise ValueError("checkpoint unavailable")
    if events[seq-1]["event_hash"] != pin["event_hash"]:
        raise ValueError("checkpoint hash mismatch")
    return events[:seq]


def key(row):
    return row["server"], row["symbol"], row["offset"]


def feature(row):
    direction = row["expected_direction"]
    trend = "TREND_UP" if direction == 1 else "TREND_DOWN"
    aligned = sum(row["regimes"][tf] == trend for tf in ("H1", "H4"))
    return ("UP" if direction == 1 else "DOWN") + ":" + str(aligned)


def resolved(rows, cutoff):
    return [r for r in rows if r["status"] == "RESOLVED"
            and r["expected_direction"] in (-1, 1)
            and r["observed_direction"] in (-1, 1)
            and r["as_of"] <= r["archived_at"] < r["target_start"]
            < r["target_end"] <= r["outcome_available_at"] <= cutoff]


def sample_summary(rows, minimum, minimum_class):
    n = len(rows)
    up = sum(r["observed_direction"] == 1 for r in rows)
    span = max((r["as_of"] for r in rows), default=0) - min(
        (r["as_of"] for r in rows), default=0)
    return {"resolved": n, "up": up, "down": n-up, "span_seconds": span,
            "passes_minimum": n >= minimum and min(up, n-up) >= minimum_class
            and span >= MIN_SPAN_SECONDS}


def fit_groups(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[key(row)].append(row)
    result = []
    for (server, symbol, offset), group in sorted(groups.items()):
        sample = sample_summary(group, MIN_TRAIN, MIN_TRAIN_CLASS)
        model = {"server": server, "symbol": symbol, "offset": offset,
                 "sample": sample, "status": "INSUFFICIENT_TRAINING_EVIDENCE",
                 "base_probability_up": None, "conditional": {}}
        if sample["passes_minimum"]:
            p = (sample["up"]+1)/(sample["resolved"]+2)
            counts = defaultdict(lambda: [0, 0])
            for r in group:
                bucket = counts[feature(r)]
                bucket[0] += 1
                bucket[1] += r["observed_direction"] == 1
            model.update(status="FROZEN_RESEARCH_MODEL", base_probability_up=p,
                         conditional={f: {"count": n, "up": up,
                                          "probability_up": (up+SHRINKAGE*p)/(n+SHRINKAGE)}
                                      for f, (n, up) in sorted(counts.items())})
        result.append(model)
    return result


def policy():
    return {"train_minimum": MIN_TRAIN, "test_minimum": MIN_TEST,
            "train_minimum_per_class": MIN_TRAIN_CLASS,
            "test_minimum_per_class": MIN_TEST_CLASS,
            "minimum_span_seconds": MIN_SPAN_SECONDS, "embargo_seconds": EMBARGO_SECONDS,
            "shrinkage": SHRINKAGE, "target": "FIRST_FULL_FUTURE_M15_OPEN_TO_CLOSE_NONFLAT",
            "features": ["hypothesis_direction", "higher_timeframes_aligned_count"]}


def freeze(events, training_checkpoint):
    train = prefix(events, training_checkpoint)
    cutoff = train[-1]["event_time"]
    evidence = evidence_report(Prefix(train))
    rows = resolved(evidence["outcomes"], cutoff)
    models = fit_groups(rows)
    ready = any(m["status"] == "FROZEN_RESEARCH_MODEL" for m in models)
    return {"schema": 1, "model": VERSION, "evidence_version": EVIDENCE_VERSION,
            "status": "FROZEN_RESEARCH_MODEL" if ready else "INSUFFICIENT_TRAINING_EVIDENCE",
            "training_checkpoint": checkpoint(train), "training_cutoff": cutoff,
            "training_status_counts": evidence["status_counts"],
            "rejected_training_archives": len(evidence["rejected_archives"]),
            "policy": policy(), "groups": models,
            "calibration_verified": False, "profitability_verified": False,
            "source_authentication_verified": False, "new_order_authorized": False,
            "resource_acquisition_authorized": False}


def scores(predictions):
    n = len(predictions)
    if not n:
        return None
    return {"brier": sum((p-y)**2 for p, y in predictions)/n,
            "log_loss": -sum(y*math.log(p)+(1-y)*math.log1p(-p)
                             for p, y in predictions)/n}


def verify_training_evidence(training_rows, later_rows):
    """Fail closed if later evidence revises or invalidates any training row."""
    def identity(row):
        return (*key(row), row["event_id"], row["event_hash"])

    later = {}
    for row in later_rows:
        ident = identity(row)
        if ident in later:
            raise ValueError("ambiguous later observation identity")
        later[ident] = row
    for row in training_rows:
        current = later.get(identity(row))
        if current is None or canonical(current) != canonical(row):
            raise ValueError("training evidence changed; reconcile journal before evaluation: "
                             + row["event_id"])
    return len(training_rows)


def evaluate(events, model, evaluation_checkpoint):
    # Reproduce the frozen artifact using ONLY its training prefix.
    frozen = freeze(events, model["training_checkpoint"])
    if canonical(model) != canonical(frozen):
        raise ValueError("frozen artifact does not reproduce from training prefix")
    holdout = prefix(events, evaluation_checkpoint)
    if len(holdout) <= model["training_checkpoint"]["seq"]:
        raise ValueError("evaluation checkpoint must follow training checkpoint")
    cutoff = model["training_cutoff"]
    end = holdout[-1]["event_time"]
    evidence = evidence_report(Prefix(holdout))
    training_evidence = evidence_report(Prefix(prefix(events, model["training_checkpoint"])))
    checked = verify_training_evidence(resolved(training_evidence["outcomes"], cutoff),
                                       evidence["outcomes"])
    # Exclude observations made during training or embargo; archive time alone
    # cannot turn a retrospectively imported observation into a forecast.
    eligible = [r for r in evidence["outcomes"] if r["as_of"] >= cutoff+EMBARGO_SECONDS
                and r["archived_at"] >= cutoff+EMBARGO_SECONDS]
    grouped = defaultdict(list)
    for row in eligible:
        grouped[key(row)].append(row)
    models = {(m["server"], m["symbol"], m["offset"]): m for m in model["groups"]}
    summaries, predictions = [], []
    for k in sorted(set(grouped) | set(models)):
        group = grouped[k]
        rows = resolved(group, end)
        sample = sample_summary(rows, MIN_TEST, MIN_TEST_CLASS)
        m = models.get(k)
        ready = m is not None and m["status"] == "FROZEN_RESEARCH_MODEL"
        status = ("NO_FROZEN_MODEL" if not ready else "INSUFFICIENT_HOLDOUT_EVIDENCE"
                  if not sample["passes_minimum"] else "DESCRIPTIVE_HOLDOUT_SCORES")
        metrics = None
        if status == "DESCRIPTIVE_HOLDOUT_SCORES":
            base, conditional, neutral = [], [], []
            hits = 0
            for r in rows:
                y = int(r["observed_direction"] == 1)
                p0 = m["base_probability_up"]
                bucket = m["conditional"].get(feature(r))
                p = bucket["probability_up"] if bucket else p0
                base.append((p0, y))
                conditional.append((p, y))
                neutral.append((0.5, y))
                hits += r["directional_hit"]
                predictions.append({"event_id": r["event_id"], "event_hash": r["event_hash"],
                                    "server": k[0], "symbol": k[1], "offset": k[2],
                                    "as_of": r["as_of"], "target_start": r["target_start"],
                                    "target_end": r["target_end"],
                                    "outcome_available_at": r["outcome_available_at"],
                                    "outcome_event_id": r["outcome_event_id"],
                                    "probability_up": p, "base_probability_up": p0,
                                    "observed_up": y, "unseen_feature_fallback": bucket is None})
            metrics = {"conditional": scores(conditional), "training_base_rate": scores(base),
                       "neutral": scores(neutral), "hypothesis_direction_accuracy": hits/len(rows)}
        summaries.append({"server": k[0], "symbol": k[1], "offset": k[2], "status": status,
                          "status_counts": dict(sorted(Counter(r["status"] for r in group).items())),
                          "sample": sample, "metrics": metrics})
    return {"schema": 1, "model": VERSION, "training_checkpoint": model["training_checkpoint"],
            "evaluation_checkpoint": checkpoint(holdout), "training_cutoff": cutoff,
            "eligible_from": cutoff+EMBARGO_SECONDS, "evaluation_cutoff": end,
            "groups": summaries, "predictions": predictions,
            "training_rows_rechecked": checked,
            "rejected_evaluation_archives": len(evidence["rejected_archives"]),
            "scope": "RETROSPECTIVE_FROZEN_PREFIX_BENCHMARK_NOT_PROSPECTIVE_ATTESTATION",
            "calibration_verified": False, "profitability_verified": False,
            "source_authentication_verified": False, "new_order_authorized": False,
            "resource_acquisition_authorized": False}


def read_json(path):
    with Path(path).open("rb") as handle:
        raw = handle.read(MAX_PAYLOAD_BYTES+1)
    if len(raw) > MAX_PAYLOAD_BYTES:
        raise ValueError("input file exceeds limit")
    return strict_json(raw.decode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    fit = sub.add_parser("freeze")
    fit.add_argument("--checkpoint", required=True, type=Path)
    test = sub.add_parser("evaluate")
    test.add_argument("--model", required=True, type=Path)
    test.add_argument("--checkpoint", required=True, type=Path)
    for command in (fit, test):
        command.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        events = Journal(args.db).history()
        pin = read_json(args.checkpoint)
        result = (freeze(events, pin) if args.command == "freeze"
                  else evaluate(events, read_json(args.model), pin))
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2, allow_nan=False)
            handle.write("\n")
        print(json.dumps({"model": VERSION, "groups": result["groups"],
                          "new_order_authorized": False}, indent=2))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error) as exc:
        parser.exit(2, "GTX frozen benchmark rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

"""Frozen contextual strategy selection on archived directional evidence.

Offline research only. Directional utility is not trade return or account P&L.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

try:
    from scripts.agent_memory import Journal, strict_json
    from scripts.agent_frozen_learning import Prefix, prefix, checkpoint, verify_training_evidence
    from scripts.agent_strategy_comparison import comparison_report, ALL_STRATEGIES, BASELINE, VERSION
    from scripts.agent_capture_session import MODEL as SESSION_MODEL, validate_history
    from scripts.agent_evidence_extraction import encoded, digest
except ModuleNotFoundError:
    from agent_memory import Journal, strict_json
    from agent_frozen_learning import Prefix, prefix, checkpoint, verify_training_evidence
    from agent_strategy_comparison import comparison_report, ALL_STRATEGIES, BASELINE, VERSION
    from agent_capture_session import MODEL as SESSION_MODEL, validate_history
    from agent_evidence_extraction import encoded, digest

MODEL = "QRL_FROZEN_REGIME_SELECTOR_V1"
REGIMES = ("TREND_UP", "TREND_DOWN", "RANGE_OR_TRANSITION", "VOLATILITY_SPIKE")
TIMEFRAMES = ("M15", "H1", "H4")
MIN_TRAIN = 200
MIN_TRAIN_CLASS = 30
MIN_TRAIN_SIGNALS = 30
MIN_TRAIN_SPAN = 7*86400
MIN_CONTEXT = 50
MIN_CONTEXT_CLASS = 10
MIN_CONTEXT_SIGNALS = 20
MIN_CONTEXT_SPAN = 3*86400
MIN_TEST = 100
MIN_TEST_CLASS = 20
MIN_TEST_SPAN = 7*86400
EMBARGO = 86400
MAX_ROWS = 10000
MAX_ARTIFACT_BYTES = 16*1024**2


def source(row):
    return row["server"], row["symbol"], row["offset"]


def context(row):
    regimes = row["regimes"]
    if set(regimes) != set(TIMEFRAMES) or any(regimes[t] not in REGIMES for t in TIMEFRAMES):
        raise ValueError("unknown regime context")
    return "/".join(regimes[t] for t in TIMEFRAMES)


def validate_candidates(row):
    c = row["candidates"]
    if not isinstance(c, dict) or set(c) != set(ALL_STRATEGIES) or any(
            type(v) is not int or v not in (-1, 0, 1) for v in c.values()):
        raise ValueError("invalid strategy candidates")


def verified_rows(events):
    # Preserve the R1 session contract when it is present; legacy journals
    # remain supported without inferring a schedule.
    if any(e["event_id"] == "session-open" or (
            isinstance(e["input"], dict) and e["input"].get("model") == SESSION_MODEL) for e in events[1:]):
        validate_history(events)
    r = comparison_report(Prefix(events))
    if r["journal_checkpoint"] != checkpoint(events):
        raise ValueError("comparison checkpoint mismatch")
    if len(r["windows"]) > MAX_ROWS or len(r["rejected_archives"]) > MAX_ROWS:
        raise ValueError("regime dataset row limit exceeded")
    return r


def resolved(rows, cutoff):
    result, targets = [], set()
    for row in rows:
        if row["status"] != "RESOLVED":
            continue
        validate_candidates(row)
        context(row)
        if (type(row["observed_direction"]) is not int or row["observed_direction"] not in (-1, 1)
                or not row["as_of"] <= row["archived_at"] < row["target_start"]
                < row["target_end"] <= row["outcome_available_at"] <= cutoff):
            raise ValueError("invalid resolved chronology")
        key = (*source(row), row["target_start"], row["target_end"])
        if key in targets:
            raise ValueError("duplicate resolved target")
        targets.add(key)
        result.append(row)
    return result


def sample(rows, minimum, per_class, span):
    n = len(rows)
    up = sum(r["observed_direction"] == 1 for r in rows)
    duration = max((r["as_of"] for r in rows), default=0)-min((r["as_of"] for r in rows), default=0)
    return {"resolved": n, "up": up, "down": n-up, "span_seconds": duration,
            "passes_floor": n >= minimum and min(up, n-up) >= per_class and duration >= span}


def score(directions, outcomes):
    hits = sum(d != 0 and d == y for d, y in zip(directions, outcomes, strict=True))
    misses = sum(d != 0 and d != y for d, y in zip(directions, outcomes, strict=True))
    n = len(outcomes)
    signals = hits+misses
    return {"opportunities": n, "signals": signals, "hits": hits, "misses": misses,
            "abstentions": n-signals, "directional_accuracy": hits/signals if signals else None,
            "mean_directional_utility": (hits-misses)/n if n else None}


def strategy_scores(rows):
    outcomes = [r["observed_direction"] for r in rows]
    return {name: score([r["candidates"][name] for r in rows], outcomes) for name in ALL_STRATEGIES}


def choose(scores, minimum_signals):
    # Deterministic fixed-order tie break. Require positive observed utility.
    eligible = [a for a in ALL_STRATEGIES if scores[a]["signals"] >= minimum_signals
                and scores[a]["mean_directional_utility"] > 0]
    return max(eligible, key=lambda a: scores[a]["mean_directional_utility"]) if eligible else None


def fit_group(key, rows):
    summary = sample(rows, MIN_TRAIN, MIN_TRAIN_CLASS, MIN_TRAIN_SPAN)
    scores = strategy_scores(rows)
    static = choose(scores, MIN_TRAIN_SIGNALS) if summary["passes_floor"] else None
    grouped = defaultdict(list)
    for r in rows:
        grouped[context(r)].append(r)
    buckets = {}
    for name, group in sorted(grouped.items()):
        s = sample(group, MIN_CONTEXT, MIN_CONTEXT_CLASS, MIN_CONTEXT_SPAN)
        metrics = strategy_scores(group)
        winner = choose(metrics, MIN_CONTEXT_SIGNALS) if s["passes_floor"] and static else None
        # Only substitute a context-specific rule if it beats the frozen
        # static rule on the same training opportunities, not unmatched trades.
        if winner and metrics[winner]["mean_directional_utility"] <= metrics[static]["mean_directional_utility"]:
            winner = None
        buckets[name] = {"sample": s, "scores": metrics, "override": winner}
    return {"server": key[0], "symbol": key[1], "offset": key[2], "training_sample": summary,
            "training_scores": scores, "static_strategy": static, "contexts": buckets,
            "status": "FROZEN_DIRECTIONAL_SELECTOR" if static else "INSUFFICIENT_OR_NONPOSITIVE_TRAINING"}


def policy():
    return {"train_minimum": MIN_TRAIN, "train_minimum_per_class": MIN_TRAIN_CLASS,
            "train_minimum_signals": MIN_TRAIN_SIGNALS, "train_span_seconds": MIN_TRAIN_SPAN,
            "context_minimum": MIN_CONTEXT, "context_minimum_per_class": MIN_CONTEXT_CLASS,
            "context_minimum_signals": MIN_CONTEXT_SIGNALS, "context_span_seconds": MIN_CONTEXT_SPAN,
            "test_minimum": MIN_TEST, "test_minimum_per_class": MIN_TEST_CLASS,
            "test_span_seconds": MIN_TEST_SPAN, "embargo_seconds": EMBARGO,
            "context": list(TIMEFRAMES), "strategies": list(ALL_STRATEGIES),
            "utility": "HIT_PLUS_ONE_MISS_MINUS_ONE_ABSTENTION_ZERO",
            "target": "FIRST_FULL_FUTURE_M15_DIRECTION_NONFLAT"}


def authority():
    return {"profitability_verified": False, "official_oos": False,
            "statistical_significance_verified": False, "source_authentication_verified": False,
            "strategy_promotion_authorized": False, "new_order_authorized": False,
            "resource_acquisition_authorized": False, "actual_account_pnl": None}


def freeze_from_rows(rows, cutoff):
    grouped = defaultdict(list)
    for row in rows:
        grouped[source(row)].append(row)
    return [fit_group(k, group) for k, group in sorted(grouped.items())]


def freeze(events, training_checkpoint):
    train = prefix(events, training_checkpoint)
    cutoff = train[-1]["event_time"]
    evidence = verified_rows(train)
    rows = resolved(evidence["windows"], cutoff)
    groups = freeze_from_rows(rows, cutoff)
    return {"schema": 1, "model": MODEL, "comparison_model": VERSION,
            "training_checkpoint": checkpoint(train), "training_cutoff": cutoff,
            "policy": policy(), "training_status_counts": dict(sorted(Counter(
                r["status"] for r in evidence["windows"]).items())),
            "rejected_training_archives": len(evidence["rejected_archives"]),
            "training_rows_sha256": digest(encoded(rows)), "groups": groups,
            "status": "FROZEN_DIRECTIONAL_SELECTOR" if any(g["static_strategy"] for g in groups)
            else "INSUFFICIENT_TRAINING_EVIDENCE", **authority()}


def decide(model, row):
    # This function consumes only causal candidates and regime labels.
    validate_candidates(row)
    bucket = context(row)
    static = model["static_strategy"] if model else None
    override = model["contexts"].get(bucket, {}).get("override") if model else None
    selected = override or static
    return {"context": bucket, "static_strategy": static, "selected_strategy": selected,
            "context_override": override is not None,
            "adaptive_direction": row["candidates"][selected] if selected else 0,
            "static_direction": row["candidates"][static] if static else 0,
            "baseline_direction": row["candidates"][BASELINE]}


def assess_group(model, group, cutoff):
    rows = resolved(group, cutoff)
    s = sample(rows, MIN_TEST, MIN_TEST_CLASS, MIN_TEST_SPAN)
    ready = model is not None and model["static_strategy"] is not None
    counts = dict(sorted(Counter(r["status"] for r in group).items()))
    result = {"sample": s, "status_counts": counts, "metrics": None, "contexts": [],
              "status": "NO_FROZEN_SELECTOR" if not ready else "INSUFFICIENT_HOLDOUT_EVIDENCE"}
    if not ready or not s["passes_floor"]:
        return result
    evaluated = [(r, decide(model, r)) for r in rows]

    def metrics(items):
        actual = [r["observed_direction"] for r, _ in items]
        out = {name: score([p[name+"_direction"] for _, p in items], actual)
               for name in ("adaptive", "static", "baseline")}
        out["adaptive_minus_static_utility"] = (out["adaptive"]["mean_directional_utility"]
                                                -out["static"]["mean_directional_utility"])
        out["adaptive_minus_baseline_utility"] = (out["adaptive"]["mean_directional_utility"]
                                                  -out["baseline"]["mean_directional_utility"])
        out["override_opportunities"] = sum(p["context_override"] for _, p in items)
        out["direction_changes_vs_static"] = sum(p["adaptive_direction"] != p["static_direction"]
                                                 for _, p in items)
        return out

    by_context = defaultdict(list)
    for item in evaluated:
        by_context[item[1]["context"]].append(item)
    result.update(status="DESCRIPTIVE_HOLDOUT_COMPARISON", metrics=metrics(evaluated),
                  contexts=[{"context": k, "descriptive_only": True, **metrics(v)}
                            for k, v in sorted(by_context.items())])
    return result


def evaluate(events, artifact, evaluation_checkpoint):
    training = prefix(events, artifact["training_checkpoint"])
    frozen = freeze(events, artifact["training_checkpoint"])
    if encoded(frozen) != encoded(artifact):
        raise ValueError("frozen selector does not reproduce")
    later = prefix(events, evaluation_checkpoint)
    if len(later) <= len(training):
        raise ValueError("evaluation checkpoint must follow training")
    end = later[-1]["event_time"]
    cutoff = frozen["training_cutoff"]
    train_rows = resolved(verified_rows(training)["windows"], cutoff)
    later_rows = verified_rows(later)["windows"]
    checked = verify_training_evidence(train_rows, later_rows)
    eligible = [r for r in later_rows if r["as_of"] >= cutoff+EMBARGO
                and r["archived_at"] >= cutoff+EMBARGO]
    grouped = defaultdict(list)
    for r in eligible:
        grouped[source(r)].append(r)
    models = {source(m): m for m in frozen["groups"]}
    segments = [{"server": k[0], "symbol": k[1], "offset": k[2],
                 **assess_group(models.get(k), grouped.get(k, []), end)}
                for k in sorted(set(models) | set(grouped))]
    return {"schema": 1, "model": MODEL, "status": "EXPLORATORY_DIRECTIONAL_ADAPTATION_ONLY",
            "training_checkpoint": frozen["training_checkpoint"], "evaluation_checkpoint": checkpoint(later),
            "training_cutoff": cutoff, "evaluation_cutoff": end,
            "frozen_artifact_sha256": digest(encoded(artifact)),
            "training_rows_reconciled": checked, "eligible_holdout_windows": len(eligible),
            "policy": frozen["policy"], "segments": segments, **authority(),
            "limitations": ["Directional utility is not net R, trade P&L or a probability.",
                            "Conditioned on resolved nonflat comparator windows; censoring may bias results.",
                            "Four fixed strategy rules and world-model reference, not full EA/FIO execution parity.",
                            "Context labels and decisions are recomputed offline from causal archived bars.",
                            "Frozen chronological split does not prove preregistration or untouched data.",
                            "Evidence floors are provisional, not statistical power or significance tests.",
                            "No deployment, strategy mutation, financial replay or automatic promotion."]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--checkpoint-seq", type=int, required=True)
    p.add_argument("--checkpoint-hash", required=True)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("freeze")
    test = sub.add_parser("evaluate")
    test.add_argument("--artifact", type=Path, required=True)
    args = p.parse_args()
    try:
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        events = Journal(args.db).history()
        pin = {"seq": args.checkpoint_seq, "event_hash": args.checkpoint_hash}
        if args.command == "freeze":
            result = freeze(events, pin)
        else:
            with args.artifact.open("rb") as f:
                raw = f.read(MAX_ARTIFACT_BYTES+1)
            if len(raw) > MAX_ARTIFACT_BYTES:
                raise ValueError("artifact size limit exceeded")
            result = evaluate(events, strict_json(raw.decode("utf-8")), pin)
        raw = encoded(result)+b"\n"
        if len(raw) > MAX_ARTIFACT_BYTES:
            raise ValueError("result size limit exceeded")
        with args.output.open("xb") as f:
            f.write(raw)
        print(json.dumps({"model": MODEL, "status": result["status"], "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, AttributeError, OSError, sqlite3.Error, OverflowError) as exc:
        p.exit(2, "Regime adaptation rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

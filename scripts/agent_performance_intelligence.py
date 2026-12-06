"""Read-only checkpointed directional performance and separate optional cost replay."""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

try:
    from scripts.agent_memory import Journal
    from scripts.agent_command_center import PinnedHistory
    from scripts.agent_semantic_memory import evidence_report
    from scripts.agent_strategy_comparison import comparison_report
    from scripts.agent_cost_resilience import resilience_report
except ModuleNotFoundError:
    from agent_memory import Journal
    from agent_command_center import PinnedHistory
    from agent_semantic_memory import evidence_report
    from agent_strategy_comparison import comparison_report
    from agent_cost_resilience import resilience_report

MODEL = "RESEARCH_PERFORMANCE_INTELLIGENCE_V1"
MIN_RESOLVED = 100
MIN_CLASS = 20
MIN_SPAN = 7*86400
MAX_REPLAY_BYTES = 32*1024**2


def ratio(n, d):
    return n/d if d else None


def source(row):
    return row["server"], row["symbol"], row["offset"]


def unique_targets(rows):
    targets = Counter(r["target_start"] for r in rows)
    return [r for r in rows if targets[r["target_start"]] == 1]


def metrics(rows):
    # Exclude every repeated target within a source instead of picking winners.
    unique = unique_targets(rows)
    resolved = [r for r in unique if r["status"] == "RESOLVED"]
    tp = tn = fp = fn = 0
    for r in resolved:
        actual, predicted = r["observed_direction"], r["expected_direction"]
        if (type(actual) is not int or actual not in (-1, 1)
                or type(predicted) is not int or predicted not in (-1, 1)
                or r["directional_hit"] is not (actual == predicted)
                or not r["as_of"] <= r["archived_at"] < r["target_start"] < r["target_end"]
                <= r["outcome_available_at"]):
            raise ValueError("invalid resolved directional evidence")
        if predicted == 1:
            tp += actual == 1
            fp += actual == -1
        else:
            tn += actual == -1
            fn += actual == 1
    n = len(resolved)
    up, down = tp+fn, tn+fp
    acc = ratio(tp+tn, n)
    up_recall, down_recall = ratio(tp, up), ratio(tn, down)
    days = defaultdict(list)
    for r in resolved:
        days[r["target_start"]//86400].append(r)
    daily = [{"utc_day_start": d*86400, "resolved": len(g),
              "accuracy": sum(r["directional_hit"] for r in g)/len(g)}
             for d, g in sorted(days.items())]
    span = max(r["target_start"] for r in resolved)-min(r["target_start"] for r in resolved) if n else 0
    values = [r["accuracy"] for r in daily]
    return {"observations": len(rows), "duplicate_target_rows_excluded": len(rows)-len(unique),
            "status_counts": dict(sorted(Counter(r["status"] for r in unique).items())),
            "resolved_nonflat": n, "hits": tp+tn, "misses": fp+fn,
            "confusion_matrix": {"true_up": tp, "true_down": tn, "false_up": fp, "false_down": fn},
            "accuracy": acc, "up_precision": ratio(tp, tp+fp), "down_precision": ratio(tn, tn+fn),
            "up_recall": up_recall, "down_recall": down_recall,
            "balanced_accuracy": (up_recall+down_recall)/2
            if up_recall is not None and down_recall is not None else None,
            "same_resolved_windows_baselines": {
                "always_up_accuracy": ratio(up, n), "always_down_accuracy": ratio(down, n),
                "fair_coin_expected_accuracy": .5 if n else None,
                "advantage_vs_always_up": acc-up/n if n else None,
                "advantage_vs_always_down": acc-down/n if n else None},
            "resolved_span_seconds": span, "resolved_utc_days": len(daily),
            "daily_accuracy": daily, "unweighted_daily_mean_accuracy": mean(values) if values else None,
            "daily_accuracy_range": [min(values), max(values)] if values else None,
            "meets_descriptive_sample_floor": n >= MIN_RESOLVED and min(up, down) >= MIN_CLASS
            and span >= MIN_SPAN,
            "statistical_significance_verified": False, "independence_verified": False}


def summarize(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[source(r)].append(r)
    segments = []
    for (server, symbol, offset), group in sorted(groups.items()):
        regimes = defaultdict(list)
        for r in unique_targets(group):
            regimes[tuple(r["regimes"][tf] for tf in ("M15", "H1", "H4"))].append(r)
        segments.append({"server": server, "symbol": symbol, "offset": offset,
                         "overall": metrics(group),
                         "regime_groups": [{"regimes": dict(zip(("M15", "H1", "H4"), key, strict=True)),
                                            "metrics": metrics(g)}
                                           for key, g in sorted(regimes.items())]})
    return segments


def optional_replay(inputs):
    if inputs is None:
        return {"status": "NOT_PROVIDED", "segments": None, "provenance": None,
                "linked_to_journal_checkpoint": False, "actual_account_pnl": None}
    if len(inputs) != 4 or any(not isinstance(x, bytes) or not 0 < len(x) <= MAX_REPLAY_BYTES for x in inputs):
        raise ValueError("four bounded replay input files required")
    result = resilience_report(*inputs)
    return {"status": result["status"], "segments": result["segments"],
            "provenance": result["input_provenance"],
            "provenance_sha256": result["input_provenance_sha256"],
            "scenario_inputs": result["scenario_inputs"], "linked_to_journal_checkpoint": False,
            "actual_account_pnl": None, "execution_costs_verified": False,
            "portfolio_simulated": False, "limitations": result["limitations"]}


def report(db, now, *, replay_inputs=None):
    return from_verified_events(Journal(db).history(), now, replay_inputs=replay_inputs)


def from_verified_events(events, now, *, replay_inputs=None):
    """Internal adapter for a single already hash-verified history."""
    if type(now) is not int or now <= 0 or now < events[-1]["event_time"]:
        raise ValueError("invalid report timestamp")
    pinned = PinnedHistory(events)
    cp = {"seq": events[-1]["seq"], "event_hash": events[-1]["event_hash"]}
    semantic = evidence_report(pinned)
    comparison = comparison_report(pinned)
    if any(r["journal_checkpoint"] != cp for r in (semantic, comparison)):
        raise ValueError("performance component checkpoint mismatch")
    return {"schema": 1, "model": MODEL, "observed_at_utc": now, "journal_checkpoint": cp,
            "state": events[-1]["output"]["state"],
            "directional": {"segments": summarize(semantic["outcomes"]),
                            "status_counts": semantic["status_counts"],
                            "unique_observations": semantic["unique_observations"],
                            "duplicates_excluded": semantic["duplicates_excluded"],
                            "rejected_archives": semantic["rejected_archives"]},
            "strategy_comparison": {"scope": comparison["scope"], "segments": comparison["segments"],
                                    "unique_windows": comparison["unique_windows"],
                                    "duplicates_excluded": comparison["duplicates_excluded"],
                                    "mql5_parity_certified": False},
            "separate_cost_replay": optional_replay(replay_inputs),
            "sample_floor": {"resolved": MIN_RESOLVED, "per_observed_class": MIN_CLASS,
                             "span_seconds": MIN_SPAN, "is_significance_test": False},
            "actual_account_pnl": None, "actual_account_equity": None,
            "profitability_verified": False, "statistical_significance_verified": False,
            "calibration_verified": False, "official_oos": False, "strategy_promotion_authorized": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False,
            "limitations": ["Directional hypotheses and retrospective strategy rules are different populations.",
                            "Baselines use identical resolved nonflat directional windows only.",
                            "Repeated target rows are excluded in directional metrics; strategy comparator has its own contract.",
                            "Daily variation is descriptive, not an independence or significance test.",
                            "Pending, late, flat, conflicting and non-directional outcomes do not enter accuracy.",
                            "Optional cost replay is a separate provenance-checked research sample, not linked to this journal.",
                            "No actual fills, account returns or trading permissions."]}


def read_bounded(path):
    with Path(path).open("rb") as f:
        raw = f.read(MAX_REPLAY_BYTES+1)
    if not 0 < len(raw) <= MAX_REPLAY_BYTES:
        raise ValueError("replay file size outside limit")
    return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    for name in ("observations", "ticks", "policy", "provenance"):
        parser.add_argument("--"+name, type=Path)
    args = parser.parse_args()
    try:
        paths = [args.observations, args.ticks, args.policy, args.provenance]
        if any(paths) and not all(paths):
            raise ValueError("all four replay inputs must be supplied together")
        inputs = tuple(read_bounded(p) for p in paths) if all(paths) else None
        result = report(args.db, int(time.time()), replay_inputs=inputs)
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2, allow_nan=False)
            f.write("\n")
        print(json.dumps({"model": MODEL, "checkpoint": result["journal_checkpoint"],
                          "directional_segments": len(result["directional"]["segments"]),
                          "cost_replay": result["separate_cost_replay"]["status"],
                          "new_order_authorized": False}, indent=2))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError) as exc:
        parser.exit(2, "Performance diagnostic rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

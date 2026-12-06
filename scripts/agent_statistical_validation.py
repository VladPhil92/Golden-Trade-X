"""Exploratory chronological validation of matched shadow-replay opportunities."""
from __future__ import annotations

import argparse
import itertools
import json
import math
import random
from collections import defaultdict
from pathlib import Path
from statistics import mean

try:
    from scripts import agent_comparative_backtesting as comparison
    from scripts.agent_memory import strict_json
    from scripts.strategy_shadow_replay import ReplayPolicy, parse_observations, digest
except ModuleNotFoundError:
    import agent_comparative_backtesting as comparison
    from agent_memory import strict_json
    from strategy_shadow_replay import ReplayPolicy, parse_observations, digest

MODEL = "QRL_CHRONOLOGICAL_BLOCK_VALIDATION_V1"
ARMS = comparison.ARMS
PAIRS = tuple(itertools.combinations(ARMS, 2))
ALPHA = .05
RESAMPLES = 12000
MIN_BLOCKS = 20
MIN_ROWS = 100
MIN_COVERAGE = .8
MAX_BLOCKS = 60
MAX_SYMBOLS = 2


def validate_plan(raw, policy):
    p = strict_json(raw.decode("utf-8"))
    if not isinstance(p, dict) or set(p) != {"schema", "split_broker_epoch", "block_days"}:
        raise ValueError("invalid statistical plan contract")
    if any(type(v) is not int for v in p.values()) or p["schema"] != 1:
        raise ValueError("invalid statistical plan integers")
    split = p["split_broker_epoch"]
    if split % 900 or not policy.window_start < split < policy.window_end:
        raise ValueError("split must be inside replay window on M15 grid")
    if p["block_days"] not in (1, 2, 7):
        raise ValueError("block days must be 1, 2 or 7")
    width = p["block_days"]*86400
    if (policy.window_end-split)//width > MAX_BLOCKS:
        raise ValueError("holdout block budget exceeded")
    return p


def horizon(observed, policy):
    return (observed+1+policy.entry_timeout_seconds+policy.hold_seconds
            +policy.max_tick_gap_seconds)


def partition(expected, policy, plan):
    split = plan["split_broker_epoch"]
    width = plan["block_days"]*86400
    nblocks = (policy.window_end-split)//width
    end = split+nblocks*width
    discovery, holdout = set(), set()
    excluded = defaultdict(int)
    for decision, observed in expected.items():
        if not policy.window_start <= observed < policy.window_end:
            excluded["OUTSIDE_REPLAY_WINDOW"] += 1
        elif decision < split:
            if horizon(observed, policy) >= split:
                excluded["DISCOVERY_BOUNDARY_PURGE"] += 1
            else:
                discovery.add(decision)
        elif decision >= end:
            excluded["PARTIAL_HOLDOUT_TAIL"] += 1
        elif horizon(observed, policy) >= end:
            excluded["HOLDOUT_BOUNDARY_PURGE"] += 1
        else:
            holdout.add(decision)
    return discovery, holdout, dict(sorted(excluded.items())), nblocks, end


def block_correlation(values):
    # Lag-one Pearson correlation across adjacent occupied calendar blocks.
    if len(values) < 3 or any(v is None for v in values):
        return None
    x, y = values[:-1], values[1:]
    mx, my = mean(x), mean(y)
    a, b = [v-mx for v in x], [v-my for v in y]
    sx, sy = math.sqrt(math.fsum(v*v for v in a)), math.sqrt(math.fsum(v*v for v in b))
    return math.fsum((u/sx)*(v/sy) for u, v in zip(a, b)) if sx and sy else None


def bootstrap(blocks, family_size):
    """Resample whole disjoint time blocks, preserving cross-arm pairing."""
    tail = ALPHA/(2*family_size)
    if RESAMPLES*tail < 10:
        raise ValueError("insufficient bootstrap tail resolution")
    rng = random.Random(19427)
    samples = [[] for _ in PAIRS]
    for _ in range(RESAMPLES):
        selected = rng.choices(blocks, k=len(blocks))
        count = sum(b[0] for b in selected)
        totals = [math.fsum(b[1][i] for b in selected)/count for i in range(len(ARMS))]
        for values, (a, b) in zip(samples, PAIRS, strict=True):
            values.append(totals[ARMS.index(a)]-totals[ARMS.index(b)])
    lo = math.floor(RESAMPLES*tail)
    hi = RESAMPLES-1-lo
    intervals = []
    for values in samples:
        values.sort()
        # Degenerate resamples are not evidence of zero uncertainty.
        intervals.append([values[lo], values[hi]] if values[0] != values[-1] else None)
    return intervals


def summarize_symbol(segment, expected, policy, plan, family_size):
    rows = {}
    for row in segment["common_rows"]:
        decision = row["decision"]
        if (row["symbol"] != segment["symbol"] or decision not in expected or decision in rows
                or set(row["net_r_per_opportunity"]) != set(ARMS)
                or set(row["status"]) != set(ARMS)):
            raise ValueError("invalid paired opportunity identity")
        for arm in ARMS:
            value, state = row["net_r_per_opportunity"][arm], row["status"][arm]
            if (type(value) not in (int, float) or not math.isfinite(value)
                    or state not in ("NO_SIGNAL", "RESOLVED_TRADE")
                    or (state == "NO_SIGNAL" and value != 0)):
                raise ValueError("invalid paired outcome")
        rows[decision] = row
    if len(rows) != segment["all_arm_evaluable"] or len(expected) != segment["total_opportunities"]:
        raise ValueError("paired population accounting mismatch")
    discovery, holdout, exclusions, nblocks, end = partition(expected, policy, plan)
    split, width = plan["split_broker_epoch"], plan["block_days"]*86400
    training_rows = [rows[d] for d in sorted(discovery & rows.keys())]
    test_rows = [rows[d] for d in sorted(holdout & rows.keys())]
    buckets = [[] for _ in range(nblocks)]
    for row in test_rows:
        buckets[(row["decision"]-split)//width].append(row)
    blocks = [(len(b), [math.fsum(r["net_r_per_opportunity"][a] for r in b) for a in ARMS])
              for b in buckets]
    coverage = len(test_rows)/len(holdout) if holdout else None
    flags = []
    if nblocks < MIN_BLOCKS:
        flags.append("INSUFFICIENT_FULL_TIME_BLOCKS")
    if any(not b for b in buckets):
        flags.append("EMPTY_HOLDOUT_BLOCKS")
    if len(test_rows) < MIN_ROWS:
        flags.append("INSUFFICIENT_MATCHED_OPPORTUNITIES")
    if coverage is None or coverage < MIN_COVERAGE:
        flags.append("LOW_MATCHED_COVERAGE")
    intervals = [None]*len(PAIRS) if flags else bootstrap(blocks, family_size)

    def avg(group, a, b):
        return mean(r["net_r_per_opportunity"][a]-r["net_r_per_opportunity"][b]
                    for r in group) if group else None

    contrasts = []
    for (a, b), interval in zip(PAIRS, intervals, strict=True):
        block_means = [(totals[ARMS.index(a)]-totals[ARMS.index(b)])/n if n else None
                       for n, totals in blocks]
        contrasts.append({"arm_a": a, "arm_b": b, "discovery_mean_difference_r": avg(training_rows, a, b),
                          "holdout_mean_difference_r": avg(test_rows, a, b),
                          "holdout_traded_a": sum(r["status"][a] == "RESOLVED_TRADE" for r in test_rows),
                          "holdout_traded_b": sum(r["status"][b] == "RESOLVED_TRADE" for r in test_rows),
                          "adjacent_block_mean_lag1_correlation": block_correlation(block_means),
                          "approximate_bonferroni_block_interval_r": interval,
                          "interval_status": ("INSUFFICIENT_EVIDENCE" if flags else
                                              "DEGENERATE_RESAMPLES" if interval is None else
                                              "DESCRIPTIVE_EXCLUDES_ZERO" if interval[0] > 0 or interval[1] < 0
                                              else "DESCRIPTIVE_INCLUDES_ZERO")})
    return {"symbol": segment["symbol"], "discovery_imported_opportunities": len(discovery),
            "discovery_matched_opportunities": len(training_rows),
            "holdout_imported_opportunities": len(holdout), "holdout_matched_opportunities": len(test_rows),
            "holdout_matched_coverage": coverage, "partition_exclusions": exclusions,
            "holdout_full_block_end_broker_epoch": end, "full_blocks": nblocks,
            "occupied_blocks": sum(bool(b) for b in buckets),
            "matched_rows_per_block": [len(b) for b in buckets],
            "review_flags": flags, "contrasts": contrasts}


def report(obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, plan_raw):
    if not isinstance(plan_raw, bytes) or not 0 < len(plan_raw) <= 16384:
        raise ValueError("invalid statistical plan size")
    policy = ReplayPolicy(**strict_json(policy_raw.decode("utf-8")))
    policy.validate()
    plan = validate_plan(plan_raw, policy)
    # Recompute from original inputs; never trust a user-edited comparative report.
    original = comparison.report(obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw)
    observations, _ = parse_observations(obs_raw)
    expected = defaultdict(dict)
    for o in observations:
        if o.strategy == comparison.STRATEGIES[0]:
            expected[o.symbol][o.decision] = o.observed
    if not 1 <= len(expected) <= MAX_SYMBOLS:
        raise ValueError("statistical symbol budget exceeded")
    if {s["symbol"] for s in original["symbols"]} != set(expected):
        raise ValueError("symbol population mismatch")
    family_size = len(PAIRS)*len(expected)
    segments = [summarize_symbol(s, expected[s["symbol"]], policy, plan, family_size)
                for s in original["symbols"]]
    return {"schema": 1, "model": MODEL, "status": "EXPLORATORY_STATISTICAL_DIAGNOSTIC",
            "input_hashes": dict(original["input_hashes"], statistical_plan=digest(plan_raw)),
            "input_provenance": original["input_provenance"], "plan": plan,
            "method": {"family_nominal_alpha": ALPHA, "planned_comparisons": family_size,
                       "per_comparison_nominal_alpha": ALPHA/family_size,
                       "bootstrap_resamples": RESAMPLES, "seed": 19427,
                       "min_full_blocks": MIN_BLOCKS, "min_matched_opportunities": MIN_ROWS,
                       "min_matched_coverage": MIN_COVERAGE,
                       "unit": "R_PER_MATCHED_OPPORTUNITY", "weighted_by_opportunity_count": True},
            "segments": segments, "plan_preregistered_verified": False,
            "temporal_independence_verified": False, "statistical_significance_verified": False,
            "official_oos": False, "profitability_verified": False, "actual_account_pnl": None,
            "strategy_promotion_authorized": False, "new_order_authorized": False,
            "resource_acquisition_authorized": False,
            "limitations": ["Chronological holdout is not evidence of prior registration or untouched data.",
                            "All-arm matched population excludes unknown execution; selection bias may remain.",
                            "Coverage denominator is imported opportunities, not expected market slots.",
                            "Nonoverlapping blocks preserve within-block dependence only; cross-block dependence persists.",
                            "Bonferroni adjusts the specified holdout family, not prior strategy or plan searches.",
                            "Percentile intervals are approximate and conditional on block resampling assumptions.",
                            "Discovery contrasts are descriptive; no winner selection or fitting is performed.",
                            "Opportunity returns are not portfolio P&L or a validated trading edge."]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    names = ("observations", "ticks", "policy", "provenance", "limits")
    for name in (*names, "plan", "output"):
        p.add_argument("--"+name, type=Path, required=True)
    args = p.parse_args()
    try:
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        with args.plan.open("rb") as f:
            plan_raw = f.read(16385)
        result = report(*(comparison.read(getattr(args, n)) for n in names), plan_raw)
        raw = json.dumps(result, indent=2, allow_nan=False)
        with args.output.open("x", encoding="utf-8") as f:
            f.write(raw+"\n")
        print(json.dumps({"model": MODEL, "status": result["status"], "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        p.exit(2, "Statistical validation rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

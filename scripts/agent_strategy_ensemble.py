"""Chronologically separated offline strategy ensemble research; no order authority."""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from pathlib import Path

from scripts.agent_comparative_backtesting import (
    MAX_BYTES, MAX_OBSERVATIONS, MAX_TICKS, MAX_WORK, read, opportunity_value,
)
from scripts.agent_cost_resilience import index_outcomes, net_metrics
from scripts.agent_memory import strict_json
from scripts.agent_portfolio_risk import simulation, validate_limits
from scripts.agent_financial_reporting import summarize_admission
from scripts.strategy_shadow_replay import (
    STRATEGIES, ReplayPolicy, build_report, digest, parse_observations, parse_ticks, replay,
)

MODEL = "QRL_CHRONOLOGICAL_ENSEMBLE_V1"
FIXED = "FIXED_CONSENSUS_V1"
WEIGHTED = "TRAINING_WEIGHTED_CONSENSUS_V1"
EMBARGO = 86400
MIN_MATCHED = 100
MIN_SPAN = 7*86400
MIN_COVERAGE = .8
MIN_TRADES = 20


def validate_plan(raw, policy):
    plan = strict_json(raw.decode("utf-8"))
    if not isinstance(plan, dict) or set(plan) != {"schema", "split_broker_epoch"}:
        raise ValueError("invalid ensemble plan contract")
    if any(type(v) is not int for v in plan.values()) or plan["schema"] != 1:
        raise ValueError("invalid ensemble plan integers")
    split = plan["split_broker_epoch"]
    if split % 900 or not policy.window_start < split < policy.window_end-EMBARGO:
        raise ValueError("split or embargo outside replay window")
    return plan


def horizon(o, p):
    return o.observed+1+p.entry_timeout_seconds+p.hold_seconds+p.max_tick_gap_seconds


def partition(groups, p, split):
    train, holdout = [], []
    excluded = Counter()
    for group in groups:
        o = group[STRATEGIES[0]]
        if not p.window_start <= o.observed < p.window_end:
            excluded["OUTSIDE_WINDOW"] += 1
        elif o.decision < split:
            if horizon(o, p) >= split:
                excluded["TRAINING_BOUNDARY_PURGE"] += 1
            else:
                train.append(group)
        elif o.decision < split+EMBARGO:
            excluded["EMBARGO"] += 1
        elif horizon(o, p) >= p.window_end:
            excluded["HOLDOUT_BOUNDARY_PURGE"] += 1
        else:
            holdout.append(group)
    return train, holdout, dict(sorted(excluded.items()))


def canonical_hash(obj):
    return digest(json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())


def replay_row(o, ticks, times, p):
    return {"identity": list(o.identity), **asdict(replay(o, ticks[o.symbol], times[o.symbol], p))}


def fit(groups, ticks, p):
    """Only receives a truncated training policy and pre-cutoff quote paths."""
    if any(t.time_ms >= p.window_end*1000 for seq in ticks.values() for t in seq):
        raise ValueError("future tick in training prefix")
    times = {s: [t.time_ms for t in seq] for s, seq in ticks.items()}
    ledger = []
    for group in groups:
        first = group[STRATEGIES[0]]
        if first.decision >= p.window_end or horizon(first, p) >= p.window_end:
            raise ValueError("unpurged training observation")
        rows = {}
        for arm in STRATEGIES:
            o = group[arm]
            row = replay_row(o, ticks, times, p)
            value, status = opportunity_value(o, row, p)
            rows[arm] = {"direction": o.direction, "value": value, "status": status,
                         "outcome": row}
        ledger.append({"decision": first.decision, "observed": first.observed, "arms": rows})
    common = [r for r in ledger if all(r["arms"][a]["value"] is not None for a in STRATEGIES)]
    coverage = len(common)/len(ledger) if ledger else None
    span = common[-1]["decision"]-common[0]["decision"] if common else 0
    flags = []
    if len(common) < MIN_MATCHED:
        flags.append("INSUFFICIENT_MATCHED_TRAINING")
    if span < MIN_SPAN:
        flags.append("INSUFFICIENT_TRAINING_SPAN")
    if coverage is None or coverage < MIN_COVERAGE:
        flags.append("LOW_TRAINING_COVERAGE")
    weights = {}
    diagnostics = {}
    for a in STRATEGIES:
        trades = sum(r["arms"][a]["status"] == "RESOLVED_TRADE" for r in common)
        avg = math.fsum(r["arms"][a]["value"] for r in common)/len(common) if common else None
        # Bounded nonnegative weight on net R per matched opportunity, not a probability.
        weight = min(1., max(0., avg)) if trades >= MIN_TRADES and avg is not None else 0.
        weights[a] = weight
        diagnostics[a] = {"resolved_trades": trades, "mean_net_r_per_opportunity": avg,
                          "candidate_weight": weight}
    if sum(w > 0 for w in weights.values()) < 2:
        flags.append("FEWER_THAN_TWO_SUPPORTED_POSITIVE_ARMS")
    model = {"training_imported": len(ledger), "training_matched": len(common),
             "training_observations_sha256": canonical_hash([
                 asdict(group[a]) for group in groups for a in STRATEGIES]),
             "training_unique_quotes_sha256": canonical_hash({
                 symbol: [asdict(t) for t in seq] for symbol, seq in sorted(ticks.items())}),
             "training_coverage": coverage, "training_span_seconds": span,
             "training_policy": asdict(p), "training_ledger_sha256": canonical_hash(ledger),
             "diagnostics": diagnostics, "weights": None if flags else weights,
             "review_flags": flags, "status": "INSUFFICIENT_EVIDENCE" if flags else "FROZEN_RESEARCH_WEIGHTS"}
    model["model_sha256"] = canonical_hash(model)
    return model


def consensus(group, weights):
    first = group[STRATEGIES[0]]
    if not first.data_valid or not first.quote_valid:
        return 0, "INVALID_SHARED_SNAPSHOT"
    if weights is None:
        raise ValueError("unavailable weights cannot be scored as abstention")
    total = math.fsum(weights.values())
    positive = math.fsum(weights[a] for a in STRATEGIES if group[a].direction == 1)
    negative = math.fsum(weights[a] for a in STRATEGIES if group[a].direction == -1)
    margin = positive-negative
    side = (margin > 0)-(margin < 0)
    supporters = sum(weights[a] > 0 and group[a].direction == side for a in STRATEGIES) if side else 0
    if side and supporters >= 2 and abs(margin) >= total/2:
        return side, "CONSENSUS"
    if positive and negative:
        return 0, "CONTRADICTORY_OR_WEAK_CONSENSUS"
    return 0, "INSUFFICIENT_CONSENSUS"


def comparison(rows, arms):
    """Shared opportunity population; deliberate abstention zero, unknown excluded."""
    common = [r for r in rows if all(r["values"][a] is not None for a in arms)]
    coverage = len(common)/len(rows) if rows else None
    span = common[-1]["decision"]-common[0]["decision"] if common else 0
    flags = []
    if len(common) < MIN_MATCHED:
        flags.append("INSUFFICIENT_MATCHED_HOLDOUT")
    if span < MIN_SPAN:
        flags.append("INSUFFICIENT_HOLDOUT_SPAN")
    if coverage is None or coverage < MIN_COVERAGE:
        flags.append("LOW_HOLDOUT_COVERAGE")
    means = {a: math.fsum(r["values"][a] for r in common)/len(common) if common else None for a in arms}
    contrasts = []
    for ensemble in (a for a in arms if a in (FIXED, WEIGHTED)):
        for baseline in STRATEGIES:
            both = [r for r in rows if r["statuses"][ensemble] == r["statuses"][baseline] == "RESOLVED_TRADE"]
            contrasts.append({"ensemble": ensemble, "baseline": baseline,
                              "matched_mean_difference_r": math.fsum(
                                  r["values"][ensemble]-r["values"][baseline] for r in common)/len(common)
                              if common else None,
                              "both_traded_resolved": len(both),
                              "both_traded_mean_difference_r": math.fsum(
                                  r["values"][ensemble]-r["values"][baseline] for r in both)/len(both)
                              if both else None})
    return {"arms": list(arms), "imported_opportunities": len(rows), "matched_opportunities": len(common),
            "matched_coverage": coverage, "matched_span_seconds": span, "review_flags": flags,
            "mean_net_r_per_matched_opportunity": means, "contrasts": contrasts}


def evaluate(groups, ticks, p, limits, model):
    weights = {FIXED: dict.fromkeys(STRATEGIES, 1.)}
    if model["weights"] is not None:
        weights[WEIGHTED] = model["weights"]
    arms = (*STRATEGIES, *weights)
    times = {s: [t.time_ms for t in seq] for s, seq in ticks.items()}
    outcome_rows = defaultdict(list)
    ledger = []
    for group in groups:
        first = group[STRATEGIES[0]]
        values, statuses, directions, reasons = {}, {}, {}, {}
        for arm in arms:
            if arm in weights:
                direction, reason = consensus(group, weights[arm])
                o = replace(first, strategy=arm, direction=direction)
                reasons[arm] = reason
            else:
                o = group[arm]
            row = replay_row(o, ticks, times, p)
            value, status = opportunity_value(o, row, p)
            values[arm], statuses[arm], directions[arm] = value, status, o.direction
            outcome_rows[arm].append(row)
        ledger.append({"decision": first.decision, "observed": first.observed,
                       "values": values, "statuses": statuses, "directions": directions,
                       "ensemble_reasons": reasons})
    summaries = []
    for arm in arms:
        rows = outcome_rows[arm]
        result = summarize_admission(simulation(rows, limits), limits)
        summaries.append({"arm": arm, "statuses": dict(sorted(Counter(r["status"] for r in rows).items())),
                          "isolated_metrics": net_metrics([r["net_r"] for r in rows if r["net_r"] is not None]),
                          "nominal_portfolio": {k: v for k, v in result.items() if k != "closed_balance_curve"}})
    comparisons = [comparison(ledger, (*STRATEGIES, FIXED))]
    if WEIGHTED in weights:
        comparisons.append(comparison(ledger, arms))
    return {"holdout_arms": summaries, "comparisons": comparisons, "holdout_ledger": ledger,
            "weighted_arm_available": WEIGHTED in weights}


def report(obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, plan_raw):
    inputs = (obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, plan_raw)
    if any(not isinstance(r, bytes) or not 0 < len(r) <= MAX_BYTES for r in inputs):
        raise ValueError("input byte budget exceeded")
    p = ReplayPolicy(**strict_json(policy_raw.decode("utf-8")))
    p.validate()
    limits = validate_limits(strict_json(limits_raw.decode("utf-8")))
    plan = validate_plan(plan_raw, p)
    split = plan["split_broker_epoch"]
    observations, _ = parse_observations(obs_raw)
    if len(observations) > MAX_OBSERVATIONS:
        raise ValueError("observation budget exceeded")
    ticks = parse_ticks(tick_raw, observations[0].server)
    if sum(map(len, ticks.values())) > MAX_TICKS or set(ticks) != {o.symbol for o in observations}:
        raise ValueError("tick budget or symbol mismatch")
    # Four original full-window validation replays plus at most six per opportunity
    # in the disjoint training or holdout partitions.
    if 10*sum(len(ticks[o.symbol]) for o in observations if o.strategy == STRATEGIES[0]) > MAX_WORK:
        raise ValueError("ensemble replay work budget exceeded")
    original = build_report(obs_raw, tick_raw, policy_raw, provenance_raw)
    if set(index_outcomes(original)) != {o.identity for o in observations}:
        raise ValueError("original replay identity mismatch")
    groups = defaultdict(dict)
    for o in observations:
        groups[o.identity[:-1]][o.strategy] = o
    segments = []
    for symbol in sorted(ticks):
        selected = [g for k, g in sorted(groups.items()) if k[3] == symbol]
        train, holdout, exclusions = partition(selected, p, split)
        training_policy = replace(p, window_end=split)
        holdout_policy = replace(p, window_start=split+EMBARGO)
        prefix = {symbol: [t for t in ticks[symbol] if t.time_ms < split*1000]}
        model = fit(train, prefix, training_policy)
        later = {symbol: [t for t in ticks[symbol] if t.time_ms >= (split+EMBARGO)*1000]}
        result = evaluate(holdout, later, holdout_policy, limits, model)
        segments.append({"symbol": symbol, "partition_exclusions": exclusions,
                         "training_model": model, **result})
    return {"schema": 1, "model": MODEL, "status": "EXPLORATORY_CHRONOLOGICAL_ENSEMBLE",
            "input_hashes": dict(zip(("observations", "ticks", "policy", "provenance", "limits", "plan"),
                                     map(digest, inputs), strict=True)),
            "input_provenance": original["provenance"], "limits": limits, "plan": plan,
            "holdout_start_broker_epoch": split+EMBARGO,
            "method": {"embargo_seconds": EMBARGO, "minimum_matched": MIN_MATCHED,
                       "minimum_span_seconds": MIN_SPAN, "minimum_coverage": MIN_COVERAGE,
                       "minimum_resolved_trades_per_weight": MIN_TRADES},
            "segments": segments, "prospective_freeze_verified": False,
            "statistical_significance_verified": False, "official_oos": False,
            "actual_account_pnl": None, "profitability_verified": False,
            "source_authentication_verified": False, "strategy_promotion_authorized": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False,
            "limitations": ["Retrospective split; training hash is not prospective external attestation.",
                            "Fixed archived signals, shared causal snapshot, no live or adaptive order execution.",
                            "Weights are bounded heuristic net-R means, not probabilities or optimal allocations.",
                            "Missing execution excluded; all-arm coverage uses imported opportunities only.",
                            "Separate per-symbol nominal simulations; no multi-asset allocation or mark-to-market.",
                            "No uncertainty certification, independence guarantee, or significance tests."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    names = ("observations", "ticks", "policy", "provenance", "limits", "plan")
    for name in (*names, "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        result = report(*(read(getattr(args, n)) for n in names))
        raw = json.dumps(result, indent=2, allow_nan=False)
        with args.output.open("x", encoding="utf-8") as f:
            f.write(raw+"\n")
        print(json.dumps({"model": MODEL, "status": result["status"], "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        parser.exit(2, "Ensemble research rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

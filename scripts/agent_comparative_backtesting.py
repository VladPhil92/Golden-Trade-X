"""Matched offline strategy comparisons with separate nominal risk simulations."""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from pathlib import Path
from statistics import mean

try:
    from scripts.agent_memory import strict_json
    from scripts.strategy_shadow_replay import (
        STRATEGIES, ReplayPolicy, build_report, digest, parse_observations, parse_ticks, replay,
    )
    from scripts.agent_portfolio_risk import simulation, validate_limits, RESOLVED
    from scripts.agent_cost_resilience import net_metrics, index_outcomes
except ModuleNotFoundError:
    from agent_memory import strict_json
    from strategy_shadow_replay import (
        STRATEGIES, ReplayPolicy, build_report, digest, parse_observations, parse_ticks, replay,
    )
    from agent_portfolio_risk import simulation, validate_limits, RESOLVED
    from agent_cost_resilience import net_metrics, index_outcomes

MODEL = "QRL_MATCHED_BACKTEST_V1"
CONTROLS = ("FAST_SLOW_MEAN_CONTROL_V1", "HASH_DIRECTION_CONTROL_V1")
ARMS = STRATEGIES + CONTROLS
MAX_BYTES = 32*1024**2
MAX_OBSERVATIONS = 5000
MAX_TICKS = 250000
MAX_WORK = 30000000


def control_direction(o, arm):
    if not o.data_valid:
        return 0
    if arm == CONTROLS[0]:
        fast, slow = o.context[4:]
        return int(fast > slow)-int(fast < slow)
    if arm == CONTROLS[1]:
        # Fixed before outcomes; deterministic reference, not a randomness test.
        key = json.dumps([MODEL, o.server, o.symbol, o.decision], separators=(",", ":"))
        return 1 if hashlib.sha256(key.encode()).digest()[0] % 2 else -1
    raise ValueError("unknown reference control")


def in_scope(o, policy):
    return (policy.window_start <= o.observed < policy.window_end
            and o.observed+1+policy.entry_timeout_seconds+policy.hold_seconds
            +policy.max_tick_gap_seconds < policy.window_end)


def opportunity_value(o, row, policy):
    if not in_scope(o, policy):
        return None, "OUTSIDE_COMPARABLE_WINDOW"
    if not o.data_valid or not o.quote_valid:
        return None, "INVALID_SHARED_SNAPSHOT"
    if row["status"] in RESOLVED:
        if not o.direction or row["net_r"] is None:
            raise ValueError("invalid resolved opportunity")
        return row["net_r"], "RESOLVED_TRADE"
    if not o.direction and row["status"] == "NOT_ELIGIBLE":
        # Known deliberate abstention, not missing execution evidence.
        return 0., "NO_SIGNAL"
    return None, row["status"]


def paired(groups, policy):
    """All-arm common opportunity population, plus pairwise matched trades."""
    all_rows = []
    exclusions = Counter()
    pairs = {pair: [] for pair in itertools.combinations(ARMS, 2)}
    for key, candidates in sorted(groups.items()):
        if set(candidates) != set(ARMS):
            raise ValueError("incomplete comparative opportunity")
        values = {arm: opportunity_value(o, r, policy)
                  for arm, (o, r) in candidates.items()}
        if all(v is not None for v, _ in values.values()):
            all_rows.append({"symbol": key[3], "decision": key[4],
                             "net_r_per_opportunity": {arm: values[arm][0] for arm in ARMS},
                             "status": {arm: values[arm][1] for arm in ARMS}})
        else:
            exclusions.update({why for v, why in values.values() if v is None})
        for a, b in pairs:
            va, sa = values[a]
            vb, sb = values[b]
            if sa == sb == "RESOLVED_TRADE":
                pairs[a, b].append((va, vb))
    contrasts = []
    for a, b in itertools.combinations(ARMS, 2):
        diffs = [r["net_r_per_opportunity"][a]-r["net_r_per_opportunity"][b] for r in all_rows]
        trades = pairs[a, b]
        contrasts.append({"arm_a": a, "arm_b": b,
                          "common_opportunities": len(diffs),
                          "mean_a_minus_b_r_per_opportunity": mean(diffs) if diffs else None,
                          "both_traded_resolved": len(trades),
                          "mean_a_minus_b_r_both_traded": mean(x-y for x, y in trades) if trades else None})
    return {"total_opportunities": len(groups), "all_arm_evaluable": len(all_rows),
            "excluded_from_all_arm_comparison": len(groups)-len(all_rows),
            "exclusion_reason_opportunity_counts_nonexclusive": dict(sorted(exclusions.items())),
            "per_arm_mean_r_per_opportunity": {
                arm: mean(r["net_r_per_opportunity"][arm] for r in all_rows) if all_rows else None
                for arm in ARMS},
            "contrasts": contrasts, "common_rows": all_rows}


def report(obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw):
    inputs = (obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw)
    if any(not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES for raw in inputs):
        raise ValueError("input byte budget exceeded")
    limits = validate_limits(strict_json(limits_raw.decode("utf-8")))
    policy = ReplayPolicy(**strict_json(policy_raw.decode("utf-8")))
    policy.validate()
    observations, _ = parse_observations(obs_raw)
    if len(observations) > MAX_OBSERVATIONS:
        raise ValueError("observation budget exceeded")
    ticks = parse_ticks(tick_raw, observations[0].server)
    if sum(map(len, ticks.values())) > MAX_TICKS:
        raise ValueError("tick budget exceeded")
    if set(ticks) != {o.symbol for o in observations}:
        raise ValueError("tick/observation symbol mismatch")
    # Conservative bound includes all candidate scans, even if they exit early.
    if sum(len(ticks[o.symbol]) for o in observations if o.strategy == STRATEGIES[0])*len(ARMS) > MAX_WORK:
        raise ValueError("comparative replay work budget exceeded")
    original = build_report(obs_raw, tick_raw, policy_raw, provenance_raw)
    indexed = index_outcomes(original)
    if set(indexed) != {o.identity for o in observations}:
        raise ValueError("replay identity mismatch")
    times = {s: [t.time_ms for t in series] for s, series in ticks.items()}
    groups = defaultdict(dict)
    arm_rows = defaultdict(list)
    for o in observations:
        row = indexed[o.identity]
        groups[o.identity[:-1]][o.strategy] = (o, row)
        arm_rows[o.strategy].append(row)
        if o.strategy == STRATEGIES[0]:
            for arm in CONTROLS:
                direction = control_direction(o, arm)
                candidate = replace(o, strategy=arm, direction=direction)
                outcome = replay(candidate, ticks[o.symbol], times[o.symbol], policy)
                derived = {"identity": list(candidate.identity), **asdict(outcome)}
                groups[o.identity[:-1]][arm] = (candidate, derived)
                arm_rows[arm].append(derived)
    per_arm = []
    for arm in ARMS:
        rows = arm_rows[arm]
        admitted = simulation(rows, limits)
        values = [a["net_r"] for a in admitted["audit"] if a["event"] == "CLOSED_SIMULATION"]
        if len(values) != admitted["closed"] or any(not math.isfinite(v) for v in values):
            raise ValueError("portfolio accounting mismatch")
        summary = {k: v for k, v in admitted.items() if k != "audit"}
        # A zero-position run is not a measured investment return.
        if not admitted["admitted"]:
            summary["final_reference_balance_index"] = None
        per_arm.append({"arm": arm, "origin": "OFFLINE_RECOMPUTED_CONTROL" if arm in CONTROLS
                        else "IMPORTED_SHADOW_CANDIDATE",
                        "isolated_status_counts": dict(sorted(Counter(r["status"] for r in rows).items())),
                        "isolated_trade_metrics": net_metrics([r["net_r"] for r in rows
                                                               if r["net_r"] is not None]),
                        "independent_nominal_portfolio": summary,
                        "admitted_closed_metrics": net_metrics(values)})
    symbols = sorted(ticks)
    comparison = [{"symbol": symbol, **paired({k: v for k, v in groups.items() if k[3] == symbol}, policy)}
                  for symbol in symbols]
    return {"schema": 1, "model": MODEL, "status": "EXPLORATORY_COMPARISON_ONLY",
            "input_provenance": original["provenance"], "input_provenance_sha256": digest(provenance_raw),
            "input_hashes": dict(zip(("observations", "ticks", "policy", "provenance", "limits"),
                                     map(digest, inputs), strict=True)),
            "policy": asdict(policy), "limits": limits, "arms": per_arm, "symbols": comparison,
            "exact_duplicates": original["exact_duplicates"],
            "full_architecture_comparison_available": False,
            "actual_account_pnl": None, "actual_account_equity": None,
            "source_authentication_verified": False, "statistical_significance_verified": False,
            "profitability_verified": False, "official_oos": False, "strategy_promotion_authorized": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False,
            "limitations": ["Four imported shadow candidates and two offline controls, not six deployed EAs.",
                            "Fast/slow mean control is not a certified EMA EA; hash control is not a statistical test.",
                            "All-arm opportunities score only valid abstentions as zero; missing/censored data excluded.",
                            "Pairwise resolved-trade contrasts use different populations from all-arm comparisons.",
                            "Opportunity metrics ignore portfolio constraints; separate nominal portfolios enforce them.",
                            "Closed-only drawdown is not marked-to-market drawdown; no broker margin or market impact.",
                            "Fixed policies and local provenance do not establish prospective registration or OOS."]}


def read(path):
    with Path(path).open("rb") as f:
        raw = f.read(MAX_BYTES+1)
    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("input byte budget exceeded")
    return raw


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("observations", "ticks", "policy", "provenance", "limits", "output"):
        p.add_argument("--"+name, type=Path, required=True)
    args = p.parse_args()
    try:
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        result = report(*(read(getattr(args, n)) for n in
                          ("observations", "ticks", "policy", "provenance", "limits")))
        raw = json.dumps(result, indent=2, allow_nan=False)
        with args.output.open("x", encoding="utf-8") as f:
            f.write(raw+"\n")
        print(json.dumps({"model": MODEL, "arms": len(result["arms"]),
                          "status": result["status"], "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        p.exit(2, "Comparative backtest rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

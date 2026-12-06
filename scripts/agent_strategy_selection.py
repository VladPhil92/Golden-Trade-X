"""Historical scenario-conditioned strategy research, never an execution selector."""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_evidence_gateway as gateway
from scripts import agent_scenario_cohort as cohort
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_comparative_backtesting import (
    MAX_BYTES, MAX_OBSERVATIONS, MAX_TICKS, MAX_WORK, opportunity_value, read,
)
from scripts.agent_memory import Journal, strict_json
from scripts.strategy_shadow_replay import (
    STRATEGIES, ReplayPolicy, build_report, digest, parse_observations, parse_ticks,
)

MODEL = "GTX_SCENARIO_STRATEGY_RESEARCH_V1"
ABSTAIN = "NO_TRADE"
ARMS = (*STRATEGIES, ABSTAIN)
MIN_COVERAGE = .8
MIN_TRADES = 30
DOWNSIDE_WEIGHT = .25
MAX_OUTPUT = 8 * 1024 * 1024


def parse_plan(raw):
    plan = strict_json(raw.decode("utf-8"))
    if (not isinstance(plan, dict)
            or set(plan) != {"schema", "source", "clock_id", "training_checkpoint", "evaluation_checkpoint"}
            or type(plan["schema"]) is not int or plan["schema"] != 1):
        raise ValueError("invalid selection plan")
    prob.source_contract(plan["source"])
    clock = plan["clock_id"]
    if not isinstance(clock, str) or not 0 < len(clock) <= 128 or clock != clock.strip():
        raise ValueError("invalid replay clock identity")
    for key in ("training_checkpoint", "evaluation_checkpoint"):
        pin = plan[key]
        if (not isinstance(pin, dict) or set(pin) != {"seq", "event_hash"}
                or type(pin["seq"]) is not int or not 1 <= pin["seq"] <= cohort.MAX_EVENTS
                or not isinstance(pin["event_hash"], str) or not gateway.HASH.fullmatch(pin["event_hash"])):
            raise ValueError("invalid selection checkpoint")
    if plan["evaluation_checkpoint"]["seq"] <= plan["training_checkpoint"]["seq"]:
        raise ValueError("evaluation must follow training")
    return plan


def replay_inputs(obs_raw, tick_raw, policy_raw, provenance_raw, plan):
    if any(not isinstance(x, bytes) or not 0 < len(x) <= MAX_BYTES
           for x in (obs_raw, tick_raw, policy_raw, provenance_raw)):
        raise ValueError("replay input byte budget exceeded")
    policy = ReplayPolicy(**strict_json(policy_raw.decode("utf-8")))
    policy.validate()
    obs, _ = parse_observations(obs_raw)
    source = plan["source"]
    if len(obs) > MAX_OBSERVATIONS or {o.symbol for o in obs} != {source["symbol"]}:
        raise ValueError("observation budget or exact symbol mismatch")
    if {o.server for o in obs} != {source["server"]}:
        raise ValueError("replay server mismatch")
    ticks = parse_ticks(tick_raw, source["server"])
    if set(ticks) != {source["symbol"]} or sum(map(len, ticks.values())) > MAX_TICKS:
        raise ValueError("tick budget or symbol mismatch")
    if len(obs)*len(ticks[source["symbol"]]) > MAX_WORK:
        raise ValueError("strategy replay work budget exceeded")
    original = build_report(obs_raw, tick_raw, policy_raw, provenance_raw)
    provenance = original["provenance"]
    if provenance["clock_id"] != plan["clock_id"]:
        raise ValueError("replay clock identity mismatch")
    if provenance["source_type"] not in ("demo", "synthetic"):
        raise ValueError("only DEMO or synthetic source supported")
    outcomes = {tuple(row["identity"]): row for row in original["outcomes"]}
    if set(outcomes) != {o.identity for o in obs}:
        raise ValueError("replay identity mismatch")
    groups = defaultdict(dict)
    for o in obs:
        groups[o.decision][o.strategy] = (o, outcomes[o.identity])
    return policy, groups, provenance


def match(dataset, groups, policy, offset, *, earliest=0):
    """Exact next-boundary match; all arms evaluated on identical opportunities."""
    rows, exclusions = [], Counter()
    eligible = [r for r in dataset["rows"] if r["decision_at"] >= earliest]
    for row in eligible:
        horizon = row["contract"]["horizon"]
        start, end = horizon["start_utc"], horizon["end_utc"]
        group = groups.get(start+offset)
        if row["status"] != "RESOLVED":
            exclusions["UNRESOLVED_SCENARIO"] += 1
            continue
        if group is None:
            exclusions["MISSING_SHADOW_BOUNDARY"] += 1
            continue
        if set(group) != set(STRATEGIES):
            raise ValueError("incomplete strategy opportunity")
        o = group[STRATEGIES[0]][0]
        observed = o.observed-offset
        expiry = observed+1+policy.entry_timeout_seconds+policy.hold_seconds+policy.max_tick_gap_seconds
        if not row["decision_at"] < start <= observed < end or expiry >= end or expiry > dataset["cutoff"]:
            exclusions["REPLAY_OUTSIDE_SCENARIO_OR_PREFIX"] += 1
            continue
        vals, statuses = {}, {}
        for arm, (obs, outcome) in group.items():
            value, status = opportunity_value(obs, outcome, policy)
            vals[arm], statuses[arm] = value, status
        if any(v is None for v in vals.values()):
            exclusions["INCOMPLETE_MATCHED_EXECUTION"] += 1
            continue
        vals[ABSTAIN], statuses[ABSTAIN] = 0., "NO_SIGNAL"
        rows.append({"origin": row, "feature": prob.features(row), "label": row["label"],
                     "decision_utc": start, "values": vals, "statuses": statuses,
                     "directions": {**{a: group[a][0].direction for a in STRATEGIES}, ABSTAIN: 0},
                     "shadow_observed_utc": observed})
    return {"rows": rows, "eligible": len(eligible), "matched": len(rows),
            "coverage": len(rows)/len(eligible) if eligible else 0.,
            "exclusions": dict(sorted(exclusions.items()))}


def payoff_fit(matched):
    rows = matched["rows"]
    stats = prob.summary([r["origin"] for r in rows], prob.MIN_TRAIN, prob.MIN_TRAIN_CLASS)
    trades = {a: sum(r["statuses"][a] == "RESOLVED_TRADE" for r in rows) for a in STRATEGIES}
    ready = stats["passes_minimum"] and matched["coverage"] >= MIN_COVERAGE
    eligible = [a for a in STRATEGIES if trades[a] >= MIN_TRADES] if ready else []
    table = {}
    for a in eligible:
        table[a] = {}
        for label in scenario.OUTCOMES:
            values = [r["values"][a] for r in rows if r["label"] == label]
            table[a][label] = {"count": len(values), "mean_net_r": mean(values),
                               "mean_downside_r": mean(max(0., -v) for v in values)}
    return {"status": "FROZEN_PAYOFF_TABLE" if eligible else "INSUFFICIENT_MATCHED_TRAINING",
            "sample": stats, "coverage": matched["coverage"], "resolved_trades": trades,
            "payoffs": table, "training_matched_sha256": scenario.sha(matched),
            "downside_weight": DOWNSIDE_WEIGHT}


def choose(feature, fitted, payoffs, conditional=True):
    """Pure historical policy: no current label, direction or realized payoff input."""
    if fitted["status"] != "FROZEN_RESEARCH_MODEL" or payoffs["status"] != "FROZEN_PAYOFF_TABLE":
        return None, {}
    base = fitted["baseline"]
    p = fitted["conditional"].get(feature, base) if conditional else base
    scores = {ABSTAIN: 0.}
    for arm, table in sorted(payoffs["payoffs"].items()):
        scores[arm] = sum(p["primary"][label] * (table[label]["mean_net_r"]
                          - DOWNSIDE_WEIGHT*table[label]["mean_downside_r"])
                          for label in scenario.OUTCOMES)
    if not all(math.isfinite(v) for v in scores.values()):
        raise ValueError("nonfinite strategy research utility")
    selected = min(scores, key=lambda a: (-scores[a], a != ABSTAIN, a))
    return selected, scores


def path_metrics(values):
    total = peak = drawdown = 0.
    for v in values:
        total += v
        peak = max(peak, total)
        drawdown = max(drawdown, peak-total)
    return {"count": len(values), "mean_net_r": mean(values) if values else None,
            "sum_net_r": total if values else None, "max_closed_cumulative_drawdown_r": drawdown if values else None,
            "negative_count": sum(v < 0 for v in values)}


def report_with_replay(events, plan_raw, obs_raw, tick_raw, policy_raw, provenance_raw):
    """Share the exact validated replay with downstream capital research."""
    if not isinstance(plan_raw, bytes) or not 0 < len(plan_raw) <= 16384:
        raise ValueError("selection plan byte budget exceeded")
    plan = parse_plan(plan_raw)
    source = plan["source"]
    train = prob.pinned(events, plan["training_checkpoint"])
    later = prob.pinned(events, plan["evaluation_checkpoint"])
    frozen = prob.freeze(train, plan["training_checkpoint"], source)
    probability_eval = prob.evaluate(later, frozen, plan["evaluation_checkpoint"])
    policy, groups, provenance = replay_inputs(obs_raw, tick_raw, policy_raw, provenance_raw, plan)
    train_data = cohort.collect(train, source)
    test_data = cohort.collect(later, source)
    training = match(train_data, groups, policy, source["offset_seconds"])
    holdout = match(test_data, groups, policy, source["offset_seconds"],
                    earliest=frozen["training_cutoff"]+prob.EMBARGO)
    payoffs = payoff_fit(training)
    fitted = frozen["fit"]
    stats = prob.summary([r["origin"] for r in holdout["rows"]], prob.MIN_TEST, prob.MIN_TEST_CLASS)
    ready = (fitted["status"] == "FROZEN_RESEARCH_MODEL" and payoffs["status"] == "FROZEN_PAYOFF_TABLE"
             and stats["passes_minimum"] and holdout["coverage"] >= MIN_COVERAGE)
    ledger = []
    paths = {a: [] for a in (*ARMS, "CONDITIONAL_POLICY", "MARGINAL_POLICY")}
    if ready:
        for row in holdout["rows"]:
            conditional, scores = choose(row["feature"], fitted, payoffs)
            marginal, _ = choose(row["feature"], fitted, payoffs, False)
            for a in ARMS:
                paths[a].append(row["values"][a])
            paths["CONDITIONAL_POLICY"].append(row["values"][conditional])
            paths["MARGINAL_POLICY"].append(row["values"][marginal])
            ledger.append({"origin_event_hash": row["origin"]["event_hash"], "decision_utc": row["decision_utc"],
                           "conditional_arm": conditional, "marginal_arm": marginal,
                           "conditional_scores_r": scores, "observed_label": row["label"],
                           "matched_net_r": row["values"], "directions": row["directions"]})
    metrics = {a: path_metrics(values) for a, values in paths.items()} if ready else None
    result = {"schema": 1, "model": MODEL, "status": "HISTORICAL_POLICY_COMPARISON" if ready else "INSUFFICIENT_EVIDENCE",
              "source": source, "replay_provenance": provenance, "plan": plan,
              "input_hashes": dict(zip(("plan", "observations", "ticks", "policy", "provenance"),
                                       map(digest, (plan_raw, obs_raw, tick_raw, policy_raw, provenance_raw)), strict=True)),
              "frozen_probability_model": frozen, "probability_holdout": probability_eval,
              "frozen_payoffs": payoffs, "training_match": {k: v for k, v in training.items() if k != "rows"},
              "holdout_match": {k: v for k, v in holdout.items() if k != "rows"}, "holdout_sample": stats,
              "holdout_ledger": ledger, "holdout_metrics": metrics,
              "conditional_minus_marginal_mean_r": metrics["CONDITIONAL_POLICY"]["mean_net_r"]
              - metrics["MARGINAL_POLICY"]["mean_net_r"] if ready else None,
              "synthetic_source": provenance["source_type"] == "synthetic",
              "clock_mapping_independently_verified": False, "source_authentication_verified": False,
              "prospective_commitment_verified": False, "calibration_verified": False,
              "actual_account_pnl": None, "profitability_verified": False, "official_oos": False,
              "strategy_selected": None, "strategy_promotion_authorized": False,
              "new_order_authorized": False, "resource_acquisition_authorized": False,
              "limitations": ["Historical common-complete opportunities only; missing replay can bias comparison.",
                              "Declared clock mapping and source identity are not independently attested.",
                              "Conditional class payoff means assume transportability across feature buckets.",
                              "Closed cumulative R drawdown is not account drawdown or portfolio simulation.",
                              "No live selection, statistical significance or forward validation."]}
    result["report_sha256"] = scenario.sha(result)
    if len(scenario.encoded(result)) > MAX_OUTPUT:
        raise ValueError("selection report exceeds output budget")
    return result, policy, groups


def report(events, plan_raw, obs_raw, tick_raw, policy_raw, provenance_raw):
    return report_with_replay(events, plan_raw, obs_raw, tick_raw, policy_raw, provenance_raw)[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    for key in ("plan", "observations", "ticks", "policy", "provenance", "output"):
        parser.add_argument("--"+key, required=True, type=Path)
    args = parser.parse_args()
    try:
        with args.plan.open("rb") as stream:
            raw = stream.read(16385)
        if len(raw) > 16384:
            raise ValueError("selection plan byte budget exceeded")
        plan = parse_plan(raw)
        pin = plan["evaluation_checkpoint"]
        events = Journal(args.db).history((pin["seq"], pin["event_hash"]))[:pin["seq"]]
        result = report(events, raw, *(read(getattr(args, k)) for k in
                        ("observations", "ticks", "policy", "provenance")))
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        with args.output.open("xb") as stream:
            stream.write(scenario.encoded(result)+b"\n")
        print(json.dumps({"model": MODEL, "status": result["status"], "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Strategy research rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

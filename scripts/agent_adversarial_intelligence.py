"""Adversarial diagnostics for frozen historical policies; no policy reselection."""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path
from statistics import mean

from scripts import agent_strategy_selection as selection
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_cohort as cohort
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_cost_resilience import scenario_policies
from scripts.agent_memory import Journal, strict_json
from scripts.strategy_shadow_replay import ReplayPolicy, parse_observations, parse_ticks, replay

MODEL = "GTX_ADVERSARIAL_INTELLIGENCE_V1"
RADII = (0.05, 0.15, 0.30)
STRESSES = ("MODERATE_COST", "SEVERE_COST", "SPREAD_3X_COST")
POLICIES = ("CONDITIONAL_POLICY", "MARGINAL_POLICY")
MAX_AGGREGATE_WORK = 60_000_000
MAX_OUTPUT = 8 * 1024 * 1024


def worst_distribution(probabilities, values, radius):
    """Exact minimum linear expectation over a finite total-variation ball."""
    keys = tuple(scenario.OUTCOMES)
    if (set(probabilities) != set(keys) or set(values) != set(keys)
            or not 0 <= radius <= 1
            or any(not math.isfinite(probabilities[k]) or not 0 <= probabilities[k] <= 1
                   or not math.isfinite(values[k]) for k in keys)
            or not math.isclose(sum(probabilities.values()), 1., abs_tol=1e-12, rel_tol=0)):
        raise ValueError("invalid probability ambiguity inputs")
    p = dict(probabilities)
    low = sorted(keys, key=lambda k: (values[k], k))
    high = list(reversed(low))
    left, right, remaining = 0, 0, radius
    while left < len(keys) and right < len(keys) and remaining > 1e-15:
        dst, src = low[left], high[right]
        if values[dst] >= values[src]:
            break
        delta = min(1-p[dst], p[src], remaining)
        p[dst] += delta
        p[src] -= delta
        remaining -= delta
        if 1-p[dst] <= 1e-15:
            left += 1
        if p[src] <= 1e-15:
            right += 1
    return {"worst_expectation_r": sum(p[k]*values[k] for k in keys),
            "adversarial_distribution": p,
            "total_variation_used": sum(abs(p[k]-probabilities[k]) for k in keys)/2}


def ambiguity(feature, arm, fitted, payoffs, conditional):
    base = fitted["baseline"]
    probabilities = (fitted["conditional"].get(feature, base) if conditional else base)["primary"]
    values = dict.fromkeys(scenario.OUTCOMES, 0.)
    if arm != selection.ABSTAIN:
        values = {k: row["mean_net_r"]-selection.DOWNSIDE_WEIGHT*row["mean_downside_r"]
                  for k, row in payoffs["payoffs"][arm].items()}
    nominal = sum(probabilities[k]*values[k] for k in scenario.OUTCOMES)
    return {"nominal_utility_r": nominal,
            "radii": [{"radius": radius, **worst_distribution(probabilities, values, radius)}
                      for radius in RADII]}


def stress_paths(ticks, policy):
    cost = scenario_policies(policy)
    # Existing combined transform also shocks mid; use pure widening here,
    # retaining timestamps and mid without importing a directional shock.
    widened = []
    for t in ticks:
        mid = t.bid+(t.ask-t.bid)/2
        half = (t.ask-t.bid)*1.5
        bid, ask = mid-half, mid+half
        if not math.isfinite(bid) or not math.isfinite(ask) or not 0 < bid <= ask:
            raise ValueError("stress quote geometry invalid")
        widened.append(type(t)(t.time_ms, bid, ask))
    return {"MODERATE_COST": (ticks, cost["MODERATE"]),
            "SEVERE_COST": (ticks, cost["SEVERE"]),
            "SPREAD_3X_COST": (widened, cost["SEVERE"])}


def stress_value(observation, ticks, times, policy):
    if not observation.data_valid or not observation.quote_valid:
        raise ValueError("baseline opportunity no longer valid")
    if not observation.direction:
        return 0., "NO_SIGNAL"
    outcome = replay(observation, ticks, times, policy)
    return outcome.net_r, outcome.status


def compare_stress(ledger, observations, paths, offset):
    indexed = {(o.decision, o.strategy): o for o in observations}
    result = {}
    for name, (ticks, policy) in paths.items():
        times = [t.time_ms for t in ticks]
        policies = {}
        for policy_name, key in zip(POLICIES, ("conditional_arm", "marginal_arm"), strict=True):
            paired_base, paired_stress, statuses = [], [], Counter()
            for row in ledger:
                arm = row[key]
                base = row["matched_net_r"][arm]
                if arm == selection.ABSTAIN:
                    value, status = 0., "NO_SIGNAL"
                else:
                    obs = indexed.get((row["decision_utc"]+offset, arm))
                    if obs is None or obs.direction != row["directions"][arm]:
                        raise ValueError("frozen replay identity mismatch")
                    value, status = stress_value(obs, ticks, times, policy)
                statuses[status] += 1
                if value is not None:
                    paired_base.append(base)
                    paired_stress.append(value)
            coverage = len(paired_stress)/len(ledger) if ledger else 0.
            policies[policy_name] = {"matched": len(paired_stress), "coverage": coverage,
                                    "statuses": dict(sorted(statuses.items())),
                                    "unresolved": len(ledger)-len(paired_stress),
                                    "paired_baseline": selection.path_metrics(paired_base),
                                    "paired_stressed": selection.path_metrics(paired_stress),
                                    "paired_mean_change_r": mean(b-a for a,b in zip(paired_base, paired_stress, strict=True))
                                    if paired_stress else None,
                                    "complete_path": len(paired_stress) == len(ledger),
                                    "review_flags": ["STRESS_MISSING_OUTCOMES"] if coverage < 1 else []}
        result[name] = {"policy": asdict(policy), "tick_path_sha256": scenario.sha(
            [[t.time_ms,t.bid,t.ask] for t in ticks]), "policies": policies}
    return result


def distribution_diagnostics(ledger):
    groups = defaultdict(list)
    for row in ledger:
        groups[row["observed_label"]].append(row)
    if set(groups) != set(scenario.OUTCOMES):
        raise ValueError("holdout scenario classes incomplete")
    p = {k: len(groups[k])/len(ledger) for k in scenario.OUTCOMES}
    result = {}
    for name, field in zip(POLICIES, ("conditional_arm", "marginal_arm"), strict=True):
        values = {k: mean(r["matched_net_r"][r[field]] for r in groups[k]) for k in scenario.OUTCOMES}
        result[name] = {"class_mean_r": values, "observed_class_frequencies": p,
                        "radii": [{"radius": radius, **worst_distribution(p, values, radius)}
                                  for radius in RADII]}
    return result


def diagnostics(base, dataset, observations, ticks, policy, offset):
    if base["status"] != "HISTORICAL_POLICY_COMPARISON":
        return None
    ledger = base["holdout_ledger"]
    if not ledger:
        raise ValueError("empty ready holdout ledger")
    origin = {r["event_hash"]: r for r in dataset["rows"]}
    fitted = base["frozen_probability_model"]["fit"]
    payoffs = base["frozen_payoffs"]
    ambiguity_rows = []
    for row in ledger:
        feature = prob.features(origin[row["origin_event_hash"]])
        for name, key, conditional in (("CONDITIONAL_POLICY", "conditional_arm", True),
                                        ("MARGINAL_POLICY", "marginal_arm", False)):
            arm = row[key]
            expected, _ = selection.choose(feature, fitted, payoffs, conditional)
            if arm != expected:
                raise ValueError("frozen policy choice mismatch")
            ambiguity_rows.append({"origin_event_hash": row["origin_event_hash"], "policy": name,
                                   "arm": arm, **ambiguity(feature, arm, fitted, payoffs, conditional)})
    stress = compare_stress(ledger, observations, stress_paths(ticks, policy), offset)
    shift = distribution_diagnostics(ledger)
    flags = set()
    for row in ambiguity_rows:
        if row["arm"] != selection.ABSTAIN and any(r["worst_expectation_r"] <= 0 for r in row["radii"]):
            flags.add("NONPOSITIVE_AMBIGUITY_UTILITY")
    for record in stress.values():
        for p in record["policies"].values():
            if not p["complete_path"]:
                flags.add("INCOMPLETE_STRESS_PATH")
            v = p["paired_stressed"]["mean_net_r"]
            if v is not None and v < 0:
                flags.add("NEGATIVE_STRESSED_MEAN")
    if any(r["worst_expectation_r"] < 0 for x in shift.values() for r in x["radii"]):
        flags.add("NEGATIVE_CLASS_SHIFT_MEAN")
    return {"probability_ambiguity": ambiguity_rows, "execution_stress": stress,
            "retrospective_class_shift": shift, "review_flags": sorted(flags)}


def report_with_selection(events, plan_raw, obs_raw, tick_raw, policy_raw, provenance_raw):
    """Return diagnostics and the exact selection report from one replay pass."""
    if any(not isinstance(x, bytes) or not 0 < len(x) <= selection.MAX_BYTES
           for x in (obs_raw, tick_raw, policy_raw, provenance_raw)):
        raise ValueError("adversarial input byte budget exceeded")
    if not isinstance(plan_raw, bytes) or not 0 < len(plan_raw) <= 16384:
        raise ValueError("selection plan byte budget exceeded")
    plan = selection.parse_plan(plan_raw)
    obs, _ = parse_observations(obs_raw)
    tick_map = parse_ticks(tick_raw, plan["source"]["server"])
    if len(obs) > selection.MAX_OBSERVATIONS or sum(map(len, tick_map.values())) > selection.MAX_TICKS:
        raise ValueError("adversarial observation or tick budget exceeded")
    # Base replay plus at most two selected arms per stress per opportunity.
    # Conservative full series scan count, not a runtime/memory guarantee.
    visits = 7*sum(len(tick_map.get(o.symbol, ())) for o in obs)
    if visits > MAX_AGGREGATE_WORK:
        raise ValueError("adversarial aggregate work budget exceeded")
    base = selection.report(events, plan_raw, obs_raw, tick_raw, policy_raw, provenance_raw)
    if any(base[key] is not False for key in ("new_order_authorized", "resource_acquisition_authorized",
                                               "strategy_promotion_authorized", "profitability_verified")):
        raise ValueError("unexpected selection authority")
    result = {"schema": 1, "model": MODEL, "status": "INSUFFICIENT_EVIDENCE",
              "selection_report_sha256": base["report_sha256"], "input_hashes": base["input_hashes"],
              "selection_status": base["status"], "training_match": base["training_match"],
              "holdout_match": base["holdout_match"], "synthetic_source": base["synthetic_source"],
              "diagnostics": None, "policy_reselected": False, "stress_probabilities_known": False,
              "calibration_verified": False, "profitability_verified": False, "official_oos": False,
              "prospective_commitment_verified": False, "source_authentication_verified": False,
              "actual_account_pnl": None, "strategy_selected": None,
              "strategy_promotion_authorized": False, "new_order_authorized": False,
              "resource_acquisition_authorized": False,
              "limitations": ["Probability ambiguity bounds conditional training utility, not calibrated risk.",
                              "Class shift reweights retrospective holdout class means; not a new price path.",
                              "Synthetic execution stresses preserve frozen choices and original timestamps.",
                              "Paired stress metrics exclude unresolved paths; no missing values treated as zero.",
                              "No account equity, actual costs, significance, robustness certification or live permission."]}
    if base["status"] == "HISTORICAL_POLICY_COMPARISON":
        data = cohort.collect(prob.pinned(events, plan["evaluation_checkpoint"]), plan["source"])
        policy = ReplayPolicy(**strict_json(policy_raw.decode("utf-8")))
        result["diagnostics"] = diagnostics(base, data, obs, tick_map[plan["source"]["symbol"]],
                                             policy, plan["source"]["offset_seconds"])
        result["status"] = "DESCRIPTIVE_ADVERSARIAL_DIAGNOSTICS"
    result["report_sha256"] = scenario.sha(result)
    if len(scenario.encoded(result)) > MAX_OUTPUT:
        raise ValueError("adversarial report exceeds output budget")
    return result, base


def report(events, plan_raw, obs_raw, tick_raw, policy_raw, provenance_raw):
    return report_with_selection(events, plan_raw, obs_raw, tick_raw, policy_raw, provenance_raw)[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    for key in ("plan", "observations", "ticks", "policy", "provenance", "output"):
        parser.add_argument("--"+key, type=Path, required=True)
    args = parser.parse_args()
    try:
        with args.plan.open("rb") as stream:
            raw = stream.read(16385)
        if len(raw) > 16384:
            raise ValueError("selection plan byte budget exceeded")
        pin = selection.parse_plan(raw)["evaluation_checkpoint"]
        events = Journal(args.db).history((pin["seq"], pin["event_hash"]))[:pin["seq"]]
        result = report(events, raw, *(selection.read(getattr(args,k)) for k in
                                      ("observations", "ticks", "policy", "provenance")))
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        with args.output.open("xb") as stream:
            stream.write(scenario.encoded(result)+b"\n")
        print(json.dumps({"model": MODEL, "status": result["status"], "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Adversarial research rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

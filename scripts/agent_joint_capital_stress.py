"""Offline joint cost and fixed nominal capital sensitivity; no order authority."""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from pathlib import Path

from scripts.agent_memory import strict_json
from scripts.agent_comparative_backtesting import read, MAX_BYTES, MAX_OBSERVATIONS, MAX_TICKS
from scripts.agent_cost_resilience import SCENARIOS, resilience_report, index_outcomes
from scripts.agent_dynamic_equity import sampled_path, mark_age_seconds, STEP_MS, MAX_WINDOW_SECONDS
from scripts.agent_financial_reporting import summarize_admission, summarize_path
from scripts.agent_portfolio_risk import simulation, validate_limits
from scripts.strategy_shadow_replay import STRATEGIES, ReplayPolicy, digest, parse_observations, parse_ticks

MODEL = "QRL_JOINT_CAPITAL_COST_STRESS_V1"
MAX_REPLAY_WORK = 30000000
MAX_MARK_WORK = 20000000


def validate_plan(plan, limits, policy):
    if not isinstance(plan, dict) or set(plan) != {
            "schema", "risk_profiles_bps", "review_drawdown_bps", "max_mark_age_seconds"}:
        raise ValueError("invalid stress plan contract")
    if type(plan["schema"]) is not int or plan["schema"] != 1:
        raise ValueError("invalid schema")
    profiles = plan["risk_profiles_bps"]
    if (not isinstance(profiles, list) or not 2 <= len(profiles) <= 6
            or any(type(r) is not int or r <= 0 for r in profiles)
            or sorted(set(profiles)) != profiles
            or limits["risk_per_position_bps"] not in profiles):
        raise ValueError("invalid risk profiles: include reference in 2-6 ascending unique integers")
    for risk in profiles:
        validate_limits(dict(limits, risk_per_position_bps=risk))
    threshold = plan["review_drawdown_bps"]
    if type(threshold) is not int or not 0 < threshold <= 10000:
        raise ValueError("invalid drawdown threshold")
    mark_age_seconds(policy, plan["max_mark_age_seconds"])
    if type(plan["max_mark_age_seconds"]) is not int:
        raise ValueError("explicit integer mark age required")
    return dict(plan)


def cell(candidates, ticks, outcomes, policy, limits, plan):
    sim = simulation(outcomes, limits)
    closed = summarize_admission(sim, limits)
    marked = summarize_path(sampled_path(candidates, ticks, outcomes, sim, policy, limits,
                            plan["review_drawdown_bps"], plan["max_mark_age_seconds"]))
    a, b = closed["final_reference_balance_index"], marked["final_reference_index"]
    if a != b and (a is None or b is None or not math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12)):
        raise ValueError("reference index reconciliation failed")
    admitted = {tuple(r["identity"]) for r in sim["audit"] if r["event"] == "ADMITTED_SIMULATION"}
    resolved = {tuple(r["identity"]): r["net_r"] for r in sim["audit"]
                if r["event"] == "CLOSED_SIMULATION"}
    summary = {
        "status_counts": dict(sorted(Counter(r["status"] for r in outcomes).items())),
        "closed_results": {k: v for k, v in closed.items() if k != "closed_balance_curve"},
        "sampled_liquidation": {k: v for k, v in marked.items() if k != "samples"},
    }
    return summary, admitted, resolved


def compare(base, other):
    a, ai, ar = base
    b, bi, br = other
    shared = sorted(set(ar) & set(br))
    av = a["closed_results"]["final_reference_balance_index"]
    bv = b["closed_results"]["final_reference_balance_index"]
    return {"shared_admissions": len(ai & bi), "base_only_admissions": len(ai-bi),
            "stress_only_admissions": len(bi-ai), "shared_closed": len(shared),
            "matched_mean_delta_net_r": math.fsum(br[k]-ar[k] for k in shared)/len(shared)
            if shared else None,
            "final_index_delta": bv-av if av is not None and bv is not None else None}


def envelope(cells):
    """Observed scenario extrema only; missing or no-exposure cells are not zero."""
    finals = [c["closed_results"]["final_reference_balance_index"] for c in cells]
    sampled = [c["sampled_liquidation"] for c in cells]
    complete = all(s["sampled_path_complete"] for s in sampled)
    observed = [s["max_observed_drawdown_bps"] for s in sampled
                if s["max_observed_drawdown_bps"] is not None]
    return {"all_final_indices_available": all(v is not None for v in finals),
            "lowest_final_index_across_all_cost_cases": min(finals)
            if all(v is not None for v in finals) else None,
            "all_sampled_paths_complete": complete,
            "max_observed_sampled_drawdown_bps_partial_allowed": max(observed) if observed else None,
            "scenarios_with_unresolved_exposure": sum(c["closed_results"]["unresolved_admitted"] > 0
                                                       for c in cells),
            "scenarios_with_no_exposure": sum(not c["closed_results"]["admitted"] for c in cells),
            "scenarios_with_closed_breaker": sum(c["closed_results"]["circuit_breaker_latched"]
                                                  for c in cells),
            "scenarios_with_sampled_threshold_breach": sum(
                s["first_observed_threshold_breach_ms"] is not None for s in sampled)}


def report(obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, plan_raw):
    inputs = (obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, plan_raw)
    if any(not isinstance(r, bytes) or not 0 < len(r) <= MAX_BYTES for r in inputs):
        raise ValueError("input byte budget exceeded")
    policy = ReplayPolicy(**strict_json(policy_raw.decode("utf-8")))
    policy.validate()
    if policy.window_end-policy.window_start > MAX_WINDOW_SECONDS:
        raise ValueError("sampled window exceeds seven days")
    limits = validate_limits(strict_json(limits_raw.decode("utf-8")))
    plan = validate_plan(strict_json(plan_raw.decode("utf-8")), limits, policy)
    observations, _ = parse_observations(obs_raw)
    if len(observations) > MAX_OBSERVATIONS:
        raise ValueError("observation budget exceeded")
    ticks = parse_ticks(tick_raw, observations[0].server)
    if sum(map(len, ticks.values())) > MAX_TICKS or set(ticks) != {o.symbol for o in observations}:
        raise ValueError("tick budget or symbol mismatch")
    if len(SCENARIOS)*sum(len(ticks[o.symbol]) for o in observations) > MAX_REPLAY_WORK:
        raise ValueError("replay work budget exceeded")
    n_samples = (policy.window_end-policy.window_start)*1000//STEP_MS+2*len(observations)+2
    if (n_samples*limits["max_concurrent_positions"]*len(SCENARIOS)*len(STRATEGIES)
            *len(plan["risk_profiles_bps"]) > MAX_MARK_WORK):
        raise ValueError("sample/position work budget exceeded")
    # Original evidence is verified by the inherited cost engine before any
    # derived policy is replayed. No arbitrary report or P&L is accepted.
    cost = resilience_report(obs_raw, tick_raw, policy_raw, provenance_raw)
    indexed = {n: index_outcomes(cost["scenario_reports"][n]) for n in SCENARIOS}
    expected = {o.identity for o in observations}
    if any(set(rows) != expected for rows in indexed.values()):
        raise ValueError("cost replay identity mismatch")
    policies = {n: ReplayPolicy(**cost["scenario_inputs"][n]["policy"]) for n in SCENARIOS}
    arms = []
    for arm in STRATEGIES:
        candidates = [o for o in observations if o.strategy == arm]
        rows = {n: [indexed[n][o.identity] for o in candidates] for n in SCENARIOS}
        profiles = []
        for risk in plan["risk_profiles_bps"]:
            profile = dict(limits, risk_per_position_bps=risk)
            cases = {n: cell(candidates, ticks, rows[n], policies[n], profile, plan) for n in SCENARIOS}
            cases_out = [{"scenario": n, **cases[n][0],
                          "comparison_vs_same_risk_base": compare(cases["BASE"], cases[n])}
                         for n in SCENARIOS]
            profiles.append({"risk_per_position_bps": risk, "scenarios": cases_out,
                             "observed_cost_envelope": envelope(cases_out)})
        arms.append({"strategy": arm, "profiles": profiles})
    return {"schema": 1, "model": MODEL, "status": "EXPLORATORY_JOINT_COST_CAPITAL_STRESS",
            "input_hashes": dict(zip(("observations", "ticks", "policy", "provenance", "limits", "plan"),
                                     map(digest, inputs), strict=True)),
            "input_provenance": cost["input_provenance"], "scenario_inputs": cost["scenario_inputs"],
            "reference_limits": limits, "plan": plan, "arms": arms,
            "actual_account_pnl": None, "actual_account_equity": None,
            "execution_costs_verified": False, "source_authentication_verified": False,
            "quote_path_shocks_included": False, "risk_of_ruin_estimated": False,
            "profitability_verified": False, "official_oos": False, "optimal_risk_selected": False,
            "strategy_promotion_authorized": False, "new_order_authorized": False,
            "resource_acquisition_authorized": False,
            "limitations": ["Fixed hypothetical cost scenarios on unchanged quote paths.",
                            "Nominal initial index 100; no compounding, lots or broker margin.",
                            "Observed extrema are not future bounds; no scenario probabilities.",
                            "Matched closed subsets may differ; missing evidence is not zero.",
                            "Sampled liquidation drawdown is not continuous intraday drawdown.",
                            "No parameter selection, official OOS, or live authorization."]}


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
        with args.output.open("x", encoding="utf-8") as handle:
            handle.write(raw+"\n")
        print(json.dumps({"model": MODEL, "status": result["status"], "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        parser.exit(2, "Joint capital/cost stress rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

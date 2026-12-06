"""Offline joint nominal capital, quote-path and cost stress diagnostics."""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from scripts.agent_adversarial_market import (
    SCENARIOS as QUOTE_SCENARIOS, transform, path_digest, matched,
    validate_plan as validate_shock,
)
from scripts.agent_capital_efficiency import case, compare_profiles, validate_plan as validate_capital
from scripts.agent_comparative_backtesting import read, MAX_BYTES, MAX_OBSERVATIONS, MAX_TICKS
from scripts.agent_cost_resilience import index_outcomes, scenario_policies
from scripts.agent_dynamic_equity import STEP_MS, MAX_WINDOW_SECONDS
from scripts.agent_joint_capital_stress import compare, envelope
from scripts.agent_memory import strict_json
from scripts.agent_portfolio_risk import validate_limits
from scripts.strategy_shadow_replay import (
    STRATEGIES, ReplayPolicy, build_report, digest, parse_observations, parse_ticks, replay,
)

MODEL = "QRL_JOINT_ADVERSARIAL_CAPITAL_V1"
# Fixed suite, not a full quote-path x cost Cartesian product.
SCENARIOS = (
    ("BASE", "BASE", "BASE"),
    ("MODERATE_COST", "BASE", "MODERATE"),
    ("SEVERE_COST", "BASE", "SEVERE"),
    *((name, name, "SEVERE" if name == "COMBINED_DOWN_COST" else "BASE")
      for name in QUOTE_SCENARIOS if name != "BASE"),
)
MAX_REPLAY_WORK = 30000000
MAX_MARK_WORK = 20000000
MAX_INDEX_WORK = 30000000


def validate_plan(plan, limits, policy):
    if not isinstance(plan, dict) or set(plan) != {"schema", "capital", "shock"}:
        raise ValueError("invalid joint plan contract")
    if type(plan["schema"]) is not int or plan["schema"] != 1:
        raise ValueError("invalid joint plan schema")
    return {"schema": 1, "capital": validate_capital(plan["capital"], limits, policy),
            "shock": validate_shock(plan["shock"], policy)}


def validate_work(observations, ticks, policy, limits, profiles):
    n_ticks = sum(map(len, ticks.values()))
    n_cases = len(SCENARIOS)*len(STRATEGIES)*len(profiles)
    # Base original replay is reused; seven additional replays at most.
    if len(SCENARIOS)*sum(len(ticks[o.symbol]) for o in observations) > MAX_REPLAY_WORK:
        raise ValueError("joint replay work budget exceeded")
    samples = (policy.window_end-policy.window_start)*1000//STEP_MS+2*len(observations)+2
    if n_cases*samples*limits["max_concurrent_positions"] > MAX_MARK_WORK:
        raise ValueError("joint sample/position work budget exceeded")
    # sampled_path may rebuild indexes for every scenario/arm/profile cell.
    if n_cases*n_ticks > MAX_INDEX_WORK:
        raise ValueError("joint tick indexing work budget exceeded")


def report(obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, plan_raw):
    inputs = (obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, plan_raw)
    if any(not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES for raw in inputs):
        raise ValueError("input byte budget exceeded")
    policy = ReplayPolicy(**strict_json(policy_raw.decode("utf-8")))
    policy.validate()
    if policy.window_end-policy.window_start > MAX_WINDOW_SECONDS:
        raise ValueError("sampled window exceeds seven days")
    limits = validate_limits(strict_json(limits_raw.decode("utf-8")))
    plan = validate_plan(strict_json(plan_raw.decode("utf-8")), limits, policy)
    capital = plan["capital"]
    profiles = capital["risk_profiles_bps"]
    reference = limits["risk_per_position_bps"]
    observations, _ = parse_observations(obs_raw)
    if len(observations) > MAX_OBSERVATIONS:
        raise ValueError("observation budget exceeded")
    ticks = parse_ticks(tick_raw, observations[0].server)
    if sum(map(len, ticks.values())) > MAX_TICKS or set(ticks) != {o.symbol for o in observations}:
        raise ValueError("tick budget or symbol mismatch")
    validate_work(observations, ticks, policy, limits, profiles)
    original = build_report(obs_raw, tick_raw, policy_raw, provenance_raw)
    base = index_outcomes(original)
    if set(base) != {o.identity for o in observations}:
        raise ValueError("original replay identity mismatch")
    policies = scenario_policies(policy)
    candidates = {arm: [o for o in observations if o.strategy == arm] for arm in STRATEGIES}
    matrix = {arm: {risk: {} for risk in profiles} for arm in STRATEGIES}
    metadata = []
    for name, quote_case, cost_case in SCENARIOS:
        p = policies[cost_case]
        paths, changes = {}, {}
        for symbol, seq in sorted(ticks.items()):
            paths[symbol], changes[symbol] = transform(seq, quote_case, plan["shock"])
        times = {s: [t.time_ms for t in seq] for s, seq in paths.items()}
        indexed = base if name == "BASE" else index_outcomes({"outcomes": [
            {"identity": list(o.identity), **asdict(replay(o, paths[o.symbol], times[o.symbol], p))}
            for o in observations]})
        if set(indexed) != set(base):
            raise ValueError("scenario replay identity mismatch")
        canonical_policy = json.dumps(asdict(p), sort_keys=True, separators=(",", ":"),
                                      allow_nan=False).encode()
        metadata.append({"scenario": name, "quote_case": quote_case, "cost_case": cost_case,
                         "hypothetical": name != "BASE", "policy": asdict(p),
                         "canonical_policy_sha256": digest(canonical_policy),
                         "transformed_unique_tick_sha256": path_digest(paths),
                         "quote_changes": changes,
                         "matched_isolated_segments_vs_base": matched(base, indexed)})
        for arm, obs in candidates.items():
            rows = [indexed[o.identity] for o in obs]
            cases = [case(obs, paths, rows, p, dict(limits, risk_per_position_bps=risk), capital)
                     for risk in profiles]
            # Proves matched isolated R is invariant to nominal sizing.
            compare_profiles(cases, reference)
            for risk, result in zip(profiles, cases, strict=True):
                matrix[arm][risk][name] = result
    arms = []
    for arm in STRATEGIES:
        risk_results = []
        for risk in profiles:
            cells = matrix[arm][risk]
            summaries = [{"scenario": name, **cells[name][0],
                          "comparison_vs_same_risk_base": compare(cells["BASE"], cells[name])}
                         for name, _, _ in SCENARIOS]
            bounds = envelope(summaries)
            bounds["lowest_final_index_across_all_scenarios"] = bounds.pop(
                "lowest_final_index_across_all_cost_cases")
            risk_results.append({"risk_per_position_bps": risk, "scenarios": summaries,
                                 "observed_adversarial_envelope": bounds})
        arms.append({"strategy": arm, "profiles": risk_results})
    return {"schema": 1, "model": MODEL, "status": "EXPLORATORY_JOINT_ADVERSARIAL_CAPITAL",
            "input_hashes": dict(zip(("observations", "ticks", "policy", "provenance", "limits", "plan"),
                                     map(digest, inputs), strict=True)),
            "input_provenance": original["provenance"], "reference_limits": limits,
            "plan": plan, "scenario_metadata": metadata, "arms": arms,
            "scenario_count": len(SCENARIOS),
            "simulation_cells": len(SCENARIOS)*len(STRATEGIES)*len(profiles),
            "actual_account_pnl": None, "actual_account_equity": None,
            "full_quote_cost_factorial": False, "scenario_probabilities_estimated": False,
            "source_authentication_verified": False, "execution_costs_verified": False,
            "broker_margin_simulated": False, "risk_of_ruin_estimated": False,
            "profitability_verified": False, "official_oos": False, "optimal_risk_selected": False,
            "strategy_promotion_authorized": False, "new_order_authorized": False,
            "resource_acquisition_authorized": False,
            "limitations": [
                "Eight fixed scenario cases, not every quote/cost combination.",
                "Archived signals held fixed; no adaptive signal generation on altered quotes.",
                "Quote shocks are half-open; combined severe cost applies throughout the window.",
                "Exposure is gross nominal risk-time; not margin use or actual ROI.",
                "Outages follow inherited gap/freshness rules; no fabricated execution.",
                "Matched closed subsets may differ; missing values are not zero returns.",
                "Sampled drawdown may miss extremes; observed scenario extrema are not future bounds.",
                "No scenario probabilities, actual account P&L, automatic selection or execution."]}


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
        print(json.dumps({"model": MODEL, "status": result["status"],
                          "simulation_cells": result["simulation_cells"], "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        parser.exit(2, "Joint adversarial capital rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

"""Offline fixed-initial-capital risk sensitivity on original shadow replay.

No account sizing, broker margin, optimization, or order authority.
"""
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

try:
    from scripts.agent_memory import strict_json
    from scripts.agent_comparative_backtesting import read, MAX_BYTES, MAX_OBSERVATIONS, MAX_TICKS
    from scripts.strategy_shadow_replay import (
        STRATEGIES, ReplayPolicy, build_report, digest, parse_observations, parse_ticks,
    )
    from scripts.agent_portfolio_risk import simulation, validate_limits
    from scripts.agent_dynamic_equity import sampled_path, mark_age_seconds, STEP_MS, MAX_WINDOW_SECONDS
    from scripts.agent_financial_reporting import summarize_admission, summarize_path
except ModuleNotFoundError:
    from agent_memory import strict_json
    from agent_comparative_backtesting import read, MAX_BYTES, MAX_OBSERVATIONS, MAX_TICKS
    from strategy_shadow_replay import (
        STRATEGIES, ReplayPolicy, build_report, digest, parse_observations, parse_ticks,
    )
    from agent_portfolio_risk import simulation, validate_limits
    from agent_dynamic_equity import sampled_path, mark_age_seconds, STEP_MS, MAX_WINDOW_SECONDS
    from agent_financial_reporting import summarize_admission, summarize_path

MODEL = "QRL_CAPITAL_EFFICIENCY_V1"
MAX_PROFILES = 6
MAX_REPLAY_WORK = 30000000
MAX_MARK_WORK = 20000000
MAX_INDEX_WORK = 30000000


def validate_plan(plan, limits, policy):
    if not isinstance(plan, dict) or set(plan) != {
            "schema", "risk_profiles_bps", "review_drawdown_bps", "max_mark_age_seconds"}:
        raise ValueError("invalid capital sensitivity plan")
    if type(plan["schema"]) is not int or plan["schema"] != 1:
        raise ValueError("invalid plan schema")
    profiles = plan["risk_profiles_bps"]
    if (not isinstance(profiles, list) or not 2 <= len(profiles) <= MAX_PROFILES
            or any(type(r) is not int or r <= 0 for r in profiles)
            or sorted(set(profiles)) != profiles):
        raise ValueError("risk profiles must be sorted unique positive integers")
    if limits["risk_per_position_bps"] not in profiles:
        raise ValueError("reference risk profile missing")
    for risk in profiles:
        validate_limits(dict(limits, risk_per_position_bps=risk))
    threshold = plan["review_drawdown_bps"]
    if type(threshold) is not int or not 0 < threshold <= 10000:
        raise ValueError("invalid diagnostic drawdown threshold")
    if type(plan["max_mark_age_seconds"]) is not int:
        raise ValueError("explicit integer mark age required")
    mark_age_seconds(policy, plan["max_mark_age_seconds"])
    return dict(plan)


def exposure(admission, policy):
    """Integrate gross reserved nominal risk over the entire replay window.

    Same-ms audit entries/exits have zero elapsed duration between them.
    Censored positions stay reserved through the end of the window.
    """
    start, end = policy.window_start*1000, policy.window_end*1000
    prev, reserved, area, occupied_ms = start, 0, 0, 0
    by_exit = defaultdict(list)
    for event in admission["audit"]:
        stamp = event["time_msc"]
        if type(stamp) is not int or not prev <= stamp < end:
            raise ValueError("admission outside exposure window")
        area += reserved*(stamp-prev)
        if reserved:
            occupied_ms += stamp-prev
        prev = stamp
        if event["event"] == "CLOSED_SIMULATION":
            by_exit[stamp].append(event["reference_balance_change"])
        if "reserved_bps" in event:
            reserved = event["reserved_bps"]
            if type(reserved) is not int or reserved < 0:
                raise ValueError("invalid reservation")
    area += reserved*(end-prev)
    if reserved:
        occupied_ms += end-prev
    if reserved != admission["remaining_reserved_bps"]:
        raise ValueError("terminal reservation mismatch")
    # Simultaneous realized changes are one batch, not an arbitrary trade order.
    run = longest = 0
    losses = 0
    for batch in by_exit.values():
        if math.fsum(batch) < 0:
            losses += 1
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    return {"reserved_bps_hours": area/3600000,
            "mean_reserved_bps_over_window": area/(end-start),
            "exposed_window_fraction": occupied_ms/(end-start),
            "negative_close_batches": losses, "longest_negative_close_batch_run": longest,
            "close_batches": len(by_exit)}


def case(observations, ticks, outcomes, policy, limits, plan):
    admission = simulation(outcomes, limits)
    closed = summarize_admission(admission, limits)
    path = sampled_path(observations, ticks, outcomes, admission, policy, limits,
                        plan["review_drawdown_bps"], plan["max_mark_age_seconds"])
    sampled = summarize_path(path)
    final = closed["final_reference_balance_index"]
    if final != sampled["final_reference_index"] and (
            final is None or sampled["final_reference_index"] is None
            or not math.isclose(final, sampled["final_reference_index"], rel_tol=1e-12, abs_tol=1e-12)):
        raise ValueError("final index reconciliation failed")
    exp = exposure(admission, policy)
    change = final-100 if final is not None else None
    # Efficiency is a descriptive ratio of index points to risk-time, not
    # annualized performance or return on broker margin.
    risk_hours = exp["reserved_bps_hours"]/100
    efficiency = change/risk_hours if change is not None and risk_hours > 0 else None
    ids = {tuple(a["identity"]) for a in admission["audit"] if a["event"] == "ADMITTED_SIMULATION"}
    closed_ids = {tuple(a["identity"]): a["net_r"] for a in admission["audit"]
                  if a["event"] == "CLOSED_SIMULATION"}
    summary = {"risk_per_position_bps": limits["risk_per_position_bps"],
               "closed_results": {k: v for k, v in closed.items() if k != "closed_balance_curve"},
               "sampled_liquidation": {k: v for k, v in sampled.items() if k != "samples"},
               "exposure": exp, "final_reference_index_change": change,
               "index_points_per_reserved_percent_hour": efficiency,
               "review_flags": sorted(
                   (["NO_ADMITTED_EXPOSURE"] if not admission["admitted"] else [])
                   + (["UNRESOLVED_ADMISSIONS"] if admission["unresolved_admitted"] else [])
                   + (["INCOMPLETE_SAMPLED_PATH"] if not sampled["sampled_path_complete"] else [])
                   + (["SAMPLED_DRAWDOWN_THRESHOLD_BREACH"]
                      if sampled["first_observed_threshold_breach_ms"] is not None else [])
                   + (["CLOSED_DRAWDOWN_BREAKER"] if admission["circuit_breaker_latched"] else []))}
    return summary, ids, closed_ids


def compare_profiles(cases, reference_risk):
    reference = next(c for c in cases if c[0]["risk_per_position_bps"] == reference_risk)
    base, base_ids, base_closed = reference
    for summary, ids, closed in cases:
        shared = set(closed) & set(base_closed)
        if any(closed[k] != base_closed[k] for k in shared):
            raise ValueError("fixed opportunity outcome changed with nominal sizing")
        a, b = summary["final_reference_index_change"], base["final_reference_index_change"]
        summary["comparison_vs_reference"] = {
            "shared_admissions": len(ids & base_ids), "reference_only_admissions": len(base_ids-ids),
            "profile_only_admissions": len(ids-base_ids), "shared_closed_admissions": len(shared),
            "shared_closed_mean_net_r": math.fsum(closed[k] for k in sorted(shared))/len(shared)
            if shared else None,
            "final_index_change_difference": a-b if a is not None and b is not None else None}
    return [c[0] for c in cases]


def report(obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, plan_raw):
    inputs = (obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, plan_raw)
    if any(not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES for raw in inputs):
        raise ValueError("input byte budget exceeded")
    p = ReplayPolicy(**strict_json(policy_raw.decode("utf-8")))
    p.validate()
    if p.window_end-p.window_start > MAX_WINDOW_SECONDS:
        raise ValueError("sampled window exceeds seven days")
    limits = validate_limits(strict_json(limits_raw.decode("utf-8")))
    plan = validate_plan(strict_json(plan_raw.decode("utf-8")), limits, p)
    observations, _ = parse_observations(obs_raw)
    if len(observations) > MAX_OBSERVATIONS:
        raise ValueError("observation budget exceeded")
    ticks = parse_ticks(tick_raw, observations[0].server)
    if sum(map(len, ticks.values())) > MAX_TICKS or set(ticks) != {o.symbol for o in observations}:
        raise ValueError("tick budget or symbol mismatch")
    if sum(len(ticks[o.symbol]) for o in observations) > MAX_REPLAY_WORK:
        raise ValueError("replay work budget exceeded")
    # Upper bound on sample/position visits, not a hard runtime or memory limit.
    n_samples = (p.window_end-p.window_start)*1000//STEP_MS+2*len(observations)+2
    if n_samples*limits["max_concurrent_positions"]*len(plan["risk_profiles_bps"])*len(STRATEGIES) > MAX_MARK_WORK:
        raise ValueError("capital sensitivity mark work budget exceeded")
    if len(plan["risk_profiles_bps"])*len(STRATEGIES)*sum(map(len, ticks.values())) > MAX_INDEX_WORK:
        raise ValueError("capital sensitivity tick indexing work budget exceeded")
    original = build_report(obs_raw, tick_raw, policy_raw, provenance_raw)
    arms = []
    for arm in STRATEGIES:
        candidates = [o for o in observations if o.strategy == arm]
        outcomes = [r for r in original["outcomes"] if r["identity"][5] == arm]
        cases = [case(candidates, ticks, outcomes, p, dict(limits, risk_per_position_bps=risk), plan)
                 for risk in plan["risk_profiles_bps"]]
        arms.append({"strategy": arm, "profiles": compare_profiles(cases, limits["risk_per_position_bps"])})
    return {"schema": 1, "model": MODEL, "status": "EXPLORATORY_FIXED_NOMINAL_SENSITIVITY",
            "input_hashes": dict(zip(("observations", "ticks", "policy", "provenance", "limits", "plan"),
                                     map(digest, inputs), strict=True)),
            "input_provenance": original["provenance"], "reference_limits": limits,
            "plan": plan, "arms": arms, "actual_account_pnl": None,
            "actual_account_equity": None, "broker_margin_simulated": False,
            "risk_of_ruin_estimated": False, "source_authentication_verified": False,
            "profitability_verified": False, "official_oos": False,
            "optimal_risk_selected": False, "strategy_promotion_authorized": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False,
            "limitations": ["Nominal risk is fixed relative to initial reference index 100.",
                            "No compounding, lot sizing, margin, liquidation, or risk-of-ruin probability.",
                            "All risk profiles reuse identical isolated fills; admissions may differ.",
                            "Exposure efficiency is index change per reserved percent-hour, not ROI.",
                            "Closed drawdown and sampled liquidation drawdown are different diagnostics.",
                            "Missing marks and unresolved positions are not zero returns.",
                            "Same-time realized losses are aggregated; streaks count negative close batches.",
                            "No selection or preregistration proof; observed extremes are not future bounds."]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    names = ("observations", "ticks", "policy", "provenance", "limits", "plan")
    for name in (*names, "output"):
        p.add_argument("--"+name, type=Path, required=True)
    args = p.parse_args()
    try:
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        result = report(*(read(getattr(args, n)) for n in names))
        raw = json.dumps(result, indent=2, allow_nan=False)
        with args.output.open("x", encoding="utf-8") as f:
            f.write(raw+"\n")
        print(json.dumps({"model": MODEL, "status": result["status"], "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        p.exit(2, "Capital efficiency rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

"""Offline capital stress testing on the existing shadow portfolio replay.

Counterfactual stress is not a forecast, liquidation model, or live risk gate.
No broker connection, capital acquisition, orders, or policy changes.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

try:
    from scripts.agent_memory import strict_json
    from scripts.agent_cost_resilience import resilience_report, SCENARIOS
    from scripts.agent_portfolio_risk import simulation, validate_limits, read, MAX_BYTES, MAX_OBSERVATIONS
    from scripts.strategy_shadow_replay import digest, parse_observations
except ModuleNotFoundError:
    from agent_memory import strict_json
    from agent_cost_resilience import resilience_report, SCENARIOS
    from agent_portfolio_risk import simulation, validate_limits, read, MAX_BYTES, MAX_OBSERVATIONS
    from strategy_shadow_replay import digest, parse_observations

VERSION = "PORTFOLIO_CAPITAL_STRESS_V1"
EXIT_PENALTY_R = .5
CLUSTER_PENALTY_R = 2.0
STRESS_NAMES = (*SCENARIOS, "SEVERE_EXIT_PENALTY", "SEVERE_CLUSTER_PENALTY")


def validate_stress(stress, policy):
    fields = {"cluster_start", "cluster_end"}
    if not isinstance(stress, dict) or set(stress) != fields:
        raise ValueError("invalid stress contract")
    a, b = stress["cluster_start"], stress["cluster_end"]
    if type(a) is not int or type(b) is not int:
        raise ValueError("cluster bounds must be integer broker-clock seconds")
    if not policy["window_start"] <= a < b <= policy["window_end"]:
        raise ValueError("cluster outside replay window")
    if b-a > 7*86400:
        raise ValueError("cluster exceeds seven-day bound")
    return dict(stress)


def penalize(outcomes, penalty, interval=None):
    """Apply a hypothetical additional realized loss, preserving exit chronology.

    No penalty is imputed to censored or unfilled opportunities. This does not
    simulate a changed price path or fill; only the resolved net-R value changes.
    """
    if type(penalty) not in (int, float) or not math.isfinite(penalty) or penalty <= 0:
        raise ValueError("invalid penalty")
    result, affected = [], 0
    for original in outcomes:
        row = dict(original)
        if row["net_r"] is not None:
            stamp = row["exit_ms"]
            if type(stamp) is not int:
                raise ValueError("resolved outcome missing exit")
            if interval is None or interval[0]*1000 <= stamp < interval[1]*1000:
                row["net_r"] -= penalty
                if not math.isfinite(row["net_r"]):
                    raise ValueError("invalid stressed result")
                affected += 1
        result.append(row)
    return result, affected


def admitted_ids(result):
    return {tuple(row["identity"]) for row in result["audit"]
            if row["event"] == "ADMITTED_SIMULATION"}


def compare_scenarios(reports, limits, stress):
    if set(reports) != set(SCENARIOS):
        raise ValueError("missing cost scenario")
    identities = [{tuple(row["identity"]) for row in reports[name]["outcomes"]}
                  for name in SCENARIOS]
    if any(s != identities[0] for s in identities[1:]):
        raise ValueError("scenario opportunity identities differ")
    a, b = stress["cluster_start"], stress["cluster_end"]
    severe = reports["SEVERE"]["outcomes"]
    exit_rows, n_exit = penalize(severe, EXIT_PENALTY_R)
    cluster_rows, n_cluster = penalize(severe, CLUSTER_PENALTY_R, (a, b))
    plans = [(name, reports[name]["outcomes"], None) for name in SCENARIOS]
    plans.extend([("SEVERE_EXIT_PENALTY", exit_rows, n_exit),
                  ("SEVERE_CLUSTER_PENALTY", cluster_rows, n_cluster)])
    cases = []
    baseline = baseline_ids = None
    for name, rows, affected in plans:
        sim = simulation(rows, limits)
        ids = admitted_ids(sim)
        if name == "BASE":
            baseline = sim
            baseline_ids = ids
        final = sim["final_reference_balance_index"]
        base_final = baseline["final_reference_balance_index"]
        delta = final-base_final if final is not None and base_final is not None else None
        admitted_penalized = None
        if affected is not None:
            original = {tuple(r["identity"]): r["net_r"] for r in severe}
            admitted_penalized = sum(tuple(r["identity"]) in ids
                                     and r["net_r"] != original[tuple(r["identity"])]
                                     for r in rows)
        cases.append({"scenario": name, "penalized_resolved_opportunities": affected,
                      "penalized_admitted_opportunities": admitted_penalized,
                      "shared_admissions_with_base": len(ids & baseline_ids),
                      "base_only_admissions": len(baseline_ids-ids),
                      "scenario_only_admissions": len(ids-baseline_ids),
                      "final_index_delta_vs_base": delta, "simulation": sim})
    complete = all(c["simulation"]["final_reference_balance_index"] is not None for c in cases)
    has_closed = any(c["simulation"]["closed"] > 0 for c in cases)
    worst = min(c["simulation"]["final_reference_balance_index"] for c in cases) if complete and has_closed else None
    status = ("INCOMPLETE_CENSORED_STRESS" if not complete else
              "DESCRIPTIVE_COMPLETE_CLOSED_STRESS" if has_closed else "NO_CLOSED_EXPOSURE")
    return {"status": status, "any_closed_exposure": has_closed,
            "all_final_indices_available": complete,
            "lowest_final_reference_balance_index": worst,
            "largest_observed_closed_drawdown_bps": max(
                c["simulation"]["max_closed_drawdown_bps"] for c in cases),
            "circuit_breaker_scenarios": [c["scenario"] for c in cases
                                         if c["simulation"]["circuit_breaker_latched"]],
            "scenarios": cases}


def stress_report(obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, stress_raw):
    inputs = (obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, stress_raw)
    if any(not isinstance(raw, bytes) or not raw or len(raw) > MAX_BYTES for raw in inputs):
        raise ValueError("invalid input size")
    limits = validate_limits(strict_json(limits_raw.decode("utf-8")))
    policy = strict_json(policy_raw.decode("utf-8"))
    stress = validate_stress(strict_json(stress_raw.decode("utf-8")), policy)
    observations, _ = parse_observations(obs_raw)
    if len(observations) > MAX_OBSERVATIONS:
        raise ValueError("observation budget exceeded")
    cost = resilience_report(obs_raw, tick_raw, policy_raw, provenance_raw)
    comparison = compare_scenarios(cost["scenario_reports"], limits, stress)
    return {"schema": 1, "model": VERSION, "scope": "DETERMINISTIC_HYPOTHETICAL_CLOSED_RESULT_STRESS",
            "limits": limits, "stress": stress, "limits_sha256": digest(limits_raw),
            "stress_sha256": digest(stress_raw), "input_provenance": cost["input_provenance"],
            "input_provenance_sha256": cost["input_provenance_sha256"],
            "cost_scenario_inputs": cost["scenario_inputs"],
            "penalties": {"all_resolved_exit_r": EXIT_PENALTY_R, "cluster_exit_r": CLUSTER_PENALTY_R,
                          "cluster_clock": "DECLARED_BROKER_SECONDS_HALF_OPEN"},
            "comparison": comparison,
            "source_authentication_verified": False, "execution_costs_verified": False,
            "official_oos": False, "profitability_verified": False,
            "scenario_probabilities_estimated": False, "broker_margin_simulated": False,
            "mark_to_market_equity_simulated": False, "automatic_promotion_authorized": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False,
            "limitations": [
                "Fixed stress assumptions, not estimated market probabilities or actual broker charges.",
                "Additional net-R penalties are separate hypothetical realized losses, not new price paths.",
                "Cost scenarios preserve observed spread; no actual spread or liquidity shock simulation.",
                "Each scenario independently applies the same limits; admissions may differ.",
                "Closed-result balance index only; no account equity, liquidation, margin or ruin probability.",
                "Censored admitted positions remain reserved; worst final index unavailable if any scenario is incomplete.",
                "Cluster bounds must be declared before inspecting outcomes for prospective research."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("observations", "ticks", "policy", "provenance", "limits", "stress", "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    args = parser.parse_args()
    try:
        result = stress_report(*(read(getattr(args, name)) for name in
                                 ("observations", "ticks", "policy", "provenance", "limits", "stress")))
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2, allow_nan=False)
            handle.write("\n")
        summary = result["comparison"]
        print(json.dumps({"status": summary["status"],
                          "lowest_final_reference_balance_index": summary["lowest_final_reference_balance_index"],
                          "circuit_breaker_scenarios": summary["circuit_breaker_scenarios"],
                          "new_order_authorized": False}, indent=2))
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        parser.exit(2, "GTX capital stress rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

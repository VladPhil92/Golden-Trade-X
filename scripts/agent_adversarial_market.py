"""Counterfactual quote-path stress on fixed archived shadow decisions.

No historical data mutation, broker connection, trading, or scenario probability.
"""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path

try:
    from scripts.agent_memory import strict_json
    from scripts.agent_comparative_backtesting import read, MAX_BYTES, MAX_OBSERVATIONS, MAX_TICKS
    from scripts.strategy_shadow_replay import (
        STRATEGIES, Tick, ReplayPolicy, digest, build_report, parse_observations, parse_ticks, replay,
    )
    from scripts.agent_cost_resilience import scenario_policies, index_outcomes, net_metrics
    from scripts.agent_portfolio_risk import simulation, validate_limits
except ModuleNotFoundError:
    from agent_memory import strict_json
    from agent_comparative_backtesting import read, MAX_BYTES, MAX_OBSERVATIONS, MAX_TICKS
    from strategy_shadow_replay import (
        STRATEGIES, Tick, ReplayPolicy, digest, build_report, parse_observations, parse_ticks, replay,
    )
    from agent_cost_resilience import scenario_policies, index_outcomes, net_metrics
    from agent_portfolio_risk import simulation, validate_limits

MODEL = "QRL_ADVERSARIAL_QUOTE_PATH_V1"
SCENARIOS = ("BASE", "SPREAD_WIDEN_10X", "PRICE_DOWN_5PCT", "PRICE_UP_5PCT",
             "QUOTE_OUTAGE", "COMBINED_DOWN_COST")
MAX_WORK = 30000000


def validate_plan(plan, policy):
    if not isinstance(plan, dict) or set(plan) != {"schema", "shock_start", "shock_end"}:
        raise ValueError("invalid adversarial plan contract")
    if any(type(v) is not int for v in plan.values()) or plan["schema"] != 1:
        raise ValueError("invalid adversarial plan integers")
    a, b = plan["shock_start"], plan["shock_end"]
    if not policy.window_start <= a < b <= policy.window_end or b-a > 86400:
        raise ValueError("shock outside replay window or exceeds one day")
    return dict(plan)


def transform(series, name, plan):
    if name not in SCENARIOS:
        raise ValueError("unknown stress scenario")
    a, b = plan["shock_start"]*1000, plan["shock_end"]*1000
    result = []
    affected = removed = changed = 0
    for tick in series:
        if not a <= tick.time_ms < b or name == "BASE":
            result.append(tick)
            continue
        affected += 1
        if name == "QUOTE_OUTAGE":
            removed += 1
            continue
        factor = (.95 if name in ("PRICE_DOWN_5PCT", "COMBINED_DOWN_COST") else
                  1.05 if name == "PRICE_UP_5PCT" else 1.)
        widen = 10 if name == "SPREAD_WIDEN_10X" else 3 if name == "COMBINED_DOWN_COST" else 1
        # Preserve mid for pure widening; scale mid and absolute half-width
        # together for price shocks. Never create or reorder timestamps.
        mid = tick.bid+(tick.ask-tick.bid)/2
        half = (tick.ask-tick.bid)/2*widen*factor
        bid, ask = mid*factor-half, mid*factor+half
        if not math.isfinite(bid) or not math.isfinite(ask) or not 0 < bid <= ask:
            raise ValueError("stress quote geometry invalid; do not clip or fabricate")
        stressed = Tick(tick.time_ms, bid, ask)
        changed += stressed != tick
        result.append(stressed)
    return result, {"in_window": affected, "changed": changed, "removed": removed,
                    "original_ticks": len(series), "retained_ticks": len(result)}


def path_digest(series):
    # Reproducibility of the transformed unique-tick representation, not
    # a provenance assertion that the broker emitted these quotes.
    raw = json.dumps({s: [asdict(t) for t in ticks] for s, ticks in sorted(series.items())},
                     sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return digest(raw)


def summarize_arm(rows, limits):
    sim = simulation(rows, limits)
    vals = [r["net_r"] for r in sim["audit"] if r["event"] == "CLOSED_SIMULATION"]
    if len(vals) != sim["closed"]:
        raise ValueError("admitted result accounting mismatch")
    summary = {k: v for k, v in sim.items() if k != "audit"}
    if not sim["admitted"]:
        summary["final_reference_balance_index"] = None
    return {"isolated_status_counts": dict(sorted(Counter(r["status"] for r in rows).items())),
            "isolated_metrics": net_metrics([r["net_r"] for r in rows if r["net_r"] is not None]),
            "nominal_portfolio": summary, "admitted_closed_metrics": net_metrics(vals)}


def matched(original, stressed):
    if set(original) != set(stressed):
        raise ValueError("stress opportunity identity mismatch")
    groups = defaultdict(list)
    for ident in original:
        groups[ident[3], ident[5]].append(ident)
    segments = []
    for (symbol, strategy), ids in sorted(groups.items()):
        paired = [i for i in ids if original[i]["net_r"] is not None and stressed[i]["net_r"] is not None]
        a = [original[i]["net_r"] for i in paired]
        b = [stressed[i]["net_r"] for i in paired]
        lost = [i for i in ids if original[i]["net_r"] is not None and stressed[i]["net_r"] is None]
        transitions = Counter((original[i]["status"], stressed[i]["status"]) for i in ids)
        segments.append({"symbol": symbol, "strategy": strategy, "opportunities": len(ids),
                         "both_resolved": len(paired), "base_resolved_now_unresolved": len(lost),
                         "lost_result_statuses": dict(sorted(Counter(stressed[i]["status"] for i in lost).items())),
                         "stress_only_resolved": sum(original[i]["net_r"] is None
                                                     and stressed[i]["net_r"] is not None for i in ids),
                         "base_matched": net_metrics(a), "stress_matched": net_metrics(b),
                         "matched_mean_delta_r": math.fsum(y-x for x, y in zip(a, b, strict=True))/len(a)
                         if a else None,
                         "status_transitions": [{"base": x, "stress": y, "count": n}
                                                for (x, y), n in sorted(transitions.items())]})
    return segments


def report(obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, plan_raw):
    inputs = (obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, plan_raw)
    if any(not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES for raw in inputs):
        raise ValueError("input byte budget exceeded")
    policy = ReplayPolicy(**strict_json(policy_raw.decode("utf-8")))
    policy.validate()
    plan = validate_plan(strict_json(plan_raw.decode("utf-8")), policy)
    limits = validate_limits(strict_json(limits_raw.decode("utf-8")))
    observations, _ = parse_observations(obs_raw)
    if len(observations) > MAX_OBSERVATIONS:
        raise ValueError("observation budget exceeded")
    ticks = parse_ticks(tick_raw, observations[0].server)
    if sum(map(len, ticks.values())) > MAX_TICKS or set(ticks) != {o.symbol for o in observations}:
        raise ValueError("tick budget or symbol mismatch")
    if (len(SCENARIOS)+1)*sum(len(ticks[o.symbol]) for o in observations) > MAX_WORK:
        raise ValueError("adversarial replay work budget exceeded")
    original = build_report(obs_raw, tick_raw, policy_raw, provenance_raw)
    base = index_outcomes(original)
    if set(base) != {o.identity for o in observations}:
        raise ValueError("base opportunity identity mismatch")
    cases = []
    for name in SCENARIOS:
        paths, changes = {}, {}
        for symbol, series in ticks.items():
            paths[symbol], changes[symbol] = transform(series, name, plan)
        p = scenario_policies(policy)["SEVERE"] if name == "COMBINED_DOWN_COST" else policy
        times = {s: [t.time_ms for t in series] for s, series in paths.items()}
        outcomes = [{"identity": list(o.identity), **asdict(replay(o, paths[o.symbol], times[o.symbol], p))}
                    for o in observations]
        indexed = index_outcomes({"outcomes": outcomes})
        if name == "BASE" and indexed != base:
            raise ValueError("base replay reproduction mismatch")
        cases.append({"scenario": name, "hypothetical": name != "BASE", "policy": asdict(p),
                      "transformed_unique_tick_sha256": path_digest(paths), "quote_changes": changes,
                      "matched_segments_vs_base": matched(base, indexed),
                      "arms": [{"strategy": arm, **summarize_arm(
                          [r for r in outcomes if r["identity"][5] == arm], limits)}
                               for arm in STRATEGIES]})
    arm_summary = []
    for i, arm in enumerate(STRATEGIES):
        portfolios = [case["arms"][i]["nominal_portfolio"] for case in cases]
        finals = [p["final_reference_balance_index"] for p in portfolios]
        arm_summary.append({"strategy": arm, "all_scenario_final_indices_available": all(
            v is not None for v in finals), "lowest_final_reference_balance_index": min(finals)
            if all(v is not None for v in finals) else None,
            "max_observed_closed_drawdown_bps": max(p["max_closed_drawdown_bps"] for p in portfolios),
            "circuit_breaker_scenarios": [c["scenario"] for c, p in zip(cases, portfolios, strict=True)
                                         if p["circuit_breaker_latched"]],
            "censored_admission_scenarios": [c["scenario"] for c, p in zip(cases, portfolios, strict=True)
                                             if p["unresolved_admitted"]]})
    return {"schema": 1, "model": MODEL, "status": "EXPLORATORY_COUNTERFACTUAL_STRESS_ONLY",
            "input_hashes": dict(zip(("observations", "ticks", "policy", "provenance", "limits", "plan"),
                                     map(digest, inputs), strict=True)),
            "input_provenance": original["provenance"], "plan": plan, "limits": limits,
            "scenarios": cases, "arm_stress_summary": arm_summary,
            "actual_account_pnl": None, "source_authentication_verified": False,
            "scenario_probabilities_estimated": False, "execution_costs_verified": False,
            "official_oos": False, "profitability_verified": False, "strategy_promotion_authorized": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False,
            "limitations": ["Counterfactual quote paths, not historical observations or predicted prices.",
                            "Fixed original decisions/snapshots; no recomputation of signals on shocked paths.",
                            "Shock is half-open in broker seconds; discontinuity at the end is intentional.",
                            "Combined scenario applies severe hypothetical costs globally.",
                            "Quote removal is missing evidence, not an assumed fill or zero return.",
                            "Matched resolved metrics exclude unresolved outcomes; selection bias can remain.",
                            "Independent nominal portfolios, no broker margin, liquidity, equity or ruin model.",
                            "Scenario parameters and time window are not independently preregistered."]}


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
        p.exit(2, "Adversarial market stress rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

"""Offline gross multi-asset/strategy cap comparison; no allocation optimizer."""
from __future__ import annotations

import argparse
import itertools
import json
import math
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path
from statistics import correlation

from scripts.agent_capital_efficiency import exposure
from scripts.agent_comparative_backtesting import (
    MAX_BYTES, MAX_OBSERVATIONS, MAX_TICKS, MAX_WORK, read, opportunity_value,
)
from scripts.agent_cost_resilience import index_outcomes
from scripts.agent_financial_reporting import summarize_admission
from scripts.agent_memory import strict_json
from scripts.agent_portfolio_risk import simulation, validate_limits
from scripts.strategy_shadow_replay import STRATEGIES, ReplayPolicy, build_report, digest, parse_observations, parse_ticks

MODEL = "QRL_PORTFOLIO_ALLOCATION_V1"
MIN_PAIRS = 30
MIN_SPAN = 7*86400
MAX_SYMBOLS = 4
MAX_PROFILES = 4


def validate_plan(plan, symbols, limits):
    if not isinstance(plan, dict) or set(plan) != {"schema", "profiles"}:
        raise ValueError("invalid portfolio allocation plan")
    if type(plan["schema"]) is not int or plan["schema"] != 1:
        raise ValueError("invalid plan schema")
    profiles = plan["profiles"]
    if not isinstance(profiles, list) or not 1 <= len(profiles) <= MAX_PROFILES:
        raise ValueError("invalid allocation profile count")
    names = {"REFERENCE"}
    for p in profiles:
        if not isinstance(p, dict) or set(p) != {"name", "symbol_caps_bps", "strategy_caps_bps"}:
            raise ValueError("invalid allocation profile")
        name = p["name"]
        if (not isinstance(name, str) or not 1 <= len(name) <= 48 or not name.isascii()
                or not name.replace("_", "").isalnum() or name in names):
            raise ValueError("invalid or duplicate profile name")
        names.add(name)
        for key, expected, maximum in (
            ("symbol_caps_bps", set(symbols), limits["max_symbol_risk_bps"]),
            ("strategy_caps_bps", set(STRATEGIES), limits["max_portfolio_risk_bps"]),
        ):
            caps = p[key]
            if (not isinstance(caps, dict) or set(caps) != expected
                    or any(type(v) is not int or not 0 <= v <= maximum for v in caps.values())):
                raise ValueError("allocation caps must cover every sleeve and never exceed base limits")
    return plan


def concentration(admission, policy, risk):
    """Time-integrated gross reserved risk by symbol and strategy, not capital weights."""
    active = {}
    area = {"symbol": Counter(), "strategy": Counter()}
    peak = {"symbol": Counter(), "strategy": Counter()}
    used = {"symbol": Counter(), "strategy": Counter()}
    end = policy.window_end*1000
    for event in admission["audit"]:
        kind = event["event"]
        if kind not in ("ADMITTED_SIMULATION", "CLOSED_SIMULATION"):
            continue
        ident = tuple(event["identity"])
        stamp = event["time_msc"]
        if kind == "ADMITTED_SIMULATION":
            if ident in active:
                raise ValueError("duplicate exposure admission")
            active[ident] = stamp
            for dim, index in (("symbol", 3), ("strategy", 5)):
                key = ident[index]
                used[dim][key] += risk
                peak[dim][key] = max(peak[dim][key], used[dim][key])
        else:
            if ident not in active:
                raise ValueError("close without exposure reservation")
            elapsed = stamp-active.pop(ident)
            if elapsed < 0:
                raise ValueError("negative reservation duration")
            for dim, index in (("symbol", 3), ("strategy", 5)):
                key = ident[index]
                used[dim][key] -= risk
                area[dim][key] += elapsed*risk
    if len(active) != admission["unresolved_admitted"]:
        raise ValueError("unresolved allocation accounting mismatch")
    for ident, start in active.items():
        for dim, index in (("symbol", 3), ("strategy", 5)):
            area[dim][ident[index]] += (end-start)*risk
    aggregate = exposure(admission, policy)
    total_hours = aggregate["reserved_bps_hours"]
    result = {}
    for dim in ("symbol", "strategy"):
        total = sum(area[dim].values())
        if not math.isclose(total/3600000, total_hours, rel_tol=1e-12, abs_tol=1e-12):
            raise ValueError("gross risk-time reconciliation failed")
        shares = {k: v/total for k, v in sorted(area[dim].items())} if total else {}
        result[dim] = {"reserved_bps_hours": {k: v/3600000 for k, v in sorted(area[dim].items())},
                       "peak_reserved_bps": dict(sorted(peak[dim].items())),
                       "terminal_reserved_bps": dict(sorted(used[dim].items())),
                       "risk_time_shares": shares,
                       "risk_time_hhi": math.fsum(v*v for v in shares.values()) if shares else None}
    return {"aggregate": aggregate, **result}


def pair_diagnostics(observations, indexed, policy):
    series = defaultdict(dict)
    imported = defaultdict(set)
    for o in observations:
        key = (o.symbol, o.strategy)
        imported[key].add(o.decision)
        value, _ = opportunity_value(o, indexed[o.identity], policy)
        if value is not None:
            series[key][o.decision] = value
    result = []
    for a, b in itertools.combinations(sorted(imported), 2):
        x, y = series[a], series[b]
        common = sorted(x.keys() & y.keys())
        possible = imported[a] & imported[b]
        n = len(common)
        span = common[-1]-common[0] if common else 0
        coverage = n/len(possible) if possible else None
        r = None
        status = "INSUFFICIENT_MATCHED_EVIDENCE"
        if n >= MIN_PAIRS and span >= MIN_SPAN and coverage is not None and coverage >= .8:
            av, bv = [x[t] for t in common], [y[t] for t in common]
            if min(av) == max(av) or min(bv) == max(bv):
                status = "ZERO_VARIANCE"
            else:
                r = correlation(av, bv)
                if not math.isfinite(r):
                    raise ValueError("nonfinite dependence diagnostic")
                status = "DESCRIPTIVE_MATCHED_CORRELATION"
        result.append({"left": list(a), "right": list(b), "matched": n,
                       "common_imported": len(possible), "coverage": coverage,
                       "span_seconds": span, "pearson": r, "status": status})
    return result


def run_profile(rows, policy, limits, profile=None):
    allocation = {k: v for k, v in profile.items() if k != "name"} if profile else None
    sim = simulation(rows, limits, allocation=allocation)
    closed = summarize_admission(sim, limits)
    ids = {tuple(a["identity"]) for a in sim["audit"] if a["event"] == "ADMITTED_SIMULATION"}
    closed_ids = {tuple(a["identity"]): a["net_r"] for a in sim["audit"] if a["event"] == "CLOSED_SIMULATION"}
    return {"name": profile["name"] if profile else "REFERENCE", "additional_caps": allocation,
            "closed_results": {k: v for k, v in closed.items() if k != "closed_balance_curve"},
            "gross_concentration": concentration(sim, policy, limits["risk_per_position_bps"])}, ids, closed_ids


def report(obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, plan_raw):
    inputs = (obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, plan_raw)
    if any(not isinstance(r, bytes) or not 0 < len(r) <= MAX_BYTES for r in inputs):
        raise ValueError("input byte budget exceeded")
    p = ReplayPolicy(**strict_json(policy_raw.decode("utf-8")))
    p.validate()
    limits = validate_limits(strict_json(limits_raw.decode("utf-8")))
    observations, _ = parse_observations(obs_raw)
    if len(observations) > MAX_OBSERVATIONS:
        raise ValueError("observation budget exceeded")
    ticks = parse_ticks(tick_raw, observations[0].server)
    if (not 1 <= len(ticks) <= MAX_SYMBOLS or sum(map(len, ticks.values())) > MAX_TICKS
            or set(ticks) != {o.symbol for o in observations}):
        raise ValueError("tick/symbol budget or symbol mismatch")
    if sum(len(ticks[o.symbol]) for o in observations) > MAX_WORK:
        raise ValueError("allocation replay work budget exceeded")
    plan = validate_plan(strict_json(plan_raw.decode("utf-8")), ticks, limits)
    original = build_report(obs_raw, tick_raw, policy_raw, provenance_raw)
    indexed = index_outcomes(original)
    if set(indexed) != {o.identity for o in observations}:
        raise ValueError("allocation replay identity mismatch")
    rows = [indexed[o.identity] for o in observations]
    base, base_ids, base_closed = run_profile(rows, p, limits)
    cases = [base]
    for profile in plan["profiles"]:
        result, ids, closed = run_profile(rows, p, limits, profile)
        shared = set(closed) & set(base_closed)
        if any(closed[k] != base_closed[k] for k in shared):
            raise ValueError("matched isolated outcomes changed under allocation")
        a = base["closed_results"]["final_reference_balance_index"]
        b = result["closed_results"]["final_reference_balance_index"]
        result["comparison_vs_reference"] = {
            "shared_admissions": len(ids & base_ids), "reference_only_admissions": len(base_ids-ids),
            "profile_only_admissions": len(ids-base_ids), "shared_closed": len(shared),
            "final_index_delta": b-a if a is not None and b is not None else None}
        cases.append(result)
    return {"schema": 1, "model": MODEL, "status": "EXPLORATORY_GROSS_ALLOCATION_COMPARISON",
            "input_hashes": dict(zip(("observations", "ticks", "policy", "provenance", "limits", "plan"),
                                     map(digest, inputs), strict=True)),
            "input_provenance": original["provenance"], "policy": asdict(p), "base_limits": limits,
            "plan": plan, "profiles": cases, "sleeve_dependence": pair_diagnostics(observations, indexed, p),
            "correlation_risk_discount_authorized": False, "optimal_allocation_selected": False,
            "actual_account_pnl": None, "actual_account_equity": None,
            "source_authentication_verified": False, "broker_margin_simulated": False,
            "profitability_verified": False, "official_oos": False,
            "strategy_promotion_authorized": False, "new_order_authorized": False,
            "resource_acquisition_authorized": False,
            "limitations": [
                "All original strategies share one gross nominal portfolio; no broker netting or hedging model.",
                "Same-time admissions use inherited deterministic identity order, not expected profit.",
                "Caps only tighten base limits; zero caps disable sleeves. No optimizer or capital transfer.",
                "Risk-time HHI is descriptive concentration, not capital allocation weights.",
                "Pair correlation is conditional on matched archived opportunity net R, not asset-price correlation.",
                "Correlation never reduces gross risk. Missing/censored outcomes are not zero.",
                "Closed drawdown only; no account equity, lot sizing, or margin simulation."]}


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
        parser.exit(2, "Portfolio allocation rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

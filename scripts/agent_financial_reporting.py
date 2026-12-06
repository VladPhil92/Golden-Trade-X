"""Offline financial research report from original provenance-checked replay inputs.

Uses existing fixed nominal admissions and sampled liquidation values unchanged.
No account balances, real trading, strategy selection or automatic promotion.
"""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

try:
    from scripts.agent_dynamic_equity import equity_report
    from scripts.agent_portfolio_risk import read
    from scripts.agent_cost_resilience import net_metrics
    from scripts.agent_memory import strict_json
    from scripts.strategy_shadow_replay import digest, ReplayPolicy
except ModuleNotFoundError:
    from agent_dynamic_equity import equity_report
    from agent_portfolio_risk import read
    from agent_cost_resilience import net_metrics
    from agent_memory import strict_json
    from strategy_shadow_replay import digest, ReplayPolicy

MODEL = "OFFLINE_FINANCIAL_REPORT_V1"
INPUT_NAMES = ("observations", "ticks", "policy", "provenance", "limits", "equity")


def distribution(values):
    if any(type(v) not in (int, float) or not math.isfinite(v) for v in values):
        raise ValueError("invalid net R evidence")
    result = net_metrics(values)
    win, loss = result["mean_win_r"], result["mean_loss_r"]
    result.update(
        sum_net_r=math.fsum(values) if values else None,
        median_net_r=median(values) if values else None,
        min_net_r=min(values) if values else None,
        max_net_r=max(values) if values else None,
        realized_payoff_ratio=win/loss if win is not None and loss else None,
        profit_factor_status=("NO_RESOLVED_OUTCOMES" if not values else
                              "NO_LOSSES_OBSERVED" if not result["losses"] else "DEFINED"),
        resolved_only=True,
    )
    return result


def summarize_admission(admission, limits):
    """Derive only closed admitted outcomes; never score skipped or censored entries."""
    risk = limits["risk_per_position_bps"]
    admitted, closed, skipped = {}, {}, set()
    changes = defaultdict(list)
    for a in admission["audit"]:
        kind = a["event"]
        if kind == "CIRCUIT_BREAKER_LATCHED":
            continue
        ident = tuple(a["identity"])
        stamp = a["time_msc"]
        if len(ident) != 6 or type(stamp) is not int or stamp <= 0:
            raise ValueError("invalid admission identity or time")
        if kind == "ADMITTED_SIMULATION":
            if ident in admitted or ident in skipped:
                raise ValueError("duplicate admission")
            admitted[ident] = stamp
        elif kind == "SKIPPED":
            if ident in admitted or ident in skipped:
                raise ValueError("duplicate skip")
            skipped.add(ident)
        elif kind == "CLOSED_SIMULATION":
            if ident not in admitted or ident in closed or stamp < admitted[ident]:
                raise ValueError("invalid closed admission")
            value = a["net_r"]
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError("invalid closed net R")
            change = value*(risk/100)
            if not math.isfinite(change) or not math.isclose(
                    change, a["reference_balance_change"], rel_tol=1e-12, abs_tol=1e-12):
                raise ValueError("nominal change reconciliation failed")
            closed[ident] = value
            changes[stamp].append(change)
        else:
            raise ValueError("unknown admission audit event")
    unresolved = set(admitted)-set(closed)
    if (len(admitted) != admission["admitted"] or len(closed) != admission["closed"]
            or len(unresolved) != admission["unresolved_admitted"]
            or unresolved != {tuple(i) for i in admission["unresolved_identities"]}
            or len(skipped) != sum(admission["skipped_counts"].values())
            or len(admitted)+len(skipped)+sum(admission["no_modeled_entry_counts"].values())
            != admission["observations"]
            or len(unresolved)*risk != admission["remaining_reserved_bps"]):
        raise ValueError("admission accounting mismatch")
    balance = peak = 100.
    max_dd = 0.
    curve = []
    for stamp, batch in sorted(changes.items()):
        balance += math.fsum(batch)
        peak = max(peak, balance)
        dd = (peak-balance)/peak*10000
        if not math.isfinite(balance) or not math.isfinite(dd):
            raise ValueError("nonfinite balance path")
        max_dd = max(max_dd, dd)
        curve.append({"broker_time_msc": stamp, "closed_balance_index": balance,
                      "closed_drawdown_bps": dd, "closed_positions": len(batch)})
    if not math.isclose(balance, admission["closed_only_balance_index"], rel_tol=1e-12, abs_tol=1e-12):
        raise ValueError("closed balance reconciliation failed")
    if not math.isclose(max_dd, admission["max_closed_drawdown_bps"], rel_tol=1e-12, abs_tol=1e-9):
        raise ValueError("closed drawdown reconciliation failed")
    groups = defaultdict(list)
    for ident in admitted:
        groups[(ident[3], ident[5])].append(ident)
    segments = []
    for (symbol, strategy), ids in sorted(groups.items()):
        values = [closed[i] for i in ids if i in closed]
        segments.append({"symbol": symbol, "strategy": strategy, "admitted": len(ids),
                         "unresolved": len(ids)-len(values), "metrics": distribution(values)})
    return {"observations": admission["observations"], "admitted": len(admitted),
            "closed": len(closed), "unresolved_admitted": len(unresolved),
            "skipped_counts": admission["skipped_counts"],
            "no_modeled_entry_counts": admission["no_modeled_entry_counts"],
            "closed_metrics": distribution(list(closed.values())),
            "segments": segments, "closed_balance_curve": curve,
            "closed_only_balance_index": balance,
            "final_reference_balance_index": balance if admitted and not unresolved else None,
            "max_closed_drawdown_bps": max_dd if closed else None,
            "peak_reserved_bps": admission["peak_reserved_bps"],
            "peak_concurrent_positions": admission["peak_concurrent_positions"],
            "remaining_reserved_bps": admission["remaining_reserved_bps"],
            "circuit_breaker_latched": admission["circuit_breaker_latched"]}


def summarize_path(path):
    samples = path["samples"]
    valid = [s for s in samples if s["liquidation_value_index"] is not None]
    unknown = len(samples)-len(valid)
    if len(valid) != path["valid_samples"] or unknown != path["unknown_samples"]:
        raise ValueError("sampled path accounting mismatch")
    issues = Counter()
    for s in samples:
        issues.update(s["issues"])
    return {"status": path["status"], "valid_samples": len(valid), "unknown_samples": unknown,
            "sample_coverage_fraction": len(valid)/len(samples) if samples else None,
            "issue_occurrence_counts": dict(sorted(issues.items())),
            "max_observed_drawdown_bps": path["max_observed_drawdown_bps"],
            "first_observed_threshold_breach_ms": path["first_observed_threshold_breach_ms"],
            "final_reference_index": path["final_reference_index"],
            "sampled_path_complete": path["sampled_path_complete"],
            "intraday_extrema_verified": False,
            "samples": samples}


def report(obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, equity_raw):
    # The existing engine enforces input/observation/tick/work budgets and
    # checks original digests before replay. Do not accept arbitrary P&L reports.
    result = equity_report(obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, equity_raw)
    policy = ReplayPolicy(**strict_json(policy_raw.decode("utf-8")))
    policy.validate()
    admitted = summarize_admission(result["admission"], result["limits"])
    sampled = summarize_path(result["path"])
    if admitted["admitted"] and sampled["final_reference_index"] != admitted["final_reference_balance_index"]:
        a, b = sampled["final_reference_index"], admitted["final_reference_balance_index"]
        if a is None or b is None or not math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12):
            raise ValueError("final reference reconciliation failed")
    flags = []
    if not admitted["admitted"]:
        flags.append("NO_ADMITTED_EXPOSURE")
    if not admitted["closed"]:
        flags.append("NO_RESOLVED_ADMITTED_OUTCOMES")
    if admitted["unresolved_admitted"]:
        flags.append("UNRESOLVED_EXPOSURE")
    if sampled["unknown_samples"]:
        flags.append("UNKNOWN_SAMPLED_VALUES")
    if admitted["circuit_breaker_latched"]:
        flags.append("SIMULATED_CLOSED_DRAWDOWN_GATE_LATCHED")
    if sampled["first_observed_threshold_breach_ms"] is not None:
        flags.append("SAMPLED_DRAWDOWN_REVIEW_THRESHOLD_REACHED")
    return {"schema": 1, "model": MODEL, "scope": "EXPLORATORY_SIMULATION_ONLY",
            "status": "REVIEW_REQUIRED" if flags else "DESCRIPTIVE_SIMULATION",
            "review_flags": sorted(flags),
            "input_provenance": result["input_provenance"],
            "input_hashes": dict(zip(INPUT_NAMES, (digest(r) for r in (
                obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, equity_raw)), strict=True)),
            "limits": result["limits"], "risk_unit": "MODELED_INITIAL_STOP_DISTANCE_R",
            "reference_capital_index": 100.,
            "cost_assumptions": {"quoted_bid_ask_spread_used": True,
                                 "max_entry_spread_bps": policy.max_spread_bps,
                                 "slippage_bps_per_side": policy.slippage_bps_per_side,
                                 "commission_bps_roundtrip": policy.commission_bps_roundtrip,
                                 "financing_bps_roundtrip": policy.financing_bps_roundtrip,
                                 "net_r_already_includes_modeled_costs": True,
                                 "nominal_target_to_stop_ratio": policy.tp_atr/policy.sl_atr,
                                 "actual_costs_verified": False},
            "admitted_closed_results": admitted, "sampled_liquidation": sampled,
            "sampling_interval_ms": result["sampling_interval_ms"],
            "max_mark_age_seconds": result["max_mark_age_seconds"],
            "review_drawdown_bps": result["review_drawdown_bps"],
            "actual_account_currency": None, "actual_account_pnl": None, "actual_account_equity": None,
            "broker_margin_simulated": False, "profitability_verified": False,
            "source_authentication_verified": False, "official_oos": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False,
            "automatic_promotion_authorized": False,
            "limitations": ["Fixed nominal initial-capital risk; no compounding or broker lot sizing.",
                            "Resolved-only metrics omit censored positions; selection bias is possible.",
                            "R includes modeled costs, not actual commissions or execution.",
                            "Closed balance drawdown and sampled liquidation drawdown are different quantities.",
                            "Unknown samples are not interpolated; sampled extrema are not continuous extrema.",
                            "Independent replay fills do not establish actual portfolio execution or profitability."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (*INPUT_NAMES, "output"):
        parser.add_argument("--"+name, required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        result = report(*(read(getattr(args, name)) for name in INPUT_NAMES))
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2, allow_nan=False)
            f.write("\n")
        print(json.dumps({"model": MODEL, "status": result["status"],
                          "review_flags": result["review_flags"],
                          "new_order_authorized": False}, indent=2))
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        parser.exit(2, "Financial reporting rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

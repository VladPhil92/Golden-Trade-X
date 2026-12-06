"""Cost sensitivity of the existing isolated shadow tick replay.

No orders, model fitting, portfolio P&L or connection to MT5. The stress
scenarios are fixed research assumptions, not measured broker charges.
"""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from pathlib import Path
from statistics import mean

try:
    from scripts.agent_memory import strict_json
    from scripts.strategy_shadow_replay import ReplayPolicy, build_report, digest
except ModuleNotFoundError:
    from agent_memory import strict_json
    from strategy_shadow_replay import ReplayPolicy, build_report, digest

VERSION = "SHADOW_COST_RESILIENCE_V1"
SCENARIOS = ("BASE", "MODERATE", "SEVERE")


def scenario_policies(base):
    base.validate()
    policies = {"BASE": base}
    for name, multiplier, extra in (("MODERATE", 1.5, 1), ("SEVERE", 2, 2)):
        policy = replace(base,
                         slippage_bps_per_side=base.slippage_bps_per_side*multiplier+extra,
                         commission_bps_roundtrip=base.commission_bps_roundtrip*multiplier,
                         financing_bps_roundtrip=base.financing_bps_roundtrip*multiplier)
        policy.validate()
        policies[name] = policy
    return policies


def index_outcomes(report):
    rows = {}
    for row in report["outcomes"]:
        ident = tuple(row["identity"])
        if len(ident) != 6 or ident in rows:
            raise ValueError("invalid or duplicate replay identity")
        value = row["net_r"]
        if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
            raise ValueError("invalid replay net R")
        if (row["status"] in ("STOP", "TARGET", "TIME")) != (value is not None):
            raise ValueError("inconsistent resolved status")
        rows[ident] = row
    return rows


def net_metrics(values):
    """Empirical net expectancy, never a probability or predicted trade return."""
    n = len(values)
    positive = [v for v in values if v > 0]
    negative = [-v for v in values if v < 0]
    return {"resolved": n, "wins": len(positive), "losses": len(negative),
            "flats": n-len(positive)-len(negative),
            "mean_net_r": mean(values) if n else None,
            "mean_win_r": mean(positive) if positive else None,
            "mean_loss_r": mean(negative) if negative else None,
            "win_rate": len(positive)/n if n else None,
            "profit_factor_r": sum(positive)/sum(negative) if negative else None}


def paired_segments(reports):
    indexed = {name: index_outcomes(reports[name]) for name in SCENARIOS}
    original = indexed["BASE"]
    if any(set(original) != set(rows) for rows in indexed.values()):
        raise ValueError("scenario opportunity identities differ")
    groups = defaultdict(list)
    for ident in original:
        groups[(ident[3], ident[5])].append(ident)
    segments = []
    for (symbol, strategy), ids in sorted(groups.items()):
        matched = [i for i in ids if all(indexed[n][i]["net_r"] is not None for n in SCENARIOS)]
        scenarios = []
        for name in SCENARIOS:
            rows = indexed[name]
            all_values = [rows[i]["net_r"] for i in ids if rows[i]["net_r"] is not None]
            paired = [rows[i]["net_r"] for i in matched]
            deltas = [rows[i]["net_r"]-original[i]["net_r"] for i in matched]
            scenarios.append({"scenario": name,
                              "statuses": dict(sorted(Counter(rows[i]["status"] for i in ids).items())),
                              "all_resolved_metrics": net_metrics(all_values),
                              "matched_metrics": net_metrics(paired),
                              "matched_mean_change_vs_base_r": mean(deltas) if deltas else None,
                              "matched_exit_status_changes": sum(rows[i]["status"] != original[i]["status"]
                                                                 for i in matched)})
        segments.append({"symbol": symbol, "strategy": strategy, "observations": len(ids),
                         "matched_resolved": len(matched),
                         "base_resolved_missing_in_stress": sum(
                             original[i]["net_r"] is not None and i not in matched for i in ids),
                         "scenarios": scenarios, "matched_identities": [list(i) for i in matched]})
    return segments


def resilience_report(obs_raw, tick_raw, policy_raw, provenance_raw):
    # The original input hashes are verified by the existing replay. Reject
    # ambiguous JSON before passing it to the legacy parser.
    base = ReplayPolicy(**strict_json(policy_raw.decode("utf-8")))
    provenance = strict_json(provenance_raw.decode("utf-8"))
    policies = scenario_policies(base)
    reports = {"BASE": build_report(obs_raw, tick_raw, policy_raw, provenance_raw)}
    scenario_inputs = {"BASE": {"policy": asdict(base), "policy_sha256": digest(policy_raw),
                                "replay_provenance_sha256": digest(provenance_raw),
                                "derived": False}}
    for name in SCENARIOS[1:]:
        policy = policies[name]
        raw = json.dumps(asdict(policy), sort_keys=True, separators=(",", ":"),
                         allow_nan=False).encode("utf-8")
        # Derived contract retains the source evidence and replaces only its
        # policy digest. It is not an independently attested broker artifact.
        derived = dict(provenance, policy_sha256=digest(raw))
        derived_raw = json.dumps(derived, sort_keys=True, separators=(",", ":"),
                                 allow_nan=False).encode("utf-8")
        reports[name] = build_report(obs_raw, tick_raw, raw, derived_raw)
        scenario_inputs[name] = {"policy": asdict(policy), "policy_sha256": digest(raw),
                                 "replay_provenance_sha256": digest(derived_raw), "derived": True}
    return {"schema": 1, "model": VERSION, "status": "EXPLORATORY_COST_SENSITIVITY_ONLY",
            "input_provenance": provenance, "input_provenance_sha256": digest(provenance_raw),
            "scenario_inputs": scenario_inputs, "segments": paired_segments(reports),
            "scenario_reports": reports, "source_authentication_verified": False,
            "execution_costs_verified": False, "official_oos": False,
            "profitability_verified": False, "portfolio_simulated": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False,
            "limitations": [
                "Fixed hypothetical extra slippage and cost multipliers; no measured broker cost estimates.",
                "Observed spread unchanged; no spread-widening or order-book simulation.",
                "Entry slippage changes stop/target geometry; scenario outcomes need not be monotonic.",
                "Matched results exclude unresolved scenarios; counts expose selection but do not eliminate bias.",
                "Net R already includes modeled costs; do not subtract them again.",
                "Independent opportunity replay, not account equity, overlapping-position or portfolio P&L.",
                "No parameter search, uncertainty certification, or automatic strategy promotion."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("observations", "ticks", "policy", "provenance", "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    args = parser.parse_args()
    try:
        result = resilience_report(args.observations.read_bytes(), args.ticks.read_bytes(),
                                   args.policy.read_bytes(), args.provenance.read_bytes())
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2, allow_nan=False)
            handle.write("\n")
        print(json.dumps({"status": result["status"], "segments": len(result["segments"]),
                          "new_order_authorized": False}, indent=2))
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        parser.exit(2, "GTX cost resilience rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

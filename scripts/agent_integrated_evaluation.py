"""Integrated offline QRL diagnostics from original byte-verified research evidence."""
from __future__ import annotations

import argparse
import csv
import io
import json
from dataclasses import asdict, replace
from pathlib import Path

from scripts import agent_comparative_backtesting as comparative
from scripts import agent_joint_adversarial_capital as stress
from scripts import agent_portfolio_allocation as allocation
from scripts import agent_statistical_validation as statistical
from scripts import agent_strategy_ensemble as ensemble
from scripts.agent_memory import strict_json
from scripts.agent_portfolio_risk import validate_limits
from scripts.strategy_shadow_replay import (
    OBS_HEADER, TICK_HEADER, STRATEGIES, ReplayPolicy, build_report, digest,
    parse_observations, parse_ticks, read_rows,
)

MODEL = "QRL_INTEGRATED_EVALUATION_V1"
MAX_GLOBAL_REPLAY_WORK = 60000000
MAX_PLAN_BYTES = 16384
MAX_OUTPUT_BYTES = 32*1024**2


def encoded(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def csv_bytes(rows, header):
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=header, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode()


def validate_plan(raw, policy, limits, symbols):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_PLAN_BYTES:
        raise ValueError("invalid integrated plan size")
    plan = strict_json(raw.decode("utf-8"))
    if not isinstance(plan, dict) or set(plan) != {
            "schema", "split_broker_epoch", "block_days", "allocation", "stress_window", "stress"}:
        raise ValueError("invalid integrated plan contract")
    if type(plan["schema"]) is not int or plan["schema"] != 1:
        raise ValueError("invalid integrated schema")
    split = plan["split_broker_epoch"]
    ensemble_plan = {"schema": 1, "split_broker_epoch": split}
    ensemble.validate_plan(encoded(ensemble_plan), policy)
    hold_start = split+ensemble.EMBARGO
    statistical_plan = {"schema": 1, "split_broker_epoch": hold_start, "block_days": plan["block_days"]}
    statistical.validate_plan(encoded(statistical_plan), policy)
    window = plan["stress_window"]
    if (not isinstance(window, dict) or set(window) != {"start", "end"}
            or any(type(v) is not int for v in window.values())):
        raise ValueError("invalid stress window contract")
    a, b = window["start"], window["end"]
    if not hold_start <= a < b <= policy.window_end or b-a > stress.MAX_WINDOW_SECONDS:
        raise ValueError("stress window must be within holdout and at most seven days")
    if a % 900 or b % 900:
        raise ValueError("stress window must align with M15 grid")
    sp = replace(policy, window_start=a, window_end=b)
    stress.validate_plan(plan["stress"], limits, sp)
    allocation.validate_plan(plan["allocation"], symbols, limits)
    return plan, ensemble_plan, statistical_plan, replace(policy, window_start=hold_start), sp


def derive(obs_raw, tick_raw, policy, original_provenance, symbols):
    """Explicit window projection, not an independently attested source."""
    a, b = policy.window_start, policy.window_end
    obs = [r for r in read_rows(obs_raw, OBS_HEADER)
           if a <= int(r["ObservedAt"]) < b]
    ticks = [r for r in read_rows(tick_raw, TICK_HEADER)
             if a*1000 <= int(r["TimeMsc"]) < b*1000]
    obs_symbols, tick_symbols = {r["Symbol"] for r in obs}, {r["Symbol"] for r in ticks}
    details = {"window_start": a, "window_end": b, "raw_observation_rows": len(obs),
               "raw_tick_rows": len(ticks), "missing_observation_symbols": sorted(set(symbols)-obs_symbols),
               "missing_tick_symbols": sorted(set(symbols)-tick_symbols)}
    if obs_symbols != set(symbols) or tick_symbols != set(symbols):
        return None, details
    o, t, p = csv_bytes(obs, OBS_HEADER), csv_bytes(ticks, TICK_HEADER), encoded(asdict(policy))
    manifest = dict(original_provenance, observation_sha256=digest(o), tick_sha256=digest(t),
                    policy_sha256=digest(p))
    m = encoded(manifest)
    details["derived_input_hashes"] = dict(zip(("observations", "ticks", "policy", "provenance"),
                                              map(digest, (o, t, p, m)), strict=True))
    return (o, t, p, m), details


def estimate(observations, ticks, policy=None):
    selected = [o for o in observations if o.strategy == STRATEGIES[0] and (
        policy is None or policy.window_start <= o.observed < policy.window_end)]
    counts = {s: sum(policy is None or policy.window_start*1000 <= t.time_ms < policy.window_end*1000
                    for t in seq) for s, seq in ticks.items()}
    return sum(counts[o.symbol] for o in selected)


def check_bindings(report, expected):
    if any(report["input_hashes"].get(key) != value for key, value in expected.items()):
        raise ValueError("integrated component input hash mismatch")
    if any(report.get(key) is not False for key in (
            "profitability_verified", "official_oos", "strategy_promotion_authorized",
            "new_order_authorized", "resource_acquisition_authorized")):
        raise ValueError("integrated component authority contract mismatch")


def adjudicate(source, reports):
    insufficient, adverse = [], []
    if source == "synthetic":
        insufficient.append("SYNTHETIC_SOURCE_NOT_MARKET_EVIDENCE")
    for s in reports["statistical"]["segments"]:
        insufficient.extend("STATISTICAL:"+s["symbol"]+":"+flag for flag in s["review_flags"])
        if any(c["interval_status"] == "DEGENERATE_RESAMPLES" for c in s["contrasts"]):
            insufficient.append("STATISTICAL:"+s["symbol"]+":DEGENERATE_RESAMPLES")
    for s in reports["ensemble"]["segments"]:
        insufficient.extend("ENSEMBLE_TRAIN:"+s["symbol"]+":"+f for f in s["training_model"]["review_flags"])
        for c in s["comparisons"]:
            insufficient.extend("ENSEMBLE_HOLDOUT:"+s["symbol"]+":"+f for f in c["review_flags"])
        for arm in s["holdout_arms"]:
            p = arm["nominal_portfolio"]
            key = "ENSEMBLE:"+s["symbol"]+":"+arm["arm"]
            if not p["admitted"] or p["unresolved_admitted"]:
                insufficient.append(key+":NO_EXPOSURE_OR_UNRESOLVED")
            flag_financial(p, key, adverse)
    c = reports.get("comparative")
    if c is None:
        insufficient.append("COMPARATIVE_HOLDOUT_WINDOW_UNAVAILABLE")
    else:
        for s in c["symbols"]:
            if (s["all_arm_evaluable"] < statistical.MIN_ROWS or
                    s["all_arm_evaluable"]/s["total_opportunities"] < statistical.MIN_COVERAGE):
                insufficient.append("COMPARATIVE:"+s["symbol"]+":LOW_MATCHED_EVIDENCE")
    a = reports.get("allocation")
    if a is None:
        insufficient.append("ALLOCATION_HOLDOUT_WINDOW_UNAVAILABLE")
    else:
        for profile in a["profiles"]:
            p = profile["closed_results"]
            key = "ALLOCATION:"+profile["name"]
            if not p["admitted"] or p["unresolved_admitted"]:
                insufficient.append(key+":NO_EXPOSURE_OR_UNRESOLVED")
            flag_financial(p, key, adverse)
        if not any(p["pearson"] is not None for p in a["sleeve_dependence"]):
            insufficient.append("ALLOCATION:NO_ESTIMABLE_SLEEVE_DEPENDENCE")
    t = reports.get("stress")
    if t is None:
        insufficient.append("STRESS_WINDOW_UNAVAILABLE")
    else:
        for metadata in t["scenario_metadata"]:
            if metadata["quote_case"] != "BASE" and not any(
                    v["changed"] or v["removed"] for v in metadata["quote_changes"].values()):
                insufficient.append("STRESS:"+metadata["scenario"]+":NO_CHANGED_QUOTES")
        for arm in t["arms"]:
            for profile in arm["profiles"]:
                for c in profile["scenarios"]:
                    key = "STRESS:"+arm["strategy"]+":"+str(profile["risk_per_position_bps"])+":"+c["scenario"]
                    p = c["closed_results"]
                    if not p["admitted"] or p["unresolved_admitted"] or not c["sampled_liquidation"]["sampled_path_complete"]:
                        insufficient.append(key+":NO_EXPOSURE_OR_INCOMPLETE_PATH")
                    flag_financial(p, key, adverse)
                    if c["sampled_liquidation"]["first_observed_threshold_breach_ms"] is not None:
                        adverse.append(key+":SAMPLED_DRAWDOWN_THRESHOLD")
    # These are review diagnostics, not a selection criterion or a pass gate.
    state = ("INSUFFICIENT_EXPLORATORY_EVIDENCE" if insufficient else
             "ADVERSE_DIAGNOSTICS_PRESENT" if adverse else "DESCRIPTIVE_EVIDENCE_AVAILABLE")
    return {"status": state, "insufficient_evidence_flags": sorted(set(insufficient)),
            "adverse_diagnostic_flags": sorted(set(adverse)), "promotion_gate_passed": False}


def flag_financial(p, key, adverse):
    value = p["final_reference_balance_index"]
    if value is not None and value < 100:
        adverse.append(key+":NEGATIVE_FINAL_INDEX_CHANGE")
    if p["circuit_breaker_latched"]:
        adverse.append(key+":CLOSED_DRAWDOWN_BREAKER")


def report(obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, plan_raw):
    inputs = (obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, plan_raw)
    if any(not isinstance(r, bytes) or not 0 < len(r) <= comparative.MAX_BYTES for r in inputs):
        raise ValueError("input byte budget exceeded")
    p = ReplayPolicy(**strict_json(policy_raw.decode()))
    p.validate()
    limits = validate_limits(strict_json(limits_raw.decode()))
    observations, _ = parse_observations(obs_raw)
    if len(observations) > comparative.MAX_OBSERVATIONS:
        raise ValueError("observation budget exceeded")
    ticks = parse_ticks(tick_raw, observations[0].server)
    if (not 1 <= len(ticks) <= statistical.MAX_SYMBOLS or
            sum(map(len, ticks.values())) > comparative.MAX_TICKS or set(ticks) != {o.symbol for o in observations}):
        raise ValueError("integrated tick/symbol budget or symbol mismatch")
    plan, ep, sp, hp, stress_policy = validate_plan(plan_raw, p, limits, ticks)
    # 4 original + 6 statistical comparison + 10 ensemble replays;
    # 6 comparative + 4 allocation on holdout; 32 stress replays in short window.
    work = 20*estimate(observations, ticks)+10*estimate(observations, ticks, hp)+32*estimate(
        observations, ticks, stress_policy)
    if work > MAX_GLOBAL_REPLAY_WORK:
        raise ValueError("integrated replay work budget exceeded")
    original = build_report(obs_raw, tick_raw, policy_raw, provenance_raw)
    source = original["provenance"]
    original_args = inputs[:5]
    hashes = dict(zip(("observations", "ticks", "policy", "provenance", "limits", "plan"),
                      map(digest, inputs), strict=True))
    expected = {k: hashes[k] for k in ("observations", "ticks", "policy", "provenance", "limits")}
    reports = {"statistical": statistical.report(*original_args, encoded(sp)),
               "ensemble": ensemble.report(*original_args, encoded(ep))}
    for name, component_plan, plan_key in (("statistical", sp, "statistical_plan"), ("ensemble", ep, "plan")):
        check_bindings(reports[name], dict(expected, **{plan_key: digest(encoded(component_plan))}))
    hold, hold_meta = derive(obs_raw, tick_raw, hp, source, ticks)
    short, short_meta = derive(obs_raw, tick_raw, stress_policy, source, ticks)
    reports.update(comparative=None, allocation=None, stress=None)
    if hold is not None:
        args = (*hold, limits_raw)
        reports["comparative"] = comparative.report(*args)
        reports["allocation"] = allocation.report(*args, encoded(plan["allocation"]))
        bind = dict(hold_meta["derived_input_hashes"], limits=hashes["limits"])
        check_bindings(reports["comparative"], bind)
        check_bindings(reports["allocation"], dict(bind, plan=digest(encoded(plan["allocation"]))))
    if short is not None:
        reports["stress"] = stress.report(*short, limits_raw, encoded(plan["stress"]))
        check_bindings(reports["stress"], dict(short_meta["derived_input_hashes"], limits=hashes["limits"],
                                             plan=digest(encoded(plan["stress"]))))
    result = {"schema": 1, "model": MODEL, "status": "EXPLORATORY_INTEGRATED_DIAGNOSTICS",
              "input_hashes": hashes, "input_provenance": source, "plan": plan,
              "limits": limits, "scope": {"original_policy": asdict(p),
                  "statistical_holdout_start": hp.window_start,
                  "statistical_discovery_not_ensemble_training": True,
                  "ensemble_holdout_start": hp.window_start,
                  "holdout_projection": hold_meta, "stress_projection": short_meta},
              "component_reports": reports, "verdict": adjudicate(source["source_type"], reports),
              "conservative_replay_visits": work,
              "derived_provenance_independently_attested": False,
              "source_authentication_verified": False, "official_oos": False,
              "profitability_verified": False, "statistical_significance_verified": False,
              "full_system_execution_parity_verified": False, "actual_account_pnl": None,
              "strategy_promotion_authorized": False, "new_order_authorized": False,
              "resource_acquisition_authorized": False,
              "limitations": [
                  "Statistical holdout uses full blocks only; ensemble uses its purged holdout.",
                  "Allocation and comparative use the projected holdout; stress a declared shorter subset.",
                  "Modules retain distinct opportunity populations; no pooled score or ranking.",
                  "Adverse flags are descriptive for individual arms/profiles, not a system profitability verdict.",
                  "All modules are offline; no end-to-end EA execution parity or official OOS.",
                  "No prospective registration, independent source attestation, or validated edge."]}
    if len(encoded(result)) > MAX_OUTPUT_BYTES:
        raise ValueError("integrated report exceeds output budget")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    names = ("observations", "ticks", "policy", "provenance", "limits", "plan")
    for name in (*names, "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        result = report(*(comparative.read(getattr(args, n)) for n in names))
        with args.output.open("xb") as f:
            f.write(encoded(result)+b"\n")
        print(json.dumps({"model": MODEL, "verdict": result["verdict"]["status"],
                          "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        parser.exit(2, "Integrated evaluation rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

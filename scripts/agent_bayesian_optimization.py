"""Bounded Bayesian optimization of isolated shadow replay policies.

Training and holdout are separate input packages. No MT5 connection, order
authorization, online learning, account return or automatic promotion.
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
from bisect import bisect_left
from dataclasses import asdict, replace
from pathlib import Path
from statistics import mean

import numpy as np
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import RBF

try:
    from scripts.agent_memory import strict_json
    from scripts.agent_cost_resilience import scenario_policies, net_metrics
    from scripts.strategy_shadow_replay import (
        ReplayPolicy, build_report, digest, parse_observations, parse_ticks, replay, STRATEGIES,
    )
except ModuleNotFoundError:
    from agent_memory import strict_json
    from agent_cost_resilience import scenario_policies, net_metrics
    from strategy_shadow_replay import (
        ReplayPolicy, build_report, digest, parse_observations, parse_ticks, replay, STRATEGIES,
    )

VERSION = "BAYESIAN_SHADOW_POLICY_V1"
SL = (1.0, 1.5, 2.0, 2.5, 3.0)
TP = (1.5, 2.0, 3.0, 4.0, 5.0)
HOLD = (900, 1800, 3600)
TRIALS = 12
MIN_SIGNALS = 30
MIN_DAYS = 7
EMBARGO = 7*86400
MAX_INPUT_BYTES = 128*1024*1024
MAX_TICKS = 2_000_000
MAX_OBSERVATIONS = 20_000
MAX_TICK_VISITS = 1_000_000


def json_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def parameters(policy):
    return (policy.sl_atr, policy.tp_atr, policy.hold_seconds)


def fixed_fields(policy):
    return {k: v for k, v in asdict(policy).items() if k not in (
        "window_start", "window_end", "sl_atr", "tp_atr", "hold_seconds")}


def grid(base):
    # Include the exact declared baseline, even when it is outside the grid.
    if base.hold_seconds > max(HOLD):
        raise ValueError("baseline hold exceeds fixed research horizon")
    return sorted(set(itertools.product(SL, TP, HOLD)) | {parameters(base)})


def bounded_read(path, limit=MAX_INPUT_BYTES):
    with Path(path).open("rb") as handle:
        raw = handle.read(limit+1)
    if not raw or len(raw) > limit:
        raise ValueError("empty or oversized input")
    return raw


def load_package(obs_raw, tick_raw, policy_raw, provenance_raw, symbol, strategy):
    """Verify legacy contracts once, then fix a common pre-outcome universe."""
    if strategy not in STRATEGIES or not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("invalid research segment")
    if any(not isinstance(r, bytes) or not r or len(r) > MAX_INPUT_BYTES
           for r in (obs_raw, tick_raw, policy_raw, provenance_raw)):
        raise ValueError("invalid input size")
    policy = ReplayPolicy(**strict_json(policy_raw.decode("utf-8")))
    provenance = strict_json(provenance_raw.decode("utf-8"))
    policy.validate()
    grid(policy)
    # Validate all scenario policies before running any replay.
    scenario_policies(policy)
    observations, duplicates = parse_observations(obs_raw)
    if len(observations) > MAX_OBSERVATIONS:
        raise ValueError("observation budget exceeded")
    ticks = parse_ticks(tick_raw, observations[0].server)
    if sum(map(len, ticks.values())) > MAX_TICKS:
        raise ValueError("tick budget exceeded")
    if symbol not in ticks:
        raise ValueError("selected symbol missing")
    if any(not policy.window_start <= o.observed < policy.window_end for o in observations):
        raise ValueError("observation outside isolated package window")
    if any(not policy.window_start*1000 <= t.time_ms < policy.window_end*1000
           for series in ticks.values() for t in series):
        raise ValueError("tick outside isolated package window")
    # Bound work before legacy validation, including the entire input package.
    times = {s: [t.time_ms for t in seq] for s, seq in ticks.items()}
    visits = 0
    for o in observations:
        ts = times.get(o.symbol)
        if ts is None:
            raise ValueError("observation symbol missing from tick input")
        if not (o.data_valid and o.quote_valid and o.direction):
            continue
        earliest = (o.observed+1)*1000
        latest = (o.observed+1+policy.entry_timeout_seconds+max(HOLD)+policy.max_tick_gap_seconds)*1000
        visits += bisect_left(ts, latest+1)-bisect_left(ts, earliest)
    if visits > MAX_TICK_VISITS:
        raise ValueError("estimated replay work budget exceeded")
    # Existing replay checks provenance field set, hashes, source and scan schema.
    build_report(obs_raw, tick_raw, policy_raw, provenance_raw)
    selected = [o for o in observations if o.symbol == symbol and o.strategy == strategy]
    if not selected:
        raise ValueError("selected strategy missing")
    signals = [o for o in selected if o.data_valid and o.quote_valid and o.direction
               and o.observed+1+policy.entry_timeout_seconds+max(HOLD)+policy.max_tick_gap_seconds
               < policy.window_end]
    return {"policy": policy, "provenance": provenance, "symbol": symbol, "strategy": strategy,
            "signals": signals, "ticks": ticks[symbol], "times": times[symbol],
            "account_magic": [observations[0].account, observations[0].magic],
            "summary": {"windows": len(selected), "eligible_signals": len(signals),
                        "distinct_decision_days": len({o.decision//86400 for o in signals}),
                        "exact_duplicates": duplicates, "provenance_sha256": digest(provenance_raw),
                        "observation_sha256": digest(obs_raw), "tick_sha256": digest(tick_raw),
                        "base_policy_sha256": digest(policy_raw)}}


def adequate(package):
    s = package["summary"]
    return s["eligible_signals"] >= MIN_SIGNALS and s["distinct_decision_days"] >= MIN_DAYS


def evaluate_policy(package, candidate):
    base = package["policy"]
    policy = replace(base, sl_atr=candidate[0], tp_atr=candidate[1], hold_seconds=candidate[2])
    results = {}
    complete = bool(package["signals"])
    for name, p in scenario_policies(policy).items():
        values, statuses = [], {}
        for o in package["signals"]:
            outcome = replay(o, package["ticks"], package["times"], p)
            statuses[outcome.status] = statuses.get(outcome.status, 0)+1
            if outcome.net_r is not None:
                values.append(outcome.net_r)
        complete = complete and len(values) == len(package["signals"])
        results[name] = {"statuses": dict(sorted(statuses.items())), **net_metrics(values)}
    return {"parameters": list(candidate), "scenarios": results,
            "complete_common_population": complete,
            "score": min(v["mean_net_r"] for v in results.values()) if complete else None}


def coordinates(points):
    return np.asarray([[p[0]/3, p[1]/5, p[2]/3600] for p in points], dtype=float)


def next_candidate(points, trials):
    remaining = [p for p in points if list(p) not in [t["parameters"] for t in trials]]
    if not remaining:
        raise ValueError("search space exhausted")
    observed = [t for t in trials if t["score"] is not None]
    x = coordinates(remaining)
    if len(observed) < 3:
        tried = coordinates([t["parameters"] for t in trials])
        distances = np.min(np.sum((x[:, None, :]-tried[None, :, :])**2, axis=2), axis=1)
        return remaining[int(np.argmax(distances))]
    gp = GaussianProcessRegressor(kernel=RBF(length_scale=.5), optimizer=None,
                                  alpha=.05, normalize_y=True, random_state=42)
    gp.fit(coordinates([t["parameters"] for t in observed]),
           np.asarray([t["score"] for t in observed]))
    mu, std = gp.predict(x, return_std=True)
    acquisition = mu+std
    if not np.all(np.isfinite(acquisition)):
        raise ValueError("invalid surrogate acquisition")
    return remaining[int(np.argmax(acquisition))]


def flags():
    return {"official_oos": False, "profitability_verified": False,
            "source_authentication_verified": False, "execution_costs_verified": False,
            "portfolio_simulated": False, "automatic_promotion_authorized": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False}


def freeze(package):
    base = package["policy"]
    trials = []
    selected = None
    status = "INSUFFICIENT_TRAINING_EVIDENCE"
    if adequate(package):
        points = grid(base)
        trials.append(evaluate_policy(package, parameters(base)))
        status = "BASELINE_INCOMPLETE"
        if trials[0]["score"] is not None:
            for _ in range(min(TRIALS, len(points))-1):
                trials.append(evaluate_policy(package, next_candidate(points, trials)))
            valid = [t for t in trials if t["score"] is not None]
            best = max(valid, key=lambda t: t["score"])
            selected = best["parameters"]
            status = "FROZEN_EXPLORATORY_CANDIDATE"
    return {"schema": 1, "model": VERSION, "status": status, "symbol": package["symbol"],
            "strategy": package["strategy"], "training_package": package["summary"],
            "training_policy": asdict(base), "training_provenance": package["provenance"],
            "account_magic": package["account_magic"],
            "search_contract": {"grid_sl": SL, "grid_tp": TP, "grid_hold": HOLD,
                                "trials_max": TRIALS, "min_signals": MIN_SIGNALS,
                                "min_days": MIN_DAYS, "embargo_seconds": EMBARGO,
                                "acquisition": "FIXED_RBF_GP_UCB_MU_PLUS_SIGMA",
                                "objective": "WORST_SCENARIO_MEAN_NET_R_COMPLETE_COMMON_POPULATION"},
            "trials": trials, "selected_parameters": selected, **flags()}


def validate_holdout(training, frozen, holdout):
    if json_bytes(frozen) != json_bytes(freeze(training)):
        raise ValueError("frozen artifact does not reproduce")
    a, b = training["policy"], holdout["policy"]
    if b.window_start < a.window_end+EMBARGO:
        raise ValueError("holdout violates seven-day separation")
    if (training["symbol"], training["strategy"], training["account_magic"]) != (
            holdout["symbol"], holdout["strategy"], holdout["account_magic"]):
        raise ValueError("holdout segment identity differs")
    for field in ("source_type", "server", "clock_id", "git_sha", "preset_sha256"):
        if training["provenance"][field] != holdout["provenance"][field]:
            raise ValueError("holdout provenance differs: "+field)
    if fixed_fields(a) != fixed_fields(b) or parameters(a) != parameters(b):
        raise ValueError("holdout baseline policy differs")
    status = "NO_FROZEN_CANDIDATE"
    results = None
    if frozen["selected_parameters"] is not None:
        status = "INSUFFICIENT_HOLDOUT_EVIDENCE"
        if adequate(holdout):
            baseline = evaluate_policy(holdout, parameters(b))
            candidate = evaluate_policy(holdout, tuple(frozen["selected_parameters"]))
            results = {"baseline": baseline, "candidate": candidate, "score_delta": None}
            status = "INCOMPLETE_HOLDOUT_REPLAY"
            if baseline["score"] is not None and candidate["score"] is not None:
                results["score_delta"] = candidate["score"]-baseline["score"]
                status = "DESCRIPTIVE_HOLDOUT_COMPARISON"
    return {"schema": 1, "model": VERSION, "status": status,
            "scope": "RETROSPECTIVE_SEPARATE_PACKAGE_COMPARISON_ONLY",
            "frozen_sha256": digest(json_bytes(frozen)), "holdout_package": holdout["summary"],
            "holdout_policy": asdict(b), "results": results, **flags()}


def package_from_folder(folder, symbol, strategy):
    return load_package(*(bounded_read(folder/name) for name in
                          ("observations.csv", "ticks.csv", "policy.json", "provenance.json")),
                        symbol, strategy)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("freeze", "validate"):
        p = sub.add_parser(name)
        p.add_argument("--training-dir", type=Path, required=True)
        p.add_argument("--symbol", required=True)
        p.add_argument("--strategy", choices=STRATEGIES, required=True)
        p.add_argument("--output", type=Path, required=True)
        if name == "validate":
            p.add_argument("--holdout-dir", type=Path, required=True)
            p.add_argument("--frozen", type=Path, required=True)
    args = parser.parse_args()
    try:
        training = package_from_folder(args.training_dir, args.symbol, args.strategy)
        if args.command == "freeze":
            report = freeze(training)
        else:
            frozen = strict_json(bounded_read(args.frozen, 2_000_000).decode("utf-8"))
            holdout = package_from_folder(args.holdout_dir, args.symbol, args.strategy)
            report = validate_holdout(training, frozen, holdout)
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, allow_nan=False)
            handle.write("\n")
        print(json.dumps({"status": report["status"], "new_order_authorized": False}, indent=2))
    except (ValueError, TypeError, KeyError, OSError, OverflowError, np.linalg.LinAlgError) as exc:
        parser.exit(2, "GTX optimizer rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

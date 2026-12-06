"""Bounded, deduplicated market replay using the unchanged reference economics."""
from __future__ import annotations

import argparse
import csv
import json
from bisect import bisect_left
from collections import Counter, defaultdict
from pathlib import Path

from scripts import agent_scenario_intelligence as scenario
from scripts import strategy_shadow_replay as ref
from scripts.agent_comparative_backtesting import read

MODEL = "GTX_INDEXED_MARKET_REPLAY_V1"
MAX_BYTES = 32 * 1024**2
MAX_OBSERVATIONS = 20000
MAX_TICKS = 250000
MAX_WORK = 30000000
MAX_OUTPUT = 32 * 1024**2


def work_bound(o, times, policy):
    """Bound actual loop visits using the first entry and inclusive deadline tick.

    The reference loop terminates at the first tick at/after deadline, or
    earlier on a barrier, gap, window boundary, or end of data.
    """
    if (not policy.window_start <= o.observed < policy.window_end
            or not o.data_valid or not o.quote_valid or not o.direction
            or o.observed+1+policy.entry_timeout_seconds+policy.hold_seconds
            +policy.max_tick_gap_seconds >= policy.window_end):
        return 0
    earliest = (o.observed+1)*1000
    i = bisect_left(times, earliest)
    if i == len(times) or times[i] > earliest+policy.entry_timeout_seconds*1000:
        return 0
    deadline = times[i]+policy.hold_seconds*1000
    end = min(len(times), bisect_left(times, deadline, lo=i)+1)
    return end-i


def key(o):
    # The parser requires an identical causal snapshot for all four arms.
    # replay() does not use strategy identity or reason. Direction matters.
    return (*o.identity[:-1], o.direction)


def prepare(obs_raw, tick_raw, policy_raw, provenance_raw):
    inputs = (obs_raw, tick_raw, policy_raw, provenance_raw)
    if any(not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES for raw in inputs):
        raise ValueError("indexed replay input byte budget exceeded")
    provenance, policy, observations, duplicates, ticks = ref.prepare_replay(*inputs)
    if len(observations)>MAX_OBSERVATIONS or sum(map(len, ticks.values()))>MAX_TICKS:
        raise ValueError("indexed replay row budget exceeded")
    times = {s: [t.time_ms for t in series] for s,series in ticks.items()}
    representatives = {}
    full_bound = unique_bound = 0
    for o in observations:
        bound = work_bound(o, times[o.symbol], policy)
        full_bound += bound
        if key(o) not in representatives:
            representatives[key(o)] = o
            unique_bound += bound
    if unique_bound>MAX_WORK:
        raise ValueError("indexed replay horizon work budget exceeded")
    return provenance, policy, observations, duplicates, ticks, times, representatives, full_bound, unique_bound


def report(obs_raw, tick_raw, policy_raw, provenance_raw, *, verify_reference=False):
    if type(verify_reference) is not bool:
        raise ValueError("explicit reference verification flag required")
    (provenance, policy, observations, duplicates, ticks, times,
     representatives, full_bound, unique_bound) = prepare(obs_raw, tick_raw, policy_raw, provenance_raw)
    # Verification itself has an explicit aggregate work budget.
    if verify_reference and full_bound+unique_bound>MAX_WORK:
        raise ValueError("combined reference verification work budget exceeded")
    cache = {k: ref.replay(o, ticks[o.symbol], times[o.symbol], policy)
             for k,o in representatives.items()}
    original = ref.assemble_report(provenance, policy, observations, duplicates, provenance_raw,
                                   (cache[key(o)] for o in observations))
    if verify_reference:
        expected = ref.assemble_report(provenance, policy, observations, duplicates, provenance_raw,
                                       (ref.replay(o, ticks[o.symbol], times[o.symbol], policy)
                                        for o in observations))
        if scenario.encoded(expected) != scenario.encoded(original):
            raise ValueError("indexed replay differs from reference")
    outcomes_by_symbol = defaultdict(list)
    for o, outcome in zip(observations, original["outcomes"], strict=True):
        outcomes_by_symbol[o.symbol].append(outcome)
    coverage = {}
    for symbol,series in sorted(ticks.items()):
        gaps = [b.time_ms-a.time_ms for a,b in zip(series,series[1:])]
        subset = outcomes_by_symbol[symbol]
        counts = Counter(r["status"] for r in subset)
        coverage[symbol] = {"tick_count": len(series), "first_tick_ms": series[0].time_ms,
                            "last_tick_ms": series[-1].time_ms, "largest_observed_tick_gap_ms": max(gaps, default=None),
                            "gaps_above_policy_tolerance": sum(g>policy.max_tick_gap_seconds*1000 for g in gaps),
                            "outcome_statuses": dict(sorted(counts.items())),
                            "resolved_outcomes": sum(r["net_r"] is not None for r in subset),
                            "upstream_tick_completeness_verified": False}
    result = {"schema": 1, "model": MODEL, "status": "INDEXED_EXPLORATORY_REPLAY_ONLY",
              "reference_report": original, "reference_report_sha256": scenario.sha(original),
              "reference_equivalence_checked": verify_reference,
              "work": {"observations": len(observations), "unique_replay_calls": len(cache),
                       "reused_results": len(observations)-len(cache),
                       "full_series_scan_upper_bound": sum(len(ticks[o.symbol]) for o in observations),
                       "reference_horizon_tick_visit_upper_bound": full_bound,
                       "indexed_horizon_tick_visit_upper_bound": unique_bound,
                       "verification_additional_visit_upper_bound": full_bound if verify_reference else 0,
                       "runtime_speedup_measured": False},
              "quote_coverage": coverage,
              "input_hashes": dict(zip(("observations","ticks","policy","provenance"),
                                       map(ref.digest,(obs_raw,tick_raw,policy_raw,provenance_raw)),strict=True)),
              "source_authentication_verified": False, "historical_clock_independently_verified": False,
              "actual_account_pnl": None, "profitability_verified": False, "official_oos": False,
              "strategy_promotion_authorized": False, "new_order_authorized": False,
              "resource_acquisition_authorized": False,
              "limitations": ["Original reference entry/exit and cost arithmetic; isolated trades only.",
                              "Horizon and full-series bounds are not measured runtime or actual loop visits.",
                              "No inferred fills for missing/censored quotes; observed gaps are not proof of feed completeness.",
                              "CSV bytes and declared provenance verified locally, not independently authenticated.",
                              "No portfolio execution, actual account P&L, or statistical validation."]}
    result["report_sha256"] = scenario.sha(result)
    if len(scenario.encoded(result))>MAX_OUTPUT:
        raise ValueError("indexed replay output budget exceeded")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("observations","ticks","policy","provenance","output"):
        parser.add_argument("--"+arg, type=Path, required=True)
    parser.add_argument("--verify-reference", action="store_true")
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        result = report(*(read(getattr(args,k)) for k in ("observations","ticks","policy","provenance")),
                        verify_reference=args.verify_reference)
        with args.output.open("xb") as stream:
            stream.write(scenario.encoded(result)+b"\n")
        print(json.dumps({"status": result["status"], "work": result["work"], "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, OverflowError, RecursionError, csv.Error) as exc:
        parser.exit(2, "Indexed market replay rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

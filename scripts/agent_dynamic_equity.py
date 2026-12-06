"""Offline sampled liquidation-value diagnostic of admitted shadow positions.

Uses Phase 6A admissions unchanged. Not an equity-based admission gate, actual
account equity, broker margin, or execution authority.
"""
from __future__ import annotations

import argparse
import json
import math
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from pathlib import Path

try:
    from scripts.agent_memory import strict_json
    from scripts.agent_portfolio_risk import simulation, validate_limits, read, MAX_BYTES, MAX_OBSERVATIONS
    from scripts.strategy_shadow_replay import build_report, digest, parse_observations, parse_ticks, ReplayPolicy
except ModuleNotFoundError:
    from agent_memory import strict_json
    from agent_portfolio_risk import simulation, validate_limits, read, MAX_BYTES, MAX_OBSERVATIONS
    from strategy_shadow_replay import build_report, digest, parse_observations, parse_ticks, ReplayPolicy

VERSION = "SAMPLED_LIQUIDATION_VALUE_V2"
DEFAULT_MARK_AGE_SECONDS = 5
STEP_MS = 5000
MAX_SAMPLES = 250000
MAX_TICKS = 2_000_000
MAX_WINDOW_SECONDS = 7*86400


def quote_index(series, gap_ms):
    times = [t.time_ms for t in series]
    gaps = [0]
    for a, b in zip(times, times[1:]):
        gaps.append(gaps[-1]+int(b-a > gap_ms))
    return times, gaps


def liquidation_r(o, entry, tick, p):
    """Same modeled exit-side slippage and round-trip costs as isolated replay."""
    side = o.direction
    quote = tick.bid if side == 1 else tick.ask
    exit_price = quote*(1-side*p.slippage_bps_per_side/10000)
    costs = entry*(p.commission_bps_roundtrip+p.financing_bps_roundtrip)/10000
    value = (side*(exit_price-entry)-costs)/(p.sl_atr*o.atr)
    if not math.isfinite(value):
        raise ValueError("nonfinite liquidation value")
    return value


def mark_age_seconds(p, value=None):
    if value is None:
        return min(DEFAULT_MARK_AGE_SECONDS, p.max_tick_gap_seconds)
    if type(value) is not int or not 0 < value <= p.max_tick_gap_seconds:
        raise ValueError("invalid mark age: must be a positive integer within replay gap tolerance")
    return value


def sampled_path(observations, ticks, outcomes, admission, p, limits, threshold_bps,
                 max_mark_age_seconds=None):
    if type(threshold_bps) is not int or not 0 < threshold_bps <= 10000:
        raise ValueError("invalid diagnostic equity drawdown threshold")
    if p.window_end-p.window_start > MAX_WINDOW_SECONDS:
        raise ValueError("sampled window exceeds seven days")
    mark_age_ms = mark_age_seconds(p, max_mark_age_seconds)*1000
    nominal = limits["risk_per_position_bps"]/100
    by_id = {o.identity: o for o in observations}
    rows = {tuple(r["identity"]): r for r in outcomes}
    if len(rows) != len(outcomes) or len(by_id) != len(observations):
        raise ValueError("duplicate identity")
    entries, exits = defaultdict(list), defaultdict(list)
    admitted = set()
    for a in admission["audit"]:
        if a["event"] != "ADMITTED_SIMULATION":
            continue
        ident = tuple(a["identity"])
        if ident in admitted:
            raise ValueError("duplicate admission")
        admitted.add(ident)
        r = rows[ident]
        entries[r["entry_ms"]].append(ident)
        if r["exit_ms"] is not None:
            exits[r["exit_ms"]].append(ident)
    if len(admitted) != admission["admitted"]:
        raise ValueError("admission accounting mismatch")
    start, end = p.window_start*1000, p.window_end*1000-1
    if any(not start <= t <= end for t in set(entries)|set(exits)):
        raise ValueError("admission event outside window")
    if not admitted:
        return {"status": "NO_ADMITTED_EXPOSURE", "samples": [], "valid_samples": 0,
                "unknown_samples": 0, "max_observed_drawdown_bps": None,
                "first_observed_threshold_breach_ms": None, "final_reference_index": None,
                "sampled_path_complete": False}
    first = min(entries)
    last = end if any(rows[i]["exit_ms"] is None for i in admitted) else max(exits)
    timeline = sorted(set(range(first, last+1, STEP_MS)) | set(entries) | set(exits) | {last})
    if len(timeline) > MAX_SAMPLES:
        raise ValueError("sample budget exceeded")
    gap_ms = p.max_tick_gap_seconds*1000
    indexes = {s: quote_index(seq, gap_ms) for s, seq in ticks.items()}
    entry_indexes = {}
    for i in admitted:
        r = rows[i]
        o = by_id[i]
        ts, _ = indexes[o.symbol]
        k = bisect_left(ts, r["entry_ms"])
        if k == len(ts) or ts[k] != r["entry_ms"]:
            raise ValueError("entry tick not found")
        entry_indexes[i] = k
        if o.direction not in (-1, 1):
            raise ValueError("admitted position has no direction")
        entry_tick = ticks[o.symbol][k]
        slip = p.slippage_bps_per_side/10000
        expected_entry = (entry_tick.ask if o.direction == 1 else entry_tick.bid)*(1+o.direction*slip)
        if not math.isclose(r["entry"], expected_entry, rel_tol=1e-12, abs_tol=0):
            raise ValueError("entry price reconciliation failed")
        if r["exit_ms"] is not None:
            j = bisect_left(ts, r["exit_ms"])
            if j == len(ts) or ts[j] != r["exit_ms"] or j < k:
                raise ValueError("exit tick not found")
            exit_tick = ticks[o.symbol][j]
            expected_exit = (exit_tick.bid if o.direction == 1 else exit_tick.ask)*(1-o.direction*slip)
            if not math.isclose(r["exit"], expected_exit, rel_tol=1e-12, abs_tol=0):
                raise ValueError("exit price reconciliation failed")
            if not math.isclose(r["net_r"], liquidation_r(o, r["entry"], exit_tick, p),
                                rel_tol=1e-12, abs_tol=1e-12):
                raise ValueError("net R reconciliation failed")
    active = set()
    balance = peak = 100.0
    max_dd = 0.
    first_breach = None
    samples = []
    unknown = 0
    for stamp in timeline:
        active.update(entries.get(stamp, []))
        # Aggregate exits at the same timestamp, matching Phase 6A.
        closing = exits.get(stamp, [])
        if any(i not in active for i in closing):
            raise ValueError("exit without active admission")
        balance += math.fsum(rows[i]["net_r"]*nominal for i in closing)
        if not math.isfinite(balance):
            raise ValueError("nonfinite closed balance")
        active.difference_update(closing)
        marks, issues = [], Counter()
        for i in sorted(active):
            o, r = by_id[i], rows[i]
            ts, gaps = indexes[o.symbol]
            k = bisect_right(ts, stamp)-1
            initial = entry_indexes[i]
            if k < initial or stamp-ts[k] > mark_age_ms:
                issues["MISSING_OR_STALE_QUOTE"] += 1
                continue
            if gaps[k] != gaps[initial]:
                issues["POST_ENTRY_QUOTE_GAP"] += 1
                continue
            marks.append(liquidation_r(o, r["entry"], ticks[o.symbol][k], p)*nominal)
        equity = dd = None
        if issues:
            unknown += 1
        else:
            equity = balance+math.fsum(marks)
            if not math.isfinite(equity):
                raise ValueError("nonfinite reference index")
            peak = max(peak, equity)
            dd = (peak-equity)/peak*10000
            if not math.isfinite(dd):
                raise ValueError("nonfinite drawdown")
            max_dd = max(max_dd, dd)
            if first_breach is None and (dd >= threshold_bps or
                    math.isclose(dd, threshold_bps, rel_tol=0, abs_tol=1e-9)):
                first_breach = stamp
        samples.append({"time_msc": stamp, "closed_balance_index": balance,
                        "open_positions": len(active), "liquidation_value_index": equity,
                        "observed_drawdown_bps": dd, "issues": dict(sorted(issues.items()))})
    if len(active) != admission["unresolved_admitted"] or not math.isclose(
            balance, admission["closed_only_balance_index"], rel_tol=1e-12, abs_tol=1e-12):
        raise ValueError("closed replay reconciliation failed")
    complete = not active and not unknown
    valid = len(samples)-unknown
    return {"status": "DESCRIPTIVE_SAMPLED_PATH" if complete else "INCOMPLETE_SAMPLED_PATH",
            "samples": samples, "valid_samples": valid, "unknown_samples": unknown,
            "max_observed_drawdown_bps": max_dd if valid else None,
            "first_observed_threshold_breach_ms": first_breach,
            "final_reference_index": balance if not active else None,
            "sampled_path_complete": complete}


def equity_report(obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, equity_raw):
    if any(not isinstance(r, bytes) or not r or len(r) > MAX_BYTES for r in
           (obs_raw, tick_raw, policy_raw, provenance_raw, limits_raw, equity_raw)):
        raise ValueError("invalid input size")
    limits = validate_limits(strict_json(limits_raw.decode("utf-8")))
    p = ReplayPolicy(**strict_json(policy_raw.decode("utf-8")))
    p.validate()
    if p.window_end-p.window_start > MAX_WINDOW_SECONDS:
        raise ValueError("sampled window exceeds seven days")
    strict_json(provenance_raw.decode("utf-8"))
    equity = strict_json(equity_raw.decode("utf-8"))
    if not isinstance(equity, dict) or set(equity) not in (
            {"review_drawdown_bps"}, {"review_drawdown_bps", "max_mark_age_seconds"}):
        raise ValueError("invalid equity review contract")
    threshold = equity["review_drawdown_bps"]
    if "max_mark_age_seconds" in equity and equity["max_mark_age_seconds"] is None:
        raise ValueError("invalid mark age")
    max_age = mark_age_seconds(p, equity.get("max_mark_age_seconds"))
    if type(threshold) is not int or not 0 < threshold <= 10000:
        raise ValueError("invalid diagnostic equity drawdown threshold")
    observations, _ = parse_observations(obs_raw)
    if len(observations) > MAX_OBSERVATIONS:
        raise ValueError("observation budget exceeded")
    ticks = parse_ticks(tick_raw, observations[0].server)
    if sum(map(len, ticks.values())) > MAX_TICKS:
        raise ValueError("tick budget exceeded")
    if set(ticks) != {o.symbol for o in observations}:
        raise ValueError("tick/observation symbol mismatch")
    # Bound estimated work before the inherited isolated replay.
    times = {s: [t.time_ms for t in seq] for s, seq in ticks.items()}
    visits = 0
    for o in observations:
        if o.direction and o.data_valid and o.quote_valid:
            low = (o.observed+1)*1000
            high = low+(p.entry_timeout_seconds+p.hold_seconds+p.max_tick_gap_seconds)*1000
            visits += bisect_right(times[o.symbol], high)-bisect_left(times[o.symbol], low)
    if visits > 1_000_000:
        raise ValueError("estimated replay work budget exceeded")
    replay = build_report(obs_raw, tick_raw, policy_raw, provenance_raw)
    admission = simulation(replay["outcomes"], limits)
    path = sampled_path(observations, ticks, replay["outcomes"], admission, p, limits, threshold, max_age)
    return {"schema": 1, "model": VERSION, "scope": "OFFLINE_SAMPLED_REFERENCE_INDEX_ONLY",
            "input_provenance": replay["provenance"], "input_provenance_sha256": replay["provenance_sha256"],
            "limits": limits, "limits_sha256": digest(limits_raw),
            "review_drawdown_bps": threshold, "equity_policy_sha256": digest(equity_raw),
            "sampling_interval_ms": STEP_MS, "max_mark_age_seconds": max_age,
            "admission": admission, "path": path,
            "source_authentication_verified": False, "historical_clock_verified": False,
            "actual_account_equity_verified": False, "broker_margin_simulated": False,
            "intraday_extrema_verified": False, "equity_based_admission_enabled": False,
            "profitability_verified": False, "official_oos": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False,
            "automatic_promotion_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    names = ("observations", "ticks", "policy", "provenance", "limits", "equity", "output")
    for name in names:
        parser.add_argument("--"+name, required=True, type=Path)
    args = parser.parse_args()
    try:
        report = equity_report(*(read(getattr(args, name)) for name in names[:-1]))
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, allow_nan=False)
            handle.write("\n")
        print(json.dumps({k: report["path"][k] for k in
                          ("status", "valid_samples", "unknown_samples",
                           "max_observed_drawdown_bps", "first_observed_threshold_breach_ms")}, indent=2))
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        parser.exit(2, "GTX equity diagnostic rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

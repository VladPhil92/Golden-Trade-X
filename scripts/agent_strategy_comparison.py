"""Read-only comparison of fixed MQL5 strategy rules on archived GTX observations.

This is a directional research comparator, not the tick replay engine, a trading
signal service, a model selector or a profitability estimate.
"""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

try:
    from scripts.agent_memory import Journal
    from scripts.agent_semantic_memory import archived_observations, PERIOD
    from scripts.strategy_shadow_replay import STRATEGIES
except ModuleNotFoundError:
    from agent_memory import Journal
    from agent_semantic_memory import archived_observations, PERIOD
    from strategy_shadow_replay import STRATEGIES

VERSION = "ARCHIVED_STRATEGY_COMPARISON_V1"
BASELINE = "WORLD_MODEL_CONTINUATION_V1"
ALL_STRATEGIES = (*STRATEGIES, BASELINE)


@dataclass(frozen=True)
class Snapshot:
    open: float
    high: float
    low: float
    close: float
    previous_high: float
    previous_low: float
    previous_close: float
    prior_high: float
    prior_low: float
    fast_mean: float
    slow_mean: float
    atr: float


def snapshot(bars):
    """Use the same 31-bar lookback and prior-only ATR as StrategyOrchestrator.

    Require a contiguous M15 window, stricter than the MQL5 snapshot contract.
    Input bars have already passed the perception validation boundary.
    """
    if len(bars) < 31:
        raise ValueError("insufficient strategy history")
    recent = list(reversed(bars[-31:]))
    for i, b in enumerate(recent):
        if b["end"] != b["start"] + PERIOD:
            raise ValueError("invalid strategy candle duration")
        if i and b["end"] != recent[i-1]["start"]:
            raise ValueError("noncontiguous strategy history")
        prices = [b[k] for k in ("open", "high", "low", "close")]
        if (not all(math.isfinite(v) and v > 0 for v in prices)
                or not b["low"] <= min(b["open"], b["close"])
                <= max(b["open"], b["close"]) <= b["high"]):
            raise ValueError("invalid strategy candle geometry")
    s, p = recent[:2]
    fast, slow = 0.0, 0.0
    atr = 0.0
    for i in range(1, 31):
        b = recent[i]
        slow += b["close"]/30.0
        if i <= 10:
            fast += b["close"]/10.0
        if i <= 14:
            c = recent[i+1]["close"]
            atr += max(b["high"]-b["low"], abs(b["high"]-c), abs(b["low"]-c))/14.0
    hi = max(b["high"] for b in recent[1:21])
    lo = min(b["low"] for b in recent[1:21])
    if not all(math.isfinite(v) for v in (atr, fast, slow)) or atr <= 0 or hi <= lo:
        raise ValueError("invalid strategy ATR or range")
    return Snapshot(s["open"], s["high"], s["low"], s["close"],
                    p["high"], p["low"], p["close"], hi, lo, fast, slow, atr)


def direction(buy, sell):
    return 0 if buy == sell else 1 if buy else -1


def candidates(s):
    """Port the four fixed V1 rules without fitting or parameter changes."""
    if s.atr <= 0 or s.prior_high <= s.prior_low:
        raise ValueError("invalid snapshot")
    trend = (s.fast_mean-s.slow_mean)/s.atr
    body = (s.close-s.open)/s.atr
    width = s.prior_high-s.prior_low
    continuation = direction(
        trend >= .25 and s.previous_low <= s.fast_mean and s.close > s.previous_high
        and body >= .2 and s.close > s.fast_mean,
        trend <= -.25 and s.previous_high >= s.fast_mean and s.close < s.previous_low
        and body <= -.2 and s.close < s.fast_mean)
    breakout = direction(s.close > s.prior_high+.1*s.atr and body >= .3,
                         s.close < s.prior_low-.1*s.atr and body <= -.3)
    reversion = 0
    if abs(trend) <= .2 and width >= 2*s.atr:
        reversion = direction(
            s.previous_close <= s.prior_low+.2*width and s.close > s.previous_close
            and s.close < s.prior_low+.5*width and body >= .1,
            s.previous_close >= s.prior_high-.2*width and s.close < s.previous_close
            and s.close > s.prior_low+.5*width and body <= -.1)
    sweep = 0
    if not (s.low < s.prior_low and s.high > s.prior_high):
        sweep = direction(
            s.low < s.prior_low-.1*s.atr and s.prior_low < s.close < s.prior_high and body > 0,
            s.high > s.prior_high+.1*s.atr and s.prior_low < s.close < s.prior_high and body < 0)
    return dict(zip(STRATEGIES, (continuation, breakout, reversion, sweep), strict=True))


def source_key(o):
    return o["server"], o["symbol"], o["offset"]


def target_outcome(o, index, start, end):
    if o["archived_at"] >= start:
        return {"status": "ARCHIVED_TOO_LATE", "observed_direction": None}
    possible = [(later, b) for later, b in index[(*source_key(o), start)]
                if later["seq"] > o["seq"] and later["as_of"] >= end
                and b["end"] == end and end <= b["received_at"] <= later["as_of"]
                <= later["archived_at"]]
    distinct = {(b["open"], b["high"], b["low"], b["close"]) for _, b in possible}
    if len(distinct) > 1:
        return {"status": "CONFLICTING_OUTCOME", "observed_direction": None}
    if not possible:
        return {"status": "PENDING", "observed_direction": None}
    later, b = min(possible, key=lambda pair: (pair[0]["archived_at"], pair[0]["seq"]))
    d = (b["close"] > b["open"]) - (b["close"] < b["open"])
    return {"status": "RESOLVED" if d else "FLAT_OUTCOME", "observed_direction": d,
            "outcome_event_id": later["event_id"], "outcome_available_at": later["archived_at"]}


def compare_observations(observations):
    ordered = sorted(observations, key=lambda o: (o["as_of"], o["seq"], o["symbol"]))
    unique, index = {}, defaultdict(list)
    for o in ordered:
        k = source_key(o)
        unique.setdefault((*k, o["frame"]["last_closed_at"]), o)
        for b in o["bars"]:
            index[(*k, b["start"])].append((o, b))
    rows = []
    for o in unique.values():
        start = (o["as_of"]//PERIOD+1)*PERIOD
        end = start+PERIOD
        row = {k: o[k] for k in ("event_id", "event_hash", "server", "symbol", "offset",
                                  "as_of", "archived_at", "regimes")}
        row.update(target_start=start, target_end=end, candidates=None)
        try:
            s = snapshot(o["bars"])
            if o["bars"][-1]["end"] != o["frame"]["last_closed_at"]:
                raise ValueError("strategy history does not match frame")
            directions = candidates(s)
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            row.update(status="INVALID_STRATEGY_HISTORY", reason=str(exc), observed_direction=None)
            rows.append(row)
            continue
        directions[BASELINE] = (1 if o["hypothesis"] == "CONTINUATION_UP" else
                                -1 if o["hypothesis"] == "CONTINUATION_DOWN" else 0)
        row["candidates"] = directions
        row.update(target_outcome(o, index, start, end))
        rows.append(row)
    return rows, len(ordered)-len(unique)


def summarize(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[source_key(row)].append(row)
    segments = []
    for (server, symbol, offset), group in sorted(grouped.items()):
        usable = [r for r in group if r["candidates"] is not None
                  and r["status"] != "ARCHIVED_TOO_LATE"]
        strategies = []
        for name in ALL_STRATEGIES:
            signaled = [r for r in usable if r["candidates"][name] != 0]
            resolved = [r for r in signaled if r["status"] == "RESOLVED"]
            hits = sum(r["candidates"][name] == r["observed_direction"] for r in resolved)
            strategies.append({"strategy": name, "eligible_windows": len(usable),
                               "signals": len(signaled), "no_signal": len(usable)-len(signaled),
                               "signal_status_counts": dict(sorted(Counter(r["status"] for r in signaled).items())),
                               "resolved_nonflat": len(resolved), "hits": hits,
                               "directional_accuracy_descriptive": hits/len(resolved) if resolved else None})
        # Paired comparison on identical resolved windows, never compare only
        # raw accuracy across different signal-selection populations.
        paired = []
        for name in STRATEGIES:
            common = [r for r in usable if r["status"] == "RESOLVED"
                      and r["candidates"][name] and r["candidates"][BASELINE]]
            paired.append({"strategy": name, "baseline": BASELINE, "shared_resolved": len(common),
                           "strategy_hits": sum(r["candidates"][name] == r["observed_direction"] for r in common),
                           "baseline_hits": sum(r["candidates"][BASELINE] == r["observed_direction"] for r in common),
                           "direction_disagreements": sum(r["candidates"][name] != r["candidates"][BASELINE]
                                                          for r in common)})
        segments.append({"server": server, "symbol": symbol, "offset": offset,
                         "windows": len(group), "status_counts": dict(sorted(Counter(r["status"] for r in group).items())),
                         "strategies": strategies, "paired_with_baseline": paired})
    return segments


def comparison_report(journal):
    events = journal.history()
    observations, rejected = archived_observations(events)
    rows, duplicates = compare_observations(observations)
    last = events[-1]
    return {"schema": 1, "model": VERSION, "scope": "RETROSPECTIVE_DIRECTIONAL_STRATEGY_COMPARISON_ONLY",
            "journal_checkpoint": {"seq": last["seq"], "event_hash": last["event_hash"]},
            "current_state": last["output"]["state"], "unique_windows": len(rows),
            "duplicates_excluded": duplicates, "rejected_archives": rejected,
            "segments": summarize(rows), "windows": rows, "mql5_parity_certified": False,
            "execution_costs_modeled": False, "calibration_verified": False,
            "profitability_verified": False, "source_authentication_verified": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = comparison_report(Journal(args.db))
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2, allow_nan=False)
            f.write("\n")
        print(json.dumps({k: result[k] for k in ("model", "unique_windows", "duplicates_excluded",
                                                "segments", "new_order_authorized")}, indent=2))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error) as exc:
        parser.exit(2, "GTX strategy comparison rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

"""Offline, gap-aware cross-asset dependence diagnostics from GTX archives.

No trading advice, causal claims, correlation-based risk discounts, broker
connection or live execution. Observations are retrospective at a journal pin.
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import sqlite3
from collections import defaultdict
from pathlib import Path
from statistics import covariance, correlation

try:
    from scripts.agent_memory import Journal
    from scripts.agent_semantic_memory import archived_observations, PERIOD
except ModuleNotFoundError:
    from agent_memory import Journal
    from agent_semantic_memory import archived_observations, PERIOD

VERSION = "ARCHIVED_DEPENDENCE_DIAGNOSTIC_V1"
SHORT = 32
LONG = 96
COVERAGE = .75
STRONG = .7
SHIFT = .35


def assemble(observations, cutoff):
    """Deduplicate price candles; quarantine every conflicting OHLC identity.

    Input observations are already validated by the semantic archive reader.
    No cross-server or cross-offset joins, and no inferred candles.
    """
    grouped = defaultdict(dict)
    conflicts = defaultdict(set)
    duplicates = defaultdict(int)
    for o in observations:
        key = (o["server"], o["offset"], o["symbol"])
        series = grouped[key]
        if not o["as_of"] <= o["archived_at"] <= cutoff:
            raise ValueError("observation outside journal cutoff")
        for b in o["bars"]:
            start, end = b["start"], b["end"]
            if (type(start) is not int or start % PERIOD or end != start+PERIOD
                    or not end <= b["received_at"] <= o["as_of"]):
                raise ValueError("invalid archived bar chronology")
            prices = tuple(b[k] for k in ("open", "high", "low", "close"))
            if not all(type(p) in (float, int) and math.isfinite(p) and p > 0 for p in prices):
                raise ValueError("invalid archived prices")
            if not prices[2] <= min(prices[0], prices[3]) <= max(prices[0], prices[3]) <= prices[1]:
                raise ValueError("invalid archived price geometry")
            if start in series:
                if series[start] == prices:
                    duplicates[key] += 1
                else:
                    conflicts[key].add(start)
            else:
                series[start] = prices
    result = {}
    for key, series in grouped.items():
        bad = conflicts[key]
        # A conflict affects both the return ending at that close and the
        # next return. Never bridge a gap using the last available price.
        returns = {}
        for start, prices in series.items():
            previous = start-PERIOD
            if start in bad or previous in bad or previous not in series:
                continue
            returns[start+PERIOD] = math.log(prices[3])-math.log(series[previous][3])
        result[key] = {"returns": returns, "unique_bars": len(series),
                       "conflicting_bar_starts": sorted(bad),
                       "repeated_identical_price_rows": duplicates[key],
                       "latest_bar_end": max(series)+PERIOD if series else None}
    return result


def window(left, right, end, slots):
    """Fixed calendar slots, not a last-N-common-rows window."""
    ends = range(end-(slots-1)*PERIOD, end+PERIOD, PERIOD)
    common = [t for t in ends if t in left and t in right]
    n = len(common)
    result = {"start_exclusive": end-slots*PERIOD, "end_inclusive": end,
              "expected_slots": slots, "left_available": sum(t in left for t in ends),
              "right_available": sum(t in right for t in ends), "common_slots": n,
              "coverage": n/slots, "pearson": None, "sample_covariance": None,
              "status": "INSUFFICIENT_COVERAGE"}
    if n < math.ceil(slots*COVERAGE):
        return result
    x, y = [left[t] for t in common], [right[t] for t in common]
    if max(x) == min(x) or max(y) == min(y):
        result["status"] = "ZERO_VARIANCE"
        return result
    r = correlation(x, y)
    cov = covariance(x, y)
    if not math.isfinite(r) or not math.isfinite(cov):
        raise ValueError("nonfinite dependence statistic")
    result.update(pearson=r, sample_covariance=cov, status="DESCRIPTIVE_ESTIMATE")
    return result


def pair_diagnostics(left, right, end):
    recent = window(left, right, end, SHORT)
    prior = window(left, right, end-SHORT*PERIOD, SHORT)
    longer = window(left, right, end, LONG)
    r, p = recent["pearson"], prior["pearson"]
    delta = r-p if r is not None and p is not None else None
    alerts = []
    if r is not None and abs(r) >= STRONG:
        alerts.append("HIGH_ABSOLUTE_DEPENDENCE")
    if delta is not None and abs(delta) >= SHIFT:
        alerts.append("CORRELATION_CHANGE")
    return {"recent": recent, "previous_disjoint": prior, "long": longer,
            "recent_minus_previous": delta, "review_flags": alerts,
            "status": "INSUFFICIENT_CURRENT_PAIR_EVIDENCE" if r is None else
            "REVIEW_REQUIRED" if alerts else "DESCRIPTIVE_NO_HEURISTIC_ALERT",
            "comparison_available": delta is not None}


def correlation_report(journal):
    events = journal.history()
    last = events[-1]
    cutoff = last["event_time"]
    end = cutoff//PERIOD*PERIOD
    observations, rejected = archived_observations(events)
    assembled = assemble(observations, cutoff)
    sources = defaultdict(dict)
    for (server, offset, symbol), series in assembled.items():
        sources[server, offset][symbol] = series
    groups = []
    for (server, offset), symbols in sorted(sources.items()):
        pairs = []
        for a, b in itertools.combinations(sorted(symbols), 2):
            pairs.append({"left": a, "right": b, **pair_diagnostics(
                symbols[a]["returns"], symbols[b]["returns"], end)})
        groups.append({"server": server, "server_offset_seconds": offset,
                       "status": "INSUFFICIENT_INSTRUMENTS" if not pairs else
                       "DESCRIPTIVE_PAIR_DIAGNOSTICS",
                       "symbols": [{"symbol": s, **{k: v for k, v in data.items() if k != "returns"},
                                    "contiguous_returns": len(data["returns"])}
                                   for s, data in sorted(symbols.items())],
                       "pairs": pairs})
    usable = [p for g in groups for p in g["pairs"] if p["recent"]["pearson"] is not None]
    return {"schema": 1, "model": VERSION, "scope": "RETROSPECTIVE_M15_PRICE_RETURN_DEPENDENCE_ONLY",
            "status": "DESCRIPTIVE_PAIR_EVIDENCE" if usable else "INSUFFICIENT_PAIR_EVIDENCE",
            "journal_checkpoint": {"seq": last["seq"], "event_hash": last["event_hash"]},
            "as_of": cutoff, "window_end": end, "accepted_symbol_observations": len(observations),
            "rejected_archives": rejected, "groups": groups,
            "policy": {"recent_slots": SHORT, "long_slots": LONG, "minimum_coverage": COVERAGE,
                       "absolute_correlation_review": STRONG, "correlation_change_review": SHIFT},
            "historical_offsets_verified": False, "source_authentication_verified": False,
            "statistical_significance_verified": False, "causal_relationship_verified": False,
            "portfolio_covariance_matrix_certified": False, "risk_discount_authorized": False,
            "profitability_verified": False, "new_order_authorized": False,
            "resource_acquisition_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        report = correlation_report(Journal(args.db))
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, allow_nan=False)
            handle.write("\n")
        print(json.dumps({k: report[k] for k in ("status", "journal_checkpoint", "groups",
                                                "new_order_authorized")}, indent=2))
    except (ValueError, TypeError, KeyError, OSError, OverflowError, sqlite3.Error) as exc:
        parser.exit(2, "GTX correlation diagnostic rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

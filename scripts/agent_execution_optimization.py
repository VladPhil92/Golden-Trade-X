"""Matched historical quote admission research; never simulate actual fills."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_evidence_gateway as gateway
from scripts import agent_institutional_readiness as ready
from scripts import agent_liquidity_intelligence as liq
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario

MODEL = "GTX_MATCHED_QUOTE_ADMISSION_V1"
POLICIES = ("IMMEDIATE_FRESH", "IMMEDIATE_SPREAD_SCREEN", "BOUNDED_WAIT_SCREEN")
STRESS = {"BASE": (1., 0.), "MODERATE": (1.5, 1.), "SEVERE": (2., 2.)}
STRIDE = 6  # non-overlapping 30 second decision windows
WAIT = 3    # at most 15 seconds, inclusive
MIN_OPPORTUNITIES = 10
MAX_OUTPUT = 8*1024**2


def request(raw, expected):
    if preserve.digest(raw) != expected:
        raise ValueError("retained execution research request digest mismatch")
    obj = forward.parse(raw, 16384)
    if (not isinstance(obj, dict) or set(obj) != {"schema", "liquidity_report_sha256"}
            or type(obj["schema"]) is not int or obj["schema"] != 1
            or not isinstance(obj["liquidity_report_sha256"], str)
            or not gateway.HASH.fullmatch(obj["liquidity_report_sha256"])):
        raise ValueError("invalid execution research request")
    return obj


def chosen(rows, policy):
    """Only inspect observations available at each candidate instant."""
    if policy == "IMMEDIATE_FRESH":
        return rows[0] if rows[0]["status"] != "NO_FRESH_QUOTE" else None
    eligible = rows[:1] if policy == "IMMEDIATE_SPREAD_SCREEN" else rows
    return next((row for row in eligible if row["status"] == "QUOTE_SCREEN_PASS"), None)


def cost_proxy(row, assumptions):
    # Same hypothetical stress convention as 5D/E, excluding financing:
    # this is a quote-time proxy, not a round-trip trade outcome.
    s = assumptions["assumed_slippage_bps_per_side"]
    c = assumptions["assumed_commission_bps_roundtrip"]
    return {name: row["spread_bps"] + 2*(s*multiplier+extra) + c*multiplier
            for name, (multiplier, extra) in STRESS.items()}


def compare(ledger, assumptions):
    # Input is reconstructed by 13.7, not a caller-supplied report.
    opportunities = []
    for i in range(0, len(ledger)-WAIT, STRIDE):
        rows = ledger[i:i+WAIT+1]
        origin = rows[0]["time_utc_candidate_ms"]
        selections = {}
        for name in POLICIES:
            row = chosen(rows, name)
            selections[name] = (None if row is None else {
                "selected_at_utc_candidate_ms": row["time_utc_candidate_ms"],
                "quote_raw_time_ms": row["quote_raw_time_ms"],
                "delay_ms": row["time_utc_candidate_ms"]-origin,
                "quote_age_ms": row["quote_age_ms"], "spread_bps": row["spread_bps"],
                "cost_proxy_bps": cost_proxy(row, assumptions)})
        opportunities.append({"decision_utc_candidate_ms": origin, "alternatives": selections})
    n = len(opportunities)
    matched = [o for o in opportunities if all(o["alternatives"][p] is not None for p in POLICIES)]
    summaries = {}
    for name in POLICIES:
        rows = [o["alternatives"][name] for o in opportunities if o["alternatives"][name] is not None]
        common = [o["alternatives"][name] for o in matched]
        summaries[name] = {
            "selected": len(rows), "abstained": n-len(rows),
            "selection_fraction": len(rows)/n if n else None,
            "delay_ms": liq.distribution([r["delay_ms"] for r in rows]),
            "all_selected_cost_proxy_bps": {
                stress: liq.distribution([r["cost_proxy_bps"][stress] for r in rows])
                for stress in STRESS},
            "common_selected_cost_proxy_bps": {
                stress: liq.distribution([r["cost_proxy_bps"][stress] for r in common])
                for stress in STRESS},
            "common_delta_vs_immediate_bps": {
                stress: liq.distribution([
                    o["alternatives"][name]["cost_proxy_bps"][stress] -
                    o["alternatives"]["IMMEDIATE_FRESH"]["cost_proxy_bps"][stress]
                    for o in matched]) for stress in STRESS}}
    # Pairwise comparisons expose the wider population of each pair.
    pairwise = {}
    for name in POLICIES[1:]:
        pairs = [o for o in opportunities if o["alternatives"][name] is not None
                 and o["alternatives"]["IMMEDIATE_FRESH"] is not None]
        pairwise[name] = {"matched": len(pairs), "delta_vs_immediate_bps": {
            stress: liq.distribution([
                o["alternatives"][name]["cost_proxy_bps"][stress] -
                o["alternatives"]["IMMEDIATE_FRESH"]["cost_proxy_bps"][stress]
                for o in pairs]) for stress in STRESS}}
    return {"opportunities": n, "common_selected": len(matched), "policies": summaries,
            "pairwise": pairwise, "opportunity_ledger": opportunities,
            "opportunity_ledger_sha256": scenario.sha(opportunities)}


def report(raw, expected, liquidity_raw, liquidity_sha, artifacts):
    req = request(raw, expected)
    source = liq.report(liquidity_raw, liquidity_sha, artifacts)
    if source["report_sha256"] != req["liquidity_report_sha256"]:
        raise ValueError("reconstructed 13.7 report digest mismatch")
    rows = {}
    for symbol, asset in source["assets"].items():
        rows[symbol] = {"source": asset["source"], "manifest_sha256": asset["manifest_sha256"],
                        "liquidity_screen_status": asset["screen"]["status"] if asset["screen"] else None,
                        "comparison": None}
    if source["status"] == "HISTORICAL_QUOTE_LIQUIDITY_REVIEW":
        for symbol, asset in source["assets"].items():
            rows[symbol]["comparison"] = compare(asset["screen"]["grid_ledger"], source["assumptions"])
    status = ("BLOCKED_BY_QUOTE_DIAGNOSTICS" if source["status"] == "BLOCKED_BY_QUOTE_DIAGNOSTICS"
              else "INSUFFICIENT_QUOTE_COVERAGE" if source["status"] != "HISTORICAL_QUOTE_LIQUIDITY_REVIEW"
              else "INSUFFICIENT_OPPORTUNITIES" if any(
                  a["comparison"]["opportunities"] < MIN_OPPORTUNITIES for a in rows.values())
              else "HISTORICAL_ADMISSION_COST_REVIEW")
    if status == "INSUFFICIENT_OPPORTUNITIES":
        for row in rows.values():
            row["comparison"] = None
    result = {"schema": 1, "model": MODEL, "status": status,
              "request_sha256": expected, "liquidity_request_sha256": liquidity_sha,
              "liquidity_report_sha256": source["report_sha256"],
              "policy": {"decision_stride_ms": STRIDE*liq.GRID_MS, "maximum_wait_ms": WAIT*liq.GRID_MS,
                         "minimum_opportunities_per_asset": MIN_OPPORTUNITIES,
                         "alternatives": list(POLICIES), "stress": STRESS,
                         "selection_rule": "FIRST_ELIGIBLE_QUOTE_NO_LOOKAHEAD",
                         "scope": "SCHEDULED_QUOTE_OPPORTUNITIES_NOT_STRATEGY_SIGNALS"},
              "assets": rows, "actual_slippage_verified": False, "actual_fills_verified": False,
              "market_depth_verified": False, "delay_price_impact_verified": False,
              "net_expectancy_verified": False, "execution_policy_promoted": False,
              **dict.fromkeys(ready.DENIED, False),
              "limitations": [
                  "Fixed alternatives, no parameter search or selection of a winning policy.",
                  "Quote admission and hypothetical cost proxies, not fills, returns or account P&L.",
                  "No price change cost during waiting, financing, volume, latency or depth modeled.",
                  "Common and pairwise selected populations are conditional and may be biased.",
                  "No independent historical clock, source or completeness attestation.",
                  "No actual strategy signals, risk admission, broker connection or new orders."]}
    result["report_sha256"] = scenario.sha(result)
    if len(preserve.encoded(result)) > MAX_OUTPUT:
        raise ValueError("execution research report exceeds budget")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("request", "liquidity-request", "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--expected-request-sha256", required=True)
    parser.add_argument("--expected-liquidity-request-sha256", required=True)
    parser.add_argument("--asset", nargs=2, action="append", required=True,
                        metavar=("SYMBOL", "EXPORT_FOLDER"))
    args = parser.parse_args()
    try:
        raw = preserve.read(args.request, 16384)
        liquidity_raw = preserve.read(args.liquidity_request, 16384)
        req = liq.request(liquidity_raw, args.expected_liquidity_request_sha256)
        folders = {s: Path(p) for s, p in args.asset}
        if len(folders) != len(args.asset) or set(folders) != {a["source"]["symbol"] for a in req["assets"]}:
            raise ValueError("exact quote artifact inventory required")
        if (args.output.suffix.lower() != ".json" or args.output.exists()
                or any(p.resolve() in args.output.resolve().parents for p in folders.values())):
            raise ValueError("new JSON outside quote artifacts required")
        artifacts = {}
        remaining = liq.MAX_TOTAL_BYTES
        for symbol, folder in folders.items():
            manifest = preserve.read(folder/"tick-manifest.json", min(liq.MAX_MANIFEST, remaining))
            remaining -= len(manifest)
            projection = preserve.read(folder/"raw-quote-projection.csv", min(liq.MAX_BYTES, remaining))
            remaining -= len(projection)
            tick_path = folder/"ticks.csv"
            ticks = preserve.read(tick_path, min(liq.MAX_BYTES, remaining)) if tick_path.exists() else None
            remaining -= len(ticks) if ticks is not None else 0
            artifacts[symbol] = (manifest, projection, ticks)
        result = report(raw, args.expected_request_sha256, liquidity_raw,
                        args.expected_liquidity_request_sha256, artifacts)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status": result["status"], "report_sha256": result["report_sha256"],
                          "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, OverflowError, RecursionError, csv.Error) as exc:
        parser.exit(2, "Execution research rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

"""Frozen synthetic portfolio joint stress review; no broker or orders."""
from __future__ import annotations

import argparse
import json
import sqlite3
from fractions import Fraction
from pathlib import Path

from scripts import agent_capital_preservation as cp
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_execution_optimization as execution
from scripts import agent_institutional_readiness as ready
from scripts import agent_leverage_margin_intelligence as margin
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_risk_reservation as risk
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal

MODEL = "GTX_FROZEN_SYNTHETIC_PORTFOLIO_STRESS_V1"
MAX_INPUT = 16384
MAX_OUTPUT = 2*1024**2
STRESS = (("BASE", 0, 10000, "BASE"), ("MODERATE", 500, 15000, "MODERATE"),
          ("SEVERE", 1500, 20000, "SEVERE"), ("EXTREME", 3000, 30000, "SEVERE"))


def request(raw, expected):
    if not isinstance(raw, bytes) or preserve.digest(raw) != expected:
        raise ValueError("retained stress request digest mismatch")
    obj = forward.parse(raw, MAX_INPUT)
    cp.shape(obj, "schema source_type checkpoint quote_assumptions")
    if type(obj["schema"]) is not int or obj["schema"] != 1 or obj["source_type"] != "SYNTHETIC":
        raise ValueError("synthetic stress request required")
    checkpoint = obj["checkpoint"]
    cp.shape(checkpoint, "seq event_hash")
    cp.integer(checkpoint["seq"], 1, cp.MAX_EVENTS)
    if (not isinstance(checkpoint["event_hash"], str) or len(checkpoint["event_hash"]) != 64
            or any(c not in "0123456789abcdef" for c in checkpoint["event_hash"])):
        raise ValueError("invalid checkpoint digest")
    assumptions = obj["quote_assumptions"]
    if not isinstance(assumptions, dict) or not 1 <= len(assumptions) <= 8:
        raise ValueError("invalid quote assumptions inventory")
    for symbol, row in assumptions.items():
        if not risk.safe_id(symbol) or symbol != symbol.upper():
            raise ValueError("invalid asset")
        cp.shape(row, "spread_bps assumed_slippage_bps_per_side assumed_commission_bps_roundtrip")
        for k, upper in (("spread_bps", 10000), ("assumed_slippage_bps_per_side", 1000),
                         ("assumed_commission_bps_roundtrip", 1000)):
            cp.integer(row[k], 0, upper)
    return obj


def ceiling(value):
    return -(-value.numerator // value.denominator)


def assess(config, snapshot, equity, peak, quotes):
    amounts = cp.exposures(config, snapshot["reservation_snapshot"], snapshot["notionals_cents"])
    if set(amounts) != set(quotes):
        raise ValueError("quote assumptions must cover exact portfolio")
    if amounts != snapshot["gross_notionals_by_symbol_cents"]:
        raise ValueError("frozen exposure mismatch")
    active = [s for s in sorted(amounts) if amounts[s]]
    policy = config["margin_policy"]
    owner = cp.validate(config)
    reserve = snapshot["reservation_snapshot"]
    fixed_floor = margin.ceildiv(equity*policy["minimum_free_margin_bps"], 10000)
    cases = []

    def cell(name, shocks, multiplier, cost_level, unavailable=()):
        # All scenario inputs are explicit; no inferred prices for missing quotes.
        costs = {}
        losses = {}
        collateral = {}
        for symbol, notional in sorted(amounts.items()):
            q = quotes[symbol]
            cost = execution.cost_proxy(q, q)[cost_level]
            costs[symbol] = ceiling(Fraction(str(cost))*notional/10000)
            losses[symbol] = margin.ceildiv(notional*shocks.get(symbol, 0), 10000)
            collateral[symbol] = margin.ceildiv(
                notional*policy["margin_rates_bps"][symbol]*multiplier, 10000**2)
        # Keep unknown exposures reserved. The indicative mark is not a
        # liquidatable value when any required quote is unavailable.
        blocked = sorted(set(unavailable) & set(active))
        marked = equity-sum(losses.values())-sum(costs.values())
        used = sum(collateral.values())
        free = marked-used
        gross = sum(amounts.values())
        level = marked*10000//used if used else None
        leverage = margin.ceildiv(gross*10000, marked) if marked > 0 else None
        drawdown = Fraction(100*(peak-marked), peak)
        flags = []
        if marked <= 0:
            flags.append("NONPOSITIVE_STRESSED_EQUITY")
        if free < fixed_floor:
            flags.append("FREE_MARGIN_BELOW_FROZEN_FLOOR")
        if level is not None and level < policy["minimum_margin_level_bps"]:
            flags.append("MARGIN_LEVEL_BELOW_FLOOR")
        if leverage is None or leverage > policy["maximum_gross_leverage_bps"]:
            flags.append("GROSS_LEVERAGE_LIMIT")
        if drawdown >= Fraction(str(owner.max_drawdown_pct)):
            flags.append("DRAWDOWN_LIMIT")
        if not cp.adjusted_risk_pass(config, reserve, marked):
            flags.append("CURRENT_EQUITY_RISK_LIMIT")
        if snapshot["state"] in cp.LATCHED or snapshot["state"] == "CAUTIOUS":
            flags.append("EXISTING_PROTECTIVE_STATE")
        if blocked:
            flags.append("MISSING_QUOTE_NO_LIQUIDATION_VALUATION")
        return {"scenario": name, "shocks_bps": dict(sorted(shocks.items())),
                "margin_multiplier_bps": multiplier, "cost_level": cost_level,
                "unavailable_active_assets": blocked, "mark_loss_by_symbol_cents": losses,
                "declared_cost_by_symbol_cents": costs, "collateral_by_symbol_cents": collateral,
                "indicative_equity_cents": marked if not blocked else None,
                "free_margin_cents": free if not blocked else None,
                "margin_level_bps": level if not blocked else None,
                "gross_leverage_bps": leverage if not blocked else None,
                "drawdown_pct": float(drawdown) if not blocked else None,
                "flags": flags, "verdict": "BLOCKED" if blocked else "BREACH" if flags else "PASS"}

    for name, shock, multiplier, level in STRESS:
        cases.append(cell("JOINT_"+name, dict.fromkeys(amounts, shock), multiplier, level))
    for symbol in active:
        cases.append(cell("ISOLATED_"+symbol, {symbol: 3000}, 30000, "SEVERE"))
    if active:
        cases.append(cell("JOINT_QUOTE_UNAVAILABLE", dict.fromkeys(amounts, 3000),
                          30000, "SEVERE", active))
    return {"gross_notionals_by_symbol_cents": amounts, "frozen_state": snapshot["state"],
            "reserved_risk": risk.totals(risk.previous_snapshot(
                config["reservation_config"], reserve)[0]),
            "reference_equity_cents": equity, "reference_high_water_cents": peak,
            "independent_13_4_margin_screen": margin.screen(amounts, equity, policy),
            "cases": cases, "cases_sha256": scenario.sha(cases),
            "scenario_verdicts": {r["scenario"]: r["verdict"] for r in cases},
            "all_numeric_cases_pass": all(r["verdict"] == "PASS" for r in cases
                                          if not r["unavailable_active_assets"]),
            "quote_outage_fail_closed": all(r["verdict"] == "BLOCKED" for r in cases
                                             if r["unavailable_active_assets"]) if active else None}


def report(raw, expected, db):
    req = request(raw, expected)
    checkpoint = req["checkpoint"]
    events = cp.validate_history(Journal(db).history((checkpoint["seq"], checkpoint["event_hash"])))
    if len(events) != checkpoint["seq"]:
        raise ValueError("exact frozen journal copy required; later events present")
    config, last = events[0]["input"], events[-1]
    if set(config["margin_policy"]["margin_rates_bps"]) != set(req["quote_assumptions"]):
        raise ValueError("quote assumptions must cover exact portfolio")
    snapshot = last["output"]
    comparison = None
    status = "NOT_PROVIDED_FROZEN_FINANCIAL_SNAPSHOT"
    # The final event itself must have evaluated a fresh synthetic financial
    # input; never reuse an older balance after a halt or uncertain transition.
    if (last["input"].get("operation") in ("ASSESS", "RESERVE")
            and snapshot.get("financial_metrics") is not None):
        equity = last["input"]["financial"]["equity_cents"]
        comparison = assess(config, snapshot, equity, snapshot["high_water_cents"],
                            req["quote_assumptions"])
        status = ("SYNTHETIC_STRESS_BREACH" if not comparison["all_numeric_cases_pass"]
                  else "SYNTHETIC_STRESS_REVIEW")
        if not any(comparison["gross_notionals_by_symbol_cents"].values()):
            status = "NO_SYNTHETIC_EXPOSURE"
    result = {"schema": 1, "model": MODEL, "status": status, "request_sha256": expected,
              "checkpoint": checkpoint, "configuration_sha256": scenario.sha(config),
              "currency": config["currency"], "comparison": comparison,
              "criterion_status": {
                  "synthetic_joint_stress": status,
                  "historical_correlation_and_tail_validation": "NOT_PROVIDED",
                  "same_policy_strategy_execution_validation": "NOT_PROVIDED",
                  "actual_broker_reconciliation": "NOT_PROVIDED"},
              "actual_margin_verified": False, "actual_portfolio_loss_verified": False,
              "portfolio_stress_empirically_verified": False, "risk_limit_change_authorized": False,
              **dict.fromkeys(ready.DENIED, False),
              "limitations": [
                  "Frozen isolated synthetic reservation inventory, not actual positions.",
                  "Fixed joint and isolated adverse shocks, no empirical correlation or tail probability.",
                  "Hypothetical quoted roundtrip cost applied once to gross notional; no actual execution.",
                  "13.4 standalone screen is separate, never added to joint scenario losses.",
                  "Missing quotes suppress valuation; no assumed liquidation or release.",
                  "No actual stop-loss, financing, FX, calibrated probabilities or policy promotion."]}
    result["report_sha256"] = scenario.sha(result)
    if len(preserve.encoded(result)) > MAX_OUTPUT:
        raise ValueError("stress report exceeds budget")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--expected-request-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".json" or args.output.exists():
            raise ValueError("new JSON output required")
        result = report(preserve.read(args.request, MAX_INPUT), args.expected_request_sha256, args.db)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status": result["status"], "report_sha256": result["report_sha256"],
                          "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Portfolio stress rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

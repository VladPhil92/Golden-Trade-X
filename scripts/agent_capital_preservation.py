"""Synthetic capital preservation integration; dedicated offline journal only."""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
from pathlib import Path

from scripts import agent_control as control
from scripts import agent_leverage_margin_intelligence as margin
from scripts import agent_risk_reservation as risk
from scripts.agent_memory import Journal, canonical

MODEL = "GTX_SYNTHETIC_CAPITAL_PRESERVATION_V1"
MAX_AMOUNT = 10**12
MAX_EVENTS = 512
LATCHED = {"SHUTDOWN", "EMERGENCY_STOP", "CAPITAL_PRESERVATION", "HIBERNATION"}


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("invalid bounded integer")
    return value


def shape(obj, fields):
    if not isinstance(obj, dict) or set(obj) != set(fields.split()):
        raise ValueError("unexpected preservation fields")


def validate(config):
    shape(config, "model source_type currency initial_capital_cents owner_policy reservation_config margin_policy")
    if config["model"] != MODEL or config["source_type"] != "SYNTHETIC":
        raise ValueError("synthetic preservation config required")
    currency = config["currency"]
    if not isinstance(currency, str) or len(currency) != 3 or not currency.isascii() or not currency.isalpha() or not currency.isupper():
        raise ValueError("invalid currency")
    integer(config["initial_capital_cents"], 1, MAX_AMOUNT)
    shape(config["owner_policy"], "max_drawdown_pct caution_drawdown_pct min_runway_days max_snapshot_age_seconds demo_authorized")
    policy = control.OwnerPolicy(**config["owner_policy"])
    policy.validate()
    if policy.demo_authorized:
        raise ValueError("DEMO permission prohibited")
    risk.validate_config(config["reservation_config"])
    p = config["margin_policy"]
    shape(p, "margin_rates_bps minimum_free_margin_bps minimum_margin_level_bps maximum_gross_leverage_bps stress_cost_bps")
    rates = p["margin_rates_bps"]
    if not isinstance(rates, dict) or not 1 <= len(rates) <= 8:
        raise ValueError("invalid asset inventory")
    for symbol, rate in rates.items():
        if not risk.safe_id(symbol) or symbol != symbol.upper():
            raise ValueError("invalid asset key")
        integer(rate, 1, 10000)
    for key, lo, hi in (("minimum_free_margin_bps", 0, 10000),
                        ("minimum_margin_level_bps", 10000, 1000000),
                        ("maximum_gross_leverage_bps", 1, 1000000),
                        ("stress_cost_bps", 0, 10000)):
        integer(p[key], lo, hi)
    return policy


def genesis():
    return {"state": "RESEARCH", "action": "NO_TRADE", "reason": "INITIALIZED_RESEARCH_ONLY",
            "new_order_authorized": False, "resource_acquisition_authorized": False}


def previous(config, old):
    if old == genesis():
        return "RESEARCH", config["initial_capital_cents"], genesis(), {}
    if old.get("model") != MODEL:
        raise ValueError("wrong preservation history")
    return old["state"], old["high_water_cents"], old["reservation_snapshot"], dict(old["notionals_cents"])


def exposures(config, snapshot, notionals):
    records, _ = risk.previous_snapshot(config["reservation_config"], snapshot)
    active = {k for k, v in records.items() if v["status"] in risk.ACTIVE}
    if set(notionals) != active:
        raise ValueError("reservation and exposure inventory mismatch")
    amounts = dict.fromkeys(config["margin_policy"]["margin_rates_bps"], 0)
    for ident in sorted(active):
        amounts[records[ident]["symbol"]] += integer(notionals[ident], 1, MAX_AMOUNT)
    return amounts


def financial(config, raw, now, high_water):
    shape(raw, "observed_at period_days equity_cents net_trading_pnl_cents infrastructure_cost_cents operating_reserve_cents")
    integer(raw["observed_at"], 1, 2**40)
    integer(raw["period_days"], 1, 3650)
    for key in ("equity_cents", "infrastructure_cost_cents", "operating_reserve_cents"):
        integer(raw[key], 0, MAX_AMOUNT)
    integer(raw["net_trading_pnl_cents"], -MAX_AMOUNT, MAX_AMOUNT)
    policy = validate(config)
    if not 0 <= now-raw["observed_at"] <= policy.max_snapshot_age_seconds:
        raise ValueError("stale or future synthetic snapshot")
    peak = max(high_water, raw["equity_cents"])
    snapshot = control.FinancialSnapshot(
        config["currency"], raw["period_days"], config["initial_capital_cents"]/100,
        raw["equity_cents"]/100, raw["net_trading_pnl_cents"]/100,
        raw["infrastructure_cost_cents"]/100, raw["operating_reserve_cents"]/100,
        peak/100, raw["observed_at"])
    return snapshot, peak, policy


def adjusted_risk_pass(config, snapshot, equity):
    # Reservation bps refer to fixed initial capital. A decline in current
    # equity must not silently expand the money-at-risk budget.
    records, _ = risk.previous_snapshot(config["reservation_config"], snapshot)
    usage = risk.totals(records)
    limits = config["reservation_config"]["limits"]
    initial = config["initial_capital_cents"]
    return (equity > 0 and usage["reserved_bps"]*initial <= limits["max_portfolio_risk_bps"]*equity
            and all(v*initial <= limits["max_symbol_risk_bps"]*equity
                    for v in usage["by_symbol_bps"].values())
            and all(v["risk_bps"]*initial <= limits["risk_per_position_bps"]*equity
                    for v in records.values() if v["status"] in risk.ACTIVE))


def transition(config, old, req, now):
    validate(config)
    state, peak, snapshot, notionals = previous(config, old)
    if not isinstance(req, dict):
        raise ValueError("invalid preservation request")
    action = req.get("operation")
    if action in ("STOP", "EMERGENCY"):
        shape(req, "operation")
    elif action == "MARK_UNCERTAIN":
        shape(req, "operation reservation_id")
    elif action == "ASSESS":
        shape(req, "operation financial")
    elif action == "RESERVE":
        shape(req, "operation financial reservation_id symbol risk_bps notional_cents")
        risk.request_contract({k: req[k] for k in ("operation", "reservation_id", "symbol", "risk_bps")})
        integer(req["notional_cents"], 1, MAX_AMOUNT)
        if req["symbol"] not in config["margin_policy"]["margin_rates_bps"]:
            raise ValueError("unknown synthetic asset")
    else:
        raise ValueError("unsupported operation; no release or reset authority")

    reason, before, proposed, metrics = "RESEARCH_ONLY", None, None, None
    accepted = False
    amounts = exposures(config, snapshot, notionals)
    if action in ("STOP", "EMERGENCY"):
        state = ("SHUTDOWN" if action == "STOP" or state == "SHUTDOWN" else "EMERGENCY_STOP")
        reason = "OWNER_STOP_LATCHED"
    elif action == "MARK_UNCERTAIN":
        snapshot = risk.transition(config["reservation_config"], snapshot, req)
        reason = "UNCERTAIN_RESERVATION_RETAINED"
    elif state in LATCHED:
        reason = "PROTECTIVE_STATE_LATCHED_OWNER_REVIEW"
    else:
        try:
            financial_snapshot, peak, policy = financial(config, req["financial"], now, peak)
        except (ValueError, TypeError, KeyError, OverflowError):
            reason = "INVALID_OR_STALE_SYNTHETIC_EVIDENCE"
        else:
            metrics = financial_snapshot.metrics()
            equity = req["financial"]["equity_cents"]
            decision = control.evaluate_state(financial_snapshot, policy, now=now,
                                              owner_shutdown=False, emergency=False,
                                              evidence_ready=False, previous=control.State(state))
            state = decision.state.value
            before = margin.screen(amounts, equity, config["margin_policy"])
            if state not in LATCHED and (not before["all_scenarios_pass"]
                                         or not adjusted_risk_pass(config, snapshot, equity)):
                state = "CAPITAL_PRESERVATION"
                reason = "EXISTING_EXPOSURE_OR_MARGIN_BREACH"
            elif state in LATCHED or state == "CAUTIOUS":
                reason = decision.reason
            elif action == "RESERVE":
                candidate = risk.transition(config["reservation_config"], snapshot,
                                            {k: req[k] for k in ("operation", "reservation_id", "symbol", "risk_bps")})
                if candidate["reason"] != "SIMULATED_RESERVATION_HELD":
                    # Retain original ledger rejection and consumed reservation ID.
                    snapshot = candidate
                    reason = candidate["reason"]
                else:
                    proposed_notionals = dict(notionals, **{req["reservation_id"]: req["notional_cents"]})
                    proposed = margin.screen(exposures(config, candidate, proposed_notionals),
                                             equity, config["margin_policy"])
                    if not proposed["all_scenarios_pass"] or not adjusted_risk_pass(config, candidate, equity):
                        reason = "PROPOSED_EXPOSURE_OR_MARGIN_REJECTED"
                    else:
                        snapshot, notionals = candidate, proposed_notionals
                        accepted = True
                        reason = "SYNTHETIC_RESERVATION_HELD"
            else:
                reason = "SYNTHETIC_EXISTING_EXPOSURE_REVIEW"
    amounts = exposures(config, snapshot, notionals)
    return {"model": MODEL, "state": state, "action": "NO_TRADE", "reason": reason,
            "high_water_cents": peak, "financial_metrics": metrics, "reservation_snapshot": snapshot,
            "notionals_cents": notionals, "gross_notionals_by_symbol_cents": amounts,
            "existing_margin_screen": before, "proposed_margin_screen": proposed,
            "synthetic_reservation_held": accepted, "actual_risk_reserved": False,
            "actual_account_verified": False, "broker_reconciliation_verified": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False,
            "risk_limit_change_authorized": False, "reservation_release_authorized": False,
            "reset_authorized": False, "profitability_verified": False}


def validate_history(events):
    if not 1 <= len(events) <= MAX_EVENTS:
        raise ValueError("preservation history exceeds event bound")
    config = events[0]["input"]
    validate(config)
    old = events[0]["output"]
    if old != genesis():
        raise ValueError("wrong preservation genesis")
    for event in events[1:]:
        if event["kind"] != "CYCLE":
            raise ValueError("unexpected preservation event")
        expected = transition(config, old, event["input"], event["event_time"])
        if canonical(expected) != canonical(event["output"]):
            raise ValueError("preservation semantic replay mismatch")
        old = event["output"]
    return events


def initialize(path, config, now):
    validate(config)
    return Journal(path).initialize(config, now)


def apply(path, ident, req, now):
    # Reuse the existing transaction, locking, hash chain and idempotence.
    return Journal(path).transact(ident, "CYCLE", now, req,
                                  lambda config, old: transition(config, old, req, now),
                                  validate_history=validate_history)


def status(path):
    events = validate_history(Journal(path).history())
    last = events[-1]
    return {"checkpoint": {"seq": last["seq"], "event_hash": last["event_hash"]},
            "snapshot": last["output"], "new_order_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("--config", type=Path, required=True)
    event = sub.add_parser("apply")
    event.add_argument("--event-id", required=True)
    event.add_argument("--request", type=Path, required=True)
    sub.add_parser("status")
    args = parser.parse_args()
    try:
        if args.command == "init":
            initialize(args.db, risk.read_json(args.config), int(time.time()))
            result = status(args.db)
        elif args.command == "apply":
            result = apply(args.db, args.event_id, risk.read_json(args.request), int(time.time()))
        else:
            result = status(args.db)
        print(json.dumps(result, allow_nan=False))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Capital preservation rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

"""Isolated research-only transactional nominal-risk reservation ledger.

No broker access, live risk reservation, orders, actual capital movement,
automatic policy changes, or authorization. Every transition is simulated.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
from pathlib import Path

try:
    from scripts.agent_memory import Journal, canonical, strict_json
except ModuleNotFoundError:
    from agent_memory import Journal, canonical, strict_json

VERSION = "SIMULATED_ATOMIC_RISK_LEDGER_V1"
MAX_RESERVATIONS = 128
MAX_CONFIG_BYTES = 16384
ACTIVE = {"HELD", "UNCERTAIN"}
LIMIT_FIELDS = {"risk_per_position_bps", "max_portfolio_risk_bps",
                "max_symbol_risk_bps", "max_concurrent_positions"}


def safe_id(value):
    return (isinstance(value, str) and 1 <= len(value) <= 128 and
            all(c.isascii() and (c.isalnum() or c in "._:-") for c in value))


def validate_config(config):
    if not isinstance(config, dict) or set(config) != {"model", "scope_id", "limits"}:
        raise ValueError("invalid reservation ledger config")
    if config["model"] != VERSION or not safe_id(config["scope_id"]):
        raise ValueError("wrong research ledger model or scope")
    limits = config["limits"]
    if not isinstance(limits, dict) or set(limits) != LIMIT_FIELDS:
        raise ValueError("invalid reservation limits")
    if any(type(v) is not int or v <= 0 for v in limits.values()):
        raise ValueError("limits must be positive integers")
    if not (limits["risk_per_position_bps"] <= limits["max_symbol_risk_bps"]
            <= limits["max_portfolio_risk_bps"] <= 10000):
        raise ValueError("inconsistent nominal risk limits")
    if limits["max_concurrent_positions"] > MAX_RESERVATIONS:
        raise ValueError("position limit exceeds ledger capacity")
    return limits


def totals(records):
    symbols = {}
    count = 0
    for row in records.values():
        if row["status"] in ACTIVE:
            count += 1
            s = row["symbol"]
            symbols[s] = symbols.get(s, 0)+row["risk_bps"]
    return {"active_count": count, "reserved_bps": sum(symbols.values()),
            "by_symbol_bps": dict(sorted(symbols.items()))}


def request_contract(req):
    if not isinstance(req, dict):
        raise ValueError("invalid request contract")
    action = req.get("operation")
    fields = {
        "RESERVE": {"operation", "reservation_id", "symbol", "risk_bps"},
        "MARK_UNCERTAIN": {"operation", "reservation_id"},
        "CANCEL_HELD": {"operation", "reservation_id"},
        "RESOLVE_SIMULATED": {"operation", "reservation_id", "evidence_id"},
        "HALT": {"operation"},
    }
    if not isinstance(action, str) or action not in fields or set(req) != fields[action]:
        raise ValueError("invalid request fields")
    if action != "HALT" and not safe_id(req["reservation_id"]):
        raise ValueError("invalid reservation identity")
    if action == "RESERVE":
        if not safe_id(req["symbol"]) or req["symbol"] != req["symbol"].upper():
            raise ValueError("symbol must be an uppercase exact research key")
        if type(req["risk_bps"]) is not int or not 0 < req["risk_bps"] <= 10000:
            raise ValueError("invalid nominal risk")
    if action == "RESOLVE_SIMULATED" and not safe_id(req["evidence_id"]):
        raise ValueError("invalid simulated evidence identity")
    return action


def previous_snapshot(config, previous):
    limits = validate_config(config)
    if previous == {"state": "RESEARCH", "action": "NO_TRADE",
                    "reason": "INITIALIZED_RESEARCH_ONLY",
                    "new_order_authorized": False, "resource_acquisition_authorized": False}:
        return {}, False
    if (previous.get("model") != VERSION or previous.get("scope_id") != config["scope_id"]
            or type(previous.get("halted")) is not bool
            or not isinstance(previous.get("reservations"), dict)):
        raise ValueError("invalid previous reservation snapshot")
    records = previous["reservations"]
    if len(records) > MAX_RESERVATIONS:
        raise ValueError("reservation ledger capacity exceeded")
    for ident, row in records.items():
        if (not safe_id(ident) or not isinstance(row, dict)
                or set(row) != {"symbol", "risk_bps", "status", "reason", "evidence_id"}
                or not safe_id(row["symbol"]) or row["symbol"] != row["symbol"].upper()
                or type(row["risk_bps"]) is not int or not 0 < row["risk_bps"] <= 10000
                or row["status"] not in ("HELD", "UNCERTAIN", "RELEASED", "REJECTED")
                or not isinstance(row["reason"], str)
                or (row["evidence_id"] is not None and not safe_id(row["evidence_id"]))):
            raise ValueError("invalid persisted reservation record")
        if row["status"] in ACTIVE and row["risk_bps"] > limits["risk_per_position_bps"]:
            raise ValueError("persisted position cap exceeded")
    usage = totals(records)
    if (usage != previous.get("usage") or usage["reserved_bps"] > limits["max_portfolio_risk_bps"]
            or usage["active_count"] > limits["max_concurrent_positions"]
            or any(v > limits["max_symbol_risk_bps"] for v in usage["by_symbol_bps"].values())):
        raise ValueError("persisted risk totals inconsistent")
    return {k: dict(v) for k, v in records.items()}, previous["halted"]


def transition(config, previous, req):
    action = request_contract(req)
    limits = validate_config(config)
    records, halted = previous_snapshot(config, previous)
    ident = req.get("reservation_id")
    if action == "RESERVE":
        if halted:
            raise ValueError("research reservations halted")
        if ident in records:
            raise ValueError("reservation identity already consumed")
        if len(records) >= MAX_RESERVATIONS:
            raise ValueError("research ledger capacity reached")
        usage = totals(records)
        risk, symbol = req["risk_bps"], req["symbol"]
        reason = "SIMULATED_RESERVATION_HELD"
        if risk > limits["risk_per_position_bps"]:
            reason = "PER_POSITION_LIMIT"
        elif usage["active_count"] >= limits["max_concurrent_positions"]:
            reason = "CONCURRENT_POSITION_LIMIT"
        elif usage["reserved_bps"]+risk > limits["max_portfolio_risk_bps"]:
            reason = "PORTFOLIO_RISK_LIMIT"
        elif usage["by_symbol_bps"].get(symbol, 0)+risk > limits["max_symbol_risk_bps"]:
            reason = "SYMBOL_RISK_LIMIT"
        records[ident] = {"symbol": symbol, "risk_bps": risk,
                          "status": "HELD" if reason == "SIMULATED_RESERVATION_HELD" else "REJECTED",
                          "reason": reason, "evidence_id": None}
    elif action == "HALT":
        if halted:
            raise ValueError("research reservations already halted")
        halted = True
        reason = "SIMULATED_ADMISSIONS_HALTED"
    else:
        if ident not in records:
            raise ValueError("unknown reservation")
        row = records[ident]
        required = "UNCERTAIN" if action == "RESOLVE_SIMULATED" else "HELD"
        if row["status"] != required:
            raise ValueError("invalid reservation state transition")
        if action == "MARK_UNCERTAIN":
            row["status"] = "UNCERTAIN"
            reason = "SIMULATED_OUTCOME_UNKNOWN_RISK_RETAINED"
        elif action == "CANCEL_HELD":
            row["status"] = "RELEASED"
            reason = "SIMULATED_HELD_RESERVATION_CANCELLED"
        else:
            row["status"] = "RELEASED"
            row["evidence_id"] = req["evidence_id"]
            reason = "OPERATOR_DECLARED_SIMULATED_RESOLUTION"
        row["reason"] = reason
    return {"state": "RESEARCH", "action": "NO_TRADE", "reason": reason,
            "model": VERSION, "scope_id": config["scope_id"], "halted": halted,
            "reservations": records, "usage": totals(records),
            "new_order_authorized": False, "resource_acquisition_authorized": False,
            "broker_reconciliation_verified": False, "actual_risk_reserved": False}


def validate_history(events):
    config = events[0]["input"]
    validate_config(config)
    previous = events[0]["output"]
    if previous != {"state": "RESEARCH", "action": "NO_TRADE",
                    "reason": "INITIALIZED_RESEARCH_ONLY",
                    "new_order_authorized": False, "resource_acquisition_authorized": False}:
        raise ValueError("wrong reservation genesis")
    # Semantic verification complements the inherited hash-chain verification.
    # It is not authentication against a fully privileged database writer.
    for event in events[1:]:
        if event["kind"] != "CYCLE":
            raise ValueError("unexpected event kind in reservation ledger")
        expected = transition(config, previous, event["input"])
        if canonical(expected) != canonical(event["output"]):
            raise ValueError("reservation semantic replay mismatch")
        previous = event["output"]
    return events


def verified_history(journal):
    return validate_history(journal.history())


def initialize(path, config, now):
    validate_config(config)
    return Journal(path).initialize(config, now)


def apply(path, event_id, req, now):
    request_contract(req)
    journal = Journal(path)
    # The same writer transaction verifies the entire semantic history,
    # checks idempotence, evaluates limits and validates the appended event.
    result = journal.transact(event_id, "CYCLE", now, req,
                              lambda config, previous: transition(config, previous, req),
                              validate_history=validate_history)
    # For retries, the returned historical event is not a new/current grant.
    event = result.get("historical_event") if result["idempotent"] else result["event"]
    return {"model": VERSION, "idempotent": result["idempotent"],
            "recorded_event": event, "historical_result_only": True,
            "actual_risk_reserved": False, "new_order_authorized": False,
            "resource_acquisition_authorized": False}


def status(path):
    events = verified_history(Journal(path))
    config, last = events[0]["input"], events[-1]
    records, halted = previous_snapshot(config, last["output"])
    return {"model": VERSION, "scope_id": config["scope_id"], "limits": config["limits"],
            "checkpoint": {"seq": last["seq"], "event_hash": last["event_hash"]},
            "halted": halted, "reservations": records, "usage": totals(records),
            "capacity_remaining": MAX_RESERVATIONS-len(records),
            "actual_risk_reserved": False, "broker_reconciliation_verified": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False}


def read_json(path):
    with path.open("rb") as handle:
        raw = handle.read(MAX_CONFIG_BYTES+1)
    if not raw or len(raw) > MAX_CONFIG_BYTES:
        raise ValueError("invalid JSON file size")
    return strict_json(raw.decode("utf-8"))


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
            initialize(args.db, read_json(args.config), int(time.time()))
            result = status(args.db)
        elif args.command == "apply":
            result = apply(args.db, args.event_id, read_json(args.request), int(time.time()))
        else:
            result = status(args.db)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error) as exc:
        parser.exit(2, "GTX research reservation rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

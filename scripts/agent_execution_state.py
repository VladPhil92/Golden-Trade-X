"""Persistent offline execution lifecycle rehearsal; never sends orders."""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import time
from pathlib import Path

try:
    from scripts.agent_memory import Journal, canonical, strict_json
    from scripts import agent_risk_reservation as risk
    from scripts import agent_order_reconciliation as recon
except ModuleNotFoundError:
    from agent_memory import Journal, canonical, strict_json
    import agent_risk_reservation as risk
    import agent_order_reconciliation as recon

VERSION = "SIMULATED_EXECUTION_LIFECYCLE_V1"
GENESIS = {"state": "RESEARCH", "action": "NO_TRADE",
           "reason": "INITIALIZED_RESEARCH_ONLY",
           "new_order_authorized": False, "resource_acquisition_authorized": False}
OBSERVABLE = {"ATTEMPT_RECORDED", "UNKNOWN", "PLACED", "PARTIAL"}
RESOLVABLE = OBSERVABLE | {"FILLED", "REJECTED", "CANCELED"}
MAX_RECEIPTS = 8


def validate_config(config):
    recon.shape(config, "model risk_config", "execution config")
    if config["model"] != VERSION:
        raise ValueError("wrong execution ledger model")
    risk.validate_config(config["risk_config"])


def identifier(value):
    if not risk.safe_id(value):
        raise ValueError("invalid execution or evidence identity")
    return value


def transition(config, previous, req):
    validate_config(config)
    rc = config["risk_config"]
    if previous == GENESIS:
        intents, evidence, risk_state = {}, [], GENESIS
    else:
        if previous.get("model") != VERSION:
            raise ValueError("invalid previous execution state")
        intents = {k: dict(v) for k, v in previous["intents"].items()}
        evidence = list(previous["evidence_ids"])
        risk_state = previous["risk_state"]
    _, halted = risk.previous_snapshot(rc, risk_state)
    if not isinstance(req, dict):
        raise ValueError("invalid request")
    op = req.get("operation")
    fields = {
        "PREPARE": "operation intent_id symbol side requested_units risk_bps",
        "RECORD_ATTEMPT": "operation intent_id",
        "OBSERVE_SYNTHETIC": "operation intent_id evidence_id outcome order_ticket filled_units",
        "CANCEL_PREPARED": "operation intent_id",
        "RESOLVE_SYNTHETIC": "operation intent_id evidence_id",
        "HALT": "operation",
    }
    if not isinstance(op, str) or op not in fields:
        raise ValueError("unsupported execution operation")
    recon.shape(req, fields[op], "execution request")
    rid = identifier(req["intent_id"]) if op != "HALT" else None
    rr = None
    if op == "PREPARE":
        if halted or rid in intents or len(intents) >= risk.MAX_RESERVATIONS:
            raise ValueError("halted, consumed identity or ledger capacity reached")
        recon.instrument(req)
        recon.units(req["requested_units"])
        rr = {"operation": "RESERVE", "reservation_id": rid,
              "symbol": req["symbol"], "risk_bps": req["risk_bps"]}
        risk_state = risk.transition(rc, risk_state, rr)
        status = ("PREPARED" if risk_state["reservations"][rid]["status"] == "HELD"
                  else "RISK_REJECTED")
        intents[rid] = {"symbol": req["symbol"], "side": req["side"],
                        "requested_units": req["requested_units"], "status": status,
                        "attempt_count": 0, "receipt_count": 0,
                        "order_ticket": None, "filled_units": 0}
        rr = None
    elif op == "HALT":
        rr = {"operation": "HALT"}
    else:
        if rid not in intents:
            raise ValueError("unknown intent")
        row = intents[rid]
        state = row["status"]
        if op == "RECORD_ATTEMPT":
            if halted or state != "PREPARED" or row["attempt_count"]:
                raise ValueError("attempt forbidden or already recorded")
            row.update(status="ATTEMPT_RECORDED", attempt_count=1)
            rr = {"operation": "MARK_UNCERTAIN", "reservation_id": rid}
        elif op == "CANCEL_PREPARED":
            if state != "PREPARED":
                raise ValueError("only an unattempted intent may be canceled")
            row["status"] = "CANCELED_BEFORE_ATTEMPT"
            rr = {"operation": "CANCEL_HELD", "reservation_id": rid}
        else:
            eid = identifier(req["evidence_id"])
            if eid in evidence:
                raise ValueError("evidence identity already consumed")
            if op == "RESOLVE_SYNTHETIC":
                if state not in RESOLVABLE:
                    raise ValueError("intent not awaiting synthetic resolution")
                row["status"] = "RESOLVED_SYNTHETIC"
                rr = {"operation": "RESOLVE_SIMULATED", "reservation_id": rid,
                      "evidence_id": eid}
            else:
                if state not in OBSERVABLE or row["receipt_count"] >= MAX_RECEIPTS:
                    raise ValueError("receipt not allowed in current state")
                outcome, ticket = req["outcome"], req["order_ticket"]
                filled = recon.units(req["filled_units"], 0)
                requested = row["requested_units"]
                if outcome not in ("UNKNOWN", "PLACED", "PARTIAL", "FILLED", "REJECTED", "CANCELED"):
                    raise ValueError("invalid synthetic outcome")
                if not row["filled_units"] <= filled <= requested:
                    raise ValueError("nonmonotonic or excessive cumulative fill")
                if ticket is not None:
                    recon.ticket(ticket)
                    if any(k != rid and v["order_ticket"] == ticket for k, v in intents.items()):
                        raise ValueError("order ticket already associated")
                if row["order_ticket"] is not None and ticket != row["order_ticket"]:
                    raise ValueError("order identity changed or omitted")
                if outcome == "UNKNOWN":
                    if filled != row["filled_units"]:
                        raise ValueError("unknown receipt cannot assert a new fill")
                elif outcome == "REJECTED":
                    if filled != 0 or ticket is not None or row["order_ticket"] is not None:
                        raise ValueError("rejection inconsistent with observed order")
                elif (ticket is None or (outcome == "PLACED" and filled != 0)
                      or (outcome == "PARTIAL" and not 0 < filled < requested)
                      or (outcome == "FILLED" and filled != requested)
                      or (outcome == "CANCELED" and filled == requested)):
                    raise ValueError("inconsistent outcome volume or ticket")
                row.update(status=outcome, order_ticket=ticket, filled_units=filled,
                           receipt_count=row["receipt_count"]+1)
            evidence.append(eid)
    if rr is not None:
        risk_state = risk.transition(rc, risk_state, rr)
    records, halted = risk.previous_snapshot(rc, risk_state)
    if set(records) != set(intents):
        raise ValueError("intent and risk identity mismatch")
    for key, row in intents.items():
        expected = ("HELD" if row["status"] == "PREPARED" else
                    "REJECTED" if row["status"] == "RISK_REJECTED" else
                    "RELEASED" if row["status"] in ("RESOLVED_SYNTHETIC", "CANCELED_BEFORE_ATTEMPT")
                    else "UNCERTAIN")
        if records[key]["status"] != expected:
            raise ValueError("intent and risk state mismatch")
    return {"state": "RESEARCH", "action": "NO_TRADE", "reason": "SIMULATED_"+op,
            "model": VERSION, "scope_id": rc["scope_id"], "halted": halted,
            "intents": intents, "evidence_ids": evidence, "risk_state": risk_state,
            "usage": risk.totals(records), "actual_risk_reserved": False,
            "broker_reconciliation_verified": False, "new_order_authorized": False,
            "resource_acquisition_authorized": False}


def validate_history(events):
    config = events[0]["input"]
    validate_config(config)
    previous = events[0]["output"]
    if previous != GENESIS:
        raise ValueError("invalid execution genesis")
    for event in events[1:]:
        if event["kind"] != "CYCLE" or canonical(transition(config, previous, event["input"])) != canonical(event["output"]):
            raise ValueError("execution semantic replay mismatch")
        previous = event["output"]
    return events


def initialize(db, config, now):
    validate_config(config)
    return Journal(db).initialize(config, now)


def apply(db, event_id, req, now):
    result = Journal(db).transact(event_id, "CYCLE", now, req,
                                  lambda c, p: transition(c, p, req),
                                  validate_history=validate_history)
    return {"model": VERSION, "idempotent": result["idempotent"],
            "recorded_event": result["historical_event"] if result["idempotent"] else result["event"],
            "historical_result_only": True, "new_order_authorized": False,
            "resource_acquisition_authorized": False}


def status(db):
    events = validate_history(Journal(db).history())
    last = events[-1]
    out = last["output"]
    return {"model": VERSION, "checkpoint": {"seq": last["seq"], "event_hash": last["event_hash"]},
            "scope_id": events[0]["input"]["risk_config"]["scope_id"],
            "halted": out.get("halted", False), "intents": out.get("intents", {}),
            "usage": out.get("usage", risk.totals({})), "new_order_authorized": False,
            "resource_acquisition_authorized": False, "actual_risk_reserved": False}


def reconciliation_report(db, raw):
    """Reuse the read-only reconciler against the same atomic checkpoint."""
    if not isinstance(raw, bytes) or not 0 < len(raw) <= recon.MAX_BYTES:
        raise ValueError("invalid snapshot size")
    snapshot = strict_json(raw.decode("utf-8"))
    events = validate_history(Journal(db).history())
    last = events[-1]
    intents = last["output"].get("intents", {})
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("bindings"), list):
        raise ValueError("invalid reconciliation bindings")
    for b in snapshot["bindings"]:
        recon.shape(b, "reservation_id order_ticket side requested_units", "binding")
        row = intents.get(identifier(b["reservation_id"]))
        if (row is None or row["order_ticket"] is None or row["order_ticket"] != b["order_ticket"]
                or row["side"] != b["side"] or row["requested_units"] != b["requested_units"]):
            raise ValueError("binding differs from recorded synthetic intent")
    projected = [{"input": events[0]["input"]["risk_config"]},
                 {**last, "output": last["output"].get("risk_state", GENESIS)}]
    result = recon.reconcile(projected, snapshot)
    # The order/deal history must also agree with the cumulative receipt.
    for finding in result["findings"]:
        observed = finding["opening_deal_units_observed"]
        if observed is not None and observed != intents[finding["reservation_id"]]["filled_units"]:
            finding["flags"] = sorted(set(finding["flags"]) | {"SYNTHETIC_RECEIPT_VOLUME_MISMATCH"})
            finding["status"] = result["status"] = "REVIEW_REQUIRED"
    return dict(result, snapshot_sha256=hashlib.sha256(raw).hexdigest(),
                lifecycle_model=VERSION, state_transition_performed=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    init = sub.add_parser("init")
    init.add_argument("--config", required=True, type=Path)
    event = sub.add_parser("apply")
    event.add_argument("--event-id", required=True)
    event.add_argument("--request", required=True, type=Path)
    rec = sub.add_parser("reconcile")
    rec.add_argument("--snapshot", required=True, type=Path)
    rec.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "init":
            initialize(args.db, risk.read_json(args.config), int(time.time()))
            result = status(args.db)
        elif args.command == "apply":
            result = apply(args.db, args.event_id, risk.read_json(args.request), int(time.time()))
        elif args.command == "reconcile":
            with args.snapshot.open("rb") as handle:
                result = reconciliation_report(args.db, handle.read(recon.MAX_BYTES+1))
            with args.output.open("x", encoding="utf-8") as handle:
                json.dump(result, handle, indent=2, allow_nan=False)
                handle.write("\n")
        else:
            result = status(args.db)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error) as exc:
        parser.exit(2, "GTX lifecycle rehearsal rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

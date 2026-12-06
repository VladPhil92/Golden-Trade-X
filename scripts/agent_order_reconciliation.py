"""Checkpointed, offline order reconciliation for simulated reservations.

Normalized inputs are declarations, not authenticated broker records.
No account access, orders, automatic releases or changes to the ledger.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from collections import defaultdict
from pathlib import Path

try:
    from scripts.agent_memory import Journal, strict_json
    from scripts.agent_risk_reservation import ACTIVE, safe_id, verified_history, previous_snapshot
except ModuleNotFoundError:
    from agent_memory import Journal, strict_json
    from agent_risk_reservation import ACTIVE, safe_id, verified_history, previous_snapshot

VERSION = "OFFLINE_ORDER_RECONCILIATION_V1"
MAX_BYTES = 4*1024*1024
MAX_ROWS = 10000
MAX_UNITS = 10**12
SIDES = ("BUY", "SELL")
ORDER_STATES = ("OPEN", "PARTIAL", "FILLED", "CANCELED", "REJECTED")
ENTRIES = ("IN", "OUT", "INOUT", "OUT_BY")


def shape(obj, fields, label):
    if not isinstance(obj, dict) or set(obj) != set(fields.split()):
        raise ValueError("invalid "+label+" fields")


def ticket(value):
    if (not isinstance(value, str) or not 1 <= len(value) <= 20
            or not value.isascii() or not value.isdigit() or value[0] == "0"
            or int(value) > 2**64-1):
        raise ValueError("invalid ticket or position identifier")
    return value


def units(value, minimum=1):
    if type(value) is not int or not minimum <= value <= MAX_UNITS:
        raise ValueError("invalid volume units")
    return value


def instrument(row):
    if not safe_id(row["symbol"]) or row["symbol"] != row["symbol"].upper():
        raise ValueError("invalid exact research symbol")
    if row["side"] not in SIDES:
        raise ValueError("invalid side")


def index(rows, kind):
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise ValueError("invalid "+kind+" row count")
    result, position_tickets = {}, set()
    for row in rows:
        if kind == "orders":
            shape(row, "ticket symbol side requested_units remaining_units state", kind)
            key = ticket(row["ticket"])
            requested = units(row["requested_units"])
            remaining = units(row["remaining_units"], 0)
            state = row["state"]
            if (state not in ORDER_STATES or remaining > requested
                    or (state in ("OPEN", "REJECTED") and remaining != requested)
                    or (state == "FILLED" and remaining != 0)
                    or (state == "PARTIAL" and not 0 < remaining < requested)):
                raise ValueError("invalid normalized order volume/state")
        elif kind == "deals":
            shape(row, "ticket order_ticket position_id symbol side entry volume_units", kind)
            key = ticket(row["ticket"])
            ticket(row["order_ticket"])
            ticket(row["position_id"])
            units(row["volume_units"])
            if row["entry"] not in ENTRIES:
                raise ValueError("invalid deal entry")
        else:
            shape(row, "identifier ticket symbol side volume_units", kind)
            key = ticket(row["identifier"])
            position_ticket = ticket(row["ticket"])
            if position_ticket in position_tickets:
                raise ValueError("duplicate position ticket")
            position_tickets.add(position_ticket)
            units(row["volume_units"])
        instrument(row)
        if key in result:
            raise ValueError("duplicate "+kind+" identity")
        result[key] = row
    return result


def reconcile(events, snapshot):
    config, last = events[0]["input"], events[-1]
    records, halted = previous_snapshot(config, last["output"])
    checkpoint = {"seq": last["seq"], "event_hash": last["event_hash"]}
    shape(snapshot, "schema scope_id ledger_checkpoint observed_at account_mode source_type "
          "coverage_complete_declared bindings orders deals positions", "snapshot")
    if type(snapshot["schema"]) is not int or snapshot["schema"] != 1:
        raise ValueError("unsupported snapshot schema")
    if snapshot["scope_id"] != config["scope_id"]:
        raise ValueError("scope mismatch")
    declared = snapshot["ledger_checkpoint"]
    shape(declared, "seq event_hash", "checkpoint")
    if type(declared["seq"]) is not int or declared != checkpoint:
        raise ValueError("ledger checkpoint mismatch")
    if type(snapshot["observed_at"]) is not int or snapshot["observed_at"] < last["event_time"]:
        raise ValueError("observation precedes ledger checkpoint")
    if snapshot["account_mode"] != "HEDGING":
        raise ValueError("only normalized hedging observations supported")
    if snapshot["source_type"] not in ("SYNTHETIC", "OPERATOR_NORMALIZED"):
        raise ValueError("unsupported observation source")
    if type(snapshot["coverage_complete_declared"]) is not bool:
        raise ValueError("invalid coverage declaration")
    orders = index(snapshot["orders"], "orders")
    deals = index(snapshot["deals"], "deals")
    positions = index(snapshot["positions"], "positions")
    by_order, by_position = defaultdict(list), defaultdict(list)
    for row in deals.values():
        by_order[row["order_ticket"]].append(row)
        by_position[row["position_id"]].append(row)
    bindings = snapshot["bindings"]
    if not isinstance(bindings, list) or len(bindings) > len(records):
        raise ValueError("invalid binding count")
    mapped, mapped_tickets = {}, set()
    for b in bindings:
        shape(b, "reservation_id order_ticket side requested_units", "binding")
        rid, order = b["reservation_id"], ticket(b["order_ticket"])
        if (not safe_id(rid) or rid not in records or records[rid]["status"] not in ACTIVE
                or rid in mapped or order in mapped_tickets):
            raise ValueError("invalid, inactive or duplicate binding")
        if b["side"] not in SIDES:
            raise ValueError("invalid binding side")
        units(b["requested_units"])
        mapped[rid] = b
        mapped_tickets.add(order)

    findings = []
    linked_deals, linked_positions = set(), set()
    position_claims = defaultdict(set)
    for rid, b in mapped.items():
        for deal in by_order[b["order_ticket"]]:
            if deal["entry"] == "IN":
                position_claims[deal["position_id"]].add(rid)
    for rid, record in sorted(records.items()):
        if record["status"] not in ACTIVE:
            continue
        flags, opened = set(), defaultdict(int)
        binding = mapped.get(rid)
        order = None
        if not snapshot["coverage_complete_declared"]:
            flags.add("COVERAGE_NOT_DECLARED_COMPLETE")
        if binding is None:
            flags.add("NO_EXPLICIT_ORDER_BINDING")
        else:
            order = orders.get(binding["order_ticket"])
            if order is None:
                flags.add("ORDER_NOT_OBSERVED")
            else:
                if order["symbol"] != record["symbol"] or order["side"] != binding["side"]:
                    flags.add("ORDER_IDENTITY_MISMATCH")
                if order["requested_units"] != binding["requested_units"]:
                    flags.add("ORDER_REQUEST_VOLUME_MISMATCH")
                if order["state"] in ("OPEN", "PARTIAL"):
                    flags.add("ORDER_NOT_TERMINAL")
            for deal in by_order[binding["order_ticket"]]:
                linked_deals.add(deal["ticket"])
                if deal["symbol"] != record["symbol"] or deal["side"] != binding["side"]:
                    flags.add("DEAL_IDENTITY_MISMATCH")
                if deal["entry"] != "IN":
                    flags.add("NON_OPENING_DEAL_ON_BOUND_ORDER")
                    continue
                linked_positions.add(deal["position_id"])
                opened[deal["position_id"]] += deal["volume_units"]
            filled = sum(opened.values())
            if filled > binding["requested_units"]:
                flags.add("FILLED_VOLUME_EXCEEDS_REQUEST")
            if order and filled != order["requested_units"]-order["remaining_units"]:
                flags.add("ORDER_DEAL_VOLUME_MISMATCH")
            if not filled:
                flags.add("NO_OPENING_FILL_OBSERVED")
            for pid, opened_units in sorted(opened.items()):
                if len(position_claims[pid]) > 1:
                    flags.add("POSITION_CLAIMED_BY_MULTIPLE_RESERVATIONS")
                if any(d["order_ticket"] != binding["order_ticket"] for d in by_position[pid]):
                    flags.add("POSITION_HISTORY_REQUIRES_RECONCILIATION")
                pos = positions.get(pid)
                if pos is None:
                    flags.add("POSITION_ABSENT_OR_CLOSED_UNKNOWN")
                    continue
                if pos["symbol"] != record["symbol"] or pos["side"] != binding["side"]:
                    flags.add("POSITION_IDENTITY_MISMATCH")
                if pos["volume_units"] != opened_units:
                    flags.add("POSITION_VOLUME_REQUIRES_RECONCILIATION")
        findings.append({"reservation_id": rid, "reservation_status": record["status"],
                         "symbol": record["symbol"], "nominal_risk_bps_retained": record["risk_bps"],
                         "declared_order_ticket": binding["order_ticket"] if binding else None,
                         "observed_order_state": order["state"] if order else None,
                         "opening_deal_units_observed": sum(opened.values()) if binding else None,
                         "opening_position_ids": sorted(opened), "flags": sorted(flags),
                         "status": "REVIEW_REQUIRED" if flags else "OBSERVED_FIELDS_CONSISTENT"})
    unmatched = {"orders": sorted(set(orders)-mapped_tickets),
                 "deals": sorted(set(deals)-linked_deals),
                 "positions": sorted(set(positions)-linked_positions)}
    review = (not snapshot["coverage_complete_declared"] or
              any(f["flags"] for f in findings) or any(unmatched.values()))
    return {"schema": 1, "model": VERSION, "scope_id": config["scope_id"],
            "ledger_checkpoint": checkpoint, "observed_at_declared": snapshot["observed_at"],
            "source_type": snapshot["source_type"],
            "coverage_complete_declared": snapshot["coverage_complete_declared"],
            "status": "REVIEW_REQUIRED" if review else
                      "OBSERVED_FIELDS_CONSISTENT" if findings else "NO_ACTIVE_RESERVATIONS",
            "ledger_halted": halted, "findings": findings,
            "unmatched_observation_ids": unmatched,
            "retained_nominal_risk_bps": sum(f["nominal_risk_bps_retained"] for f in findings),
            "source_authentication_verified": False, "account_identity_verified": False,
            "history_completeness_verified": False, "broker_reconciliation_verified": False,
            "actual_risk_reserved": False, "reservation_release_authorized": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False}


def report(db, raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("invalid snapshot size")
    snapshot = strict_json(raw.decode("utf-8"))
    events = verified_history(Journal(db))
    result = reconcile(events, snapshot)
    return dict(result, snapshot_sha256=hashlib.sha256(raw).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("db", "snapshot", "output"):
        parser.add_argument("--"+arg, required=True, type=Path)
    args = parser.parse_args()
    try:
        with args.snapshot.open("rb") as handle:
            raw = handle.read(MAX_BYTES+1)
        result = report(args.db, raw)
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2, allow_nan=False)
            handle.write("\n")
        print(json.dumps({"status": result["status"], "new_order_authorized": False,
                          "reservation_release_authorized": False}, indent=2))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error) as exc:
        parser.exit(2, "GTX reconciliation diagnostic rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

"""Synthetic execution intelligence: sizing arithmetic and fail-closed lifecycle drills."""
from __future__ import annotations

import argparse
import json
import hashlib
from pathlib import Path

from scripts import agent_execution_state as lifecycle
from scripts import agent_risk_reservation as risk
from scripts import agent_order_reconciliation as recon
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import strict_json

MODEL = "GTX_EXECUTION_INTELLIGENCE_V1"
MAX_BYTES = 16384
MAX_AMOUNT = 10**12
DRILLS = ("FULL_FILL", "PARTIAL_FILL", "UNKNOWN_RECEIPT", "REJECTED", "HALT_BEFORE_ATTEMPT")


def integer(value, name, minimum=1, maximum=MAX_AMOUNT):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError("invalid integer: "+name)
    return value


def parse(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("invalid rehearsal input size")
    obj = strict_json(raw.decode("utf-8"))
    recon.shape(obj, "schema source_type account contract intent risk_config", "rehearsal")
    if type(obj["schema"]) is not int or obj["schema"] != 1 or obj["source_type"] != "SYNTHETIC":
        raise ValueError("synthetic rehearsal only")
    account, contract, intent = obj["account"], obj["contract"], obj["intent"]
    recon.shape(account, "equity_cents free_margin_cents", "synthetic account")
    equity = integer(account["equity_cents"], "equity")
    integer(account["free_margin_cents"], "free margin", 0, equity)
    recon.shape(contract, "symbol tick_value_cents_per_unit margin_cents_per_unit "
                "roundtrip_cost_cents_per_unit min_units max_units step_units", "synthetic linear contract")
    for k in ("tick_value_cents_per_unit", "margin_cents_per_unit", "min_units", "max_units", "step_units"):
        integer(contract[k], k)
    integer(contract["roundtrip_cost_cents_per_unit"], "roundtrip cost", 0)
    if not contract["step_units"] <= contract["min_units"] <= contract["max_units"]:
        raise ValueError("inconsistent volume bounds")
    if contract["min_units"] % contract["step_units"] or contract["max_units"] % contract["step_units"]:
        raise ValueError("unaligned volume bounds")
    recon.shape(intent, "intent_id symbol side requested_units entry_ticks stop_ticks adverse_gap_ticks", "intent")
    lifecycle.identifier(intent["intent_id"])
    recon.instrument(intent)
    if intent["symbol"] != contract["symbol"]:
        raise ValueError("contract symbol mismatch")
    units = integer(intent["requested_units"], "requested units")
    if (not contract["min_units"] <= units <= contract["max_units"]
            or units % contract["step_units"]):
        raise ValueError("volume outside synthetic contract grid")
    entry = integer(intent["entry_ticks"], "entry")
    stop = integer(intent["stop_ticks"], "stop")
    integer(intent["adverse_gap_ticks"], "gap", 0)
    if (intent["side"] == "BUY" and stop >= entry) or (intent["side"] == "SELL" and stop <= entry):
        raise ValueError("stop on wrong side")
    risk.validate_config(obj["risk_config"])
    return obj


def ceildiv(n, d):
    return (n+d-1)//d


def sizing(obj):
    account, contract, intent = obj["account"], obj["contract"], obj["intent"]
    limits = obj["risk_config"]["limits"]
    per_unit = ((abs(intent["entry_ticks"]-intent["stop_ticks"])+intent["adverse_gap_ticks"])
                *contract["tick_value_cents_per_unit"]+contract["roundtrip_cost_cents_per_unit"])
    margin_per = contract["margin_cents_per_unit"]
    cap = limits["risk_per_position_bps"]
    step = contract["step_units"]
    # Integer-only arithmetic; nominal loss includes declared gap and round-trip costs.
    risk_units = account["equity_cents"]*cap//(10000*per_unit)
    margin_units = account["free_margin_cents"]//margin_per
    maximum = min(risk_units, margin_units, contract["max_units"])//step*step
    if maximum < contract["min_units"]:
        maximum = 0
    requested = intent["requested_units"]
    loss = requested*per_unit
    nominal_bps = ceildiv(loss*10000, account["equity_cents"])
    margin = requested*margin_per
    flags = []
    if nominal_bps > cap:
        flags.append("SYNTHETIC_POSITION_RISK_EXCEEDED")
    if margin > account["free_margin_cents"]:
        flags.append("SYNTHETIC_FREE_MARGIN_EXCEEDED")
    return {"requested_units": requested, "loss_cents_under_declared_gap": loss,
            "nominal_risk_bps_rounded_up": nominal_bps,
            "standalone_margin_cents": margin, "max_grid_units_under_declared_model": maximum,
            "flags": flags, "status": "REHEARSAL_INPUT_ACCEPTED" if not flags else "REHEARSAL_INPUT_REJECTED",
            "actual_margin_verified": False, "actual_risk_reserved": False,
            "sizing_recommendation": None}


def reconciliation(config, state, intent, name):
    """Construct deliberately synthetic records and reconcile without a database."""
    rid = intent["intent_id"]
    row = state["intents"][rid]
    checkpoint = {"seq": 1, "event_hash": scenario.sha(state)}
    snapshot = {"schema": 1, "scope_id": config["risk_config"]["scope_id"],
                "ledger_checkpoint": checkpoint, "observed_at": 1, "account_mode": "HEDGING",
                "source_type": "SYNTHETIC", "coverage_complete_declared": True,
                "bindings": [], "orders": [], "deals": [], "positions": []}
    filled = row["filled_units"]
    ticket = row["order_ticket"]
    if ticket is not None:
        snapshot["bindings"].append({"reservation_id": rid, "order_ticket": ticket,
                                    "side": row["side"], "requested_units": row["requested_units"]})
        snapshot["orders"].append({"ticket": ticket, "symbol": row["symbol"], "side": row["side"],
                                   "requested_units": row["requested_units"],
                                   "remaining_units": row["requested_units"]-filled,
                                   "state": "FILLED" if name == "FULL_FILL" else "PARTIAL"})
        if filled:
            snapshot["deals"].append({"ticket": "201", "order_ticket": ticket, "position_id": "301",
                                      "symbol": row["symbol"], "side": row["side"], "entry": "IN",
                                      "volume_units": filled})
            snapshot["positions"].append({"identifier": "301", "ticket": "401",
                                          "symbol": row["symbol"], "side": row["side"],
                                          "volume_units": filled})
    projected = [{"input": config["risk_config"]},
                 {"seq": checkpoint["seq"], "event_hash": checkpoint["event_hash"],
                  "event_time": 1, "output": state["risk_state"]}]
    return recon.reconcile(projected, snapshot)


def drill(obj, sizing_report, name):
    if name not in DRILLS:
        raise ValueError("unsupported drill")
    config = {"model": lifecycle.VERSION, "risk_config": obj["risk_config"]}
    intent = obj["intent"]
    rid = intent["intent_id"]
    state = lifecycle.GENESIS
    trace = []

    def apply(operation, **fields):
        nonlocal state
        req = {"operation": operation, **fields}
        state = lifecycle.transition(config, state, req)
        trace.append({"request": req, "state_sha256": scenario.sha(state),
                      "status": state["intents"].get(rid, {}).get("status"),
                      "halted": state["halted"], "reserved_bps": state["usage"]["reserved_bps"]})

    apply("PREPARE", intent_id=rid, symbol=intent["symbol"], side=intent["side"],
          requested_units=intent["requested_units"], risk_bps=sizing_report["nominal_risk_bps_rounded_up"])
    if state["intents"][rid]["status"] != "PREPARED":
        raise ValueError("unexpected nominal reservation rejection")
    if name == "HALT_BEFORE_ATTEMPT":
        apply("HALT")
        apply("CANCEL_PREPARED", intent_id=rid)
    else:
        apply("RECORD_ATTEMPT", intent_id=rid)
        amount = intent["requested_units"]
        step = obj["contract"]["step_units"]
        if name == "PARTIAL_FILL" and amount == step:
            return {"drill": name, "status": "NOT_APPLICABLE_SINGLE_STEP_VOLUME",
                    "trace": [], "reconciliation": None}
        filled = amount if name == "FULL_FILL" else (amount//step//2)*step if name == "PARTIAL_FILL" else 0
        outcome = {"FULL_FILL": "FILLED", "PARTIAL_FILL": "PARTIAL",
                   "UNKNOWN_RECEIPT": "UNKNOWN", "REJECTED": "REJECTED"}[name]
        apply("OBSERVE_SYNTHETIC", intent_id=rid, evidence_id="receipt-"+name,
              outcome=outcome, order_ticket="101" if filled else None, filled_units=filled)
        apply("HALT")
    reconciled = reconciliation(config, state, intent, name)
    return {"drill": name, "status": "SYNTHETIC_DRILL_COMPLETE", "trace": trace,
            "final_intent": state["intents"][rid], "halted": state["halted"],
            "retained_nominal_bps": state["usage"]["reserved_bps"],
            "reconciliation": reconciled, "retry_authorized": False,
            "actual_order_sent": False, "actual_risk_reserved": False}


def report(raw):
    obj = parse(raw)
    sized = sizing(obj)
    drills = [drill(obj, sized, name) for name in DRILLS] if not sized["flags"] else []
    result = {"schema": 1, "model": MODEL, "source_type": "SYNTHETIC",
              "request_sha256": hashlib.sha256(raw).hexdigest(),
              "status": "SYNTHETIC_DRILLS_COMPLETE" if drills else "SYNTHETIC_INPUT_REJECTED",
              "sizing": sized, "drills": drills, "broker_access_authorized": False,
              "actual_order_sent": False, "new_order_authorized": False,
              "resource_acquisition_authorized": False, "strategy_promotion_authorized": False,
              "actual_margin_verified": False, "actual_risk_reserved": False,
              "broker_reconciliation_verified": False, "actual_account_pnl": None,
              "execution_authorized": False, "journal_mutation_authorized": False,
              "profitability_verified": False,
              "limitations": ["Declared linear synthetic contract; no broker lot/tick conversion or live quotes.",
                              "Independent drills start from empty simulated risk state, not concurrent account exposure.",
                              "Declared gap/cost are not maximum possible loss; margin is standalone fixed arithmetic.",
                              "Synthetic receipt reconciliation cannot release attempted risk or authorize retry."]}
    result["report_sha256"] = scenario.sha(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        with args.request.open("rb") as stream:
            raw = stream.read(MAX_BYTES+1)
        result = report(raw)
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        with args.output.open("xb") as stream:
            stream.write(scenario.encoded(result)+b"\n")
        print(json.dumps({"model": MODEL, "status": result["status"], "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, OverflowError, RecursionError) as exc:
        parser.exit(2, "Execution rehearsal rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

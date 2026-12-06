"""Static, offline GTX intelligence coordination; no trading or dynamic dispatch."""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from pathlib import Path

from scripts import agent_capability_registry as registry
from scripts import agent_capability_contracts as contracts
from scripts import agent_evidence_gateway as gateway
from scripts import agent_dynamic_world as dynamic
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_cognition import MarketFact, PayoffScenario, ResearchCandidate, rank_candidates

MODEL = "GTX_INTELLIGENCE_ORCHESTRATOR_V1"
MAX_ASSUMPTIONS_BYTES = 32 * 1024
MAX_CANDIDATES = 16
MAX_SCENARIOS = 8
MAX_OUTPUT_BYTES = 4 * 1024 * 1024
AUTHORITY = ("module_execution_authorized", "new_order_authorized", "broker_access_authorized",
             "journal_mutation_authorized", "strategy_promotion_authorized", "resource_acquisition_authorized")
FIELDS = {"id", "symbol", "strategy", "direction", "scenarios", "cost_r", "uncertainty_r", "tail_r"}


def encoded(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def number(value, lower, upper):
    if type(value) not in (int, float) or not lower <= value <= upper:
        raise ValueError("assumption numeric value out of bounds")
    return float(value)


def identifier(value):
    if not isinstance(value, str) or not contracts.IDENT.fullmatch(value):
        raise ValueError("invalid assumption identifier")
    return value


def assumptions(raw, symbols):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_ASSUMPTIONS_BYTES:
        raise ValueError("assumptions byte budget exceeded")
    obj = contracts.parse(raw)
    if (not isinstance(obj, dict) or set(obj) != {"schema", "candidates"}
            or type(obj["schema"]) is not int or obj["schema"] != 1):
        raise ValueError("invalid assumption contract")
    rows = obj["candidates"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_CANDIDATES:
        raise ValueError("invalid candidate count")
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != FIELDS:
            raise ValueError("invalid candidate fields")
        key = identifier(row["id"])
        identifier(row["strategy"])
        if key in seen:
            raise ValueError("duplicate candidate id")
        seen.add(key)
        if row["symbol"] not in symbols:
            raise ValueError("candidate symbol outside pinned evidence")
        if type(row["direction"]) is not int or row["direction"] not in (-1, 1):
            raise ValueError("invalid candidate direction")
        for field in ("cost_r", "uncertainty_r", "tail_r"):
            number(row[field], 0, 100)
        scenarios = row["scenarios"]
        if not isinstance(scenarios, list) or not 2 <= len(scenarios) <= MAX_SCENARIOS:
            raise ValueError("invalid scenario count")
        seen_scenarios = set()
        for item in scenarios:
            if not isinstance(item, dict) or set(item) != {"id", "probability", "gross_r"}:
                raise ValueError("invalid scenario fields")
            sid = identifier(item["id"])
            if sid in seen_scenarios:
                raise ValueError("duplicate scenario id")
            seen_scenarios.add(sid)
            number(item["probability"], 0, 1)
            number(item["gross_r"], -100, 100)
        if abs(sum(item["probability"] for item in scenarios)-1) > 1e-9:
            raise ValueError("scenario probabilities do not sum to one")
    return rows


def require_denied(report):
    if any(report.get(key) is not False for key in AUTHORITY):
        raise ValueError("unexpected component authority")


def perception(evidence):
    world = evidence["world_model"]
    if world["status"] != "DESCRIPTIVE_ONLY" or world["rejected"]:
        raise ValueError("unexpected world evidence status")
    gateway.require_no_authority(world)
    return {"status": "DESCRIPTIVE_ONLY", "evidence_sha256": evidence["evidence_sha256"],
            "symbols": world["symbols"], "context": world["context"],
            "correlations": world["correlations"], "calibration_verified": False,
            "new_order_authorized": False}


def cognition(evidence, rows):
    now = evidence["decision_at_utc"]
    by_symbol = {s["symbol"]: s for s in evidence["world_model"]["symbols"]}
    # One closed price fact per symbol. The archive time is a conservative
    # receipt time; use a fixed causal expiry bounded by the next M15 close.
    groups = []
    for symbol in sorted({r["symbol"] for r in rows}):
        frame = by_symbol[symbol]["frames"]["M15"]
        expiry = min(frame["last_closed_at"] + 900,
                     evidence["observed_at_utc"] + gateway.MAX_ARCHIVE_AGE + 1)
        fact = MarketFact("m15_close", frame["source"], symbol, frame["last_closed_at"],
                          evidence["archived_at_utc"], expiry, frame["latest_close"], "quote_price")
        candidates = [
            ResearchCandidate(row["id"], row["strategy"], symbol, row["direction"], now, expiry,
                              evidence["evidence_sha256"], (fact.fact_id,),
                              tuple(PayoffScenario(s["id"], s["probability"], s["gross_r"])
                                    for s in row["scenarios"]),
                              row["cost_r"], row["uncertainty_r"], row["tail_r"])
            for row in rows if row["symbol"] == symbol
        ]
        results = rank_candidates(candidates, [fact], now)
        if any(r["new_order_authorized"] is not False or r["calibration_verified"] is not False
               or r["evidence_id"] != evidence["evidence_sha256"] or r["symbol"] != symbol
               for r in results):
            raise ValueError("unexpected cognition result")
        groups.append({"symbol": symbol, "ranked_assumptions": results,
                       "no_trade_reference_utility_r": 0.0,
                       "selected_strategy": None})
    return {"status": "SUPPLIED_ASSUMPTIONS_ONLY", "evidence_sha256": evidence["evidence_sha256"],
            "groups": groups, "calibration_verified": False, "new_order_authorized": False,
            "limitations": ["Scenario probabilities and payoffs are operator assumptions, not learned predictions.",
                            "Ranking is within each symbol; no order or strategy selection."]}


def run(db, request_raw, assumptions_raw=None, *, dynamic_world=False, scenarios=False):
    if type(dynamic_world) is not bool or type(scenarios) is not bool:
        raise ValueError("explicit research switches required")
    dynamic_world = dynamic_world or scenarios
    root = registry.ROOT
    catalog_raw = registry.read_config(root / registry.REGISTRY_PATH)
    policy_raw = registry.read_config(root / registry.PERMISSIONS_PATH)
    req = gateway.request(request_raw)
    rows = None if assumptions_raw is None else assumptions(assumptions_raw, req["symbols"])
    targets = ["perception"] if rows is None else ["cognition"]
    expected = ["perception"] if rows is None else ["perception", "cognition"]
    if dynamic_world:
        targets.append("dynamic_world")
        expected.append("dynamic_world")
    if scenarios:
        targets.append("scenario_intelligence")
        expected.append("scenario_intelligence")
    plan = registry.report(root, catalog_raw, policy_raw, targets)
    require_denied(plan)
    if (plan["plan"]["status"] != "METADATA_PLAN_AVAILABLE"
            or plan["plan"]["prerequisite_order"] != expected):
        raise ValueError("static workflow not permitted by registry")
    inventory = plan["inventory"]["capabilities"]
    stage_keys = [*expected, "evidence_gateway", "intelligence_orchestrator"]
    if any(not inventory[key]["inventory_ready"] for key in stage_keys):
        raise ValueError("static adapter source inventory not ready")
    fingerprints = {key: inventory[key]["modules"] for key in stage_keys}
    if dynamic_world:
        evidence, bundle = gateway.build_with_perception(db, request_raw)
    else:
        evidence = gateway.build(db, request_raw)
    require_denied(evidence)
    if evidence["status"] != "PINNED_MARKET_EVIDENCE_AVAILABLE":
        raise ValueError("gateway evidence unavailable")
    stages = [{"stage": "perception", "result": perception(evidence)}]
    if rows is not None:
        stages.append({"stage": "cognition", "result": cognition(evidence, rows)})
    if dynamic_world:
        state = dynamic.from_verified_bundle(evidence, bundle)
        if (state["status"] != "DESCRIPTIVE_ONLY"
                or state["evidence_sha256"] != evidence["evidence_sha256"]):
            raise ValueError("unexpected dynamic world result")
        gateway.require_no_authority(state)
        stages.append({"stage": "dynamic_world", "result": state})
    if scenarios:
        hypotheses = scenario.from_dynamic_state(evidence, state)
        if (hypotheses["status"] != "UNWEIGHTED_SCENARIOS_ONLY"
                or hypotheses["evidence_sha256"] != evidence["evidence_sha256"]
                or hypotheses["probabilities"] is not None):
            raise ValueError("unexpected scenario result")
        gateway.require_no_authority(hypotheses)
        stages.append({"stage": "scenario_intelligence", "result": hypotheses})
    # All adapters are fixed call sites; no imported names are supplied by JSON.
    trace = [{"stage": s["stage"], "result_sha256": sha(encoded(s["result"]))} for s in stages]
    result = {"schema": 1, "model": MODEL, "status": "OFFLINE_RESEARCH_CYCLE_COMPLETE",
              "checkpoint": evidence["checkpoint"], "decision_at_utc": evidence["decision_at_utc"],
              "input_hashes": {"request": sha(request_raw),
                               "assumptions": None if assumptions_raw is None else sha(assumptions_raw),
                               **plan["input_hashes"]},
              "metadata_plan": plan["plan"], "source_fingerprints": fingerprints,
              "evidence": evidence, "stages": stages, "trace": trace,
              "research_adapter_calls_completed": len(stages),
              "calibration_verified": False, "profitability_verified": False, "official_oos": False,
              "strategy_selected": None, "live_state_verified": False,
              **dict.fromkeys(AUTHORITY, False),
              "limitations": ["Historical read-only cycle, not a live scheduler or general task runner.",
                              "Fixed adapter calls are not module dispatch permissions.",
                              "No learned probabilities, broker execution, actual P&L or strategy promotion."]}
    body = encoded(result)
    if len(body) > MAX_OUTPUT_BYTES:
        raise ValueError("orchestrator report exceeds byte budget")
    result["cycle_sha256"] = sha(body)
    return result


def read(path, limit):
    with path.open("rb") as stream:
        return stream.read(limit + 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--assumptions", type=Path)
    parser.add_argument("--dynamic-world", action="store_true")
    parser.add_argument("--scenarios", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        raw = read(args.request, gateway.MAX_REQUEST_BYTES)
        supplied = None if args.assumptions is None else read(args.assumptions, MAX_ASSUMPTIONS_BYTES)
        result = run(args.db, raw, supplied, dynamic_world=args.dynamic_world, scenarios=args.scenarios)
        with args.output.open("xb") as stream:
            stream.write(encoded(result) + b"\n")
        print(json.dumps({"model": MODEL, "status": result["status"],
                          "cycle_sha256": result["cycle_sha256"], "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Research orchestration rejected: " + str(exc) + "\n")


if __name__ == "__main__":
    main()

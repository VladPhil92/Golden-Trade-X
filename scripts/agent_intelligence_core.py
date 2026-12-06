"""Unified local research evidence. No orders, network, process control or model promotion."""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
from pathlib import Path

try:
    from scripts.agent_memory import Journal
    from scripts import agent_command_center as dashboard
    from scripts import agent_operational_supervisor as operations
    from scripts import agent_system_health as health
    from scripts import agent_performance_intelligence as performance
    from scripts import agent_financial_reporting as finance
    from scripts import agent_conversational_query as conversation
    from scripts import agent_evidence_explanations as explanations
    from scripts.agent_portfolio_risk import read
except ModuleNotFoundError:
    from agent_memory import Journal
    import agent_command_center as dashboard
    import agent_operational_supervisor as operations
    import agent_system_health as health
    import agent_performance_intelligence as performance
    import agent_financial_reporting as finance
    import agent_conversational_query as conversation
    import agent_evidence_explanations as explanations
    from agent_portfolio_risk import read

MODEL = "PINNED_INTELLIGENCE_CORE_V1"
ERRORS = (ValueError, TypeError, KeyError, AttributeError, OSError, sqlite3.Error, OverflowError)
TOPICS = {"operaciones": "operations", "rendimiento": "performance",
          "simulacion financiera": "finance", "integracion": "overview"}


def deny_authority(result):
    for key in ("new_order_authorized", "resource_acquisition_authorized"):
        if result.get(key) is not False:
            raise ValueError("unexpected component authorization")


def component(call, cp, field):
    try:
        result = call()
        deny_authority(result)
        if result.get(field) != cp:
            return {"status": "CHECKPOINT_MISMATCH", "report": None}
        return {"status": "AVAILABLE", "report": result}
    except ERRORS:
        return {"status": "UNVERIFIED", "report": None}


def finance_component(inputs):
    if inputs is None:
        return {"status": "NOT_PROVIDED", "report": None, "linked_to_journal_checkpoint": False}
    try:
        if len(inputs) != 6:
            raise ValueError("six original financial inputs required")
        r = finance.report(*inputs)
        deny_authority(r)
        if r["scope"] != "EXPLORATORY_SIMULATION_ONLY" or r["actual_account_pnl"] is not None:
            raise ValueError("unexpected financial evidence scope")
        # Preserve the independent provenance and summary, without duplicating
        # potentially large sampled paths and closed-balance timelines.
        summary = {k: v for k, v in r.items() if k not in (
            "admitted_closed_results", "sampled_liquidation")}
        summary["admitted_closed_results"] = {
            k: v for k, v in r["admitted_closed_results"].items() if k != "closed_balance_curve"}
        summary["sampled_liquidation"] = {
            k: v for k, v in r["sampled_liquidation"].items() if k != "samples"}
        return {"status": "AVAILABLE", "report": summary, "linked_to_journal_checkpoint": False}
    except ERRORS:
        return {"status": "UNVERIFIED", "report": None, "linked_to_journal_checkpoint": False}


def assemble(events, now, *, host, bundle=None, financial_inputs=None):
    if type(now) is not int or now <= 0:
        raise ValueError("invalid integration timestamp")
    cp = None
    if events and events[-1]["event_time"] <= now:
        cp = {"seq": events[-1]["seq"], "event_hash": events[-1]["event_hash"]}
    op = operations.from_verified_events(events if cp else None, now, host=host, bundle=bundle)
    deny_authority(op)
    # A domain-invalid research journal is not a basis for other modules.
    verified = cp is not None and op["checkpoint"] == cp
    if verified:
        market = component(lambda: dashboard.dashboard_from_verified_events(events, now), cp, "checkpoint")
        perf = component(lambda: performance.from_verified_events(events, now), cp, "journal_checkpoint")
    else:
        market = perf = {"status": "UNVERIFIED", "report": None}
    financial = finance_component(financial_inputs)
    flags = ["OPERATIONS:"+f for f in op["review_flags"]]
    for name, item in (("MARKET", market), ("PERFORMANCE", perf), ("FINANCE", financial)):
        if item["status"] != "AVAILABLE":
            flags.append(name+":"+item["status"])
    if financial["status"] == "AVAILABLE":
        flags.extend("FINANCE:"+f for f in financial["report"]["review_flags"])
    if perf["status"] == "AVAILABLE":
        groups = perf["report"]["directional"]["segments"]
        if not groups or any(not g["overall"]["meets_descriptive_sample_floor"] for g in groups):
            flags.append("PERFORMANCE:INSUFFICIENT_DESCRIPTIVE_SAMPLE")
    consistent = verified and op["snapshot_consistency_verified"] and all(
        item["status"] == "AVAILABLE" for item in (market, perf))
    critical = (op["status"] == "STOP_AND_REVIEW" or not consistent
                or financial["status"] == "UNVERIFIED")
    state = "STOP_AND_REVIEW" if critical else "REVIEW_REQUIRED" if flags else "OBSERVED_CHECKS_CONSISTENT"
    return {"schema": 1, "model": MODEL, "observed_at_utc": now,
            "research_checkpoint": cp if verified else None, "status": state,
            "review_flags": sorted(set(flags)),
            "research_snapshot_consistent": consistent,
            "operations": op, "market_memory": market, "performance": perf, "finance": financial,
            "actual_account_pnl": None, "actual_account_equity": None,
            "live_connection_verified": False, "profitability_verified": False,
            "source_authentication_verified": False, "calibration_verified": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False,
            "automatic_recovery_authorized": False, "automatic_shutdown_authorized": False,
            "strategy_promotion_authorized": False,
            "limitations": ["One verified research snapshot; host and backup observations are separate.",
                            "Financial replay is independent of journal evidence.",
                            "Advisory status only; no execution or automatic recovery.",
                            "No proof of live connectivity, profitability or statistical significance."]}


def answer(report, question, *, events=None, event_id=None, symbol=None):
    normalized = conversation.normalize(question)
    topic = TOPICS.get(normalized)
    cp = report["research_checkpoint"]
    result = {"schema": 1, "model": MODEL, "research_checkpoint": cp,
              "status": "ANSWERED_FROM_REPORT", "evidence": None,
              "new_order_authorized": False, "resource_acquisition_authorized": False,
              "profitability_verified": False}
    if topic:
        if event_id is not None or symbol is not None:
            raise ValueError("integrated topic does not accept event or symbol filter")
        if topic == "overview":
            result.update(answer="Estado del diagnóstico integrado; no es autorización operativa.",
                          evidence={k: report[k] for k in ("status", "review_flags",
                                                           "research_snapshot_consistent")})
        elif topic == "operations":
            result.update(answer="Diagnóstico de salud e incidencias; no confirma conexión en vivo.",
                          evidence={k: report["operations"][k] for k in (
                              "status", "review_flags", "checkpoint", "operator_guidance", "backup")})
        else:
            item = report[topic]
            result.update(status="ANSWERED_FROM_REPORT" if item["status"] == "AVAILABLE"
                          else "INSUFFICIENT_EVIDENCE",
                          answer=("Simulación independiente, no ganancias reales." if topic == "finance"
                                  else "Evidencia direccional descriptiva; no prueba rentabilidad."),
                          evidence=item)
        return result
    market = report["market_memory"]
    if cp is None or market["status"] != "AVAILABLE":
        return dict(result, status="INSUFFICIENT_EVIDENCE", answer="Memoria de investigación no verificada.")
    intent = conversation.route(question)
    if intent == "explain":
        if event_id is None or symbol is None or not events:
            raise ValueError("explicit event and symbol required")
        if cp != {"seq": events[-1]["seq"], "event_hash": events[-1]["event_hash"]}:
            raise ValueError("explanation checkpoint mismatch")
        symbol = conversation.checked_symbol(symbol)
        value = explanations.explain_from_verified_events(events, event_id, symbol, report["observed_at_utc"])
        deny_authority(value)
        if value["research_checkpoint"] != cp:
            raise ValueError("explanation checkpoint mismatch")
        return dict(result, status=value["status"], answer=value["answer"], evidence=value)
    if event_id is not None:
        raise ValueError("event id is supported only for explanation")
    value = conversation.answer(market["report"], question, symbol)
    deny_authority(value)
    if value["research_checkpoint"] != cp:
        raise ValueError("conversation checkpoint mismatch")
    return value


def build(db, now, *, host, bundle=None, financial_inputs=None, question=None,
          event_id=None, symbol=None):
    try:
        events = Journal(db).history()
    except ERRORS:
        events = None
    result = assemble(events, now, host=host, bundle=bundle, financial_inputs=financial_inputs)
    if question is not None:
        result["query"] = answer(result, question, events=events, event_id=event_id, symbol=symbol)
    elif event_id is not None or symbol is not None:
        raise ValueError("question required for event or symbol filter")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--pid", type=int)
    parser.add_argument("--backup-bundle", type=Path)
    parser.add_argument("--question")
    parser.add_argument("--event-id")
    parser.add_argument("--symbol")
    for name in finance.INPUT_NAMES:
        parser.add_argument("--financial-"+name, type=Path)
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        paths = [getattr(args, "financial_"+name) for name in finance.INPUT_NAMES]
        if any(paths) and not all(paths):
            raise ValueError("all six financial inputs required together")
        inputs = tuple(read(p) for p in paths) if all(paths) else None
        host = health.probe(args.db, args.pid)
        result = build(args.db, int(time.time()), host=host, bundle=args.backup_bundle,
                       financial_inputs=inputs, question=args.question,
                       event_id=args.event_id, symbol=args.symbol)
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2, allow_nan=False)
            f.write("\n")
        print(json.dumps({"model": MODEL, "status": result["status"],
                          "checkpoint": result["research_checkpoint"],
                          "review_flags": result["review_flags"],
                          "new_order_authorized": False}, indent=2))
    except ERRORS as exc:
        parser.exit(2, "Intelligence integration rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

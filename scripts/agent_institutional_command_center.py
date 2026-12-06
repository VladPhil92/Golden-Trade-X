"""Institutional read-only report over explicit local GTX research inputs."""
from __future__ import annotations

import argparse
import html
import json
import sqlite3
from pathlib import Path

from scripts import agent_adversarial_intelligence as adv
from scripts import agent_capability_registry as registry
from scripts import agent_decision_intelligence as decision
from scripts import agent_evidence_gateway as gateway
from scripts import agent_execution_intelligence as execution
from scripts import agent_experience_learning as experience
from scripts import agent_intelligence_orchestrator as orchestrator
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_intelligence as scenario
from scripts import agent_strategy_selection as selection
from scripts.agent_memory import Journal

MODEL = "GTX_INSTITUTIONAL_COMMAND_CENTER_V1"
MAX_OUTPUT = 8 * 1024 * 1024
REPLAY_NAMES = ("plan", "observations", "ticks", "policy", "provenance")
DENIED = (*decision.DENIED, "broker_access_authorized", "journal_mutation_authorized",
          "execution_authorized", "actual_risk_reserved", "actual_margin_verified",
          "broker_reconciliation_verified", "live_state_verified", "module_execution_authorized")


def absent():
    return {"status": "NOT_PROVIDED", "scope": None, "report": None}


def section(scope, report, **fields):
    return {"status": report["status"], "scope": scope, "report": report, **fields}


def denied(report):
    gateway.require_no_authority(report)
    for key in DENIED:
        if key in report and report[key] is not False:
            raise ValueError("unexpected component authority: "+key)


def digest_matches(report, key):
    value = dict(report)
    expected = value.pop(key)
    if scenario.sha(value) != expected:
        raise ValueError("component digest mismatch: "+key)
    return expected


def economic_summary(base, stress):
    review = decision.evaluate_review(base, stress)
    for report in (base, stress, review):
        denied(report)
    base_hash = digest_matches(base, "report_sha256")
    stress_hash = digest_matches(stress, "report_sha256")
    if base["report_sha256"] != stress["selection_report_sha256"]:
        raise ValueError("selection/adversarial binding mismatch")
    diagnostics = stress["diagnostics"]
    stress_summary = None
    if diagnostics is not None:
        stress_summary = {"review_flags": diagnostics["review_flags"],
                          "execution_stress": diagnostics["execution_stress"],
                          "retrospective_class_shift": diagnostics["retrospective_class_shift"],
                          "ambiguity_observation_count": len(diagnostics["probability_ambiguity"])}
    return {
        "probability": section("HISTORICAL_CHRONOLOGICAL_HOLDOUT", base["probability_holdout"],
                               frozen_model_sha256=base["frozen_probability_model"]["model_sha256"],
                               synthetic_source=base["synthetic_source"]),
        "strategy": section("MATCHED_HISTORICAL_REPLAY", {
            "status": base["status"], "report_sha256": base_hash, "source": base["source"],
            "training_match": base["training_match"], "holdout_match": base["holdout_match"],
            "holdout_sample": base["holdout_sample"], "holdout_metrics": base["holdout_metrics"],
            "synthetic_source": base["synthetic_source"],
            "input_hashes": base["input_hashes"], "plan": base["plan"]}),
        "adversarial": section("COUNTERFACTUAL_STRESS", {
            "status": stress["status"], "report_sha256": stress_hash, "diagnostics": stress_summary},
                              synthetic_source=base["synthetic_source"]),
        "decision": section("DESCRIPTIVE_REVIEW_ONLY", review,
                            selection_report_sha256=base_hash, adversarial_report_sha256=stress_hash,
                            synthetic_source=base["synthetic_source"])
    }


def build(db=None, *, market_raw=None, replay_inputs=None, monitor_pin=None, execution_raw=None):
    if (market_raw is not None or replay_inputs is not None) and db is None:
        raise ValueError("stable research journal copy required")
    if monitor_pin is not None and replay_inputs is None:
        raise ValueError("monitor requires original replay inputs")
    if replay_inputs is not None and len(replay_inputs) != len(REPLAY_NAMES):
        raise ValueError("all five original replay inputs required")
    if market_raw is not None:
        market_req = gateway.request(market_raw)
    else:
        market_req = None
    root = registry.ROOT
    inv = registry.report(root, registry.read_config(root / registry.REGISTRY_PATH),
                          registry.read_config(root / registry.PERMISSIONS_PATH))
    denied(inv)
    inventory = inv["inventory"]
    if inventory["uncatalogued_modules"] or inventory["missing_registered_modules"]:
        raise ValueError("capability catalog mismatch")
    sections = {key: absent() for key in ("market", "probability", "strategy", "adversarial",
                                         "decision", "learning", "execution")}
    if market_req is not None:
        market = orchestrator.run(db, market_raw, scenarios=True)
        denied(market)
        if market["checkpoint"] != market_req["checkpoint"]:
            raise ValueError("market checkpoint mismatch")
        digest_matches(market, "cycle_sha256")
        sections["market"] = section("PINNED_HISTORICAL_MARKET", market)
    if replay_inputs is not None:
        if not isinstance(replay_inputs[0], bytes) or not 0 < len(replay_inputs[0]) <= 16384:
            raise ValueError("selection plan byte budget exceeded")
        plan = selection.parse_plan(replay_inputs[0])
        pin = plan["evaluation_checkpoint"] if monitor_pin is None else monitor_pin
        if (not isinstance(pin, dict) or set(pin) != {"seq", "event_hash"}
                or type(pin["seq"]) is not int or not 1 <= pin["seq"] <= gateway.MAX_PREFIX_EVENTS
                or not isinstance(pin["event_hash"], str) or not gateway.HASH.fullmatch(pin["event_hash"])):
            raise ValueError("invalid evaluation checkpoint")
        events = Journal(db).history((pin["seq"], pin["event_hash"]))[:pin["seq"]]
        if monitor_pin is None:
            stress, base = adv.report_with_selection(events, *replay_inputs)
        else:
            learning, base, stress = experience.report_with_evidence(
                events, replay_inputs[0], monitor_pin, *replay_inputs[1:])
            denied(learning)
            digest_matches(learning, "experience_report_sha256")
            if (learning["selection_report_sha256"] != base["report_sha256"]
                    or learning["adversarial_report_sha256"] != stress["report_sha256"]):
                raise ValueError("learning reference binding mismatch")
            sections["learning"] = section("SEPARATE_HISTORICAL_MONITOR_WINDOW", learning,
                                           synthetic_source=base["synthetic_source"])
        sections.update(economic_summary(base, stress))
    if execution_raw is not None:
        rehearsal = execution.report(execution_raw)
        denied(rehearsal)
        digest_matches(rehearsal, "report_sha256")
        sections["execution"] = section("INDEPENDENT_SYNTHETIC_REHEARSAL", rehearsal)
    # Distinct pins and source scopes remain distinct, even when they happen
    # to refer to the same journal. No contemporaneous/live claim.
    flags = [k.upper()+":NOT_PROVIDED" for k,v in sections.items() if v["report"] is None]
    for k in ("probability", "strategy", "decision", "learning"):
        if "INSUFFICIENT" in sections[k]["status"] or "REVIEW_REQUIRED" in sections[k]["status"]:
            flags.append(k.upper()+":"+sections[k]["status"])
    if sections["execution"]["status"] == "SYNTHETIC_INPUT_REJECTED":
        flags.append("EXECUTION:SYNTHETIC_INPUT_REJECTED")
    result = {"schema": 1, "model": MODEL, "status": "OFFLINE_SUPERVISION_ONLY",
              "inventory": inv, "sections": sections, "review_flags": sorted(flags),
              "actual_account_equity": None, "actual_account_pnl": None, "strategy_selected": None,
              "shared_live_snapshot_verified": False, **dict.fromkeys(DENIED, False),
              "limitations": ["Historical market, economic and monitoring checkpoints may differ.",
                              "Execution rehearsal is independently synthetic; it cannot establish broker readiness.",
                              "Inventory is source/package metadata, not a runtime or CI attestation.",
                              "No automatic refresh, execution, promotion, account control or resource acquisition.",
                              "Use stable journal copies and original bounded inputs. No independent source attestation."]}
    result["report_sha256"] = scenario.sha(result)
    if len(scenario.encoded(result)) > MAX_OUTPUT:
        raise ValueError("institutional report exceeds output budget")
    return result


def escape(value):
    return html.escape(str(value), quote=True)


def details(value):
    return "<details><summary>Ver evidencia y trazabilidad</summary><pre>"+escape(
        json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))+"</pre></details>"


def summary_rows(key, report):
    if key == "market":
        state = next(s["result"] for s in report["stages"] if s["stage"] == "dynamic_world")
        hypotheses = next(s["result"] for s in report["stages"] if s["stage"] == "scenario_intelligence")
        rows = [["Checkpoint", report["checkpoint"]["seq"]], ["Decisión UTC epoch", report["decision_at_utc"]]]
        rows.extend([s["symbol"], s["alignment"]["status"]] for s in state["symbols"])
        rows.extend([s["symbol"]+" · hipótesis", s["status"]] for s in hypotheses["symbols"])
        return rows
    if key == "probability":
        scores = report["conditional"] or {}
        return [["Observaciones", report["sample"]["count"]],
                ["Brier multiclase", scores.get("multiclass_brier")],
                ["Log Loss", scores.get("multiclass_log_loss")]]
    if key == "strategy":
        scores = (report["holdout_metrics"] or {}).get("CONDITIONAL_POLICY", {})
        return [["Cobertura histórica", report["holdout_match"]["coverage"]],
                ["Expectativa simulada (R)", scores.get("mean_net_r")],
                ["Drawdown acumulado (R)", scores.get("max_closed_cumulative_drawdown_r")]]
    if key == "adversarial":
        d = report["diagnostics"]
        return [["Alertas", ", ".join(d["review_flags"]) or "Ninguna en pruebas definidas"]] if d else [["Diagnóstico", None]]
    if key == "decision":
        return [["Decisión", report["decision"]],
                ["Criterios por revisar", len(report["review_reasons"])],
                ["Requisitos independientes pendientes", len(report["independent_requirements_outstanding"])]]
    if key == "learning":
        w = report["windows"]
        return [["Ventana posterior", w["status"]], ["Propuestas", len(report["proposals"])],
                ["Candidato promovido", "No"]]
    return [["Riesgo nominal (bps)", report["sizing"]["nominal_risk_bps_rounded_up"]],
            ["Ensayos sintéticos", len(report["drills"])], ["Órdenes reales", "No"]]


def summary_table(rows):
    return "<table><tbody>"+"".join("<tr><th>"+escape(k)+"</th><td>"+
        escape("No disponible" if v is None else format(v, ".4f") if type(v) is float else v)+
        "</td></tr>" for k,v in rows)+"</tbody></table>"


def render(report):
    digest_matches(report, "report_sha256")
    denied(report)
    labels = {"market": "Mercado y escenarios", "probability": "Probabilidades",
              "strategy": "Estrategias y resultados en R", "adversarial": "Estrés adversarial",
              "decision": "Revisión de decisiones", "learning": "Aprendizaje y deterioro",
              "execution": "Ensayo de ejecución sintética"}
    inventory = report["inventory"]["inventory"]
    rows = "".join("<tr><td>"+escape(k)+"</td><td>"+escape(v["mode"])+"</td><td>"+
                   escape("METADATOS DISPONIBLES" if v["inventory_ready"] else "REVISAR")+
                   "</td></tr>" for k,v in sorted(inventory["capabilities"].items()))
    panels = []
    for k, name in labels.items():
        part = report["sections"][k]
        scope = part["scope"] or "No proporcionado"
        body = ("<p>No se aportaron insumos para este módulo.</p>" if part["report"] is None else
                summary_table(summary_rows(k, part["report"]))+details(part["report"]))
        if part.get("synthetic_source") is True or (part["report"] or {}).get("synthetic_source") is True:
            scope += " · fuente sintética declarada"
        panels.append('<section><h2>'+escape(name)+'</h2><p class="status">'+escape(part["status"])+
                      '</p><p class="muted">'+escape(scope)+'</p>'+body+'</section>')
    flags = "".join("<li>"+escape(x)+"</li>" for x in report["review_flags"]) or "<li>Sin alertas de disponibilidad.</li>"
    limitations = "".join("<li>"+escape(x)+"</li>" for x in report["limitations"])
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src &apos;none&apos;; style-src &apos;unsafe-inline&apos;; base-uri &apos;none&apos;; form-action &apos;none&apos;">'
            '<title>Golden Trade X | Institutional Command Center</title>'
            '<style>body{margin:0;background:#f4f4f2;color:#20252b;font:15px/1.55 system-ui,sans-serif}'
            'header{background:#20252b;color:#fff;padding:30px max(24px,calc((100vw - 1100px)/2))}'
            'h1{font-size:28px;margin:0}h2{font-size:17px;margin:0 0 10px}'
            'main{max-width:1100px;margin:auto;padding:24px;display:grid;gap:16px}'
            '.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}'
            'section{background:white;border:1px solid #dcdedb;border-radius:5px;padding:18px;min-width:0}'
            '.status{font-weight:650;overflow-wrap:anywhere;color:#66542d}.muted{color:#5e6872}'
            'pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px;background:#f4f4f2;padding:12px}'
            'table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:8px;border-bottom:1px solid #ddd}'
            'summary{cursor:pointer}code{overflow-wrap:anywhere}</style></head><body>'
            '<header><p>GOLDEN TRADE X / GTX 9.12</p><h1>Institutional Command Center</h1>'
            '<p>Supervisión offline · Sin autorización de ejecución</p></header><main>'
            '<section><h2>Estado de supervisión</h2><p class="status">OFFLINE_SUPERVISION_ONLY</p>'
            '<p>Capital, patrimonio, rentabilidad y P&amp;L reales: no verificados.</p>'
            '<p>Huella del informe: <code>'+escape(report["report_sha256"])+'</code></p>'
            '<ul>'+flags+'</ul></section><div class="grid">'+''.join(panels)+'</div>'
            '<section><h2>Inventario de capacidades</h2><p>'+escape(inventory["registered_module_count"])+
            ' módulos registrados · '+escape(len(inventory["capabilities"]))+' grupos</p>'
            '<table><thead><tr><th>Capacidad</th><th>Modo</th><th>Inventario</th></tr></thead><tbody>'+
            rows+'</tbody></table>'+details(report["inventory"])+'</section>'
            '<section><h2>Restricciones</h2><ul>'+limitations+'</ul>'
            '<p>No se envían órdenes ni se modifica el journal.</p></section></main></body></html>')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path)
    parser.add_argument("--market-request", type=Path)
    parser.add_argument("--monitor-checkpoint", type=Path)
    parser.add_argument("--execution-request", type=Path)
    for key in REPLAY_NAMES:
        parser.add_argument("--"+key, type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        paths = [getattr(args,k) for k in REPLAY_NAMES]
        if any(paths) and not all(paths):
            raise ValueError("all five original replay files required")
        replay_inputs = (orchestrator.read(paths[0], 16384), *(selection.read(p) for p in paths[1:])) if all(paths) else None
        if args.output.suffix.lower() not in (".json", ".html"):
            raise ValueError("new JSON or HTML output required")
        result = build(args.db, market_raw=None if args.market_request is None else
                       orchestrator.read(args.market_request, gateway.MAX_REQUEST_BYTES),
                       replay_inputs=replay_inputs, monitor_pin=None if args.monitor_checkpoint is None else
                       prob.read(args.monitor_checkpoint),
                       execution_raw=None if args.execution_request is None else
                       orchestrator.read(args.execution_request, execution.MAX_BYTES))
        data = scenario.encoded(result) if args.output.suffix.lower() == ".json" else render(result).encode("utf-8")
        if len(data) > 32*1024*1024:
            raise ValueError("rendered output exceeds byte budget")
        with args.output.open("xb") as stream:
            stream.write(data+b"\n")
        print(json.dumps({"model": MODEL, "status": result["status"], "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Institutional supervision rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

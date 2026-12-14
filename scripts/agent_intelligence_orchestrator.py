"""Static, offline GTX intelligence coordination; no trading or dynamic dispatch."""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import xml.etree.ElementTree as ET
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


MAX_EVENT_BYTES = 4096
EVENT_MODEL = "GTX_EVENT_ROUTE_V1"
# Fixed research adapters only. The deferred routes are descriptive
# candidates for separate evidence contracts, never dispatch targets.
EVENT_ROUTES = {
    "bar_closed": ("market_intelligence", ("perception", "dynamic_world", "scenario_intelligence"), True),
    "research_assumptions": ("strategy_prediction", ("perception", "cognition"), True),
    "news_published": ("fundamental_intelligence", ("official_context",), False),
    "volatility_changed": ("market_intelligence", ("advanced_market_regime",), False),
    "signal_generated": ("risk_guardian", ("capital_preservation",), False),
    "exposure_changed": ("capital_manager", ("capital",), False),
    "connection_failed": ("system_supervisor", ("native_mtf_recovery_state", "operations"), False),
    "session_closed": ("memory_learning", ("memory", "experience_learning"), False),
    "order_reconciled": ("execution_controller", ("execution_rehearsal",), False),
}


def route_event(event_raw):
    """Describe one explicit event, without granting or invoking authority."""
    if type(event_raw) is not bytes or not 0 < len(event_raw) <= MAX_EVENT_BYTES:
        raise ValueError("event byte budget exceeded")
    event = contracts.parse(event_raw)
    fields = {"schema", "event_type", "decision_at_utc", "request_sha256", "assumptions_sha256"}
    if (type(event) is not dict or set(event) != fields
            or type(event["schema"]) is not int or event["schema"] != 1):
        raise ValueError("invalid event contract")
    kind = event["event_type"]
    if type(kind) is not str or kind not in EVENT_ROUTES:
        raise ValueError("unsupported event type")
    if type(event["decision_at_utc"]) is not int:
        raise ValueError("invalid event decision timestamp")
    gateway.timestamp(event["decision_at_utc"])
    group, skills, supported = EVENT_ROUTES[kind]
    for field, required in (("request_sha256", supported),
                            ("assumptions_sha256", kind == "research_assumptions")):
        value = event[field]
        if required:
            if type(value) is not str or not gateway.HASH.fullmatch(value):
                raise ValueError("invalid event evidence pin")
        elif value is not None:
            raise ValueError("unexpected event evidence pin")
    result = {"schema": 1, "model": EVENT_MODEL,
              "status": "OFFLINE_ROUTE_AVAILABLE" if supported else "DEFERRED_ADAPTER_CONTRACT",
              "event_type": kind, "decision_at_utc": event["decision_at_utc"],
              "event_sha256": sha(event_raw), "request_sha256": event["request_sha256"],
              "assumptions_sha256": event["assumptions_sha256"], "functional_group": group,
              "candidate_skills": list(skills), "event_source_authenticated": False,
              "registry_approval_verified": False, "scheduler_active": False,
              **dict.fromkeys(AUTHORITY, False)}
    result["route_sha256"] = sha(encoded(result))
    return result


def run_event(db, request_raw, event_raw, assumptions_raw=None):
    """Explicit one-shot historical cycle via the existing reviewed adapters."""
    route = route_event(event_raw)
    if route["status"] != "OFFLINE_ROUTE_AVAILABLE":
        raise ValueError("event adapter contract deferred")
    if type(request_raw) is not bytes or sha(request_raw) != route["request_sha256"]:
        raise ValueError("event request pin mismatch")
    request = gateway.request(request_raw)
    if request["decision_at_utc"] != route["decision_at_utc"]:
        raise ValueError("event decision cutoff mismatch")
    if route["event_type"] == "research_assumptions":
        if type(assumptions_raw) is not bytes or sha(assumptions_raw) != route["assumptions_sha256"]:
            raise ValueError("event assumptions pin mismatch")
        cycle = run(db, request_raw, assumptions_raw)
    else:
        if assumptions_raw is not None:
            raise ValueError("unexpected event assumptions")
        cycle = run(db, request_raw, scenarios=True)
    require_denied(cycle)
    if (cycle["status"] != "OFFLINE_RESEARCH_CYCLE_COMPLETE"
            or cycle["decision_at_utc"] != route["decision_at_utc"]
            or [stage["stage"] for stage in cycle["stages"]] != route["candidate_skills"]):
        raise ValueError("unexpected event cycle result")
    result = {"schema": 1, "model": "GTX_EVENT_RESEARCH_CYCLE_V1",
              "status": "OFFLINE_EVENT_CYCLE_COMPLETE", "route": route, "cycle": cycle,
              "scheduler_active": False, "event_source_authenticated": False,
              "profitability_verified": False, "live_state_verified": False,
              **dict.fromkeys(AUTHORITY, False)}
    result["cycle_sha256"] = sha(encoded(result))
    if len(encoded(result)) > MAX_OUTPUT_BYTES:
        raise ValueError("event cycle exceeds byte budget")
    return result


MAX_BATCH_EVENTS = 32
MAX_BATCH_BYTES = 128 * 1024
MAX_BATCH_STAGE_CALLS = 96
BATCH_MODEL = "GTX_EVENT_BATCH_PLAN_V1"
# Diagnostic tie-break only; never a live execution or safety priority.
EVENT_PRIORITY = {kind: i for i, kind in enumerate((
    "connection_failed", "signal_generated", "exposure_changed",
    "order_reconciled", "session_closed", "news_published",
    "volatility_changed", "bar_closed", "research_assumptions",
))}


def plan_events(event_raws, *, max_cycles, max_stage_calls):
    """Bounded metadata-only batch; no adapters, persistence or scheduler."""
    if type(event_raws) not in (list, tuple) or not 1 <= len(event_raws) <= MAX_BATCH_EVENTS:
        raise ValueError("invalid event batch count")
    if (type(max_cycles) is not int or not 1 <= max_cycles <= MAX_BATCH_EVENTS
            or type(max_stage_calls) is not int or not 1 <= max_stage_calls <= MAX_BATCH_STAGE_CALLS):
        raise ValueError("invalid event batch budget")
    if any(type(raw) is not bytes or not 0 < len(raw) <= MAX_EVENT_BYTES for raw in event_raws):
        raise ValueError("invalid event batch member size")
    if sum(map(len, event_raws)) > MAX_BATCH_BYTES:
        raise ValueError("event batch byte budget exceeded")

    # Validate every input before planning. Deduplicate identical envelopes
    # only; a digest is not proof of an underlying event's identity.
    unique = {}
    for raw in event_raws:
        route = route_event(raw)
        key = route["event_sha256"]
        if key not in unique:
            unique[key] = {"route": route, "occurrences": 0}
        unique[key]["occurrences"] += 1

    ordered = sorted(unique.values(), key=lambda item: (
        item["route"]["decision_at_utc"],
        EVENT_PRIORITY[item["route"]["event_type"]],
        item["route"]["event_sha256"],
    ))
    counts = {"PLANNED_OFFLINE": 0, "DEFERRED_ADAPTER_CONTRACT": 0,
              "DEFERRED_BUDGET": 0}
    cycles, stages, exhausted = 0, 0, False
    rows = []
    for item in ordered:
        route = item["route"]
        cost = len(route["candidate_skills"])
        if route["status"] != "OFFLINE_ROUTE_AVAILABLE":
            status = "DEFERRED_ADAPTER_CONTRACT"
        elif exhausted or cycles == max_cycles or stages + cost > max_stage_calls:
            # Do not skip an earlier eligible event to fit a later one.
            exhausted = True
            status = "DEFERRED_BUDGET"
        else:
            status = "PLANNED_OFFLINE"
            cycles += 1
            stages += cost
        counts[status] += 1
        rows.append({"route": route, "occurrences": item["occurrences"],
                     "priority": EVENT_PRIORITY[route["event_type"]],
                     "status": status,
                     "planned_stage_calls": cost if status == "PLANNED_OFFLINE" else 0})
    result = {"schema": 1, "model": BATCH_MODEL, "status": "METADATA_BATCH_PLAN_ONLY",
              "input_count": len(event_raws), "unique_envelopes": len(rows),
              "duplicate_envelopes": len(event_raws) - len(rows), "counts": counts,
              "budget": {"max_cycles": max_cycles, "max_stage_calls": max_stage_calls,
                         "planned_cycles": cycles, "planned_stage_calls": stages},
              "events": rows, "adapter_calls_completed": 0, "scheduler_active": False,
              "event_source_authenticated": False, "registry_approval_verified": False,
              **dict.fromkeys(AUTHORITY, False)}
    result["plan_sha256"] = sha(encoded(result))
    if len(encoded(result)) > MAX_OUTPUT_BYTES:
        raise ValueError("batch plan exceeds byte budget")
    return result


def plan_event_batch(batch_raw):
    """Decode a strict batch envelope preserving each original UTF-8 event."""
    if type(batch_raw) is not bytes or not 0 < len(batch_raw) <= MAX_BATCH_BYTES:
        raise ValueError("event batch byte budget exceeded")
    batch = contracts.parse(batch_raw)
    if (type(batch) is not dict or set(batch) != {"schema", "events", "max_cycles", "max_stage_calls"}
            or type(batch["schema"]) is not int or batch["schema"] != 1
            or type(batch["events"]) is not list or not 1 <= len(batch["events"]) <= MAX_BATCH_EVENTS
            or any(type(event) is not str for event in batch["events"])):
        raise ValueError("invalid event batch contract")
    return plan_events([event.encode("utf-8") for event in batch["events"]],
                       max_cycles=batch["max_cycles"], max_stage_calls=batch["max_stage_calls"])


def screen_event_batch(batch_raw):
    """Select eligible static research skills using one fresh inventory per batch."""
    plan = plan_event_batch(batch_raw)
    root = registry.ROOT
    catalog_raw = registry.read_config(root / registry.REGISTRY_PATH)
    policy_raw = registry.read_config(root / registry.PERMISSIONS_PATH)
    caps = contracts.registry(catalog_raw)
    allowed = contracts.permissions(policy_raw, caps)
    snapshot = registry.report(root, catalog_raw, policy_raw)
    require_denied(snapshot)
    if snapshot["plan"]["status"] != "INVENTORY_ONLY":
        raise ValueError("unexpected batch inventory status")
    inventory = snapshot["inventory"]
    global_flags = []
    if inventory["uncatalogued_modules"]:
        global_flags.append("UNCATALOGUED_MODULES")
    if inventory["missing_registered_modules"]:
        global_flags.append("MISSING_REGISTERED_MODULES")
    rows, selected, fingerprints = [], {}, {}
    blocked_prefix = False
    for row in plan["events"]:
        route = row["route"]
        flags = []
        status = row["status"]
        skills = []
        if status == "PLANNED_OFFLINE":
            order = contracts.topological(caps, route["candidate_skills"])
            flags.extend(global_flags)
            if order != route["candidate_skills"]:
                flags.append("STATIC_ROUTE_MISMATCH")
            for key in order:
                if key not in allowed:
                    flags.append("PLANNING_DENIED:" + key)
            for key in [*order, "evidence_gateway", "intelligence_orchestrator"]:
                if not inventory["capabilities"][key]["inventory_ready"]:
                    flags.append("INVENTORY_NOT_READY:" + key)
            if blocked_prefix:
                flags.append("EARLIER_EVENT_BLOCKED")
            if flags:
                status = "BLOCKED_PREFLIGHT"
                blocked_prefix = True
            else:
                status = "SELECTED_OFFLINE_METADATA"
                skills = order
                for key in skills:
                    selected[key] = selected.get(key, 0) + 1
                for key in [*skills, "evidence_gateway", "intelligence_orchestrator"]:
                    fingerprints[key] = inventory["capabilities"][key]["modules"]
        rows.append({"event_sha256": route["event_sha256"], "status": status,
                     "selected_skills": skills, "review_flags": sorted(set(flags))})
    result = {"schema": 1, "model": "GTX_EVENT_BATCH_SELECTION_V1",
              "status": "METADATA_SELECTION_ONLY", "batch_plan_sha256": plan["plan_sha256"],
              "input_hashes": snapshot["input_hashes"], "events": rows,
              "selected_skill_calls": selected, "selected_stage_calls": sum(selected.values()),
              "source_fingerprints": fingerprints, "inventory_snapshots": 1,
              "adapter_calls_completed": 0, "scheduler_active": False,
              "resource_limits_enforced": False, "event_source_authenticated": False,
              **dict.fromkeys(AUTHORITY, False)}
    result["selection_sha256"] = sha(encoded(result))
    if len(encoded(result)) > MAX_OUTPUT_BYTES:
        raise ValueError("batch selection exceeds byte budget")
    return result


MAX_NEWS_SNAPSHOTS = 4
NEWS_TOPICS = {"FED_MONETARY": "monetary_policy", "BLS_CPI": "inflation",
               "BLS_EMPLOYMENT": "employment"}


def review_news_event(event_raw, snapshots, publication_id):
    """Explicit operator-only review of original retained RSS evidence."""
    route = route_event(event_raw)
    if route["event_type"] != "news_published":
        raise ValueError("news review requires news_published event")
    if (type(publication_id) is not str or not publication_id.startswith("rss-")
            or not gateway.HASH.fullmatch(publication_id[4:])):
        raise ValueError("invalid publication identity")
    if type(snapshots) not in (list, tuple) or not 1 <= len(snapshots) <= MAX_NEWS_SNAPSHOTS:
        raise ValueError("invalid news snapshot count")

    # Explicit fixed read-only adapter; not a registry dispatch or network call.
    from scripts import agent_official_publication_ledger as ledger
    report = ledger.build_ledger(snapshots, route["decision_at_utc"])
    for field in ("new_order_authorized", "training_authorized",
                  "network_requests_performed", "source_authentication_verified",
                  "sentiment_verified", "news_coverage_complete"):
        if report.get(field) is not False:
            raise ValueError("unexpected publication ledger authority or attestation")
    if report["as_of"] != route["decision_at_utc"]:
        raise ValueError("publication ledger cutoff mismatch")
    matches = [row for row in report["publications"] if row["event_id"] == publication_id]
    if len(matches) != 1:
        raise ValueError("publication not uniquely observed at cutoff")
    selected = matches[0]
    if not selected["published_at"] <= selected["first_available_at"] <= report["as_of"]:
        raise ValueError("invalid publication chronology")
    result = {"schema": 1, "model": "GTX_NEWS_EVENT_REVIEW_V1",
              "status": "OFFLINE_PUBLICATION_REVIEW_ONLY", "route": route,
              "ledger_sha256": sha(encoded(report)), "publication": selected,
              "topic": NEWS_TOPICS[selected["source_id"]],
              "publication_age_seconds": report["as_of"] - selected["published_at"],
              "observation_age_seconds": report["as_of"] - selected["first_available_at"],
              "snapshot_pins": [row["manifest_sha256"] for row in report["snapshots"]],
              "repeat_observations": selected["observation_count"] - 1,
              "possible_url_variants": [row for row in report["possible_url_variants"]
                                        if publication_id in row["event_ids"]],
              "source_status": report["snapshots"],
              "market_impact": None, "asset_relevance": None, "economic_surprise": None,
              "technical_fusion_verified": False, "source_authentication_verified": False,
              "news_coverage_complete": False, "sentiment_verified": False,
              "training_authorized": False, "network_requests_performed": False,
              "scheduler_active": False, **dict.fromkeys(AUTHORITY, False)}
    result["review_sha256"] = sha(encoded(result))
    if len(encoded(result)) > MAX_OUTPUT_BYTES:
        raise ValueError("news review exceeds byte budget")
    return result


def review_market_context(db, request_raw, market_event_raw, news_event_raw, snapshots, publication_id):
    """Recompute technical and fundamental evidence at one explicit cutoff."""
    market_route = route_event(market_event_raw)
    news_route = route_event(news_event_raw)
    if market_route["event_type"] != "bar_closed" or news_route["event_type"] != "news_published":
        raise ValueError("context review requires bar_closed and news_published events")
    cutoff = market_route["decision_at_utc"]
    if news_route["decision_at_utc"] != cutoff:
        raise ValueError("technical and fundamental cutoff mismatch")
    if type(request_raw) is not bytes or sha(request_raw) != market_route["request_sha256"]:
        raise ValueError("context market request pin mismatch")
    request = gateway.request(request_raw)
    if request["decision_at_utc"] != cutoff:
        raise ValueError("context request cutoff mismatch")

    news = review_news_event(news_event_raw, snapshots, publication_id)
    require_denied(news)
    if (news["status"] != "OFFLINE_PUBLICATION_REVIEW_ONLY"
            or news["route"] != news_route
            or news["publication"]["event_id"] != publication_id
            or not news["publication"]["first_available_at"] <= cutoff
            or any(news.get(key) is not False for key in (
                "training_authorized", "network_requests_performed",
                "source_authentication_verified", "sentiment_verified"))):
        raise ValueError("unexpected fundamental context result")
    market = run_event(db, request_raw, market_event_raw)
    require_denied(market)
    cycle = market["cycle"]
    require_denied(cycle)
    if (market["status"] != "OFFLINE_EVENT_CYCLE_COMPLETE"
            or market["route"] != market_route
            or cycle["decision_at_utc"] != cutoff
            or cycle["input_hashes"]["request"] != sha(request_raw)
            or [stage["stage"] for stage in cycle["stages"]] != market_route["candidate_skills"]
            or cycle["strategy_selected"] is not None
            or cycle["profitability_verified"] is not False):
        raise ValueError("unexpected technical context result")
    evidence = cycle["evidence"]
    require_denied(evidence)
    if (evidence["decision_at_utc"] != cutoff
            or evidence["request_sha256"] != sha(request_raw)
            or not evidence["observed_at_utc"] <= evidence["archived_at_utc"] <= cutoff):
        raise ValueError("technical evidence chronology or pin mismatch")

    result = {"schema": 1, "model": "GTX_ALIGNED_MARKET_CONTEXT_V1",
              "status": "OFFLINE_ALIGNED_CONTEXT_ONLY", "decision_at_utc": cutoff,
              "symbols": request["symbols"],
              "technical": market, "fundamental": news,
              "input_hashes": {"market_event": sha(market_event_raw),
                               "news_event": sha(news_event_raw), "market_request": sha(request_raw)},
              "publication_available_before_market_observation":
                  news["publication"]["first_available_at"] <= evidence["observed_at_utc"],
              "shared_cutoff_verified": True, "source_authentication_verified": False,
              "market_impact": None, "asset_relevance": None, "causal_effect_verified": False,
              "strategy_selected": None, "profitability_verified": False,
              "training_authorized": False, "network_requests_performed": False,
              "scheduler_active": False, **dict.fromkeys(AUTHORITY, False)}
    result["context_sha256"] = sha(encoded(result))
    if len(encoded(result)) > MAX_OUTPUT_BYTES:
        raise ValueError("aligned context exceeds byte budget")
    return result


MAX_MEMORY_REQUEST_BYTES = 4096
MAX_MEMORY_ROWS = 100


def review_session_memory(db, event_raw, memory_raw):
    """Read-only retrieval of directional evidence, not model learning."""
    route = route_event(event_raw)
    if route["event_type"] != "session_closed":
        raise ValueError("memory review requires session_closed event")
    if type(memory_raw) is not bytes or not 0 < len(memory_raw) <= MAX_MEMORY_REQUEST_BYTES:
        raise ValueError("invalid memory request size")
    query = contracts.parse(memory_raw)
    fields = {"schema", "checkpoint", "decision_at_utc", "server", "symbol",
              "offset_seconds", "max_rows"}
    if (type(query) is not dict or set(query) != fields
            or type(query["schema"]) is not int or query["schema"] != 1):
        raise ValueError("invalid memory request contract")
    cp = query["checkpoint"]
    if (type(cp) is not dict or set(cp) != {"seq", "event_hash"}
            or type(cp["seq"]) is not int or not 1 <= cp["seq"] <= gateway.MAX_PREFIX_EVENTS
            or type(cp["event_hash"]) is not str or not gateway.HASH.fullmatch(cp["event_hash"])):
        raise ValueError("invalid memory checkpoint")
    cutoff = query["decision_at_utc"]
    if type(cutoff) is not int or cutoff != route["decision_at_utc"]:
        raise ValueError("memory cutoff mismatch")
    server, symbol, offset, limit = (query[k] for k in
                                    ("server", "symbol", "offset_seconds", "max_rows"))
    if (type(server) is not str or not 0 < len(server) <= 128 or server != server.strip()
            or type(symbol) is not str or not gateway.SYMBOL.fullmatch(symbol)
            or type(offset) is not int or abs(offset) > 50400 or offset % 900
            or type(limit) is not int or not 1 <= limit <= MAX_MEMORY_ROWS):
        raise ValueError("invalid memory selection")

    from scripts.agent_memory import Journal
    from scripts.agent_command_center import PinnedHistory
    from scripts.agent_semantic_memory import evidence_report

    # Journal.history verifies the full local chain; only the pinned prefix
    # is passed to the semantic evaluator. No later outcomes are admitted.
    events = Journal(db).history((cp["seq"], cp["event_hash"]))[:cp["seq"]]
    if events[-1]["event_time"] > cutoff:
        raise ValueError("memory checkpoint unavailable at cutoff")
    report = evidence_report(PinnedHistory(events))
    if (report["journal_checkpoint"] != cp
            or report["scope"] != "OFFLINE_DIRECTIONAL_EVIDENCE_ONLY"
            or any(report.get(k) is not False for k in (
                "new_order_authorized", "resource_acquisition_authorized",
                "source_authentication_verified", "calibration_verified", "profitability_verified"))):
        raise ValueError("unexpected semantic evidence scope or authority")
    rows = [row for row in report["outcomes"]
            if (row["server"], row["symbol"], row["offset"]) == (server, symbol, offset)]
    counts, hits, misses = {}, 0, 0
    for row in rows:
        available = row["outcome_available_at"]
        if not row["as_of"] <= row["archived_at"] <= cutoff or (
                available is not None and not row["archived_at"] <= available <= cutoff):
            raise ValueError("memory outcome unavailable at cutoff")
        status = row["status"]
        counts[status] = counts.get(status, 0) + 1
        if status == "RESOLVED":
            if type(row["directional_hit"]) is not bool or available is None:
                raise ValueError("invalid resolved memory outcome")
            hits += int(row["directional_hit"])
            misses += int(not row["directional_hit"])
        elif row["directional_hit"] is not None:
            raise ValueError("unresolved memory outcome scored")
    recent = sorted(rows, key=lambda row: (row["as_of"], row["event_hash"]))[-limit:]
    result = {"schema": 1, "model": "GTX_SESSION_MEMORY_REVIEW_V1",
              "status": "OFFLINE_MEMORY_REVIEW_ONLY", "route": route,
              "request_sha256": sha(memory_raw), "journal_checkpoint": cp,
              "checkpoint_state": report["current_state"], "semantic_sha256": sha(encoded(report)),
              "scope": {"server": server, "symbol": symbol, "offset_seconds": offset},
              "matching_observations": len(rows), "status_counts": dict(sorted(counts.items())),
              "resolved_hits": hits, "resolved_misses": misses,
              "returned_observations": len(recent), "omitted_observations": len(rows)-len(recent),
              "recent_observations": recent,
              "descriptive_accuracy": hits/(hits+misses) if hits+misses else None,
              "actual_account_pnl": None, "training_authorized": False,
              "calibration_verified": False, "profitability_verified": False,
              "source_authentication_verified": False, "scheduler_active": False,
              "network_requests_performed": False, **dict.fromkeys(AUTHORITY, False)}
    result["memory_sha256"] = sha(encoded(result))
    if len(encoded(result)) > MAX_OUTPUT_BYTES:
        raise ValueError("memory review exceeds byte budget")
    return result


MAX_DRIFT_REQUEST_BYTES = 16384


def review_model_drift(bundle, dataset_raw, manifest_pin, request_pin, experiment_pin):
    """Explicit operator review of an existing frozen experiment, never promotion."""
    for pin in (manifest_pin, request_pin, experiment_pin):
        if type(pin) is not str or not gateway.HASH.fullmatch(pin):
            raise ValueError("invalid retained drift pin")
    if (type(dataset_raw) is not bytes or not 0 < len(dataset_raw) <= MAX_DRIFT_REQUEST_BYTES
            or sha(dataset_raw) != request_pin):
        raise ValueError("retained drift request mismatch")

    from scripts import agent_historical_training_dataset as dataset
    from scripts import agent_predictive_model_drift as drift
    from scripts import agent_institutional_readiness as readiness

    request = dataset.request(dataset_raw)
    if request["monitor_checkpoint"] is None:
        raise ValueError("drift requires three pinned checkpoints")
    report = drift.report(bundle, manifest_pin, dataset_raw, request_pin, experiment_pin)
    digest = readiness.bind(report)
    if (report["model"] != drift.MODEL
            or report["evidence_manifest_sha256"] != manifest_pin
            or report["dataset_request_sha256"] != request_pin
            or report["model_experiment_report_sha256"] != experiment_pin
            or report["source"] != request["source"]
            or report["checkpoints"] != {key: request[key+"_checkpoint"] for key in dataset.PARTITIONS}
            or any(report.get(flag) is not False for flag in (*readiness.DENIED,
                "automatic_retraining_authorized", "automatic_strategy_change_authorized",
                "drift_statistically_confirmed"))):
        raise ValueError("unexpected drift report binding or authority")
    actions = {"BLOCKED_BY_MODEL_EXPERIMENT": "RETAIN_INSUFFICIENT_EVIDENCE",
               "DRIFT_REVIEW_REQUIRED": "OPERATOR_REVIEW_REQUIRED",
               "NO_CONFIGURED_DRIFT_ALERT": "NO_CONFIGURED_ALERT_NOT_VALIDATION"}
    if report["status"] not in actions:
        raise ValueError("unsupported drift status")
    result = {"schema": 1, "model": "GTX_ORCHESTRATED_DRIFT_REVIEW_V1",
              "status": "OFFLINE_MODEL_REVIEW_ONLY", "review_disposition": actions[report["status"]],
              "drift_report_sha256": digest, "drift": report,
              "historical_reconstruction_may_fit_models": True,
              "automatic_retraining_authorized": False, "automatic_strategy_change_authorized": False,
              "candidate_promoted": False, "profitability_verified": False,
              "training_authorized": False, "scheduler_active": False,
              "network_requests_performed": False, **dict.fromkeys(AUTHORITY, False)}
    result["drift_review_sha256"] = sha(encoded(result))
    if len(encoded(result)) > MAX_OUTPUT_BYTES:
        raise ValueError("orchestrated drift report exceeds byte budget")
    return result


def review_champion_challenger(original_bundle, original_pin, later_bundle, later_pin,
                               dataset_raw, dataset_pin, comparison_raw, comparison_pin):
    """Explicit historical comparison review, with a bounded summary only."""
    for pin in (original_pin, later_pin, dataset_pin, comparison_pin):
        if type(pin) is not str or not gateway.HASH.fullmatch(pin):
            raise ValueError("invalid retained comparison pin")
    for raw, pin in ((dataset_raw, dataset_pin), (comparison_raw, comparison_pin)):
        if (type(raw) is not bytes or not 0 < len(raw) <= MAX_DRIFT_REQUEST_BYTES
                or sha(raw) != pin):
            raise ValueError("retained comparison request mismatch")

    from scripts import agent_champion_challenger as cc
    from scripts import agent_institutional_readiness as readiness

    plan = cc.contract(comparison_raw, comparison_pin)
    request = cc.dataset.request(dataset_raw)
    if (request["monitor_checkpoint"] is None
            or plan["comparison_checkpoint"]["seq"] <= request["monitor_checkpoint"]["seq"]):
        raise ValueError("comparison checkpoint must follow original monitor")
    report = cc.report(original_bundle, original_pin, later_bundle, later_pin,
                       dataset_raw, dataset_pin, comparison_raw, comparison_pin)
    digest = readiness.bind(report)
    if (report["model"] != cc.MODEL or report["policy"] != cc.POLICY
            or report["original_evidence_manifest_sha256"] != original_pin
            or report["later_evidence_manifest_sha256"] != later_pin
            or report["dataset_request_sha256"] != dataset_pin
            or report["comparison_request_sha256"] != comparison_pin
            or report["original_experiment_report_sha256"] != plan["experiment_report_sha256"]
            or report["source"] != request["source"]
            or report["comparison_checkpoint"] != plan["comparison_checkpoint"]
            or any(report.get(flag) is not False for flag in (*readiness.DENIED,
                "comparison_used_for_pair_selection", "comparison_used_for_fit",
                "automatic_model_promotion_authorized", "challenger_promoted",
                "statistical_superiority_verified"))):
        raise ValueError("unexpected champion challenger binding or authority")
    actions = {
        "BLOCKED_BY_ORIGINAL_EXPERIMENT": "RETAIN_INSUFFICIENT_ORIGINAL_EVIDENCE",
        "BLOCKED_BY_LATER_AUDIT": "OPERATOR_EVIDENCE_REVIEW_REQUIRED",
        "INSUFFICIENT_CHALLENGER_EVIDENCE": "RETAIN_INSUFFICIENT_COMPARISON_EVIDENCE",
        "CHALLENGER_REVIEW_CRITERIA_NOT_MET": "NO_CHANGE_REVIEW_CRITERIA_NOT_MET",
        "CHALLENGER_REVIEW_CANDIDATE": "OPERATOR_REVIEW_CANDIDATE_ONLY",
    }
    status = report["status"]
    if status not in actions:
        raise ValueError("unsupported champion challenger status")
    comparison = report["comparison"]
    summary = None
    scored = status in ("CHALLENGER_REVIEW_CRITERIA_NOT_MET", "CHALLENGER_REVIEW_CANDIDATE")
    if scored:
        if (type(comparison) is not dict or comparison["status"] != status
                or type(report["pair"]) is not dict
                or comparison["paired_ledger_sha256"] != sha(encoded(comparison["paired_ledger"]))):
            raise ValueError("invalid paired comparison result")
        checks = comparison["review_checks"]
        expected_checks = {"minimum_joint_gain", "no_material_component_deterioration",
                           "minimum_occupied_blocks", "positive_block_fraction",
                           "leave_one_block_out_positive", "sample_floor"}
        if (type(checks) is not dict or set(checks) != expected_checks
                or any(type(v) is not bool for v in checks.values())
                or all(checks.values()) != (status == "CHALLENGER_REVIEW_CANDIDATE")):
            raise ValueError("inconsistent challenger review criteria")
        summary = {key: comparison[key] for key in (
            "sample", "metrics", "loss_reductions", "joint_log_loss_reduction",
            "review_checks", "paired_ledger_sha256")}
        summary["paired_rows"] = len(comparison["paired_ledger"])
    elif comparison is not None:
        raise ValueError("blocked comparison must not contain scores")
    result = {"schema": 1, "model": "GTX_ORCHESTRATED_CHAMPION_CHALLENGER_V1",
              "status": "OFFLINE_PAIRED_MODEL_REVIEW_ONLY", "component_status": status,
              "review_disposition": actions[status], "component_report_sha256": digest,
              "original_evidence_manifest_sha256": original_pin,
              "later_evidence_manifest_sha256": later_pin,
              "dataset_request_sha256": dataset_pin, "comparison_request_sha256": comparison_pin,
              "original_experiment_report_sha256": plan["experiment_report_sha256"],
              "source": report["source"], "comparison_checkpoint": report["comparison_checkpoint"],
              "pair": report["pair"], "comparison_sample": report["sample"],
              "comparison_summary": summary, "full_paired_ledger_embedded": False,
              "historical_reconstruction_may_fit_models": True,
              "comparison_used_for_fit": False, "comparison_used_for_pair_selection": False,
              "automatic_model_promotion_authorized": False, "challenger_promoted": False,
              "statistical_superiority_verified": False, "profitability_verified": False,
              "training_authorized": False, "scheduler_active": False,
              "network_requests_performed": False, **dict.fromkeys(AUTHORITY, False)}
    result["challenger_review_sha256"] = sha(encoded(result))
    if len(encoded(result)) > MAX_OUTPUT_BYTES:
        raise ValueError("orchestrated challenger review exceeds byte budget")
    return result


def read(path, limit):
    with path.open("rb") as stream:
        return stream.read(limit + 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path)
    parser.add_argument("--request", type=Path)
    parser.add_argument("--assumptions", type=Path)
    parser.add_argument("--dynamic-world", action="store_true")
    parser.add_argument("--scenarios", action="store_true")
    parser.add_argument("--event", type=Path)
    parser.add_argument("--route-only", action="store_true")
    parser.add_argument("--event-batch", type=Path)
    parser.add_argument("--screen-batch", action="store_true")
    parser.add_argument("--news-snapshot", nargs=2, action="append", metavar=("DIRECTORY", "MANIFEST_SHA256"))
    parser.add_argument("--publication-id")
    parser.add_argument("--market-event", type=Path)
    parser.add_argument("--memory-review", type=Path)
    parser.add_argument("--drift-bundle", type=Path)
    parser.add_argument("--expected-manifest-sha256")
    parser.add_argument("--expected-request-sha256")
    parser.add_argument("--expected-experiment-sha256")
    parser.add_argument("--original-bundle", type=Path)
    parser.add_argument("--later-bundle", type=Path)
    parser.add_argument("--original-sha256")
    parser.add_argument("--later-sha256")
    parser.add_argument("--comparison-request", type=Path)
    parser.add_argument("--comparison-request-sha256")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        event = None if args.event is None else read(args.event, MAX_EVENT_BYTES)
        if args.screen_batch and args.event_batch is None:
            raise ValueError("screen-batch requires event-batch")
        if args.market_event is not None and (args.news_snapshot is None or args.publication_id is None):
            raise ValueError("market-event requires explicit news review inputs")
        pins = (args.expected_manifest_sha256, args.expected_request_sha256,
                args.expected_experiment_sha256)
        paired = (args.original_bundle, args.later_bundle, args.original_sha256,
                  args.later_sha256, args.comparison_request, args.comparison_request_sha256)
        if any(value is not None for value in paired):
            if (any(value is None for value in paired) or args.request is None
                    or args.expected_request_sha256 is None or args.expected_manifest_sha256 is not None
                    or args.expected_experiment_sha256 is not None or args.drift_bundle is not None
                    or event is not None or args.db is not None or args.memory_review is not None
                    or args.news_snapshot is not None or args.publication_id is not None
                    or args.market_event is not None or args.event_batch is not None
                    or args.route_only or args.screen_batch or args.assumptions is not None
                    or args.dynamic_world or args.scenarios):
                raise ValueError("challenger review requires only original/later bundles, requests, pins and output")
            if (args.output.exists() or any(args.output.resolve().is_relative_to(p.resolve(strict=True))
                                           for p in (args.original_bundle, args.later_bundle))):
                raise ValueError("new challenger output outside evidence required")
            result = review_champion_challenger(
                args.original_bundle, args.original_sha256, args.later_bundle, args.later_sha256,
                read(args.request, MAX_DRIFT_REQUEST_BYTES), args.expected_request_sha256,
                read(args.comparison_request, MAX_DRIFT_REQUEST_BYTES), args.comparison_request_sha256)
        elif args.drift_bundle is not None or any(pin is not None for pin in pins):
            if (args.drift_bundle is None or args.request is None
                    or any(pin is None for pin in pins) or event is not None
                    or args.db is not None or args.memory_review is not None
                    or args.news_snapshot is not None or args.publication_id is not None
                    or args.market_event is not None or args.event_batch is not None
                    or args.route_only or args.screen_batch or args.assumptions is not None
                    or args.dynamic_world or args.scenarios):
                raise ValueError("drift review requires only bundle, request, retained pins and output")
            if (args.output.exists()
                    or args.output.resolve().is_relative_to(args.drift_bundle.resolve(strict=True))):
                raise ValueError("new drift output outside evidence required")
            result = review_model_drift(args.drift_bundle,
                                        read(args.request, MAX_DRIFT_REQUEST_BYTES), *pins)
        elif args.memory_review is not None:
            if (event is None or args.db is None or args.request is not None
                    or args.news_snapshot is not None or args.publication_id is not None
                    or args.market_event is not None or args.event_batch is not None
                    or args.route_only or args.screen_batch or args.assumptions is not None
                    or args.dynamic_world or args.scenarios):
                raise ValueError("memory review requires only event, db, memory-review and output")
            result = review_session_memory(args.db, event,
                                           read(args.memory_review, MAX_MEMORY_REQUEST_BYTES))
        elif args.news_snapshot is not None or args.publication_id is not None:
            if (event is None or args.news_snapshot is None or args.publication_id is None
                    or args.event_batch is not None or args.route_only or args.screen_batch
                    or args.assumptions is not None or args.dynamic_world or args.scenarios):
                raise ValueError("news review requires explicit compatible inputs")
            if any(args.output.resolve().is_relative_to(Path(folder).resolve(strict=True))
                   for folder, _ in args.news_snapshot):
                raise ValueError("news review output must be outside evidence directories")
            if args.market_event is None:
                if args.db is not None or args.request is not None:
                    raise ValueError("standalone news review does not accept market inputs")
                result = review_news_event(event, args.news_snapshot, args.publication_id)
            else:
                if args.db is None or args.request is None:
                    raise ValueError("aligned context requires db and request")
                result = review_market_context(
                    args.db, read(args.request, gateway.MAX_REQUEST_BYTES),
                    read(args.market_event, MAX_EVENT_BYTES), event,
                    args.news_snapshot, args.publication_id)
        elif args.event_batch is not None:
            if (event is not None or args.route_only or args.db is not None or args.request is not None
                    or args.assumptions is not None or args.dynamic_world or args.scenarios):
                raise ValueError("event-batch requires only batch and output")
            batch = read(args.event_batch, MAX_BATCH_BYTES)
            result = screen_event_batch(batch) if args.screen_batch else plan_event_batch(batch)
        elif args.route_only:
            if (event is None or args.db is not None or args.request is not None
                    or args.assumptions is not None or args.dynamic_world or args.scenarios):
                raise ValueError("route-only requires only event and output")
            result = route_event(event)
        else:
            if args.db is None or args.request is None:
                raise ValueError("research requires db and request")
            raw = read(args.request, gateway.MAX_REQUEST_BYTES)
            supplied = None if args.assumptions is None else read(args.assumptions, MAX_ASSUMPTIONS_BYTES)
            if event is not None:
                if args.dynamic_world or args.scenarios:
                    raise ValueError("event route determines research switches")
                result = run_event(args.db, raw, event, supplied)
            else:
                result = run(args.db, raw, supplied, dynamic_world=args.dynamic_world, scenarios=args.scenarios)
        with args.output.open("xb") as stream:
            stream.write(encoded(result) + b"\n")
        print(json.dumps({"model": result["model"], "status": result["status"],
                          "report_sha256": result.get("cycle_sha256", result.get("route_sha256", result.get("plan_sha256", result.get("selection_sha256", result.get("review_sha256", result.get("context_sha256", result.get("memory_sha256", result.get("drift_review_sha256", result.get("challenger_review_sha256"))))))))),
                          **({"cycle_sha256": result["cycle_sha256"]} if "cycle_sha256" in result else {}),
                          "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, ET.ParseError, OverflowError, RecursionError, ImportError, Warning) as exc:
        parser.exit(2, "Research orchestration rejected: " + str(exc) + "\n")


if __name__ == "__main__":
    main()

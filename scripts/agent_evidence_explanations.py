"""Explain a particular archived hypothesis using original and later evidence.

Read-only research. Never a trading signal, calibration, broker authentication,
or authorization. Event and symbol are explicit, not inferred from language.
"""
from __future__ import annotations

from pathlib import Path

try:
    from scripts.agent_memory import Journal
    from scripts.agent_runtime import validate_config
    from scripts.agent_command_center import PinnedHistory, utc
    from scripts.agent_semantic_memory import archived_observations, evidence_report, eligible_outcome_bars
except ModuleNotFoundError:
    from agent_memory import Journal
    from agent_runtime import validate_config
    from agent_command_center import PinnedHistory, utc
    from agent_semantic_memory import archived_observations, evidence_report, eligible_outcome_bars

MODEL = "ARCHIVED_HYPOTHESIS_EXPLANATION_V1"
MAX_EVIDENCE = 100
FEATURES = ("regime", "last_closed_at", "latest_close", "sma10", "sma30",
            "atr14_arithmetic", "trend_atr", "true_range_ratio", "prior_range_high",
            "prior_range_low", "breakout", "observed_gap_count", "observed_gap_seconds")
LABELS = {
    "PENDING": "Todavía no hay una vela objetivo posterior elegible en este checkpoint.",
    "RESOLVED": "Resultado direccional observado; no es una operación financiera.",
    "FLAT_OUTCOME": "La vela objetivo cerró al mismo precio de apertura; no se puntúa.",
    "CONFLICTING_OUTCOME": "Registros elegibles discrepan en OHLC; no se puntúa.",
    "ARCHIVED_TOO_LATE": "La hipótesis se archivó demasiado tarde para evaluarla prospectivamente.",
    "NON_DIRECTIONAL_NOT_SCORED": "La hipótesis no formula una dirección puntuable.",
    "DUPLICATE_EXCLUDED": "Esta observación no fue seleccionada por la deduplicación semántica.",
}


def ref(event):
    return {k: event[k] for k in ("event_id", "seq", "event_hash", "event_time")}


def rule(frame):
    # This describes the existing perception rule, not a new classifier.
    return {"priority_order": ["true_range_ratio >= 3", "trend_atr >= 0.5",
                               "trend_atr <= -0.5", "otherwise range/transition"],
            "true_range_ratio": frame["true_range_ratio"],
            "trend_atr": frame["trend_atr"], "classified_regime": frame["regime"]}


def explain(db: Path, event_id, symbol, now):
    return explain_from_verified_events(Journal(db).history(), event_id, symbol, now)


def explain_from_verified_events(events, event_id, symbol, now):
    """Internal adapter: caller must supply one hash-verified Journal history."""
    if (not isinstance(event_id, str) or not 1 <= len(event_id) <= 256
            or any(ord(c) < 32 for c in event_id)):
        raise ValueError("invalid explicit event id")
    if not isinstance(symbol, str) or not symbol.strip() or len(symbol) > 64:
        raise ValueError("invalid explicit symbol")
    if type(now) is not int or now <= 0:
        raise ValueError("invalid explanation timestamp")
    validate_config(events[0]["input"])
    last = events[-1]
    if last["event_time"] > now:
        raise ValueError("journal checkpoint is in the future")
    cp = {"seq": last["seq"], "event_hash": last["event_hash"]}
    by_id = {e["event_id"]: e for e in events}
    observations, rejected = archived_observations(events)
    selected = [o for o in observations if o["event_id"] == event_id and o["symbol"] == symbol]
    base = {"schema": 1, "model": MODEL, "research_checkpoint": cp, "generated_at": now,
            "requested_event_id": event_id, "symbol": symbol,
            "source_authentication_verified": False, "calibration_verified": False,
            "profitability_verified": False, "new_order_authorized": False,
            "resource_acquisition_authorized": False, "live_connection_verified": False,
            "limitations": ["La regla es descriptiva, no una probabilidad calibrada.",
                            "Los resultados posteriores no justifican retrospectivamente la hipótesis.",
                            "La integridad del journal no autentica al broker ni sus horarios históricos.",
                            "No se evalúan fills, costes, rentabilidad ni órdenes."]}
    if not selected:
        reason = next((r["reason"] for r in rejected if r["event_id"] == event_id), None)
        return dict(base, status="INSUFFICIENT_EVIDENCE",
                    answer="No existe una observación válida para ese evento e instrumento.",
                    rejected_archive_reason=reason, original=None, outcome=None)
    if len(selected) != 1:
        raise ValueError("ambiguous archived observation")
    o = selected[0]
    event = by_id[event_id]
    world = event["input"]["original_report"]
    market = next(s for s in world["symbols"] if s["symbol"] == symbol)
    frames = {tf: {k: f[k] for k in FEATURES if k in f} for tf, f in market["frames"].items()}
    chosen = next(h for h in market["hypotheses"] if h["support"] is True)
    original = {"event": ref(event), "as_of": o["as_of"], "server": o["server"],
                "server_offset_seconds": o["offset"], "world_model": world["model"],
                "input_sha256": world["input_sha256"], "hypothesis": chosen,
                "alternatives": [h for h in market["hypotheses"] if h["support"] is not True],
                "frames": frames, "classification_rule": rule(frames["M15"]),
                "macro_context_record_count": len(world["context"]),
                "macro_context_used_by_hypothesis_rule": False}
    semantic = evidence_report(PinnedHistory(events))
    if semantic["journal_checkpoint"] != cp:
        raise ValueError("explanation checkpoint mismatch")
    matches = [r for r in semantic["outcomes"] if r["event_id"] == event_id and r["symbol"] == symbol]
    if len(matches) > 1:
        raise ValueError("ambiguous semantic outcome")
    if not matches:
        outcome = {"status": "DUPLICATE_EXCLUDED", "directional_hit": None,
                   "candidate_count": 0, "candidate_rows": [], "omitted_candidates": 0,
                   "selected_outcome_event": None}
    else:
        row = matches[0]
        candidates = []
        if row["status"] in ("PENDING", "RESOLVED", "FLAT_OUTCOME", "CONFLICTING_OUTCOME"):
            start, end = row["target_start"], row["target_end"]
            candidates = eligible_outcome_bars(
                o, start, end, ((later, b) for later in observations
                                if all(later[k] == o[k] for k in ("server", "offset", "symbol"))
                                for b in later["bars"] if b["start"] == start))
        candidates.sort(key=lambda x: (x[0]["as_of"], x[0]["seq"]))
        distinct = {tuple(b[k] for k in ("open", "high", "low", "close")) for _, b in candidates}
        # Keep one representative per distinct OHLC before other duplicate witnesses.
        representatives, others, seen = [], [], set()
        for later, b in candidates:
            key = tuple(b[k] for k in ("open", "high", "low", "close"))
            item = {"event": ref(by_id[later["event_id"]]), "observed_at": later["as_of"],
                    "bar": {k: b[k] for k in ("start", "end", "received_at", "open", "high", "low", "close")}}
            (others if key in seen else representatives).append(item)
            seen.add(key)
        visible = (representatives+others)[:MAX_EVIDENCE]
        outcome = {**row, "candidate_count": len(candidates), "distinct_ohlc_count": len(distinct),
                   "candidate_rows": visible, "omitted_candidates": len(candidates)-len(visible),
                   "selected_outcome_event": ref(by_id[row["outcome_event_id"]])
                   if row["outcome_event_id"] else None}
    status = outcome["status"]
    answer = ("Hipótesis archivada "+chosen["hypothesis"]+" para "+symbol+" el "+
              utc(o["as_of"])+". "+LABELS[status])
    if status == "RESOLVED":
        answer += (" La dirección coincidió." if outcome["directional_hit"]
                   else " La dirección observada contradijo la hipótesis.")
    return dict(base, status="EXPLAINED_FROM_ARCHIVE", answer=answer,
                original=original, outcome=outcome)

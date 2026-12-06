"""Bounded Spanish question router over the verified local research dashboard.

No language-model API, external data, command execution, orders or mutations.
Every answer refers to a single research snapshot; rehearsal is independent.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
import unicodedata
from pathlib import Path

try:
    from scripts.agent_command_center import build_dashboard, utc
    from scripts.agent_evidence_explanations import explain
except ModuleNotFoundError:
    from agent_command_center import build_dashboard, utc
    from agent_evidence_explanations import explain

MODEL = "LOCAL_CONVERSATIONAL_QUERY_V1"
MAX_QUESTION = 240
MAX_ROWS = 100
QUESTIONS = {
    "status": ("estado", "cual es tu estado", "como estas", "estado del agente"),
    "market": ("mercado", "como esta el mercado", "que observas", "regimenes de mercado"),
    "memory": ("memoria", "cuantos eventos tienes", "cuantas observaciones tienes", "que has aprendido"),
    "accuracy": ("aciertos", "precision direccional", "cual es tu precision", "que tan precisas son tus hipotesis"),
    "correlation": ("correlaciones", "correlacion entre activos", "como se relacionan los instrumentos"),
    "risk": ("riesgo", "reservas", "riesgo simulado", "cuanto riesgo tienes reservado"),
    "execution": ("ejecucion", "por que no operas", "puedes operar", "permisos"),
    "quality": ("calidad de datos", "errores", "datos rechazados", "hay datos desactualizados"),
    "finance": ("rentabilidad", "ganancias", "saldo", "cuanto has ganado", "rendimiento financiero"),
    "explain": ("explica hipotesis", "explica la hipotesis", "evidencia de hipotesis"),
    "help": ("ayuda", "que puedo preguntar", "preguntas"),
}
LIMITATIONS = [
    "La memoria no autentica por si sola el origen del broker.",
    "La exactitud direccional no es rentabilidad ni probabilidad calibrada.",
    "No se verifica una conexion en vivo ni se autorizan operaciones.",
]


def normalize(question):
    if not isinstance(question, str) or not 0 < len(question) <= MAX_QUESTION:
        raise ValueError("invalid question length")
    if any(unicodedata.category(c).startswith("C") for c in question):
        raise ValueError("control characters are not accepted")
    decomposed = unicodedata.normalize("NFKD", question.casefold())
    text = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(text.strip(" ¿?¡!., ").split())


def route(question):
    normalized = normalize(question)
    return next((name for name, aliases in QUESTIONS.items() if normalized in aliases), None)


def checked_symbol(symbol):
    if symbol is None:
        return None
    if (not isinstance(symbol, str) or not 1 <= len(symbol) <= 64 or
            not symbol.isascii() or
            not all(c.isalnum() or c in "._:-" for c in symbol)):
        raise ValueError("invalid exact symbol filter")
    return symbol.upper()


def bounded(rows):
    return {"rows": rows[:MAX_ROWS], "total_rows": len(rows),
            "omitted_rows": max(0, len(rows)-MAX_ROWS)}


def answer(report, question, symbol=None):
    intent = route(question)
    symbol = checked_symbol(symbol)
    if intent == "explain":
        raise ValueError("explanation requires explicit event id via query")
    if symbol is not None and intent not in ("market", "accuracy", "correlation"):
        raise ValueError("symbol filter is supported only for market, accuracy and correlation")
    semantic = report["semantic"]
    status = "ANSWERED_FROM_ARCHIVE"
    fields = {}
    if intent == "status":
        fields = {k: report[k] for k in ("agent_id", "state", "reason", "event_count", "last_event_at")}
        message = ("Estado registrado: "+fields["state"]+". Motivo: "+fields["reason"]+
                   ". Ultimo evento: "+utc(fields["last_event_at"])+".")
    elif intent == "market":
        rows = [r for r in report["market"] if symbol is None or r["symbol"] == symbol]
        fields = bounded(rows)
        if not rows:
            status = "INSUFFICIENT_EVIDENCE"
            message = "No hay observaciones validas para el instrumento o alcance solicitado."
        else:
            message = ("Hay "+str(len(rows))+" últimas observaciones válidas por fuente, desfase e instrumento. "
                       "Son registros archivados, no precios ni conexion en tiempo real.")
    elif intent == "memory":
        fields = {k: semantic[k] for k in ("unique_observations", "accepted_symbol_observations",
                                          "duplicates_excluded", "status_counts")}
        fields["event_count"] = report["event_count"]
        message = ("La memoria contiene "+str(report["event_count"])+" eventos y "+
                   str(semantic["unique_observations"])+" observaciones unicas. "
                   "No se demuestra aprendizaje predictivo solo por acumular registros.")
    elif intent == "accuracy":
        rows = [r for r in semantic["groups"] if symbol is None or r["symbol"] == symbol]
        fields = bounded(rows)
        if not any(r["resolved_nonflat"] > 0 for r in rows):
            status = "INSUFFICIENT_EVIDENCE"
            message = "No hay resultados direccionales no planos resueltos para este alcance."
        else:
            message = ("La exactitud se presenta por fuente, desfase, instrumento e hipotesis, "
                       "con sus denominadores. No equivale a una tasa de operaciones rentables.")
    elif intent == "correlation":
        rows = [{"server": g["server"], "server_offset_seconds": g["server_offset_seconds"], **p}
                for g in report["correlation"] for p in g["pairs"]
                if symbol is None or symbol in (p["left"], p["right"])]
        fields = bounded(rows)
        if not any(r["recent"]["pearson"] is not None for r in rows):
            status = "INSUFFICIENT_EVIDENCE"
            message = "No hay correlacion reciente estimable con la cobertura exigida."
        else:
            message = "Correlaciones descriptivas de rendimientos M15 sincronizados; no son senales de operacion."
    elif intent == "risk":
        rehearsal = report["rehearsal"]
        if rehearsal is None:
            status = "INSUFFICIENT_EVIDENCE"
            message = "No se proporciono una memoria de ensayo. El riesgo real no esta verificado."
        else:
            fields = {k: rehearsal[k] for k in ("scope_id", "checkpoint", "halted", "usage")}
            message = ("Reserva nominal de ensayo: "+str(rehearsal["usage"]["reserved_bps"])+
                       " puntos basicos. No es una reserva de capital real.")
    elif intent == "execution":
        fields = {"state": report["state"], "reason": report["reason"],
                  "new_order_authorized": False, "live_connection_verified": False}
        message = ("Estado registrado: "+report["state"]+". El motivo registrado es "+report["reason"]+
                   ". Este motor no habilita operaciones.")
    elif intent == "quality":
        fields = bounded(report["rejected_archives"])
        fields["stale_market_rows"] = sum(r["stale"] for r in report["market"])
        message = ("Archivos rechazados: "+str(fields["total_rows"])+
                   ". Observaciones antiguas al exportar: "+str(fields["stale_market_rows"])+
                   ". Ausencia de rechazos no autentica la fuente.")
    elif intent == "finance":
        status = "INSUFFICIENT_EVIDENCE"
        fields = {"actual_balance": None, "actual_profit": None, "profitability_verified": False}
        message = "La memoria de velas no verifica saldo, ganancias, operaciones ni rentabilidad financiera."
    elif intent == "help":
        status = "HELP"
        fields = {"supported_questions": [aliases[0] for aliases in QUESTIONS.values()],
                  "symbol_filter_intents": ["market", "accuracy", "correlation", "explain"],
                  "explain_requires": ["event_id", "symbol"]}
        message = "Estas son las consultas locales disponibles. No se interpretan instrucciones de ejecucion."
    else:
        status = "UNSUPPORTED_QUESTION"
        fields = {"supported_questions": [aliases[0] for aliases in QUESTIONS.values()]}
        message = "Pregunta no reconocida. No se ejecutan instrucciones ni se inventan respuestas."
    return {"schema": 1, "model": MODEL, "status": status, "intent": intent,
            "symbol_filter": symbol, "answer": message, "evidence": fields,
            "research_checkpoint": report["checkpoint"], "generated_at": report["generated_at"],
            "evidence_scope": "VERIFIED_JOURNAL_STRUCTURE_NOT_BROKER_AUTHENTICATION",
            "limitations": list(LIMITATIONS), "source_authentication_verified": False,
            "profitability_verified": False, "live_connection_verified": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False}


def query(db, question, now, *, symbol=None, rehearsal_db=None, event_id=None):
    # Validate before doing potentially expensive archive analysis.
    intent = route(question)
    symbol = checked_symbol(symbol)
    if intent == "explain":
        if event_id is None or symbol is None or rehearsal_db is not None:
            raise ValueError("explanation requires event id and symbol, without rehearsal DB")
        return explain(db, event_id, symbol, now)
    if event_id is not None:
        raise ValueError("event id is supported only for explanation")
    report = build_dashboard(db, now, rehearsal_db)
    return answer(report, question, symbol)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--question", required=True)
    parser.add_argument("--symbol")
    parser.add_argument("--event-id")
    parser.add_argument("--rehearsal-db", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = query(args.db, args.question, int(time.time()), symbol=args.symbol,
                       rehearsal_db=args.rehearsal_db, event_id=args.event_id)
        text = json.dumps(result, ensure_ascii=True, indent=2, allow_nan=False)
        if args.output is not None:
            if args.output.suffix.lower() != ".json":
                raise ValueError("output must be a new JSON file")
            with args.output.open("x", encoding="utf-8") as handle:
                handle.write(text+"\n")
        print(text)
    except (ValueError, TypeError, KeyError, OSError, OverflowError, sqlite3.Error) as exc:
        parser.exit(2, "GTX query rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

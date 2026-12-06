"""Local in-memory contextual dialogue over a pinned research journal.

Explicit refresh only. No broker, model API, journal mutation or executable
instructions. Context is ephemeral and never an order authorization.
"""
from __future__ import annotations

import argparse
import copy
import json
import sqlite3
import time
from pathlib import Path

try:
    from scripts.agent_memory import Journal
    from scripts.agent_command_center import dashboard_from_verified_events
    from scripts.agent_conversational_query import answer, normalize, route, checked_symbol
    from scripts.agent_evidence_explanations import explain_from_verified_events
except ModuleNotFoundError:
    from agent_memory import Journal
    from agent_command_center import dashboard_from_verified_events
    from agent_conversational_query import answer, normalize, route, checked_symbol
    from agent_evidence_explanations import explain_from_verified_events

MODEL = "PINNED_CONTEXTUAL_DIALOGUE_V1"
FOLLOWUPS = {
    "por que": "original", "que evidencia usaste": "original",
    "que la invalidaria": "invalidation",
    "que paso despues": "outcome", "acertaste": "outcome",
    "muestra las evidencias": "witnesses",
    "que limitaciones tienes": "limitations",
}
MAX_TURNS = 100


class Dialogue:
    """One operator-owned process, one pinned research snapshot at a time."""

    def __init__(self, db, now):
        self._db = Path(db)
        events = Journal(self._db).history()
        self._report = dashboard_from_verified_events(events, now)
        self._events = events
        self._selection = None
        self._explanation = None
        self._turns = 0

    def _reserve_turn(self):
        if self._turns >= MAX_TURNS:
            raise ValueError("session turn limit reached; start a new session")
        self._turns += 1

    def _result(self, status, message, evidence=None):
        return {"schema": 1, "model": MODEL, "status": status, "answer": message,
                "research_checkpoint": copy.deepcopy(self._report["checkpoint"]),
                "snapshot_generated_at": self._report["generated_at"],
                "selection": copy.deepcopy(self._selection), "turn": self._turns,
                "evidence": copy.deepcopy(evidence),
                "live_connection_verified": False, "profitability_verified": False,
                "source_authentication_verified": False, "new_order_authorized": False,
                "resource_acquisition_authorized": False}

    def select(self, event_id, symbol):
        self._reserve_turn()
        symbol = checked_symbol(symbol)
        if symbol is None:
            raise ValueError("explicit symbol required")
        explanation = explain_from_verified_events(self._events, event_id, symbol,
                                                   self._report["generated_at"])
        if explanation["status"] != "EXPLAINED_FROM_ARCHIVE":
            # Do not silently retain a prior event after an unsuccessful selection.
            self._selection = self._explanation = None
            return self._result("INSUFFICIENT_EVIDENCE", explanation["answer"], explanation)
        self._selection = {"event_id": event_id, "symbol": symbol}
        self._explanation = explanation
        return self._result("SELECTION_CONFIRMED", explanation["answer"], explanation)

    def clear(self):
        self._reserve_turn()
        self._selection = self._explanation = None
        return self._result("CONTEXT_CLEARED", "Contexto de la hipótesis eliminado.")

    def refresh(self, now):
        self._reserve_turn()
        if type(now) is not int or now < self._report["generated_at"]:
            raise ValueError("refresh clock regression")
        old = self._report["checkpoint"]
        # Journal.history verifies the complete chain and confirms the old prefix.
        events = Journal(self._db).history((old["seq"], old["event_hash"]))
        report = dashboard_from_verified_events(events, now)
        explanation = None
        if self._selection is not None:
            explanation = explain_from_verified_events(
                events, self._selection["event_id"], self._selection["symbol"], now)
            if explanation["status"] != "EXPLAINED_FROM_ARCHIVE":
                raise ValueError("selected observation no longer reproducible")
            if explanation["original"] != self._explanation["original"]:
                raise ValueError("original archived evidence changed")
        # Commit the in-memory replacement only after every validation succeeds.
        self._events, self._report, self._explanation = events, report, explanation
        return self._result("SNAPSHOT_REFRESHED", "Instantánea actualizada explícitamente.",
                            {"previous_checkpoint": old,
                             "appended_events": report["checkpoint"]["seq"]-old["seq"]})

    def ask(self, question):
        self._reserve_turn()
        normalized = normalize(question)
        followup = FOLLOWUPS.get(normalized)
        intent = route(question)
        if followup is not None or intent == "explain":
            if self._explanation is None:
                return self._result("CONTEXT_REQUIRED",
                                    "Selecciona primero un evento y un instrumento.")
            exp = self._explanation
            if followup == "original":
                return self._result("ANSWERED_FROM_PINNED_EVIDENCE",
                                    "Estas son las evidencias originales, sin incorporar datos posteriores.",
                                    exp["original"])
            if followup == "invalidation":
                return self._result("ANSWERED_FROM_PINNED_EVIDENCE",
                                    "Condición descriptiva registrada: "+
                                    exp["original"]["hypothesis"]["invalidation"],
                                    exp["original"]["hypothesis"])
            if followup == "outcome":
                return self._result("ANSWERED_FROM_PINNED_EVIDENCE", exp["answer"], exp["outcome"])
            if followup == "witnesses":
                return self._result("ANSWERED_FROM_PINNED_EVIDENCE",
                                    "Registros posteriores elegibles en la instantánea fijada.",
                                    {k: exp["outcome"][k] for k in
                                     ("status", "candidate_count", "candidate_rows", "omitted_candidates")})
            if followup == "limitations":
                return self._result("ANSWERED_FROM_PINNED_EVIDENCE",
                                    "Límites de la explicación archivada.", exp["limitations"])
            return self._result("ANSWERED_FROM_PINNED_EVIDENCE", exp["answer"], exp)
        # Only explicitly scoped informational topics inherit the selected symbol.
        symbol = (self._selection["symbol"] if self._selection is not None
                  and intent in ("market", "accuracy", "correlation") else None)
        result = answer(self._report, question, symbol)
        return self._result(result["status"], result["answer"], result)

    def handle(self, line, now):
        if not isinstance(line, str) or not 0 < len(line) <= 240:
            raise ValueError("invalid input length")
        line = line.strip()
        if line == ":actualizar":
            return self.refresh(now)
        if line == ":limpiar":
            return self.clear()
        if line.startswith(":evento "):
            parts = line.split()
            if len(parts) != 3:
                raise ValueError("usage: :evento EVENT_ID SYMBOL")
            return self.select(parts[1], parts[2])
        if line.startswith(":"):
            raise ValueError("unknown local dialogue command")
        return self.ask(line)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    args = parser.parse_args()
    try:
        session = Dialogue(args.db, int(time.time()))
        print("GTX research dialogue. :evento ID SYMBOL | :actualizar | :limpiar | :salir")
        while session._turns < MAX_TURNS:
            try:
                line = input("GTX> ")
                if line.strip() == ":salir":
                    break
                result = session.handle(line, int(time.time()))
                print(json.dumps(result, ensure_ascii=True, allow_nan=False, indent=2))
            except EOFError:
                break
            except (ValueError, TypeError, KeyError, OSError, OverflowError, sqlite3.Error) as exc:
                print("Consulta rechazada: "+str(exc))
    except (ValueError, TypeError, KeyError, OSError, OverflowError, sqlite3.Error) as exc:
        parser.exit(2, "GTX dialogue rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

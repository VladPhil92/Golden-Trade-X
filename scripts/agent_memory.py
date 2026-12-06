"""Local append-only research journal. No broker access or execution authority.

Hash chaining detects accidental corruption and supports external checkpoints.
It is not authentication against a writer with full database access.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from pathlib import Path
from typing import Callable

GENESIS_HASH = "0" * 64
MAX_PAYLOAD_BYTES = 2_000_000
STATES = {"RESEARCH", "DEMO_ACTIVE", "CAUTIOUS", "CAPITAL_PRESERVATION",
          "HIBERNATION", "EMERGENCY_STOP", "SHUTDOWN"}
SCHEMA = """
CREATE TABLE events (
    seq INTEGER PRIMARY KEY CHECK(seq >= 1),
    event_id TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL CHECK(kind IN ('INIT','CYCLE','STOP')),
    event_time INTEGER NOT NULL CHECK(event_time > 0),
    input_json TEXT NOT NULL,
    output_json TEXT NOT NULL,
    previous_hash TEXT NOT NULL,
    event_hash TEXT NOT NULL UNIQUE
);
CREATE TRIGGER events_no_update BEFORE UPDATE ON events
BEGIN SELECT RAISE(ABORT, 'append-only journal'); END;
CREATE TRIGGER events_no_delete BEFORE DELETE ON events
BEGIN SELECT RAISE(ABORT, 'append-only journal'); END;
PRAGMA user_version=1;
"""


class JournalError(ValueError):
    pass


def canonical(value: object) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    if len(data.encode("utf-8")) > MAX_PAYLOAD_BYTES:
        raise JournalError("journal payload exceeds size limit")
    return data


def strict_json(raw: str) -> object:
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise JournalError("duplicate JSON key: " + key)
            result[key] = value
        return result

    def reject(value):
        raise JournalError("nonfinite JSON constant: " + value)

    return json.loads(raw, object_pairs_hook=pairs, parse_constant=reject)


def _hash(seq: int, event_id: str, kind: str, event_time: int,
          input_json: str, output_json: str, previous: str) -> str:
    envelope = canonical([1, seq, event_id, kind, event_time, input_json, output_json, previous])
    return hashlib.sha256(envelope.encode("utf-8")).hexdigest()


def _safe_id(value: str) -> bool:
    return isinstance(value, str) and 1 <= len(value) <= 128 and all(
        c.isascii() and (c.isalnum() or c in "._:-") for c in value)


def _decode(row: sqlite3.Row) -> dict:
    return {"seq": row["seq"], "event_id": row["event_id"], "kind": row["kind"],
            "event_time": row["event_time"], "input": strict_json(row["input_json"]),
            "output": strict_json(row["output_json"]), "previous_hash": row["previous_hash"],
            "event_hash": row["event_hash"]}


def _valid_output(output: object) -> bool:
    return (isinstance(output, dict) and isinstance(output.get("state"), str)
            and output["state"] in STATES and output.get("action") == "NO_TRADE"
            and output.get("new_order_authorized") is False
            and output.get("resource_acquisition_authorized") is False)


def _verify(conn: sqlite3.Connection) -> list[dict]:
    if conn.execute("PRAGMA user_version").fetchone()[0] != 1:
        raise JournalError("unsupported journal schema")
    result = []
    previous = GENESIS_HASH
    last_time = 0
    last_state = None
    for row in conn.execute("SELECT * FROM events ORDER BY seq"):
        event = _decode(row)
        if (event["seq"] != len(result) + 1 or event["previous_hash"] != previous
                or event["event_time"] < last_time or not _safe_id(event["event_id"])
                or not _valid_output(event["output"])):
            raise JournalError("invalid journal sequence, state or chronology")
        if event["event_hash"] != _hash(event["seq"], event["event_id"], event["kind"],
                                        event["event_time"], row["input_json"], row["output_json"], previous):
            raise JournalError("journal hash mismatch")
        state = event["output"]["state"]
        if not result:
            if event["kind"] != "INIT" or event["event_id"] != "genesis" or state != "RESEARCH":
                raise JournalError("invalid genesis")
        elif event["kind"] == "INIT" or event["kind"] not in ("CYCLE", "STOP"):
            raise JournalError("invalid event kind")
        if event["kind"] == "STOP" and state not in ("SHUTDOWN", "EMERGENCY_STOP"):
            raise JournalError("invalid stop event")
        if last_state == "SHUTDOWN" and state != "SHUTDOWN":
            raise JournalError("shutdown latch violated")
        if last_state == "EMERGENCY_STOP" and state not in ("SHUTDOWN", "EMERGENCY_STOP"):
            raise JournalError("emergency latch violated")
        if last_state in ("HIBERNATION", "CAPITAL_PRESERVATION") and state not in (
                last_state, "SHUTDOWN", "EMERGENCY_STOP"):
            raise JournalError("protective latch violated")
        result.append(event)
        previous, last_time, last_state = event["event_hash"], event["event_time"], state
    if not result:
        raise JournalError("missing genesis; do not silently recreate journal")
    return result


def _insert(conn, seq, event_id, kind, event_time, inputs, output, previous):
    if not _valid_output(output):
        raise JournalError("invalid or permission-granting output")
    inp, out = canonical(inputs), canonical(output)
    h = _hash(seq, event_id, kind, event_time, inp, out, previous)
    conn.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?,?)",
                 (seq, event_id, kind, event_time, inp, out, previous, h))
    return {"seq": seq, "event_id": event_id, "kind": kind, "event_time": event_time,
            "input": inputs, "output": output, "previous_hash": previous, "event_hash": h}


class Journal:
    def __init__(self, path: Path):
        self.path = Path(path)

    def _connect(self, mode: str = "ro") -> sqlite3.Connection:
        conn = sqlite3.connect(self.path.resolve().as_uri() + "?mode=" + mode,
                               uri=True, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def initialize(self, config: dict, now: int) -> dict:
        if type(now) is not int or now <= 0:
            raise JournalError("invalid initialization time")
        canonical(config)
        # Exclusive creation; never replace an existing or damaged ledger.
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(fd)
        conn = self._connect("rw")
        try:
            conn.executescript(SCHEMA)
            with conn:
                result = _insert(conn, 1, "genesis", "INIT", now, config,
                                 {"state": "RESEARCH", "action": "NO_TRADE",
                                  "reason": "INITIALIZED_RESEARCH_ONLY",
                                  "new_order_authorized": False,
                                  "resource_acquisition_authorized": False}, GENESIS_HASH)
            return result
        finally:
            conn.close()

    def history(self, checkpoint: tuple[int, str] | None = None) -> list[dict]:
        conn = self._connect()
        try:
            events = _verify(conn)
            if checkpoint is not None:
                seq, digest = checkpoint
                if type(seq) is not int or not 1 <= seq <= len(events) or events[seq-1]["event_hash"] != digest:
                    raise JournalError("external checkpoint mismatch or truncated ledger")
            return events
        finally:
            conn.close()

    def transact(self, event_id: str, kind: str, now: int, inputs: dict,
                 evaluate: Callable[[dict, dict], dict], *,
                 validate_history: Callable[[list[dict]], object] | None = None) -> dict:
        if not _safe_id(event_id) or event_id == "genesis" or kind not in ("CYCLE", "STOP"):
            raise JournalError("invalid event identity/kind")
        if type(now) is not int or now <= 0:
            raise JournalError("invalid event time")
        input_json = canonical(inputs)
        conn = self._connect("rw")
        try:
            conn.execute("BEGIN IMMEDIATE")
            events = _verify(conn)
            # A domain validator must be pure; run under the same writer lock
            # before even returning an idempotent historical response.
            if validate_history is not None:
                validate_history(events)
            last = events[-1]
            for event in events:
                if event["event_id"] != event_id:
                    continue
                if event["kind"] != kind or canonical(event["input"]) != input_json:
                    raise JournalError("conflicting event identity")
                conn.rollback()
                return {"idempotent": True, "historical_event": event,
                        "current_state": last["output"]["state"], "new_order_authorized": False}
            if now < last["event_time"] and kind != "STOP":
                raise JournalError("clock regression")
            # Stop remains recordable on a regressed clock. Preserve both
            # actual observation time in output and monotonic ledger time.
            output = evaluate(events[0]["input"], last["output"])
            if kind == "STOP":
                output = dict(output, requested_stop_time=now)
            event = _insert(conn, last["seq"]+1, event_id, kind,
                            max(now, last["event_time"]), inputs, output, last["event_hash"])
            final_events = _verify(conn)
            if validate_history is not None:
                validate_history(final_events)
            conn.commit()
            return {"idempotent": False, "event": event,
                    "current_state": output["state"], "new_order_authorized": False}
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

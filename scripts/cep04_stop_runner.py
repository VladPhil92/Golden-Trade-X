"""CEP-04J: write-ahead stop journal and one-shot runner around the pure model.

Drives cep04_stop_handoff through an injected backend. No clocks, process
discovery or signals live here; a native backend supplies them. The journal
records the stop intent (fsync) BEFORE delivery, so a crash between intent
and delivery is visible and never retried. No MT5, capture, order, training
or retry interfaces.
"""
import json
import os

from scripts import cep04_stop_handoff as model
from scripts.cep04_resource_journal import ZERO, line, pin

MAX_RECORDS = 400
MAX_BYTES = 256 * 1024
KINDS = ("header", "begin", "observation", "intent", "delivery", "final")
TERMINAL = ("STOPPED_REVIEW_REQUIRED", "DEFERRED")


class StopJournal:
    """Exclusive new file, fsync before acknowledging each record, no resume."""

    def __init__(self, path, plan_sha256):
        self.plan_sha256 = pin(plan_sha256)
        self.count = 0
        self.bytes_written = 0
        self.previous = ZERO
        self.poisoned = False
        self.stream = open(path, "xb", buffering=0)  # noqa: SIM115
        try:
            self.record("header", {"schema": 1, "plan_sha256": plan_sha256})
        except BaseException:
            self.stream.close()
            raise

    def record(self, kind, payload):
        if kind not in KINDS or self.poisoned or self.stream.closed:
            raise ValueError("journal unavailable")
        if self.count >= MAX_RECORDS:
            raise ValueError("record budget exhausted")
        raw, checksum = line(kind, self.count, self.previous, payload)
        if self.bytes_written + len(raw) > MAX_BYTES:
            raise ValueError("journal byte budget exhausted")
        self.poisoned = True
        if self.stream.write(raw) != len(raw):
            raise OSError("short journal write")
        os.fsync(self.stream.fileno())
        self.previous = checksum
        self.count += 1
        self.bytes_written += len(raw)
        self.poisoned = False

    def close(self):
        self.stream.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def inspect_bytes(raw, expected_plan_sha256):
    """Review a stopped copy; report whether delivery may have occurred."""
    pin(expected_plan_sha256)
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("journal byte budget")
    chunks = raw.split(b"\n")
    tail = chunks.pop()
    if len(chunks) > MAX_RECORDS:
        raise ValueError("journal bounds exceeded")
    previous, kinds, final = ZERO, [], None
    delivery_ok = False
    for seq, chunk in enumerate(chunks):
        record = json.loads(chunk.decode("ascii"))
        if type(record) is not dict or set(record) != {
                "kind", "seq", "previous", "payload", "sha256"}:
            raise ValueError("invalid record")
        expected, checksum = line(record["kind"], seq, previous, record["payload"])
        if record["kind"] not in KINDS or expected != chunk + b"\n" or final is not None:
            raise ValueError("noncanonical, unknown or trailing record")
        if seq == 0 and (record["kind"] != "header" or record["payload"] != {
                "schema": 1, "plan_sha256": expected_plan_sha256}):
            raise ValueError("invalid journal header")
        if record["kind"] == "delivery":
            delivery_ok = (type(record["payload"]) is dict
                           and record["payload"].get("ok") is True)
        if record["kind"] == "final":
            final = record["payload"]
        kinds.append(record["kind"])
        previous = checksum
    if not kinds:
        raise ValueError("missing header")
    intent, delivery = "intent" in kinds, "delivery" in kinds
    if kinds.count("intent") > 1 or kinds.count("delivery") > 1 or (delivery and not intent):
        raise ValueError("stop delivered more than once or without intent")
    return {
        "status": ("COMPLETE_REVIEW_REQUIRED" if final is not None and not tail
                   else "INCOMPLETE_REVIEW_REQUIRED"),
        "intent_recorded": intent, "delivery_recorded": delivery,
        "delivery_unknown": intent and not delivery_ok,
        "final": final, "last_record_sha256": previous,
        "uncommitted_tail_bytes": len(tail),
        "acquisition_authorized": False, "training_authorized": False,
        "new_order_authorized": False,
    }


def run(backend, journal, plan, parent, worker_scope, receipts, clock_ns, sleep,
        poll_seconds=0.05):
    """Issue at most one advisory stop and follow the pure model to a terminal phase.

    backend.deliver() -> bool; backend.snapshot() -> dict with marker_plan,
    parent_exited, workers_exited, inventory_stable, exit_code.
    Any backend exception is journaled and defers; nothing is retried.
    """
    if (journal.plan_sha256 != plan or journal.count != 1
            or journal.poisoned or journal.stream.closed):
        raise ValueError("fresh journal for the exact plan required")
    state = model.begin(plan, parent, worker_scope, clock_ns(), receipts)
    journal.record("begin", {"requested_ns": state.requested_ns,
                             "parent": parent, "worker_scope": worker_scope,
                             "receipts": list(receipts)})
    delivered, attempted = False, False
    for _ in range(MAX_RECORDS - 8):
        try:
            snap = backend.snapshot()
            obs = model.Observation(
                now_ns=clock_ns(), plan=plan, parent=parent, worker_scope=worker_scope,
                receipts=receipts, marker_plan=snap["marker_plan"],
                parent_exited=snap["parent_exited"], workers_exited=snap["workers_exited"],
                inventory_stable=snap["inventory_stable"], delivery_confirmed=delivered,
                exit_code=snap["exit_code"])
            state, action = model.advance(state, obs)
        except Exception as exc:  # noqa: BLE001 - fail closed: isolate and preserve
            journal.record("final", {"phase": "DEFERRED", "reason": type(exc).__name__})
            return "DEFERRED"
        journal.record("observation", {
            "phase": state.phase, "action": action, "now_ns": obs.now_ns,
            "parent_exited": obs.parent_exited, "workers_exited": obs.workers_exited,
            "exit_code": obs.exit_code, "delivery_confirmed": delivered})
        if action == "REQUEST_STOP_ONCE":
            if attempted:
                raise RuntimeError("second stop request refused")
            attempted = True
            journal.record("intent", {})
            try:
                delivered = backend.deliver() is True
            except Exception as exc:  # noqa: BLE001 - never retry
                journal.record("delivery", {"ok": False, "reason": type(exc).__name__})
                journal.record("final", {"phase": "DEFERRED", "reason": "delivery_error"})
                return "DEFERRED"
            journal.record("delivery", {"ok": delivered})
            if not delivered:
                journal.record("final", {"phase": "DEFERRED", "reason": "delivery_failed"})
                return "DEFERRED"
        if state.phase in TERMINAL:
            journal.record("final", {"phase": state.phase})
            return state.phase
        sleep(poll_seconds)
    journal.record("final", {"phase": "DEFERRED", "reason": "iteration_budget"})
    return "DEFERRED"

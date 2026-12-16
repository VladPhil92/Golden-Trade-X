"""CEP-04J: write-ahead stop journal and one-shot runner around the pure model.

Drives cep04_stop_handoff through an injected backend. No clocks, process
discovery or signals live here; a native backend supplies them. The journal
binds plan, parent/worker identities and both receipt pins in `begin`, and
records the stop intent (fsync) BEFORE delivery, so a crash between intent
and delivery is visible and never retried. A delivery error is recorded as
effect-unknown, never as "nothing happened". No MT5, capture, order,
training or retry interfaces.
"""
import json
import os
import re

from scripts import cep04_stop_handoff as model
from scripts.cep04_resource_journal import MAX_LINE, ZERO, line, pin

MAX_RECORDS = 400
MAX_BYTES = 256 * 1024
KINDS = ("header", "begin", "observation", "intent", "delivery", "final")
TERMINAL = ("STOPPED_REVIEW_REQUIRED", "DEFERRED")
REASON = re.compile(r"^[A-Za-z0-9_]{1,64}$")


class StopJournal:
    """Exclusive new file, fsync before acknowledging each record, no resume.

    Retains the plan pin it was created for; `run` refuses any other plan.
    The cumulative byte budget is enforced before each append.
    """

    def __init__(self, path, plan_sha256):
        self.plan = pin(plan_sha256)
        self.count = 0
        self.bytes = 0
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
        if self.bytes + len(raw) > MAX_BYTES:
            raise ValueError("journal byte budget exhausted")
        self.poisoned = True
        if self.stream.write(raw) != len(raw):
            raise OSError("short journal write")
        os.fsync(self.stream.fileno())
        self.previous = checksum
        self.count += 1
        self.bytes += len(raw)
        self.poisoned = False

    def close(self):
        self.stream.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def _is(value, kind):
    return type(value) is kind


def _begin_ok(p):
    return (_is(p, dict) and set(p) == {"requested_ns", "parent", "worker_scope", "receipts"}
            and _is(p["requested_ns"], int) and p["requested_ns"] >= 0
            and all(_is(p[k], str) and model._pin(p[k]) for k in ("parent", "worker_scope"))
            and _is(p["receipts"], list) and len(p["receipts"]) == 2
            and all(_is(x, str) and model._pin(x) for x in p["receipts"]))


def _obs_ok(p):
    return (_is(p, dict) and set(p) == {
        "phase", "action", "now_ns", "parent_exited", "workers_exited",
        "exit_code", "delivery_confirmed", "marker_plan", "inventory_stable"}
        and _is(p["phase"], str) and _is(p["action"], str) and _is(p["now_ns"], int)
        and all(_is(p[k], bool) for k in ("parent_exited", "workers_exited",
                                           "delivery_confirmed", "inventory_stable"))
        and (p["marker_plan"] is None or _is(p["marker_plan"], str))
        and (p["exit_code"] is None or _is(p["exit_code"], int)))


def _delivery_ok(p):
    return (_is(p, dict) and set(p) == {"ok", "effect_unknown"} | ({"reason"} & set(p))
            and _is(p["ok"], bool) and _is(p["effect_unknown"], bool)
            and not (p["ok"] and p["effect_unknown"])
            and ("reason" not in p or (_is(p["reason"], str) and REASON.match(p["reason"]))))


def _final_ok(p, delivery):
    if not _is(p, dict) or "phase" not in p or not set(p) <= {"phase", "reason"}:
        return False
    if p["phase"] == "STOPPED_REVIEW_REQUIRED":
        return set(p) == {"phase"} and delivery is not None and delivery["ok"] is True
    return (p["phase"] == "DEFERRED" and _is(p.get("reason"), str)
            and bool(REASON.match(p["reason"]))
            and ((p["reason"] in ("delivery_failed", "delivery_error"))
                 == (delivery is not None and delivery["ok"] is False)))


def _replay_stopped(plan, begin, events):
    """A claimed controlled stop must replay the exact advisory state machine.

    This checks internal consistency, not authenticity of supplied observations.
    """
    receipts = tuple(begin["receipts"])
    state = model.begin(plan, begin["parent"], begin["worker_scope"],
                        begin["requested_ns"], receipts)
    action = None
    requested = accepted = False
    for kind, payload in events:
        if kind == "observation":
            if state.phase in TERMINAL or action == "REQUEST_STOP_ONCE":
                raise ValueError("observation after terminal or undelivered request")
            if payload["delivery_confirmed"] is not accepted:
                raise ValueError("delivery observation mismatch")
            obs = model.Observation(
                now_ns=payload["now_ns"], plan=plan, parent=begin["parent"],
                worker_scope=begin["worker_scope"], receipts=receipts,
                marker_plan=payload["marker_plan"], parent_exited=payload["parent_exited"],
                workers_exited=payload["workers_exited"],
                inventory_stable=payload["inventory_stable"],
                delivery_confirmed=accepted, exit_code=payload["exit_code"])
            state, action = model.advance(state, obs)
            if (state.phase, action) != (payload["phase"], payload["action"]):
                raise ValueError("stop observation contradicts model")
        elif kind == "intent":
            if action != "REQUEST_STOP_ONCE" or requested:
                raise ValueError("intent without model request")
            requested = True
        elif kind == "delivery":
            if not requested or accepted or payload["ok"] is not True:
                raise ValueError("successful stop requires accepted request")
            accepted, action = True, None
    if not (requested and accepted and state.phase == "STOPPED_REVIEW_REQUIRED"
            and action == "PRESERVE"):
        raise ValueError("terminal stop not established by observations")


def inspect_bytes(raw, expected_plan_sha256):
    """Strictly review a stopped copy. Never repairs or adopts a torn tail.

    Grammar: header begin observation* [intent delivery observation*] final?
    A final without delivery must be DEFERRED. A non-empty tail always means
    INCOMPLETE, whatever precedes it.
    """
    pin(expected_plan_sha256)
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("journal byte budget")
    chunks = raw.split(b"\n")
    tail = chunks.pop()
    if len(chunks) > MAX_RECORDS or len(tail) >= MAX_LINE:
        raise ValueError("journal bounds exceeded")
    previous = ZERO
    stage, intent, delivery, final, begin = "start", False, None, None, None
    events = []
    for seq, chunk in enumerate(chunks):
        record = json.loads(chunk.decode("ascii"))
        if not _is(record, dict) or set(record) != {
                "kind", "seq", "previous", "payload", "sha256"}:
            raise ValueError("invalid record")
        kind, payload = record["kind"], record["payload"]
        if kind not in KINDS:
            raise ValueError("unknown record kind")
        expected, checksum = line(kind, seq, previous, payload)
        if expected != chunk + b"\n":
            raise ValueError("noncanonical or altered record")
        if stage == "start" and kind == "header":
            if payload != {"schema": 1, "plan_sha256": expected_plan_sha256}:
                raise ValueError("invalid journal header")
            stage = "header"
        elif stage == "header" and kind == "begin" and _begin_ok(payload):
            begin, stage = payload, "observing"
        elif stage == "observing" and kind == "observation" and _obs_ok(payload):
            pass
        elif stage == "observing" and kind == "intent" and payload == {}:
            intent, stage = True, "intent"
        elif stage == "intent" and kind == "delivery" and _delivery_ok(payload):
            delivery, stage = payload, "delivered"
        elif stage == "delivered" and kind == "observation" and _obs_ok(payload):
            pass
        elif stage in ("observing", "delivered") and kind == "final" and _final_ok(payload, delivery):
            final, stage = payload, "done"
        else:
            raise ValueError("record out of order or invalid for its kind")
        if kind in ("observation", "intent", "delivery"):
            events.append((kind, payload))
        previous = checksum
    if stage == "start":
        raise ValueError("missing header")
    if final is not None and final["phase"] == "STOPPED_REVIEW_REQUIRED":
        _replay_stopped(expected_plan_sha256, begin, events)
    unknown = intent and (delivery is None or delivery["effect_unknown"])
    complete = final is not None and not tail
    return {
        "status": "COMPLETE_REVIEW_REQUIRED" if complete else "INCOMPLETE_REVIEW_REQUIRED",
        "begin": begin, "intent_recorded": intent, "delivery_recorded": delivery is not None,
        "delivery_unknown": unknown, "final": final, "last_record_sha256": previous,
        "uncommitted_tail_bytes": len(tail),
        "acquisition_authorized": False, "training_authorized": False,
        "new_order_authorized": False,
    }


def run(backend, journal, plan, parent, worker_scope, receipts, clock_ns, sleep,
        poll_seconds=0.05):
    """Issue at most one advisory stop and follow the pure model to a terminal phase.

    backend.deliver() -> bool (the stop REQUEST was accepted, not received);
    backend.snapshot() -> dict with marker_plan, parent_exited, workers_exited,
    inventory_stable, exit_code. Receipt is established only by the later
    consistent exit observation (code 130), never by deliver()'s result.
    Any backend exception is journaled and defers; nothing is retried.
    """
    if journal.plan != plan:
        raise ValueError("journal was not created for the exact plan")
    if journal.count != 1:
        raise ValueError("a fresh journal is required")
    state = model.begin(plan, parent, worker_scope, clock_ns(), receipts)
    journal.record("begin", {"requested_ns": state.requested_ns, "parent": parent,
                             "worker_scope": worker_scope, "receipts": list(receipts)})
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
            "exit_code": obs.exit_code, "delivery_confirmed": delivered,
            "marker_plan": obs.marker_plan, "inventory_stable": obs.inventory_stable})
        if action == "REQUEST_STOP_ONCE":
            if attempted:
                raise RuntimeError("second stop request refused")
            attempted = True
            journal.record("intent", {})
            try:
                delivered = backend.deliver() is True
            except Exception as exc:  # noqa: BLE001 - effect unknown, never retried
                journal.record("delivery", {"ok": False, "effect_unknown": True,
                                            "reason": type(exc).__name__})
                journal.record("final", {"phase": "DEFERRED", "reason": "delivery_error"})
                return "DEFERRED"
            journal.record("delivery", {"ok": delivered, "effect_unknown": False})
            if not delivered:
                journal.record("final", {"phase": "DEFERRED", "reason": "delivery_failed"})
                return "DEFERRED"
        if state.phase in TERMINAL:
            journal.record("final", {"phase": state.phase} if state.phase != "DEFERRED"
                           else {"phase": "DEFERRED", "reason": "model_deferred"})
            return state.phase
        sleep(poll_seconds)
    journal.record("final", {"phase": "DEFERRED", "reason": "iteration_budget"})
    return "DEFERRED"

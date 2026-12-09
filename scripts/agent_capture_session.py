"""Bounded foreground DEMO capture session, with durable slot outcomes.

Use a NEW, dedicated research journal. No trading, automatic startup,
background service, account changes or migration of an active capture.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

try:
    from scripts.agent_memory import Journal, canonical, strict_json, MAX_PAYLOAD_BYTES
    from scripts.agent_runtime import validate_config
    from scripts.agent_semantic_memory import archived_observations
except ModuleNotFoundError:
    from agent_memory import Journal, canonical, strict_json, MAX_PAYLOAD_BYTES
    from agent_runtime import validate_config
    from agent_semantic_memory import archived_observations

MODEL = "BOUNDED_CAPTURE_SESSION_V1"
PERIOD = 900
GRACE = 120
MAX_SLOTS = 96
MAX_ATTEMPTS = 3
IPC_ERROR = "agent_mt5_capture.py: error: MT5 IPC initialization failed; confirm terminal and Python installation"
# Exact, allowlisted diagnostics emitted by the read-only capture CLI.
# Unknown or partially published failures remain generic and fail closed.
CLOCK_ERRORS = {
    "GTX connection rejected: clock reference ahead by one second after bounded retries":
        "CLOCK_REFERENCE_EXHAUSTED",
    "GTX connection rejected: clock reference stale or offset incorrect; verify fresh BTCUSD tick and PC clock":
        "CLOCK_REFERENCE_AGE_REJECTED",
    "GTX connection rejected: clock reference quote unavailable":
        "CLOCK_REFERENCE_UNAVAILABLE",
    "GTX connection rejected: host clock regressed during reference retry": "CLOCK_REGRESSION",
    "GTX connection rejected: host clock regressed during capture": "CLOCK_REGRESSION",
}
CAPTURE_SCRIPT = Path(__file__).resolve().with_name("agent_mt5_capture.py")


def shape(obj, keys):
    if not isinstance(obj, dict) or set(obj) != set(keys.split()):
        raise ValueError("unexpected session fields")


def binding(server, login):
    if not isinstance(server, str) or not server.strip() or len(server) > 128:
        raise ValueError("invalid server")
    if type(login) is not int or login <= 0:
        raise ValueError("invalid DEMO login")
    return hashlib.sha256(canonical([server, login]).encode()).hexdigest()


def integer(value, lo, hi):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError("invalid session integer")
    return value


def config_check(config):
    shape(config, "model start_at slots server account_binding symbol offset")
    if config["model"] != MODEL:
        raise ValueError("invalid session model")
    start = integer(config["start_at"], 10, 2**40)
    if start % PERIOD != 10:
        raise ValueError("start must be quarter-hour boundary plus ten seconds")
    integer(config["slots"], 1, MAX_SLOTS)
    if (not isinstance(config["server"], str) or not config["server"].strip()
            or len(config["server"]) > 128):
        raise ValueError("invalid server")
    digest = config["account_binding"]
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise ValueError("invalid account binding")
    if config["symbol"] != "BTCUSD":
        raise ValueError("only BTCUSD is supported")
    if integer(config["offset"], -50400, 50400) % PERIOD:
        raise ValueError("invalid offset")


def output(reason, **extra):
    return {"state": "RESEARCH", "action": "NO_TRADE", "reason": reason,
            "new_order_authorized": False, "resource_acquisition_authorized": False, **extra}


def target(config, slot):
    return config["start_at"]+(slot-1)*PERIOD


def validate_history(events):
    validate_config(events[0]["input"])
    if len(events) < 2:
        raise ValueError("session not initialized; do not recreate the journal")
    opened = events[1]
    config = opened["input"]
    config_check(config)
    if (opened["kind"] != "CYCLE" or opened["event_id"] != "session-open"
            or opened["event_time"] >= config["start_at"]
            or opened["output"] != output("CAPTURE_SESSION_OPENED")):
        raise ValueError("invalid session opening")
    blocked = False
    counts = {"recorded": 0, "missed": 0, "ipc_exhausted": 0, "blocked": 0}
    for slot, e in enumerate(events[2:], 1):
        if blocked or slot > config["slots"]:
            raise ValueError("unexpected event after session termination")
        if e["kind"] != "CYCLE" or e["event_id"] != f"session-slot-{slot:03d}":
            raise ValueError("invalid session slot sequence")
        inp, out = e["input"], e["output"]
        if not isinstance(inp, dict):
            raise ValueError("invalid slot input")
        scheduled = target(config, slot)
        if (inp.get("slot") != slot or type(inp.get("slot")) is not int
                or inp.get("scheduled_at") != scheduled or type(inp.get("scheduled_at")) is not int
                or e["event_time"] < scheduled):
            raise ValueError("invalid slot chronology")
        reason = out["reason"]
        attempts = integer(inp.get("attempts"), 0, MAX_ATTEMPTS)
        common = "slot scheduled_at attempts"
        if reason == "MARKET_OBSERVATION_ARCHIVED":
            shape(inp, common+" perception capture_manifest original_report")
            if attempts == 0 or out != output(reason, world_model=inp["original_report"]):
                raise ValueError("invalid successful slot")
            observations, rejected = archived_observations([e])
            if rejected or len(observations) != 1:
                raise ValueError("invalid archived slot")
            o = observations[0]
            if (o["server"] != config["server"] or o["offset"] != config["offset"]
                    or o["symbol"] != config["symbol"] or not scheduled <= o["as_of"] <= scheduled+GRACE
                    or o["frame"]["last_closed_at"] != scheduled//PERIOD*PERIOD
                    or e["event_time"] > scheduled+GRACE
                    or any(not scheduled <= inp["capture_manifest"][k]["host_utc"] <= o["as_of"]
                           for k in ("clock_check_before", "clock_check_after"))
                    or any(not scheduled <= b["received_at"] <= o["as_of"]
                           for series in inp["perception"]["series"] for b in series["bars"])):
                raise ValueError("capture not attributable to scheduled slot")
            counts["recorded"] += 1
        else:
            shape(inp, common+" incident")
            incident = inp["incident"]
            if out != output(reason):
                raise ValueError("invalid incident output")
            if reason == "CAPTURE_SLOT_MISSED" and incident == "WINDOW_EXPIRED":
                if attempts != 0 or e["event_time"] <= scheduled+GRACE:
                    raise ValueError("premature missed slot")
                counts["missed"] += 1
            elif reason == "CAPTURE_IPC_EXHAUSTED" and incident == "IPC_INITIALIZATION":
                if attempts == 0:
                    raise ValueError("missing IPC attempt")
                counts["ipc_exhausted"] += 1
            elif reason == "CAPTURE_SESSION_BLOCKED" and incident in (
                    "CONNECTOR_REJECTED", "CONNECTOR_TIMEOUT", "INVALID_ARTIFACT",
                    "WINDOW_EXPIRED_DURING_CAPTURE", "CLOCK_REGRESSION",
                    "CLOCK_REFERENCE_EXHAUSTED", "CLOCK_REFERENCE_AGE_REJECTED",
                    "CLOCK_REFERENCE_UNAVAILABLE"):
                if attempts == 0:
                    raise ValueError("missing blocked attempt")
                blocked = True
                counts["blocked"] += 1
            else:
                raise ValueError("unknown slot outcome")
    return config, counts, blocked


def initialize(db, runtime_config, *, now, start, slots, server, login, offset):
    validate_config(runtime_config)
    config = {"model": MODEL, "start_at": start, "slots": slots, "server": server,
              "account_binding": binding(server, login), "symbol": "BTCUSD", "offset": offset}
    config_check(config)
    if type(now) is not int or not now < start <= now+86400:
        raise ValueError("start must be within the next 24 hours")
    j = Journal(db)
    j.initialize(runtime_config, now)
    j.transact("session-open", "CYCLE", now, config, lambda c, p: output("CAPTURE_SESSION_OPENED"),
               validate_history=None)
    validate_history(j.history())


def status(db):
    events = Journal(db).history()
    config, counts, blocked = validate_history(events)
    consumed = len(events)-2
    return {"model": MODEL, "checkpoint": {"seq": events[-1]["seq"], "event_hash": events[-1]["event_hash"]},
            "scheduled_slots": config["slots"], "consumed_slots": consumed, "counts": counts,
            "state": "BLOCKED" if blocked else "COMPLETE" if consumed == config["slots"] else "PENDING",
            "next_target_utc": target(config, consumed+1) if not blocked and consumed < config["slots"] else None,
            "new_order_authorized": False}


def read(path):
    with Path(path).open("rb") as f:
        raw = f.read(MAX_PAYLOAD_BYTES+1)
    if not raw or len(raw) > MAX_PAYLOAD_BYTES:
        raise ValueError("invalid artifact size")
    return strict_json(raw.decode("utf-8"))


def connector(config, login, terminal, timeout):
    """Only the existing read-only capture CLI; redact child output from incidents."""
    with tempfile.TemporaryDirectory(prefix="gtx-capture-") as folder:
        dest = Path(folder)/"capture"
        cmd = [sys.executable, str(CAPTURE_SCRIPT), "--terminal", str(terminal),
               "--server", config["server"], "--login", str(login), "--symbols=BTCUSD",
               "capture", "--server-offset-seconds", str(config["offset"]),
               "--bars", "32", "--output-dir", str(dest)]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            return "CONNECTOR_TIMEOUT", None
        except (OSError, UnicodeError):
            # Launch or text decoding failed. Never retain the exception text
            # (it can contain paths or account details) or retry as IPC.
            return "CONNECTOR_REJECTED", None
        if result.returncode:
            if result.returncode == 2 and not dest.exists() and isinstance(result.stderr, str):
                lines = result.stderr.strip().splitlines()
                if lines:
                    if lines[-1] == IPC_ERROR:
                        return "IPC_INITIALIZATION", None
                    if lines[-1] in CLOCK_ERRORS:
                        return CLOCK_ERRORS[lines[-1]], None
            return "CONNECTOR_REJECTED", None
        try:
            return "OK", {"perception": read(dest/"market-bundle.json"),
                          "original_report": read(dest/"world-report.json"),
                          "capture_manifest": read(dest/"capture-manifest.json")}
        except (ValueError, TypeError, OSError, UnicodeError):
            return "INVALID_ARTIFACT", None


CAPTURE_FIELDS = frozenset(("perception", "capture_manifest", "original_report"))
FAILURE_OUTCOMES = frozenset(("IPC_INITIALIZATION", "CONNECTOR_REJECTED",
                             "CONNECTOR_TIMEOUT", "INVALID_ARTIFACT", *CLOCK_ERRORS.values()))


def checked_collection(collect, config, login, terminal, timeout):
    """Normalize the connector boundary without promoting failures to IPC."""
    try:
        response = collect(config, login, terminal, timeout)
    except (OSError, UnicodeError):
        # Includes temporary-directory creation/cleanup outside subprocess.run.
        return "CONNECTOR_REJECTED", None
    if type(response) is not tuple or len(response) != 2:
        return "CONNECTOR_REJECTED", None
    outcome, data = response
    if type(outcome) is not str:
        return "CONNECTOR_REJECTED", None
    if outcome == "OK":
        if (type(data) is not dict or set(data) != CAPTURE_FIELDS
                or any(type(data[k]) is not dict for k in CAPTURE_FIELDS)):
            return "INVALID_ARTIFACT", None
        return outcome, data
    if outcome not in FAILURE_OUTCOMES or data is not None:
        return "CONNECTOR_REJECTED", None
    return outcome, None


def step(db, login, terminal, *, clock=time.time, sleep=time.sleep, collect=connector):
    """Process at most one due slot. No action before its scheduled time."""
    j = Journal(db)
    events = j.history()
    config, _, blocked = validate_history(events)
    if binding(config["server"], login) != config["account_binding"]:
        raise ValueError("account binding mismatch")
    slot = len(events)-1
    if blocked or slot > config["slots"]:
        return status(db)
    scheduled = target(config, slot)
    now = int(clock())
    if now < events[-1]["event_time"]:
        raise ValueError("clock regression")
    if now < scheduled:
        return status(db)
    inp = {"slot": slot, "scheduled_at": scheduled, "attempts": 0}
    reason = "CAPTURE_SLOT_MISSED"
    incident = "WINDOW_EXPIRED"
    if now <= scheduled+GRACE:
        for attempt in range(1, MAX_ATTEMPTS+1):
            # Recheck the prefix before every read. Concurrent writers must stop.
            if j.history()[-1]["event_hash"] != events[-1]["event_hash"]:
                raise ValueError("session changed by another writer")
            before = int(clock())
            if before < now:
                raise ValueError("clock regression")
            if before > scheduled+GRACE:
                now = before
                break
            inp["attempts"] = attempt
            outcome, data = checked_collection(collect, config, login, terminal,
                                               min(40, max(1, scheduled+GRACE-before+1)))
            now = int(clock())
            if now < before:
                # Cannot safely append a chronologically regressed event.
                raise ValueError("clock regression after connector; inspect session")
            if outcome == "IPC_INITIALIZATION":
                reason, incident = "CAPTURE_IPC_EXHAUSTED", outcome
                if attempt < MAX_ATTEMPTS and now+5 <= scheduled+GRACE:
                    sleep(5)
                    continue
                break
            if outcome == "OK":
                if now > scheduled+GRACE:
                    reason, incident = "CAPTURE_SESSION_BLOCKED", "WINDOW_EXPIRED_DURING_CAPTURE"
                else:
                    candidate = dict(inp, **data)
                    out = output("MARKET_OBSERVATION_ARCHIVED", world_model=data["original_report"])
                    synthetic = {"seq": len(events)+1, "event_id": f"session-slot-{slot:03d}",
                                 "kind": "CYCLE", "event_time": now, "input": candidate,
                                 "output": out, "event_hash": "uncommitted"}
                    try:
                        # Preflight journal serialization before the successful
                        # event is proposed for a transaction.
                        canonical(candidate)
                        canonical(out)
                        validate_history(events+[synthetic])
                    except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
                        reason, incident = "CAPTURE_SESSION_BLOCKED", "INVALID_ARTIFACT"
                    else:
                        inp, reason, incident = candidate, "MARKET_OBSERVATION_ARCHIVED", None
                break
            reason, incident = "CAPTURE_SESSION_BLOCKED", outcome
            break
    if incident is not None:
        inp["incident"] = incident
    out = (output(reason, world_model=inp["original_report"])
           if reason == "MARKET_OBSERVATION_ARCHIVED" else output(reason))

    def evaluate(c, previous):
        if previous["state"] != "RESEARCH":
            raise ValueError("research state required")
        return out

    j.transact(f"session-slot-{slot:03d}", "CYCLE", now, inp, evaluate,
               validate_history=validate_history)
    return status(db)


def run(db, login, terminal):
    terminal = Path(terminal)
    if not terminal.is_file():
        raise ValueError("explicit terminal executable required")
    previous = None
    while True:
        state = step(db, login, terminal)
        if state != previous:
            print(json.dumps(state, allow_nan=False), flush=True)
            previous = state
        if state["state"] != "PENDING":
            return state
        remaining = state["next_target_utc"]-time.time()
        if remaining > 0:
            time.sleep(min(remaining, 10))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", required=True, type=Path)
    sub = p.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("--config", required=True, type=Path)
    init.add_argument("--server", required=True)
    init.add_argument("--login", required=True, type=int)
    init.add_argument("--offset", required=True, type=int)
    init.add_argument("--slots", type=int, default=96)
    init.add_argument("--start-utc", required=True, type=int)
    sub.add_parser("status")
    launch = sub.add_parser("run")
    launch.add_argument("--login", required=True, type=int)
    launch.add_argument("--terminal", required=True, type=Path)
    launch.add_argument("--acknowledge-read-only", action="store_true")
    args = p.parse_args()
    try:
        if args.command == "init":
            initialize(args.db, read(args.config), now=int(time.time()), start=args.start_utc,
                       slots=args.slots, server=args.server, login=args.login, offset=args.offset)
        if args.command == "run":
            if not args.acknowledge_read_only:
                raise ValueError("explicit read-only acknowledgement required")
            from scripts.agent_native_mtf_operator import legacy_cli_lease
            with legacy_cli_lease("legacy-r1-session"):
                run(args.db, args.login, args.terminal)
        else:
            print(json.dumps(status(args.db), indent=2, allow_nan=False))
    except KeyboardInterrupt:
        p.exit(130, "Session stopped by operator. Resume explicitly.\n")
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError) as exc:
        p.exit(2, "Capture session rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

"""One-shot, local GTX-FIO research runtime. No background loop or broker access."""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
from pathlib import Path

try:
    from scripts.agent_control import FinancialSnapshot, OwnerPolicy, State, evaluate_state
    from scripts.agent_cognition import MarketFact, PayoffScenario, ResearchCandidate
    from scripts.agent_memory import Journal, strict_json, MAX_PAYLOAD_BYTES
    from scripts.agent_perception import build_world
except ModuleNotFoundError:
    from agent_control import FinancialSnapshot, OwnerPolicy, State, evaluate_state
    from agent_cognition import MarketFact, PayoffScenario, ResearchCandidate
    from agent_memory import Journal, strict_json, MAX_PAYLOAD_BYTES
    from agent_perception import build_world

MAX_FACTS = 256
MAX_CANDIDATES = 64
MAX_SCENARIOS = 32


def _object(value, fields):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError("unexpected object fields")
    return value


def _text(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise ValueError("invalid text field")
    return value


def _array(value, limit):
    if not isinstance(value, list) or len(value) > limit:
        raise ValueError("invalid or oversized array")
    return value


def _load(path):
    with Path(path).open("rb") as f:
        raw = f.read(MAX_PAYLOAD_BYTES + 1)
    if len(raw) > MAX_PAYLOAD_BYTES:
        raise ValueError("input file too large")
    return strict_json(raw.decode("utf-8"))


def validate_config(raw):
    _object(raw, ("schema", "agent_id", "clock_id", "policy"))
    if type(raw["schema"]) is not int or raw["schema"] != 1:
        raise ValueError("unsupported configuration schema")
    _text(raw["agent_id"])
    if raw["clock_id"] != "UTC_UNIX_SECONDS":
        raise ValueError("runtime requires UTC Unix seconds; normalize broker clock upstream")
    policy = OwnerPolicy(**_object(raw["policy"], OwnerPolicy.__dataclass_fields__))
    policy.validate()
    if policy.demo_authorized:
        raise ValueError("this runtime is research-only; DEMO authorization must be false")
    return policy


def _facts(raw):
    facts = []
    for row in _array(raw, MAX_FACTS):
        f = MarketFact(**_object(row, MarketFact.__dataclass_fields__))
        for key in ("fact_id", "source", "symbol", "unit"):
            _text(getattr(f, key))
        facts.append(f)
    if len({f.fact_id for f in facts}) != len(facts):
        raise ValueError("duplicate fact identity")
    return facts


def _candidate(raw):
    _object(raw, ResearchCandidate.__dataclass_fields__)
    for key in ("candidate_id", "strategy_id", "symbol", "evidence_id"):
        _text(raw[key])
    fact_ids = tuple(_text(x) for x in _array(raw["fact_ids"], MAX_FACTS))
    scenarios = []
    for row in _array(raw["scenarios"], MAX_SCENARIOS):
        s = PayoffScenario(**_object(row, PayoffScenario.__dataclass_fields__))
        _text(s.scenario_id)
        scenarios.append(s)
    return ResearchCandidate(**dict(raw, fact_ids=fact_ids, scenarios=tuple(scenarios)))


def _base(state, reason):
    return {"state": state.value, "reason": reason, "action": "NO_TRADE",
            "new_order_authorized": False, "resource_acquisition_authorized": False,
            "evidence_verified": False, "research_results": [], "rejected": [],
            "financial_metrics": None}


def run_cycle(journal: Journal, event_id: str, inputs: dict, now: int) -> dict:
    """Persist exactly one deterministic research cycle. No external I/O except journal."""
    if not isinstance(inputs, dict) or type(inputs.get("schema")) is not int or inputs["schema"] not in (1, 2):
        raise ValueError("unsupported cycle schema")
    fields = ("schema", "clock_id", "financial", "facts", "candidates")
    _object(inputs, fields + ("perception",) if inputs["schema"] == 2 else fields)
    if inputs["clock_id"] != "UTC_UNIX_SECONDS":
        raise ValueError("invalid cycle clock")

    def evaluate(config, previous):
        old = State(previous["state"])
        if old in (State.SHUTDOWN, State.EMERGENCY_STOP, State.HIBERNATION, State.CAPITAL_PRESERVATION):
            return _base(old, "PROTECTIVE_STATE_LATCHED")
        policy = validate_config(config)
        try:
            snapshot = FinancialSnapshot(**_object(inputs["financial"], FinancialSnapshot.__dataclass_fields__))
            control = evaluate_state(snapshot, policy, now=now, owner_shutdown=False,
                                     emergency=False, evidence_ready=False, previous=old)
        except (TypeError, ValueError, OverflowError):
            return _base(State.RESEARCH, "INVALID_FINANCIAL_INPUT")
        result = _base(control.state, control.reason)
        if control.reason == "INVALID_OR_STALE_EVIDENCE":
            return result
        result["financial_metrics"] = snapshot.metrics()
        if control.state in (State.HIBERNATION, State.CAPITAL_PRESERVATION, State.CAUTIOUS):
            return result
        if inputs["schema"] == 2:
            try:
                result["world_model"] = build_world(inputs["perception"], now)
            except (TypeError, ValueError, OverflowError) as exc:
                result["reason"] = "INVALID_PERCEPTION_INPUT"
                result["perception_error"] = str(exc)
                return result
            if result["world_model"]["status"] == "INSUFFICIENT_MARKET_DATA":
                result["reason"] = "INSUFFICIENT_MARKET_DATA"
                return result
        try:
            facts = _facts(inputs["facts"])
            candidates = _array(inputs["candidates"], MAX_CANDIDATES)
            ids = [x.get("candidate_id") for x in candidates if isinstance(x, dict)
                   and isinstance(x.get("candidate_id"), str)]
            if len(set(ids)) != len(ids):
                raise ValueError("duplicate candidate identity")
        except (TypeError, ValueError, OverflowError):
            result["reason"] = "INVALID_COGNITION_INPUT"
            return result
        for index, raw in enumerate(candidates):
            candidate_id = raw.get("candidate_id") if isinstance(raw, dict) else None
            if not isinstance(candidate_id, str) or not candidate_id.strip() or len(candidate_id) > 256:
                candidate_id = "INVALID_CANDIDATE_AT_" + str(index)
            try:
                c = _candidate(raw)
                entry = c.evaluate(facts, now)
                result["research_results"].append(entry)
            except (TypeError, ValueError, OverflowError) as exc:
                result["rejected"].append({"candidate_id": candidate_id, "reason": str(exc)})
        result["research_results"].sort(key=lambda r: (-r["research_utility_r"], r["candidate_id"]))
        result["rejected"].sort(key=lambda r: r["candidate_id"])
        result["reason"] = ("RESEARCH_EVALUATED" if candidates else
                            "WORLD_MODEL_EVALUATED" if inputs["schema"] == 2 else "NO_CANDIDATES")
        return result

    return journal.transact(event_id, "CYCLE", now, inputs, evaluate)


def stop(journal: Journal, event_id: str, now: int, emergency: bool = False) -> dict:
    if type(emergency) is not bool:
        raise ValueError("invalid stop type")

    def evaluate(config, previous):
        old = State(previous["state"])
        state = State.SHUTDOWN if not emergency or old == State.SHUTDOWN else State.EMERGENCY_STOP
        return _base(state, "OWNER_SHUTDOWN" if state == State.SHUTDOWN else "OWNER_EMERGENCY_STOP")

    return journal.transact(event_id, "STOP", now, {"emergency": emergency}, evaluate)


def status(journal: Journal, checkpoint=None) -> dict:
    events = journal.history(checkpoint)
    last = events[-1]
    return {"agent_id": events[0]["input"]["agent_id"], "event_count": len(events),
            "state": last["output"]["state"], "reason": last["output"]["reason"],
            "checkpoint": {"seq": last["seq"], "event_hash": last["event_hash"]},
            "new_order_authorized": False, "resource_acquisition_authorized": False}


def summary(journal: Journal) -> dict:
    events = journal.history()
    last = events[-1]
    cycles = [e for e in events if e["kind"] == "CYCLE"]
    counts = {}
    for e in cycles:
        reason = e["output"]["reason"]
        counts[reason] = counts.get(reason, 0) + 1
    last_cycle = cycles[-1] if cycles else None
    return {"agent_id": events[0]["input"]["agent_id"], "state": last["output"]["state"],
            "reason": last["output"]["reason"], "event_count": len(events),
            "cycle_count": len(cycles), "cycle_reasons": dict(sorted(counts.items())),
            "research_candidates_evaluated": sum(len(e["output"]["research_results"]) for e in cycles),
            "research_candidates_rejected": sum(len(e["output"]["rejected"]) for e in cycles),
            "last_cycle": {"event_id": last_cycle["event_id"], "event_time": last_cycle["event_time"],
                           "output": last_cycle["output"]} if last_cycle else None,
            "checkpoint": {"seq": last["seq"], "event_hash": last["event_hash"]},
            "new_order_authorized": False, "resource_acquisition_authorized": False,
            "scope": "RESEARCH_ONLY_NOT_BROKER_PERFORMANCE"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init")
    init.add_argument("--config", type=Path, required=True)
    cycle = commands.add_parser("cycle")
    cycle.add_argument("--event-id", required=True)
    cycle.add_argument("--input", type=Path, required=True)
    halt = commands.add_parser("stop")
    halt.add_argument("--event-id", required=True)
    halt.add_argument("--emergency", action="store_true")
    verify = commands.add_parser("status")
    verify.add_argument("--checkpoint", type=Path)
    commands.add_parser("history")
    commands.add_parser("summary")
    args = parser.parse_args()
    journal = Journal(args.db)
    now = int(time.time())
    try:
        if args.command == "init":
            config = _load(args.config)
            validate_config(config)
            result = journal.initialize(config, now)
        elif args.command == "cycle":
            result = run_cycle(journal, args.event_id, _load(args.input), now)
        elif args.command == "stop":
            result = stop(journal, args.event_id, now, args.emergency)
        elif args.command == "history":
            result = journal.history()
        elif args.command == "summary":
            result = summary(journal)
        else:
            checkpoint = None
            if args.checkpoint:
                cp = _object(_load(args.checkpoint), ("seq", "event_hash"))
                checkpoint = (cp["seq"], cp["event_hash"])
            result = status(journal, checkpoint)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, TypeError, OSError, sqlite3.Error) as exc:
        parser.exit(2, "GTX research runtime rejected request: " + str(exc) + "\n")


if __name__ == "__main__":
    main()

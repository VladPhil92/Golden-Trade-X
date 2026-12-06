"""Pinned, read-only market evidence gateway for offline GTX research."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
from pathlib import Path

from scripts.agent_capability_contracts import parse
from scripts.agent_memory import Journal, canonical
from scripts.agent_perception import TIMEFRAMES, build_world, timestamp
from scripts.agent_semantic_memory import archived_observations

MODEL = "GTX_EVIDENCE_GATEWAY_V1"
MAX_REQUEST_BYTES = 16 * 1024
MAX_PREFIX_EVENTS = 10000
MAX_ARCHIVE_AGE = 120
MAX_OUTPUT_BYTES = 4 * 1024 * 1024
HASH = re.compile(r"[0-9a-f]{64}")
SYMBOL = re.compile(r"[A-Za-z0-9_.#-]{1,64}")
FIELDS = {"schema", "checkpoint", "observation_seq", "decision_at_utc",
          "server", "offset_seconds", "symbols"}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def request(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_REQUEST_BYTES:
        raise ValueError("invalid gateway request size")
    obj = parse(raw)
    if (not isinstance(obj, dict) or set(obj) != FIELDS
            or type(obj["schema"]) is not int or obj["schema"] != 1):
        raise ValueError("invalid gateway request contract")
    cp = obj["checkpoint"]
    if (not isinstance(cp, dict) or set(cp) != {"seq", "event_hash"}
            or type(cp["seq"]) is not int or not 1 <= cp["seq"] <= MAX_PREFIX_EVENTS
            or not isinstance(cp["event_hash"], str) or not HASH.fullmatch(cp["event_hash"])):
        raise ValueError("invalid pinned checkpoint")
    seq = obj["observation_seq"]
    if type(seq) is not int or not 2 <= seq <= cp["seq"]:
        raise ValueError("observation must be in pinned prefix")
    timestamp(obj["decision_at_utc"])
    server = obj["server"]
    if not isinstance(server, str) or not 0 < len(server) <= 128 or server != server.strip():
        raise ValueError("invalid pinned server")
    offset = obj["offset_seconds"]
    if type(offset) is not int or abs(offset) > 50400 or offset % 900:
        raise ValueError("invalid pinned clock offset")
    symbols = obj["symbols"]
    if (not isinstance(symbols, list) or not 1 <= len(symbols) <= 4
            or any(not isinstance(s, str) or not SYMBOL.fullmatch(s) for s in symbols)
            or symbols != sorted(set(symbols))):
        raise ValueError("symbols must be unique, sorted and explicit")
    return obj


def require_no_authority(value):
    if any(value.get(k) is not False for k in ("new_order_authorized", "resource_acquisition_authorized")):
        raise ValueError("unexpected archived authority")


def bar_key(series, bar):
    return series["symbol"], series["timeframe"], bar["start"], bar["end"]


def bar_value(bar):
    # Receipt time may legitimately change when the same closed bar is read again.
    return tuple(bar[k] for k in ("open", "high", "low", "close", "tick_volume"))


def overlapping_conflicts(events, selected, req):
    """Compare only fully revalidated archives in the pinned prefix, same clock/source."""
    target = {bar_key(s, b): bar_value(b) for s in selected["series"] for b in s["bars"]}
    compared, conflicts = 0, set()
    for event in events:
        if event["kind"] != "CYCLE" or event["output"].get("reason") != "MARKET_OBSERVATION_ARCHIVED":
            continue
        if event["seq"] == req["observation_seq"]:
            continue
        manifest = event["input"].get("capture_manifest", {})
        if not isinstance(manifest, dict) or manifest.get("server") != req["server"]:
            continue
        # Refuse malformed archives that claim the same pinned server rather than
        # quietly discard contradictory evidence from that source.
        rows, rejected = archived_observations([event])
        if rejected or not rows:
            raise ValueError("invalid same-server archive in pinned prefix")
        require_no_authority(event["output"])
        if manifest["server_offset_seconds"] != req["offset_seconds"]:
            continue
        bundle = event["input"]["perception"]
        for s in bundle["series"]:
            for b in s["bars"]:
                key = bar_key(s, b)
                if key in target:
                    compared += 1
                    if target[key] != bar_value(b):
                        conflicts.add(key)
    return compared, sorted(conflicts)


def build_with_perception(db, raw):
    """Return the verified report and original bundle from the same journal read."""
    req = request(raw)
    cp = req["checkpoint"]
    # Journal.history verifies the whole local chain. Slice explicitly: later
    # valid events must not enter a historical decision or conflict comparison.
    events = Journal(db).history((cp["seq"], cp["event_hash"]))[:cp["seq"]]
    decision = req["decision_at_utc"]
    if events[-1]["event_time"] > decision:
        raise ValueError("checkpoint was not archived by decision time")
    if events[-1]["output"].get("state") != "RESEARCH":
        raise ValueError("pinned lifecycle state is not RESEARCH")
    event = events[req["observation_seq"] - 1]
    rows, rejected = archived_observations([event])
    if rejected or not rows:
        raise ValueError("selected archive is incomplete or invalid")
    require_no_authority(event["output"])
    selected = event["input"]["perception"]
    original = event["input"]["original_report"]
    manifest = event["input"]["capture_manifest"]
    require_no_authority(original)
    if manifest["server"] != req["server"] or manifest["server_offset_seconds"] != req["offset_seconds"]:
        raise ValueError("pinned source or clock mismatch")
    if sorted(r["symbol"] for r in rows) != req["symbols"]:
        raise ValueError("pinned symbol set mismatch")
    if {s["symbol"] for s in selected["series"]} != set(req["symbols"]):
        raise ValueError("unexpected or incomplete series symbols")
    if not original["as_of"] <= event["event_time"] <= decision:
        raise ValueError("archive not available by decision time")
    if decision - original["as_of"] > MAX_ARCHIVE_AGE:
        raise ValueError("selected observation exceeds gateway freshness ceiling")
    # No reuse of stale closed bars or expired context at the actual decision.
    world = build_world(selected, decision)
    if (world["rejected"] or world["status"] != "DESCRIPTIVE_ONLY"
            or sorted(s["symbol"] for s in world["symbols"]) != req["symbols"]
            or any(set(s["frames"]) != set(TIMEFRAMES) for s in world["symbols"])):
        raise ValueError("decision-time market/context evidence incomplete or stale")
    compared, conflicts = overlapping_conflicts(events, selected, req)
    if conflicts:
        raise ValueError("conflicting closed bars in same-server pinned evidence")
    require_no_authority(world)
    result = {
        "schema": 1, "model": MODEL, "status": "PINNED_MARKET_EVIDENCE_AVAILABLE",
        "evidence_type": "ARCHIVED_PERCEPTION_V1",
        "request_sha256": digest(raw), "checkpoint": cp,
        "decision_at_utc": decision, "observed_at_utc": original["as_of"],
        "archived_at_utc": event["event_time"], "observation_seq": event["seq"],
        "observation_event_hash": event["event_hash"], "observation_event_id": event["event_id"],
        "source": {"server": req["server"], "offset_seconds": req["offset_seconds"],
                   "symbols": req["symbols"], "clock_id": selected["clock_id"]},
        "bundle_sha256": digest(canonical(selected).encode()),
        "capture_manifest_sha256": digest(canonical(manifest).encode()),
        "world_model": world,
        "overlapping_bar_comparisons": compared,
        "same_source_conflict_found": False,
        "local_chain_verified": True, "decision_time_contract_verified": True,
        "source_authentication_verified": False, "historical_clock_attested": False,
        "independent_timestamp_verified": False, "live_state_verified": False,
        "module_execution_authorized": False, "new_order_authorized": False,
        "broker_access_authorized": False, "journal_mutation_authorized": False,
        "strategy_promotion_authorized": False, "resource_acquisition_authorized": False,
        "profitability_verified": False, "official_oos": False,
        "limitations": ["Historical pinned prefix, not a check of present lifecycle authority.",
                        "Receipt times and source labels are supplied by the archived adapter.",
                        "No cross-source equivalence or independent source authentication.",
                        "No labels, future outcomes, calibrated probabilities or trading permissions."],
    }
    # A digest binds the exact canonical body, not its truth or authenticity.
    body = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    if len(body) > MAX_OUTPUT_BYTES:
        raise ValueError("gateway report exceeds byte budget")
    result["evidence_sha256"] = digest(body)
    return result, selected


def build(db, raw):
    """Preserve the phase 9.2 report-only public contract."""
    return build_with_perception(db, raw)[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".json":
            raise ValueError("new JSON output required")
        with args.request.open("rb") as stream:
            raw = stream.read(MAX_REQUEST_BYTES + 1)
        result = build(args.db, raw)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, sort_keys=True, separators=(",", ":"), allow_nan=False)
            stream.write("\n")
        print(json.dumps({"model": MODEL, "status": result["status"],
                          "evidence_sha256": result["evidence_sha256"],
                          "new_order_authorized": False}))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, OverflowError, RecursionError) as exc:
        parser.exit(2, "Evidence gateway rejected: " + str(exc) + "\n")


if __name__ == "__main__":
    main()

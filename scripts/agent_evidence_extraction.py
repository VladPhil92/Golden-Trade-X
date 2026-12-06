"""Reproducible evidence extraction from one hash-verified research journal prefix."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
from collections import Counter
from pathlib import Path

try:
    from scripts.agent_memory import Journal, strict_json
    from scripts.agent_semantic_memory import archived_observations, evidence_report, VERSION, PERIOD
    from scripts.agent_frozen_learning import Prefix
    from scripts.agent_capture_session import MODEL as SESSION_MODEL, validate_history
    from scripts.agent_strategy_comparison import compare_observations
except ModuleNotFoundError:
    from agent_memory import Journal, strict_json
    from agent_semantic_memory import archived_observations, evidence_report, VERSION, PERIOD
    from agent_frozen_learning import Prefix
    from agent_capture_session import MODEL as SESSION_MODEL, validate_history
    from agent_strategy_comparison import compare_observations

MODEL = "QRL_EVIDENCE_DATASET_V1"
FILES = ("features.jsonl", "labels.jsonl", "exclusions.jsonl")
FEATURES = ("regime", "last_closed_at", "latest_close", "sma10", "sma30",
            "atr14_arithmetic", "atr_bps", "trend_atr", "realized_log_return_std20",
            "true_range_ratio", "prior_range_high", "prior_range_low",
            "relative_tick_volume", "breakout", "observed_gap_count",
            "observed_gap_seconds", "candle_grid_phase_seconds")
LABELS = ("status", "observed_direction", "outcome_event_id", "outcome_available_at",
          "target_bar_return", "directional_hit")
MAX_ROWS = 10000
MAX_FILE_BYTES = 64*1024**2
MAX_MANIFEST_BYTES = 65536


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("utf-8")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def identity(row):
    return (row["event_id"], row["event_hash"], row["server"], row["symbol"], row["offset"])


def index(rows):
    result = {}
    for r in rows:
        k = identity(r)
        if k in result:
            raise ValueError("duplicate evidence identity")
        result[k] = r
    return result


def extract(db, checkpoint=None):
    # Journal.history verifies the full chain and the requested prefix. Slice
    # explicitly: history(checkpoint) alone returns the complete current history.
    events = Journal(db).history(checkpoint)
    if checkpoint is not None:
        events = events[:checkpoint[0]]
    last = events[-1]
    cp = {"seq": last["seq"], "event_hash": last["event_hash"]}
    marker = any(e["event_id"] == "session-open" or (
        isinstance(e["input"], dict) and e["input"].get("model") == SESSION_MODEL) for e in events[1:])
    if marker:
        validate_history(events)
    observations, rejected = archived_observations(events)
    if len(observations) > MAX_ROWS or len(rejected) > MAX_ROWS:
        raise ValueError("dataset row limit exceeded")
    evidence = evidence_report(Prefix(events))
    comparison, duplicates = compare_observations(observations)
    if (evidence["journal_checkpoint"] != cp or duplicates != evidence["duplicates_excluded"]
            or rejected != evidence["rejected_archives"]):
        raise ValueError("inconsistent evidence contracts")
    outcomes = index(evidence["outcomes"])
    strategies = index(comparison)
    accepted = index(observations)
    if set(outcomes) != set(strategies) or not set(outcomes) <= set(accepted):
        raise ValueError("inconsistent opportunity identities")
    by_id = {e["event_id"]: e for e in events}
    features, labels, exclusions = [], [], []
    for key, row in outcomes.items():
        o = accepted[key]
        e = by_id[o["event_id"]]
        report = e["input"]["original_report"]
        world = next(s for s in report["symbols"] if s["symbol"] == o["symbol"])
        c = strategies[key]
        if any(c[k] != row[k] for k in ("as_of", "archived_at", "target_start", "target_end", "regimes")):
            raise ValueError("strategy opportunity mismatch")
        if not (row["as_of"] <= row["archived_at"] <= last["event_time"]
                and row["target_start"] == (row["as_of"]//PERIOD+1)*PERIOD
                and row["target_end"] == row["target_start"]+PERIOD):
            raise ValueError("invalid evidence chronology")
        available = row["outcome_available_at"]
        witness = by_id.get(row["outcome_event_id"])
        if available is not None and (
                witness is None or witness["seq"] <= e["seq"]
                or witness["event_time"] != available
                or not row["archived_at"] < row["target_start"] < row["target_end"] <= available
                <= last["event_time"]):
            raise ValueError("invalid outcome availability")
        if available is None and witness is not None:
            raise ValueError("unexpected outcome witness")
        row_id = digest(encoded(list(key)))
        frames = {tf: {k: f.get(k) for k in FEATURES} for tf, f in world["frames"].items()}
        features.append({"row_id": row_id, "event_id": o["event_id"], "event_hash": o["event_hash"],
                         "seq": e["seq"], "server": o["server"], "symbol": o["symbol"], "offset": o["offset"],
                         "as_of": row["as_of"], "archived_at": row["archived_at"],
                         "target_start": row["target_start"], "target_end": row["target_end"],
                         "world_model": report["model"], "perception_sha256": report["input_sha256"],
                         "hypothesis": row["hypothesis"], "expected_direction": row["expected_direction"],
                         "frames": frames, "fixed_rule_candidates": c["candidates"],
                         "prospectively_archived": row["archived_at"] < row["target_start"]})
        labels.append({"row_id": row_id, **{k: row[k] for k in LABELS},
                       "outcome_event_hash": witness["event_hash"] if witness else None,
                       "eligible_directional_label": row["status"] == "RESOLVED",
                       "strategy_comparison_status": c["status"],
                       "strategy_observed_direction": c["observed_direction"],
                       "strategy_outcome_available_at": c.get("outcome_available_at"),
                       "strategy_outcome_event_id": c.get("outcome_event_id")})
    for key, o in accepted.items():
        if key not in outcomes:
            exclusions.append({"kind": "DUPLICATE_OPPORTUNITY", "event_id": o["event_id"],
                               "event_hash": o["event_hash"], "server": o["server"], "symbol": o["symbol"],
                               "offset": o["offset"], "as_of": o["as_of"]})
    for r in rejected:
        exclusions.append({"kind": "REJECTED_ARCHIVE", **r,
                           "event_hash": by_id[r["event_id"]]["event_hash"]})
    if len(features)+duplicates != len(observations):
        raise ValueError("opportunity accounting mismatch")
    counts = dict(sorted(Counter(r["status"] for r in labels).items()))
    if counts != evidence["status_counts"]:
        raise ValueError("label accounting mismatch")
    payloads = {}
    for name, rows in zip(FILES, (features, labels, exclusions), strict=True):
        raw = b"".join(encoded(r)+b"\n" for r in rows)
        if len(raw) > MAX_FILE_BYTES:
            raise ValueError("dataset byte limit exceeded")
        payloads[name] = raw
    manifest = {"schema": 1, "model": MODEL, "semantic_model": VERSION,
                "scope": "OFFLINE_RESEARCH_EVIDENCE_ONLY", "journal_checkpoint": cp,
                "cutoff_utc": last["event_time"], "journal_state": last["output"]["state"],
                "session_contract": "VERIFIED_R1" if marker else "LEGACY_SCHEDULE_UNKNOWN",
                "accepted_symbol_observations": len(observations), "unique_opportunities": len(features),
                "duplicate_opportunities": duplicates, "rejected_archives": len(rejected),
                "label_status_counts": counts, "eligible_directional_labels": counts.get("RESOLVED", 0),
                "files": {name: {"sha256": digest(payloads[name]), "bytes": len(payloads[name]),
                                 "rows": len(rows)}
                          for name, rows in zip(FILES, (features, labels, exclusions), strict=True)},
                "source_authentication_verified": False, "historical_receipt_times_verified": False,
                "profitability_verified": False, "official_oos": False, "training_authorized": False,
                "new_order_authorized": False, "resource_acquisition_authorized": False,
                "limitations": ["Features are from archived as-of reports, not later observations.",
                                "Fixed-rule candidates are retrospectively recomputed causal features, not live signals.",
                                "Labels can change with later conflicting observations; pin the evaluation checkpoint.",
                                "Do not treat eligibility as a training split or proof of independence.",
                                "No execution prices, actual trades, costs or P&L."]}
    payloads["manifest.json"] = encoded(manifest)+b"\n"
    return manifest, payloads


def create(db, directory, checkpoint=None):
    manifest, payloads = extract(db, checkpoint)
    directory = Path(directory)
    directory.mkdir(mode=0o700, exist_ok=False)
    # Manifest is the final publication marker. Interrupted writes leave an
    # incomplete directory; do not overwrite or silently delete it.
    for name, raw in payloads.items():
        with (directory/name).open("xb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
    return manifest


def verify(db, directory, expected=None):
    directory = Path(directory)
    with (directory/"manifest.json").open("rb") as f:
        raw = f.read(MAX_MANIFEST_BYTES+1)
    if len(raw) > MAX_MANIFEST_BYTES:
        raise ValueError("manifest too large")
    declared = strict_json(raw.decode("utf-8"))
    cp = declared["journal_checkpoint"]
    pin = (cp["seq"], cp["event_hash"])
    if expected is not None and pin != expected:
        raise ValueError("unexpected dataset checkpoint")
    manifest, payloads = extract(db, pin)
    # Verify the exact deterministic bytes, not just self-declared hashes.
    for name, wanted in payloads.items():
        with (directory/name).open("rb") as f:
            if f.read(len(wanted)+1) != wanted:
                raise ValueError("dataset reproduction mismatch: "+name)
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, required=True)
    p.add_argument("--directory", type=Path, required=True)
    p.add_argument("--checkpoint-seq", type=int)
    p.add_argument("--checkpoint-hash")
    p.add_argument("command", choices=("create", "verify"))
    args = p.parse_args()
    try:
        if (args.checkpoint_seq is None) != (args.checkpoint_hash is None):
            raise ValueError("both checkpoint fields required")
        pin = None if args.checkpoint_seq is None else (args.checkpoint_seq, args.checkpoint_hash)
        fn = create if args.command == "create" else verify
        print(json.dumps(fn(args.db, args.directory, pin), indent=2, allow_nan=False))
    except (ValueError, TypeError, KeyError, AttributeError, OSError, sqlite3.Error, OverflowError) as exc:
        p.exit(2, "QRL evidence rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

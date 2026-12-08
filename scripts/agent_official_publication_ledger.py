"""CMI-02.3: bounded offline publication ledger from pinned official RSS originals.

No network, model inference, trading, or historical availability attestation.
The caller supplies stable copies and independently retained manifest digests.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from scripts.agent_memory import strict_json
from scripts.agent_official_context import (
    MODEL, SOURCES, digest, epoch, parse_feed, read_bounded,
)

MAX_SNAPSHOTS = 144
MAX_OBSERVATIONS = 30000
MAX_REPORT_BYTES = 32 * 1024 * 1024
MANIFEST_FIELDS = {"schema", "model", "started_at", "completed_at", "sources", "new_order_authorized"}
CAPTURED_FIELDS = {"source_id", "url", "status", "filename", "sha256", "bytes",
                   "received_at", "parsed_items", "rejected_items"}
UNAVAILABLE_FIELDS = {"source_id", "url", "status", "error_type"}


def _pin(value):
    if (type(value) is not str or len(value) != 64
            or any(c not in "0123456789abcdef" for c in value)):
        raise ValueError("invalid SHA-256 pin")
    return value


def _regular(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("expected regular evidence file")
    return read_bounded(path)


def _count(value):
    if type(value) is not int or value < 0:
        raise ValueError("invalid manifest count")
    return value


def _snapshot(folder, expected_pin, as_of):
    """Verify exact producer manifest and raw bytes without live-context truncation."""
    folder = Path(folder)
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("invalid snapshot directory")
    raw = _regular(folder / "manifest.json")
    pin = _pin(expected_pin)
    if digest(raw) != pin:
        raise ValueError("manifest pin mismatch")
    manifest = strict_json(raw.decode("utf-8"))
    if (not isinstance(manifest, dict) or set(manifest) != MANIFEST_FIELDS
            or type(manifest["schema"]) is not int or manifest["schema"] != 1
            or manifest["model"] != MODEL or manifest["new_order_authorized"] is not False):
        raise ValueError("unsupported snapshot manifest")
    start, end = epoch(manifest["started_at"]), epoch(manifest["completed_at"])
    if not start <= end <= as_of:
        raise ValueError("snapshot unavailable at cutoff")
    rows = manifest["sources"]
    if not isinstance(rows, list) or len(rows) != len(SOURCES):
        raise ValueError("incomplete source inventory")
    seen, expected_files, articles, source_status = set(), {"manifest.json"}, [], []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid source row")
        sid = row.get("source_id")
        if type(sid) is not str or sid not in SOURCES or sid in seen:
            raise ValueError("source identity mismatch")
        if row.get("url") != SOURCES[sid][0]:
            raise ValueError("source URL mismatch")
        seen.add(sid)
        if row.get("status") == "UNAVAILABLE":
            if set(row) != UNAVAILABLE_FIELDS or type(row["error_type"]) is not str:
                raise ValueError("invalid unavailable source")
            source_status.append({"source_id": sid, "status": "UNAVAILABLE",
                                  "parsed_items": None, "rejected_items": None})
            continue
        if row.get("status") != "CAPTURED" or set(row) != CAPTURED_FIELDS:
            raise ValueError("invalid captured source")
        filename = sid + ".rss"
        if row["filename"] != filename:
            raise ValueError("source filename mismatch")
        expected_files.add(filename)
        received = epoch(row["received_at"])
        if not start <= received <= end:
            raise ValueError("invalid receipt chronology")
        source_raw = _regular(folder / filename)
        if len(source_raw) != _count(row["bytes"]) or digest(source_raw) != _pin(row["sha256"]):
            raise ValueError("source bytes/hash mismatch")
        parsed, rejected = parse_feed(source_raw, sid, received)
        if len(parsed) != _count(row["parsed_items"]) or rejected != _count(row["rejected_items"]):
            raise ValueError("source parse mismatch")
        source_status.append({"source_id": sid,
                              "status": "PARTIAL_PARSE" if rejected else "NO_ITEMS" if not parsed else "CAPTURED",
                              "parsed_items": len(parsed), "rejected_items": rejected,
                              "received_at": received, "source_sha256": row["sha256"]})
        for article in parsed:
            articles.append(dict(article, snapshot_sha256=pin,
                                 source_sha256=row["sha256"], available_at=end))
    if {p.name for p in folder.iterdir()} != expected_files:
        raise ValueError("unexpected snapshot inventory")
    return {"manifest_sha256": pin, "started_at": start, "completed_at": end,
            "source_status": sorted(source_status, key=lambda r: r["source_id"])}, articles


def build_ledger(inputs, as_of):
    """One immutable report for an explicit set of snapshots at one cutoff.

    Exact event IDs collapse repeat sightings only. Shared URLs are potential
    variants, never inferred independent events or authenticated revisions.
    """
    epoch(as_of)
    if not isinstance(inputs, (list, tuple)) or not 1 <= len(inputs) <= MAX_SNAPSHOTS:
        raise ValueError("invalid snapshot count")
    pins, folders, snapshots, events = set(), set(), [], {}
    total = 0
    for folder, expected_pin in inputs:
        folder = Path(folder)
        identity = folder.resolve(strict=True)
        pin = _pin(expected_pin)
        if identity in folders or pin in pins:
            raise ValueError("duplicate snapshot input")
        folders.add(identity)
        pins.add(pin)
        snapshot, articles = _snapshot(folder, pin, as_of)
        snapshots.append(snapshot)
        total += len(articles)
        if total > MAX_OBSERVATIONS:
            raise ValueError("observation budget exceeded")
        for row in articles:
            key = row["event_id"]
            metadata = {k: row[k] for k in ("event_id", "source_id", "title", "url", "published_at")}
            evidence = {k: row[k] for k in ("snapshot_sha256", "source_sha256", "received_at", "available_at")}
            entry = events.setdefault(key, {"metadata": metadata, "observations": []})
            if entry["metadata"] != metadata:
                raise ValueError("event identity conflict")
            entry["observations"].append(evidence)

    result, groups = [], {}
    for event_id, entry in events.items():
        observations = sorted(entry["observations"],
                              key=lambda r: (r["available_at"], r["received_at"], r["snapshot_sha256"]))
        metadata = entry["metadata"]
        result.append(dict(metadata, observations=observations,
                           first_available_at=observations[0]["available_at"],
                           first_received_at=min(r["received_at"] for r in observations),
                           last_received_at=max(r["received_at"] for r in observations),
                           observation_count=len(observations)))
        groups.setdefault(metadata["url"], []).append(event_id)
    result.sort(key=lambda r: (r["first_available_at"], r["event_id"]))
    variants = [{"url": url, "event_ids": sorted(ids), "status": "POSSIBLE_VARIANT_OR_SHARED_PUBLICATION"}
                for url, ids in sorted(groups.items()) if len(ids) > 1]
    return {"schema": 1, "model": "OFFICIAL_PUBLICATION_LEDGER_V1", "as_of": as_of,
            "snapshots": sorted(snapshots, key=lambda r: (r["completed_at"], r["manifest_sha256"])),
            "snapshot_count": len(snapshots), "observation_count": total,
            "unique_publication_count": len(result), "repeat_observation_count": total - len(result),
            "publications": result, "possible_url_variants": variants,
            "news_coverage_complete": False, "absence_of_news_verified": False,
            "source_authentication_verified": False, "historical_vintages_verified": False,
            "cross_url_deduplication_verified": False, "revision_verified": False,
            "sentiment_verified": False, "new_order_authorized": False,
            "training_authorized": False, "network_requests_performed": False}


def publish_ledger(inputs, as_of, output):
    output = Path(output)
    destination = output.resolve()
    for folder, _ in inputs:
        if destination.is_relative_to(Path(folder).resolve(strict=True)):
            raise ValueError("output must be outside evidence directories")
    report = build_ledger(inputs, as_of)
    raw = (json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False,
                      ensure_ascii=True) + "\n").encode("utf-8")
    if len(raw) > MAX_REPORT_BYTES:
        raise ValueError("report byte budget exceeded")
    with output.open("xb") as handle:
        handle.write(raw)
    return {"report_sha256": digest(raw), "bytes": len(raw),
            "unique_publication_count": report["unique_publication_count"],
            "new_order_authorized": False, "training_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", nargs=2, metavar=("DIRECTORY", "MANIFEST_SHA256"),
                        required=True, action="append")
    parser.add_argument("--as-of", required=True, type=int)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = publish_ledger(args.snapshot, args.as_of, args.output)
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, TypeError, KeyError, OverflowError, ET.ParseError) as exc:
        parser.exit(2, f"GTX publication ledger rejected: {exc}\n")


if __name__ == "__main__":
    main()

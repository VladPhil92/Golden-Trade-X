"""Offline, cutoff-bound normalization of original native MTF evidence.

Preparatory 14.2 contract: no acquisition, features, labels or trading.
"""
from __future__ import annotations

import json

from scripts import agent_native_mtf_ledger as ledger
from scripts import agent_timeframe_registry as tf


MODEL = "GTX_NATIVE_MTF_CAUSAL_NORMALIZATION_V1"
MAX_OUTPUT_BYTES = ledger.MAX_OUTPUT_BYTES


def normalize(artifacts, profile_sha256, calendar_sha256, as_of_utc):
    """Replay the canonical ledger, then project only its verified origins.

    One profile/calendar/offset per snapshot. A retained sweep cutoff is
    a conservative local availability boundary, not an attested archive
    time. A later snapshot must never stand in for an earlier decision.
    """
    verified = ledger.consolidate(
        artifacts, profile_sha256, calendar_sha256, as_of_utc)
    originals = {}
    source = None
    for raw, sha in artifacts:
        if sha in originals:
            continue
        # Every distinct original was already screened by the ledger.
        report = json.loads(raw)["capture"]
        source = report["source"]
        by_origin = {}
        for item in report["frames"]:
            o = item["observation"]
            origin = tf.digest(tf.encoded({
                "source": o["source"], "timeframe": o["timeframe"],
                "start_utc": o["start_utc"]}))
            payload = {"end_utc": o["end_utc"], "bar": item["bar"]}
            by_origin[origin] = (o["start_utc"], payload)
        originals[sha] = by_origin

    rows = []
    for origin in verified["origins"]:
        key = origin["origin_sha256"]
        start = None
        variants = []
        for variant in origin["variants"]:
            first = variant["witnesses"][0]["artifact_sha256"]
            candidate_start, payload = originals[first][key]
            if (tf.digest(tf.encoded(payload)) != variant["payload_sha256"]
                    or (start is not None and start != candidate_start)):
                raise ValueError("normalized origin or payload mismatch")
            start = candidate_start
            variants.append({
                "payload_sha256": variant["payload_sha256"],
                "end_utc": payload["end_utc"],
                "earliest_claimed_receipt_utc": variant["earliest_claimed_receipt_utc"],
                "earliest_retained_sweep_cutoff_utc": variant["earliest_retained_sweep_cutoff_utc"],
                "witnesses": variant["witnesses"]})
        unique = origin["status"] == "UNIQUE_PAYLOAD"
        row = {
            "origin_sha256": key, "timeframe": origin["timeframe"],
            "start_utc": start, "status": origin["status"],
            "variants": variants,
            "end_utc": None, "bar": None, "available_from_retained_sweep_utc": None,
        }
        if unique:
            variant = variants[0]
            _, payload = originals[variant["witnesses"][0]["artifact_sha256"]][key]
            available = variant["earliest_retained_sweep_cutoff_utc"]
            if not start < payload["end_utc"] <= available <= as_of_utc:
                raise ValueError("normalized causal chronology mismatch")
            row.update(end_utc=payload["end_utc"], bar=payload["bar"],
                       available_from_retained_sweep_utc=available)
        rows.append(row)

    order = {name: i for i, name in enumerate(tf.FRAMES)}
    rows.sort(key=lambda r: (order[r["timeframe"]], r["start_utc"], r["origin_sha256"]))
    result = {
        "schema": 1, "model": MODEL, "profile_sha256": profile_sha256,
        "calendar_sha256": calendar_sha256, "as_of_utc": as_of_utc,
        "source": source, "server_offset_seconds": verified["server_offset_seconds"],
        "ledger_report_sha256": verified["report_sha256"],
        "artifact_count": verified["artifact_count"],
        "duplicate_artifact_count": verified["duplicate_artifact_count"],
        "frame_counts": verified["frame_counts"],
        "artifacts": verified["artifacts"], "rows": rows,
        "source_authentication_verified": False,
        "historical_artifact_availability_verified": False,
        "market_completeness_verified": False,
        "training_authorized": False, "acquisition_authorized": False,
        "new_order_authorized": False,
    }
    result["report_sha256"] = tf.digest(tf.encoded(result))
    if len(tf.encoded(result)) > MAX_OUTPUT_BYTES:
        raise ValueError("normalization output byte budget exceeded")
    return result

"""Bounded offline native multiframe ledger; no live capture or orders."""
from __future__ import annotations

from scripts import agent_timeframe_registry as tf
from scripts import agent_native_mtf_evidence as evidence
from scripts import agent_report_publication as publication

MODEL = "GTX_NATIVE_MTF_EVIDENCE_LEDGER_V1"
MAX_ARTIFACTS = 512
MAX_INPUT_BYTES = 64*1024**2
MAX_OUTPUT_BYTES = 8*1024**2


def consolidate(artifacts, profile_sha256, calendar_sha256, as_of_utc):
    """Replay pinned original bytes, deduplicate origins and quarantine revisions.

    All inputs share one profile/calendar and fixed offset. No later-cutoff
    artifact can enter an earlier ledger. No missing candle is reconstructed.
    """
    tf.pin(profile_sha256)
    tf.pin(calendar_sha256)
    cutoff = tf.integer(as_of_utc, 1, tf.MAX_TIMESTAMP-1)
    if type(artifacts) is not list or not 1 <= len(artifacts) <= MAX_ARTIFACTS:
        raise ValueError("ledger artifact inventory outside budget")
    seen, origins, retained = set(), {}, []
    total_bytes, duplicate_artifacts = 0, 0
    offset = None
    for entry in artifacts:
        if type(entry) not in (tuple, list) or len(entry) != 2:
            raise ValueError("invalid ledger input")
        raw, sha = entry
        if type(raw) is not bytes:
            raise ValueError("original artifact bytes required")
        total_bytes += len(raw)
        if total_bytes > MAX_INPUT_BYTES:
            raise ValueError("ledger input byte budget exceeded")
        if tf.digest(raw) != tf.pin(sha):
            raise ValueError("artifact digest mismatch")
        if sha in seen:
            duplicate_artifacts += 1
            continue
        screened = evidence.verify(raw, sha, profile_sha256, calendar_sha256)
        if screened["capture_as_of_utc"] > cutoff:
            raise ValueError("artifact after ledger cutoff")
        if offset is None:
            offset = screened["server_offset_seconds"]
        elif offset != screened["server_offset_seconds"]:
            raise ValueError("mixed fixed offsets in ledger")
        seen.add(sha)
        retained.append({k: screened[k] for k in (
            "artifact_sha256", "capture_sha256", "capture_as_of_utc",
            "capture_status", "rejected", "stale_or_unknown_frames")})
        for row in screened["identities"]:
            key, payload = row["origin_sha256"], row["payload_sha256"]
            origin = origins.setdefault(key, {"timeframe": row["timeframe"], "variants": {}})
            variant = origin["variants"].setdefault(payload, [])
            variant.append({"artifact_sha256": sha,
                            "received_at_utc": row["received_at_utc"],
                            "capture_as_of_utc": screened["capture_as_of_utc"],
                            "fresh": row["fresh"]})
    result_rows = []
    for key, origin in sorted(origins.items()):
        variants = []
        for payload, witnesses in sorted(origin["variants"].items()):
            ordered = sorted(witnesses, key=lambda w: (w["received_at_utc"], w["artifact_sha256"]))
            variants.append({"payload_sha256": payload,
                             "earliest_claimed_receipt_utc": ordered[0]["received_at_utc"],
                             "earliest_retained_sweep_cutoff_utc": min(
                                 w["capture_as_of_utc"] for w in ordered),
                             "witnesses": ordered})
        result_rows.append({"origin_sha256": key, "timeframe": origin["timeframe"],
                            "status": "QUARANTINED_CONFLICT" if len(variants) != 1 else "UNIQUE_PAYLOAD",
                            "variants": variants})
    frame_counts = {}
    for name in tf.FRAMES:
        selected = [r for r in result_rows if r["timeframe"] == name]
        frame_counts[name] = {"unique_origins": len(selected),
                              "conflicted_origins": sum(r["status"] == "QUARANTINED_CONFLICT" for r in selected),
                              "witnesses": sum(len(v["witnesses"]) for r in selected for v in r["variants"])}
    report = {"schema": 1, "model": MODEL, "profile_sha256": profile_sha256,
              "calendar_sha256": calendar_sha256, "as_of_utc": cutoff,
              "server_offset_seconds": offset,
              "artifact_count": len(retained), "duplicate_artifact_count": duplicate_artifacts,
              "unique_origins": len(result_rows),
              "conflicted_origins": sum(r["status"] == "QUARANTINED_CONFLICT" for r in result_rows),
              "frame_counts": frame_counts, "artifacts": sorted(retained, key=lambda x: x["artifact_sha256"]),
              "origins": result_rows, "source_authentication_verified": False,
              "historical_receipt_verified": False, "market_completeness_verified": False,
              "historical_artifact_availability_verified": False,
              "training_authorized": False, "acquisition_authorized": False,
              "new_order_authorized": False}
    report["report_sha256"] = tf.digest(tf.encoded(report))
    if len(tf.encoded(report)) > MAX_OUTPUT_BYTES:
        raise ValueError("ledger output byte budget exceeded")
    return report


def publish(output, artifacts, profile_sha256, calendar_sha256, as_of_utc):
    """Rebuild from original retained evidence, publish exclusively, never overwrite."""
    destination = publication.output_path(output, ())
    report = consolidate(artifacts, profile_sha256, calendar_sha256, as_of_utc)
    raw = tf.encoded(report)
    publication.publish_bytes(destination, raw, MAX_OUTPUT_BYTES)
    return {"ledger_sha256": tf.digest(raw), "ledger_bytes": len(raw),
            "report_sha256": report["report_sha256"], "new_order_authorized": False}

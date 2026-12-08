"""Bounded offline memory across retained native profile/calendar groups.

Rebuild from original pinned bytes; no live collection or training.
"""
from __future__ import annotations

import json

from scripts import agent_native_mtf_causal_normalization as norm
from scripts import agent_native_mtf_ledger as ledger
from scripts import agent_report_publication as publication
from scripts import agent_timeframe_registry as tf

MODEL = "GTX_NATIVE_MTF_CAMPAIGN_MEMORY_V1"
MAX_GROUPS = 32
MAX_ARTIFACTS = ledger.MAX_ARTIFACTS
MAX_INPUT_BYTES = ledger.MAX_INPUT_BYTES
MAX_OUTPUT_BYTES = ledger.MAX_OUTPUT_BYTES


def consolidate(groups, as_of_utc):
    """One source, fixed offset and profile geometry; calendar revisions explicit.

    Groups identify retained profile/calendar pairs, not proof of independent
    campaigns or a complete schedule. No earlier snapshot is reconstructed
    from later evidence. All bounds apply across the entire input.
    """
    cutoff = tf.integer(as_of_utc, 1, tf.MAX_TIMESTAMP-1)
    if type(groups) is not list or not 1 <= len(groups) <= MAX_GROUPS:
        raise ValueError("memory group inventory outside budget")
    pairs, sessions = set(), set()
    total_count = total_bytes = 0
    for group in groups:
        tf.exact(group, ("profile_sha256", "calendar_sha256", "artifacts"))
        pair = (tf.pin(group["profile_sha256"]), tf.pin(group["calendar_sha256"]))
        if pair in pairs:
            raise ValueError("duplicate profile/calendar group")
        pairs.add(pair)
        entries = group["artifacts"]
        if type(entries) is not list or not entries:
            raise ValueError("nonempty original artifact inventory required")
        total_count += len(entries)
        if total_count > MAX_ARTIFACTS:
            raise ValueError("memory artifact count exceeded")
        for entry in entries:
            if type(entry) not in (tuple, list) or len(entry) != 2 or type(entry[0]) is not bytes:
                raise ValueError("original artifact bytes required")
            total_bytes += len(entry[0])
            if total_bytes > MAX_INPUT_BYTES:
                raise ValueError("memory input byte budget exceeded")

    geometry = offset = None
    retained, origins = [], {}
    for group in sorted(groups, key=lambda g: (g["profile_sha256"], g["calendar_sha256"])):
        p, c = group["profile_sha256"], group["calendar_sha256"]
        entries = group["artifacts"]
        report = norm.normalize(entries, p, c, cutoff)
        # The normalizer replays every distinct original with these pins.
        envelope = json.loads(entries[0][0])
        profile = json.loads(envelope["profile_utf8"])
        calendar = json.loads(envelope["calendar_utf8"])
        if calendar["declared_at_utc"] > cutoff:
            raise ValueError("calendar declaration after memory cutoff")
        contract = {k: v for k, v in profile.items() if k != "calendar_sha256"}
        if geometry is None:
            geometry, offset = contract, report["server_offset_seconds"]
        elif tf.encoded(geometry) != tf.encoded(contract) or offset != report["server_offset_seconds"]:
            raise ValueError("incompatible source, geometry, cadence or fixed offset")
        sessions.update((s["start_utc"], s["end_utc"]) for s in calendar["sessions"])
        retained.append({
            "profile_sha256": p, "calendar_sha256": c,
            "calendar_declared_at_utc": calendar["declared_at_utc"],
            "coverage_start_utc": calendar["coverage_start_utc"],
            "coverage_end_utc": calendar["coverage_end_utc"],
            "normalization_report_sha256": report["report_sha256"],
            "ledger_report_sha256": report["ledger_report_sha256"],
            "artifact_count": report["artifact_count"],
            "duplicate_artifact_count": report["duplicate_artifact_count"],
            "frame_counts": report["frame_counts"], "artifacts": report["artifacts"],
        })
        for row in report["rows"]:
            key = row["origin_sha256"]
            target = origins.setdefault(key, {
                "origin_sha256": key, "timeframe": row["timeframe"],
                "start_utc": row["start_utc"], "variants": {}})
            if (target["timeframe"], target["start_utc"]) != (row["timeframe"], row["start_utc"]):
                raise ValueError("inconsistent origin identity")
            for variant in row["variants"]:
                payload = variant["payload_sha256"]
                merged = target["variants"].setdefault(payload, {
                    "payload_sha256": payload, "end_utc": variant["end_utc"],
                    "bar": None, "witnesses": []})
                if merged["end_utc"] != variant["end_utc"]:
                    raise ValueError("inconsistent payload boundary")
                if row["status"] == "UNIQUE_PAYLOAD":
                    merged["bar"] = row["bar"]
                merged["witnesses"].extend(
                    dict(w, profile_sha256=p, calendar_sha256=c)
                    for w in variant["witnesses"])

    # Only explicit contradictory intervals fail. An omitted interval is
    # not evidence of closure, and new declarations need not cover old dates.
    previous_end = 0
    for start, end in sorted(sessions):
        if start < previous_end:
            raise ValueError("contradictory declared daily session intervals")
        previous_end = end

    rows = []
    for target in origins.values():
        variants = []
        unique = len(target["variants"]) == 1
        bar = end = available = None
        for item in sorted(target["variants"].values(), key=lambda v: v["payload_sha256"]):
            witnesses = sorted(item["witnesses"], key=lambda w: (
                w["received_at_utc"], w["capture_as_of_utc"], w["artifact_sha256"]))
            earliest = min(w["capture_as_of_utc"] for w in witnesses)
            variants.append({
                "payload_sha256": item["payload_sha256"], "end_utc": item["end_utc"],
                "earliest_claimed_receipt_utc": witnesses[0]["received_at_utc"],
                "earliest_retained_sweep_cutoff_utc": earliest, "witnesses": witnesses})
            if unique:
                bar, end, available = item["bar"], item["end_utc"], earliest
                if bar is None or not target["start_utc"] < end <= available <= cutoff:
                    raise ValueError("invalid memory availability")
        rows.append({
            "origin_sha256": target["origin_sha256"], "timeframe": target["timeframe"],
            "start_utc": target["start_utc"], "end_utc": end, "bar": bar,
            "available_from_retained_sweep_utc": available,
            "status": "UNIQUE_PAYLOAD" if unique else "QUARANTINED_CONFLICT",
            "variants": variants})
    order = {name: i for i, name in enumerate(tf.FRAMES)}
    rows.sort(key=lambda r: (order[r["timeframe"]], r["start_utc"], r["origin_sha256"]))
    counts = {}
    for name in tf.FRAMES:
        selected = [r for r in rows if r["timeframe"] == name]
        counts[name] = {
            "unique_origins": len(selected),
            "conflicted_origins": sum(r["status"] == "QUARANTINED_CONFLICT" for r in selected),
            "witnesses": sum(len(v["witnesses"]) for r in selected for v in r["variants"])}
    result = {
        "schema": 1, "model": MODEL, "as_of_utc": cutoff,
        "source": geometry["source"], "profile_geometry_sha256": tf.digest(tf.encoded(geometry)),
        "server_offset_seconds": offset, "group_count": len(retained),
        "artifact_count": sum(g["artifact_count"] for g in retained),
        "duplicate_artifact_count": sum(g["duplicate_artifact_count"] for g in retained),
        "groups": retained, "frame_counts": counts, "rows": rows,
        "calendar_completeness_verified": False, "campaign_continuity_verified": False,
        "source_authentication_verified": False, "historical_artifact_availability_verified": False,
        "market_completeness_verified": False, "training_authorized": False,
        "acquisition_authorized": False, "new_order_authorized": False,
    }
    result["report_sha256"] = tf.digest(tf.encoded(result))
    if len(tf.encoded(result)) > MAX_OUTPUT_BYTES:
        raise ValueError("memory output byte budget exceeded")
    return result


def publish(output, groups, as_of_utc):
    """Publish a new immutable-by-convention report; never replace a path."""
    destination = publication.output_path(output, ())
    report = consolidate(groups, as_of_utc)
    raw = tf.encoded(report)
    publication.publish_bytes(destination, raw, MAX_OUTPUT_BYTES)
    return {"memory_sha256": tf.digest(raw), "memory_bytes": len(raw),
            "report_sha256": report["report_sha256"], "new_order_authorized": False}

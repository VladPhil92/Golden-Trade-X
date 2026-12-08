"""Bounded prospective seven-frame campaign plan and offline slot reconciliation.

No scheduler, terminal access, automatic recovery, order or training authority.
"""
from __future__ import annotations

import json

from scripts import agent_timeframe_registry as tf
from scripts import agent_daily_session_calendar as calendar
from scripts import agent_native_mtf_evidence as evidence
from scripts import agent_native_mtf_ledger as ledger
from scripts import agent_report_publication as publication

MODEL = "GTX_NATIVE_MTF_CAMPAIGN_PLAN_V1"
MAX_PLAN_BYTES = 8192
MAX_SLOTS = 300
CADENCE = 60
MAX_INPUT_BYTES = ledger.MAX_INPUT_BYTES


def parse_plan(raw, expected_sha, profile_raw, calendar_raw):
    """A preregistered minute-slot plan, not permission to begin a session."""
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_PLAN_BYTES:
        raise ValueError("campaign plan byte budget exceeded")
    if tf.digest(raw) != tf.pin(expected_sha):
        raise ValueError("campaign plan digest mismatch")
    try:
        p = json.loads(raw.decode("utf-8"), object_pairs_hook=tf.strict_object,
                       parse_constant=calendar.reject_constant)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("invalid campaign plan encoding") from exc
    tf.exact(p, ("schema", "model", "profile_sha256", "calendar_sha256",
                 "server_offset_seconds", "declared_at_utc", "start_utc",
                 "slot_count", "cadence_seconds"))
    if type(p["schema"]) is not int or p["schema"] != 1 or p["model"] != MODEL:
        raise ValueError("unsupported campaign plan")
    profile = tf.parse_profile(profile_raw, p["profile_sha256"])
    calendar.parse_calendar(calendar_raw, profile_raw, p["profile_sha256"])
    if (p["calendar_sha256"] != tf.digest(calendar_raw)
            or profile["observation_interval_seconds"] != CADENCE
            or type(p["cadence_seconds"]) is not int or p["cadence_seconds"] != CADENCE):
        raise ValueError("campaign profile/calendar/cadence mismatch")
    offset = tf.integer(p["server_offset_seconds"], -50400, 50400)
    if offset % 900:
        raise ValueError("invalid campaign fixed offset")
    declared = tf.integer(p["declared_at_utc"], 1, tf.MAX_TIMESTAMP-1)
    start = tf.integer(p["start_utc"], 1, tf.MAX_TIMESTAMP-1)
    count = tf.integer(p["slot_count"], 1, MAX_SLOTS)
    if not declared < start or start % CADENCE != 10 or start+count*CADENCE >= tf.MAX_TIMESTAMP:
        raise ValueError("invalid prospective minute slot geometry")
    return p


def reconcile(plan_raw, plan_sha, profile_raw, calendar_raw, entries, as_of_utc):
    """Verify original artifacts assigned to slots; report only observed evidence.

    entries: list of (slot number, original artifact bytes, independent SHA).
    A slot is closed only after its exclusive deadline. Missing entries are
    evidence gaps, never proven collector outages or reconstructed candles.
    """
    plan = parse_plan(plan_raw, plan_sha, profile_raw, calendar_raw)
    cutoff = tf.integer(as_of_utc, 1, tf.MAX_TIMESTAMP-1)
    if cutoff < plan["declared_at_utc"]:
        raise ValueError("cutoff precedes declared plan")
    n, start = plan["slot_count"], plan["start_utc"]
    if type(entries) is not list or len(entries) > n:
        raise ValueError("invalid slot artifact inventory")
    seen, retained = set(), {}
    total = 0
    for entry in entries:
        if type(entry) not in (tuple, list) or len(entry) != 3:
            raise ValueError("invalid slot artifact entry")
        index, raw, sha = entry
        index = tf.integer(index, 1, n)
        if type(raw) is not bytes:
            raise ValueError("original artifact bytes required")
        total += len(raw)
        if total > MAX_INPUT_BYTES:
            raise ValueError("campaign input byte budget exceeded")
        if index in retained or sha in seen:
            raise ValueError("duplicate slot or artifact")
        screen = evidence.verify(raw, sha, plan["profile_sha256"], plan["calendar_sha256"])
        due = start+(index-1)*CADENCE
        if not due <= screen["capture_started_at_utc"] <= screen["capture_as_of_utc"] < due+CADENCE:
            raise ValueError("capture outside assigned prospective slot")
        if screen["capture_as_of_utc"] > cutoff or screen["server_offset_seconds"] != plan["server_offset_seconds"]:
            raise ValueError("capture cutoff or fixed offset mismatch")
        seen.add(sha)
        retained[index] = screen
    rows = []
    counts = {"COMPLETE_ARTIFACT": 0, "PARTIAL_ARTIFACT": 0,
              "MISSING_EVIDENCE": 0, "OPEN_WINDOW": 0, "NOT_DUE": 0}
    for i in range(1, n+1):
        due = start+(i-1)*CADENCE
        row = {"slot": i, "due_utc": due, "deadline_utc": due+CADENCE}
        if i in retained:
            r = retained[i]
            status = ("COMPLETE_ARTIFACT" if r["capture_status"] == "SEVEN_FRAME_PILOT_COMPLETE"
                      else "PARTIAL_ARTIFACT")
            row.update(artifact_sha256=r["artifact_sha256"],
                       capture_as_of_utc=r["capture_as_of_utc"],
                       verified_frame_count=r["verified_frame_count"])
        elif cutoff >= due+CADENCE:
            status = "MISSING_EVIDENCE"
        elif cutoff >= due:
            status = "OPEN_WINDOW"
        else:
            status = "NOT_DUE"
        row["status"] = status
        counts[status] += 1
        rows.append(row)
    result = {"schema": 1, "model": "GTX_NATIVE_MTF_SLOT_RECONCILIATION_V1",
              "plan_sha256": plan_sha, "as_of_utc": cutoff,
              "slot_count": n, "counts": counts, "slots": rows,
              "all_slots_elapsed": cutoff >= start+n*CADENCE,
              "source_authentication_verified": False, "training_authorized": False,
              "acquisition_authorized": False, "new_order_authorized": False}
    result["report_sha256"] = tf.digest(tf.encoded(result))
    return result

CHECKPOINT_MODEL = "GTX_NATIVE_MTF_CAMPAIGN_CHECKPOINT_V1"
MAX_CHECKPOINT_BYTES = 256*1024
MAX_CHECKPOINT_SEQUENCE = 10000


def checkpoint(plan_raw, plan_sha, profile_raw, calendar_raw, entries, as_of_utc,
               *, previous_raw=None, previous_sha256=None):
    """Build an immutable checkpoint from original evidence.

    Reconstruct the externally pinned predecessor before advancing. A
    previously closed missing slot is frozen: newly discovered evidence
    requires a separate review, never a silent historical correction.
    This verifies one predecessor link, not independent archival timing
    or the entire historical chain.
    """
    current = reconcile(plan_raw, plan_sha, profile_raw, calendar_raw,
                        entries, as_of_utc)
    sequence = 1
    parent = None
    if previous_raw is not None or previous_sha256 is not None:
        if (type(previous_raw) is not bytes
                or not 0 < len(previous_raw) <= MAX_CHECKPOINT_BYTES
                or tf.digest(previous_raw) != tf.pin(previous_sha256)):
            raise ValueError("previous checkpoint size or digest mismatch")
        try:
            prev = json.loads(previous_raw.decode("utf-8"),
                              object_pairs_hook=tf.strict_object,
                              parse_constant=calendar.reject_constant)
            tf.exact(prev, ("schema", "model", "sequence", "previous_checkpoint_sha256",
                            "plan_sha256", "reconciliation",
                            "historical_availability_verified", "training_authorized",
                            "acquisition_authorized", "new_order_authorized"))
            if (type(prev["schema"]) is not int or prev["schema"] != 1
                    or prev["model"] != CHECKPOINT_MODEL or prev["plan_sha256"] != plan_sha
                    or any(prev[k] is not False for k in
                           ("historical_availability_verified", "training_authorized",
                            "acquisition_authorized", "new_order_authorized"))):
                raise ValueError("invalid previous checkpoint identity or authority")
            prior_sequence = tf.integer(prev["sequence"], 1, MAX_CHECKPOINT_SEQUENCE-1)
            if prior_sequence == 1:
                if prev["previous_checkpoint_sha256"] is not None:
                    raise ValueError("genesis checkpoint has predecessor")
            else:
                tf.pin(prev["previous_checkpoint_sha256"])
            old = prev["reconciliation"]
            old_cutoff = tf.integer(old["as_of_utc"], 1, tf.MAX_TIMESTAMP-1)
            if as_of_utc <= old_cutoff:
                raise ValueError("checkpoint cutoff must advance")
            slots = old["slots"]
            if type(slots) is not list or len(slots) != current["slot_count"]:
                raise ValueError("invalid previous slot inventory")
            by_slot = {entry[0]: entry for entry in entries}
            previous_entries = []
            for index, row in enumerate(slots, 1):
                if type(row) is not dict or type(row.get("slot")) is not int or row["slot"] != index:
                    raise ValueError("invalid previous slot identity")
                if row.get("status") in ("COMPLETE_ARTIFACT", "PARTIAL_ARTIFACT"):
                    original = by_slot.get(index)
                    if original is None or original[2] != row.get("artifact_sha256"):
                        raise ValueError("previous observation missing or replaced")
                    previous_entries.append(original)
                elif row.get("status") == "MISSING_EVIDENCE" and index in by_slot:
                    raise ValueError("closed missing slot cannot be silently revised")
            reconstructed = reconcile(plan_raw, plan_sha, profile_raw, calendar_raw,
                                      previous_entries, old_cutoff)
            if tf.encoded(old) != tf.encoded(reconstructed):
                raise ValueError("previous reconciliation does not reproduce")
            if tf.encoded(prev) != previous_raw:
                raise ValueError("noncanonical previous checkpoint bytes")
            sequence = prior_sequence+1
            parent = previous_sha256
        except (KeyError, TypeError, UnicodeError, RecursionError, OverflowError) as exc:
            raise ValueError("malformed previous checkpoint") from exc
    result = {"schema": 1, "model": CHECKPOINT_MODEL, "sequence": sequence,
              "previous_checkpoint_sha256": parent, "plan_sha256": plan_sha,
              "reconciliation": current, "historical_availability_verified": False,
              "training_authorized": False, "acquisition_authorized": False,
              "new_order_authorized": False}
    if len(tf.encoded(result)) > MAX_CHECKPOINT_BYTES:
        raise ValueError("checkpoint output byte budget exceeded")
    return result


def publish_checkpoint(output, plan_raw, plan_sha, profile_raw, calendar_raw,
                       entries, as_of_utc, **previous):
    """Publish a new checkpoint exclusively; caller retains returned byte pin."""
    destination = publication.output_path(output, ())
    if not destination.parent.is_dir():
        raise FileNotFoundError("checkpoint output directory unavailable")
    result = checkpoint(plan_raw, plan_sha, profile_raw, calendar_raw,
                        entries, as_of_utc, **previous)
    raw = tf.encoded(result)
    publication.publish_bytes(destination, raw, MAX_CHECKPOINT_BYTES)
    return {"checkpoint_sha256": tf.digest(raw), "checkpoint_bytes": len(raw),
            "sequence": result["sequence"], "as_of_utc": as_of_utc,
            "new_order_authorized": False}

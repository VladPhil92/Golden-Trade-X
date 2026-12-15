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
    n = plan["slot_count"]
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
        retained[index] = _project_verified_screen(plan, index, screen, cutoff)
        seen.add(sha)
    return _report_from_verified_slots(plan, plan_sha, retained, cutoff)


def _project_verified_screen(plan, index, screen, cutoff):
    """Internal only: project a screen just returned by evidence.verify."""
    index = tf.integer(index, 1, plan["slot_count"])
    due = plan["start_utc"]+(index-1)*CADENCE
    if not due <= screen["capture_started_at_utc"] <= screen["capture_as_of_utc"] < due+CADENCE:
        raise ValueError("capture outside assigned prospective slot")
    if screen["capture_as_of_utc"] > cutoff or screen["server_offset_seconds"] != plan["server_offset_seconds"]:
        raise ValueError("capture cutoff or fixed offset mismatch")
    return {key: screen[key] for key in ("artifact_sha256", "capture_status",
                                          "capture_as_of_utc", "verified_frame_count")}


def _report_from_verified_slots(plan, plan_sha, retained, cutoff):
    """Render ephemeral verified projections, never an input/report import API.

    Callers must verify original bytes and enforce their byte budget first.
    No persisted projection is accepted by reconcile() or the runtime.
    """
    cutoff = tf.integer(cutoff, 1, tf.MAX_TIMESTAMP-1)
    if cutoff < plan["declared_at_utc"]:
        raise ValueError("cutoff precedes declared plan")
    n, start = plan["slot_count"], plan["start_utc"]
    seen = set()
    for index, screen in retained.items():
        tf.integer(index, 1, n)
        sha = screen["artifact_sha256"]
        if sha in seen:
            raise ValueError("duplicate slot or artifact")
        if screen["capture_as_of_utc"] > cutoff:
            raise ValueError("capture cutoff or fixed offset mismatch")
        seen.add(sha)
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


def prepare_plan(profile_raw, calendar_raw, *, expected_profile_sha256,
                 expected_calendar_sha256, server_offset_seconds,
                 declared_at_utc, start_utc, slot_count):
    """Prepare canonical prospective plan bytes from independently retained inputs.

    Extra authoring checks leave the legacy parser/reconciler unchanged.
    Calendar coverage is a declared claim, never a broker attestation.
    """
    profile = tf.parse_profile(profile_raw, expected_profile_sha256)
    schedule = calendar.parse_calendar(calendar_raw, profile_raw, expected_profile_sha256)
    if tf.digest(calendar_raw) != tf.pin(expected_calendar_sha256):
        raise ValueError("independent calendar pin mismatch")
    p = {"schema": 1, "model": MODEL,
         "profile_sha256": expected_profile_sha256,
         "calendar_sha256": expected_calendar_sha256,
         "server_offset_seconds": server_offset_seconds,
         "declared_at_utc": declared_at_utc, "start_utc": start_utc,
         "slot_count": slot_count, "cadence_seconds": CADENCE}
    raw = tf.encoded(p)
    pin = tf.digest(raw)
    parse_plan(raw, pin, profile_raw, calendar_raw)
    end = start_utc+slot_count*CADENCE
    if schedule["declared_at_utc"] > declared_at_utc:
        raise ValueError("calendar not declared at plan preparation")
    if not schedule["coverage_start_utc"] <= start_utc < end <= schedule["coverage_end_utc"]:
        raise ValueError("declared calendar does not cover planned window")
    if not any(row["end_utc"] <= start_utc for row in schedule["sessions"]):
        raise ValueError("no declared prior closed daily candle")
    # A sweep is a witness, not one new candle for every timeframe.
    report = {"schema": 1, "model": "GTX_NATIVE_MTF_PLAN_PREPARATION_V1",
              "status": "OFFLINE_PLAN_PREPARED_REVIEW_REQUIRED",
              "plan_sha256": pin, "profile_sha256": expected_profile_sha256,
              "calendar_sha256": expected_calendar_sha256,
              "declared_at_utc": declared_at_utc, "start_utc": start_utc,
              "end_utc": end, "slot_count": slot_count,
              "frames": [row["timeframe"] for row in profile["frames"]],
              "nominal_duration_seconds": slot_count*CADENCE,
              "maximum_frame_witnesses": slot_count*len(profile["frames"]),
              "calendar_authentication_verified": False,
              "market_open_verified": False, "terminal_connected": False,
              "resource_policy_accepted": False, "acquisition_authorized": False,
              "training_authorized": False, "new_order_authorized": False}
    return raw, report



def compare_plan_windows(first_raw, first_sha, second_raw, second_sha,
                         profile_raw, calendar_raw):
    """Compare two separately pinned plans, not their executed evidence.

    The first R4 pair deliberately uses one retained profile/calendar and
    fixed offset. A gap is reported, never filled. Both plans must have
    been declared before the first start for the preregistration screen.
    """
    first = parse_plan(first_raw, first_sha, profile_raw, calendar_raw)
    second = parse_plan(second_raw, second_sha, profile_raw, calendar_raw)
    if first_sha == second_sha:
        raise ValueError("distinct campaign plans required")
    if first["server_offset_seconds"] != second["server_offset_seconds"]:
        raise ValueError("campaign fixed offset mismatch")
    # Replay the authoring checks, including prospective calendar coverage.
    for plan in (first, second):
        prepare_plan(
            profile_raw, calendar_raw,
            expected_profile_sha256=plan["profile_sha256"],
            expected_calendar_sha256=plan["calendar_sha256"],
            server_offset_seconds=plan["server_offset_seconds"],
            declared_at_utc=plan["declared_at_utc"],
            start_utc=plan["start_utc"], slot_count=plan["slot_count"],
        )
    first_end = first["start_utc"] + first["slot_count"] * CADENCE
    second_end = second["start_utc"] + second["slot_count"] * CADENCE
    gap = second["start_utc"] - first_end
    if gap < 0:
        raise ValueError("overlapping or reversed campaign windows")
    declared_before_first = second["declared_at_utc"] < first["start_utc"]
    report = {
        "schema": 1, "model": "GTX_NATIVE_MTF_PLAN_WINDOW_REVIEW_V1",
        "status": "PLAN_WINDOWS_REVIEW_REQUIRED",
        "first_plan_sha256": first_sha, "second_plan_sha256": second_sha,
        "profile_sha256": first["profile_sha256"],
        "calendar_sha256": first["calendar_sha256"],
        "server_offset_seconds": first["server_offset_seconds"],
        "first_start_utc": first["start_utc"], "first_end_utc": first_end,
        "second_start_utc": second["start_utc"], "second_end_utc": second_end,
        "first_declared_at_utc": first["declared_at_utc"],
        "second_declared_at_utc": second["declared_at_utc"],
        "gap_seconds": gap, "gap_slots": gap // CADENCE,
        "planned_windows_adjacent": gap == 0,
        "both_declared_before_first_start": declared_before_first,
        "independent_preregistration_verified": False,
        "runtime_continuity_verified": False,
        "market_completeness_verified": False,
        "source_authentication_verified": False,
        "acquisition_authorized": False, "training_authorized": False,
        "new_order_authorized": False,
    }
    report["report_sha256"] = tf.digest(tf.encoded(report))
    return report



def compare_campaign_evidence(first_raw, first_sha, second_raw, second_sha,
                              profile_raw, calendar_raw, first_entries,
                              second_entries, first_cutoff, second_cutoff):
    """Screen two terminal slot inventories using original artifact bytes.

    This is not a runtime audit: caller supplies the retained cutoffs and
    artifact pins, not receipts, process-exit evidence or checkpoint chains.
    Keep each campaign reconciliation separate; deduplicate only the ledger
    projection. Never reconstruct missing observations.
    """
    from scripts import agent_native_mtf_ledger as ledger

    windows = compare_plan_windows(first_raw, first_sha, second_raw, second_sha,
                                   profile_raw, calendar_raw)
    first_cutoff = tf.integer(first_cutoff, 1, tf.MAX_TIMESTAMP-1)
    second_cutoff = tf.integer(second_cutoff, 1, tf.MAX_TIMESTAMP-1)
    if (first_cutoff < windows["first_end_utc"]
            or second_cutoff < windows["second_end_utc"]
            or second_cutoff < first_cutoff):
        raise ValueError("terminal campaign cutoffs required in order")
    if type(first_entries) is not list or type(second_entries) is not list:
        raise ValueError("invalid pair artifact inventory")
    if len(first_entries)+len(second_entries) > ledger.MAX_ARTIFACTS:
        raise ValueError("pair artifact count exceeds ledger budget")
    combined, seen, total = [], set(), 0
    for entries in (first_entries, second_entries):
        for entry in entries:
            if type(entry) not in (tuple, list) or len(entry) != 3 or type(entry[1]) is not bytes:
                raise ValueError("original slot artifact required")
            _, raw, sha = entry
            tf.pin(sha)
            if sha in seen:
                raise ValueError("duplicate artifact in pair")
            seen.add(sha)
            total += len(raw)
            if total > ledger.MAX_INPUT_BYTES:
                raise ValueError("pair artifact bytes exceed ledger budget")
            combined.append((raw, sha))

    first = reconcile(first_raw, first_sha, profile_raw, calendar_raw,
                      first_entries, first_cutoff)
    second = reconcile(second_raw, second_sha, profile_raw, calendar_raw,
                       second_entries, second_cutoff)
    left = {entry[2] for entry in first_entries}
    right = {entry[2] for entry in second_entries}
    frames = {name: {"unique_origins": 0, "conflicted_origins": 0,
                     "witnesses": 0, "shared_origins": 0,
                     "shared_conflicted_origins": 0} for name in tf.FRAMES}
    ledger_sha = None
    if combined:
        merged = ledger.consolidate(combined, windows["profile_sha256"],
                                    windows["calendar_sha256"], second_cutoff)
        ledger_sha = merged["report_sha256"]
        for name in tf.FRAMES:
            frames[name].update(merged["frame_counts"][name])
        for row in merged["origins"]:
            members = {w["artifact_sha256"] for v in row["variants"] for w in v["witnesses"]}
            if members & left and members & right:
                frame = frames[row["timeframe"]]
                frame["shared_origins"] += 1
                if row["status"] == "QUARANTINED_CONFLICT":
                    frame["shared_conflicted_origins"] += 1
    complete = all(r["counts"]["COMPLETE_ARTIFACT"] == r["slot_count"]
                   for r in (first, second))
    report = {
        "schema": 1, "model": "GTX_NATIVE_MTF_CAMPAIGN_PAIR_REVIEW_V1",
        "status": "CAMPAIGN_PAIR_REVIEW_REQUIRED",
        "windows": windows,
        "first_reconciliation": first, "second_reconciliation": second,
        "ledger_report_sha256": ledger_sha, "frame_counts": frames,
        "all_planned_slots_complete": complete,
        "conflict_detected": any(v["conflicted_origins"] for v in frames.values()),
        "first_cutoff_minus_second_start_seconds": first_cutoff-windows["second_start_utc"],
        "runtime_continuity_verified": False,
        "operator_process_exit_verified": False,
        "historical_artifact_availability_verified": False,
        "source_authentication_verified": False,
        "market_completeness_verified": False,
        "independent_acceptance_verified": False,
        "acquisition_authorized": False, "training_authorized": False,
        "new_order_authorized": False,
    }
    report["report_sha256"] = tf.digest(tf.encoded(report))
    return report


def publish_plan(output, profile_raw, calendar_raw, **policy):
    destination = publication.output_path(output, ())
    if not destination.parent.is_dir():
        raise FileNotFoundError("plan output directory unavailable")
    raw, report = prepare_plan(profile_raw, calendar_raw, **policy)
    publication.publish_bytes(destination, raw, MAX_PLAN_BYTES)
    return report


def main(argv=None, *, clock=None):
    """Offline authoring only; does not create a runtime or launch a terminal."""
    import argparse
    import time
    from pathlib import Path

    p = argparse.ArgumentParser(description="Prepare a new pinned native MTF plan offline")
    p.add_argument("--profile", type=Path, required=True)
    p.add_argument("--profile-sha256", required=True)
    p.add_argument("--calendar", type=Path, required=True)
    p.add_argument("--calendar-sha256", required=True)
    p.add_argument("--server-offset-seconds", type=int, required=True)
    p.add_argument("--start-utc", type=int, required=True)
    p.add_argument("--slots", type=int, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args(argv)
    try:
        output = publication.output_path(args.output, (args.profile, args.calendar))
        with args.profile.open("rb") as stream:
            pr = stream.read(tf.MAX_PROFILE_BYTES+1)
        with args.calendar.open("rb") as stream:
            cr = stream.read(calendar.MAX_CALENDAR_BYTES+1)
        now = int((time.time if clock is None else clock)())
        result = publish_plan(output, pr, cr,
                              expected_profile_sha256=args.profile_sha256,
                              expected_calendar_sha256=args.calendar_sha256,
                              server_offset_seconds=args.server_offset_seconds,
                              declared_at_utc=now, start_utc=args.start_utc,
                              slot_count=args.slots)
    except (ValueError, OSError, TypeError, OverflowError, RecursionError):
        p.exit(2, "GTX plan rejected; inspect inputs and prospective window. No capture started.\n")
    print(tf.encoded(result).decode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

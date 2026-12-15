"""Offline structural verification of retained native multiframe observations.

Requires independent byte, profile and calendar pins. No broker connection,
file writes, authentication claim or training/execution authority.
"""
from __future__ import annotations

import json
import math

from scripts import agent_timeframe_registry as tf
from scripts import agent_daily_session_calendar as calendar

MAX_BYTES = 1024**2
MODEL = "GTX_NATIVE_MTF_OBSERVATION_ARTIFACT_V1"
CAPTURE_MODEL = "GTX_NATIVE_MTF_CAPTURE_V1"
# Independent MT5 ENUM_TIMEFRAMES contract; never trust the artifact or adapter.
NATIVE_FRAME_IDS = tf.NATIVE_FRAME_IDS
FALSE_FLAGS = ("historical_offsets_verified", "source_authentication_verified",
               "market_completeness_verified", "historical_receipt_verified",
               "training_authorized", "acquisition_authorized", "new_order_authorized")
REJECTIONS = {"NATIVE_CLOSED_BAR_UNAVAILABLE", "INVALID_NATIVE_CLOSED_BAR_OR_BOUNDARY"}


def digest_field(obj, field):
    expected = tf.pin(obj[field])
    actual = tf.digest(tf.encoded({k: v for k, v in obj.items() if k != field}))
    if expected != actual:
        raise ValueError("retained payload digest mismatch: "+field)


def exact_bytes(left, right):
    return tf.encoded(left) == tf.encoded(right)


def timestamp(v):
    return tf.integer(v, 1, tf.MAX_TIMESTAMP-1)


def clock_check(obj, offset):
    tf.exact(obj, ("reference", "raw_tick_time", "host_utc",
                   "corrected_tick_utc", "corrected_tick_age_seconds"))
    tf.identity(obj["reference"], 64)
    raw, host, corrected = (timestamp(obj[k]) for k in
                             ("raw_tick_time", "host_utc", "corrected_tick_utc"))
    age = tf.integer(obj["corrected_tick_age_seconds"], 0, 60)
    if raw-offset != corrected or host-corrected != age:
        raise ValueError("inconsistent retained clock check")
    return host


def check_bar(bar, observation, offset):
    tf.exact(bar, ("raw_start", "open", "high", "low", "close",
                   "tick_volume", "spread", "real_volume"))
    if timestamp(bar["raw_start"])-offset != observation["start_utc"]:
        raise ValueError("raw bar offset mismatch")
    prices = [bar[k] for k in ("open", "high", "low", "close")]
    if any(type(x) not in (int, float) or not 0 < x <= 1e15
           or not math.isfinite(x) for x in prices):
        raise ValueError("invalid retained prices")
    o, h, low, c = prices
    if not low <= min(o, c) <= max(o, c) <= h:
        raise ValueError("invalid retained OHLC")
    for k in ("tick_volume", "spread", "real_volume"):
        tf.integer(bar[k], 0, 2**63-1)
    if observation["received_at_utc"]-observation["start_utc"] > 14*86400:
        raise ValueError("fixed-offset historical span exceeded")


def verify(raw, expected_sha256, profile_sha256, calendar_sha256):
    """Return diagnostics only after replaying every retained boundary.

    Pins must come from separately retained operator records. A successful
    result verifies internal consistency, not acquisition authenticity.
    """
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("artifact byte budget exceeded")
    if tf.digest(raw) != tf.pin(expected_sha256):
        raise ValueError("artifact digest mismatch")
    tf.pin(profile_sha256)
    tf.pin(calendar_sha256)
    try:
        envelope = json.loads(raw.decode("utf-8"), object_pairs_hook=tf.strict_object,
                              parse_constant=calendar.reject_constant)
        return _verify(envelope, expected_sha256, profile_sha256, calendar_sha256)
    except (UnicodeError, RecursionError, OverflowError, TypeError, KeyError) as exc:
        raise ValueError("malformed observation artifact") from exc


def _verify(e, artifact_sha, profile_sha, calendar_sha):
    tf.exact(e, ("schema", "model", "profile_utf8", "profile_sha256",
                 "calendar_utf8", "calendar_sha256", "capture",
                 "training_authorized", "new_order_authorized", "artifact_payload_sha256"))
    if (type(e["schema"]) is not int or e["schema"] != 1 or e["model"] != MODEL
            or e["training_authorized"] is not False or e["new_order_authorized"] is not False
            or e["profile_sha256"] != profile_sha or e["calendar_sha256"] != calendar_sha
            or not isinstance(e["profile_utf8"], str) or not isinstance(e["calendar_utf8"], str)):
        raise ValueError("invalid artifact envelope or external pins")
    digest_field(e, "artifact_payload_sha256")
    p_raw, c_raw = e["profile_utf8"].encode("utf-8"), e["calendar_utf8"].encode("utf-8")
    if tf.digest(c_raw) != calendar_sha:
        raise ValueError("calendar bytes mismatch")
    profile = tf.parse_profile(p_raw, profile_sha)
    # These local objects originate only from this artifact's exact pinned bytes.
    # Never accept a supplied context or retain it between verification calls.
    daily_calendar = calendar._parse_calendar_from_profile(c_raw, profile)
    r = e["capture"]
    tf.exact(r, ("schema", "model", "profile_sha256", "calendar_sha256", "source",
                 "server_offset_seconds", "as_of_utc", "clock_check_before", "clock_check_after",
                 "frames", "rejected", "stale_or_unknown_frames", "status",
                 "native_rows_per_frame_limit", "report_sha256", *FALSE_FLAGS))
    if (type(r["schema"]) is not int or r["schema"] != 1 or r["model"] != CAPTURE_MODEL
            or r["profile_sha256"] != profile_sha or r["calendar_sha256"] != calendar_sha
            or not exact_bytes(r["source"], profile["source"])
            or type(r["native_rows_per_frame_limit"]) is not int or r["native_rows_per_frame_limit"] != 1
            or any(r[k] is not False for k in FALSE_FLAGS)):
        raise ValueError("invalid capture identity or claims")
    digest_field(r, "report_sha256")
    offset = tf.integer(r["server_offset_seconds"], -50400, 50400)
    if offset % 900:
        raise ValueError("invalid retained offset")
    cutoff = timestamp(r["as_of_utc"])
    before = clock_check(r["clock_check_before"], offset)
    after = clock_check(r["clock_check_after"], offset)
    if not before <= after <= cutoff or r["clock_check_before"]["reference"] != r["clock_check_after"]["reference"]:
        raise ValueError("clock chronology or reference mismatch")
    frames, rejected = r["frames"], r["rejected"]
    if type(frames) is not list or len(frames) > len(tf.FRAMES) or type(rejected) is not dict:
        raise ValueError("invalid frame inventory")
    if any(k not in tf.FRAMES or not isinstance(v, str) or v not in REJECTIONS
           for k, v in rejected.items()):
        raise ValueError("invalid rejected frame inventory")
    names, native_ids, stale, identities = [], set(), [], []
    previous = before
    for item in frames:
        tf.exact(item, ("native_timeframe", "bar", "observation", "boundary",
                        "fresh_relative_to_declared_geometry"))
        o = item["observation"]
        tf.exact(o, ("timeframe", "source", "start_utc", "end_utc", "received_at_utc",
                     "as_of_utc", "calendar_sha256"))
        name = o["timeframe"]
        tf.frame(name)
        native = tf.integer(item["native_timeframe"], 1, 2**31-1)
        if native != NATIVE_FRAME_IDS[name]:
            raise ValueError("native timeframe identifier mismatch")
        if name in names or name in rejected or native in native_ids:
            raise ValueError("duplicate or contradictory frame identity")
        native_ids.add(native)
        received = timestamp(o["received_at_utc"])
        if not previous <= received <= after or o["as_of_utc"] != cutoff:
            raise ValueError("observation receipt chronology mismatch")
        previous = received
        # Both instants have already been validated as integer timestamps.
        # Identical inputs need one evaluation; distinct cutoffs need both.
        for at in ((received,) if received == cutoff else (received, cutoff)):
            observed = dict(o, as_of_utc=at)
            if name == "D1":
                boundary = calendar._verify_daily_from_context(
                    daily_calendar, profile, profile_sha, observed)
                fresh = boundary["stale_relative_to_declared_calendar"] is False
            else:
                boundary = tf._validate_boundary_from_profile(profile, profile_sha, observed)
                fresh = boundary["nominal_stale"] is False
        check_bar(item["bar"], o, offset)
        if (not exact_bytes(item["boundary"], boundary)
                or item["fresh_relative_to_declared_geometry"] is not fresh):
            raise ValueError("retained boundary or freshness mismatch")
        if not fresh:
            stale.append(name)
        names.append(name)
        # Stable origin identity excludes mutable receipt/cutoff and payload.
        origin = {"source": o["source"], "timeframe": name,
                  "start_utc": o["start_utc"]}
        payload = {"end_utc": o["end_utc"], "bar": item["bar"]}
        identities.append({"timeframe": name, "origin_sha256": tf.digest(tf.encoded(origin)),
                           "payload_sha256": tf.digest(tf.encoded(payload)),
                           "received_at_utc": received, "fresh": fresh})
    if (set(names) | set(rejected) != set(tf.FRAMES)
            or names != [k for k in tf.FRAMES if k in names]
            or r["stale_or_unknown_frames"] != stale):
        raise ValueError("incomplete or unordered frame accounting")
    status = "SEVEN_FRAME_PILOT_COMPLETE" if not rejected and not stale else "PARTIAL_OR_STALE_PILOT"
    if r["status"] != status:
        raise ValueError("capture status mismatch")
    result = {"schema": 1, "model": "GTX_NATIVE_MTF_EVIDENCE_SCREEN_V1",
              "artifact_sha256": artifact_sha, "capture_sha256": r["report_sha256"],
              "profile_sha256": profile_sha, "calendar_sha256": calendar_sha,
              "capture_status": status, "capture_as_of_utc": cutoff,
              "capture_started_at_utc": before,
              "server_offset_seconds": offset, "verified_frame_count": len(names),
              "rejected": rejected, "stale_or_unknown_frames": stale,
              "identities": identities, "structural_screen_passed": True,
              "source_authentication_verified": False, "historical_receipt_verified": False,
              "market_completeness_verified": False, "training_authorized": False,
              "acquisition_authorized": False, "new_order_authorized": False}
    result["report_sha256"] = tf.digest(tf.encoded(result))
    return result

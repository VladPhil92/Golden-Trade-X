"""Offline verification of retained declared broker D1 candle intervals.

A calendar is an externally supplied claim, not an authenticated exchange
schedule. No MT5 connection, polling, inferred candles or execution rights.
"""
from __future__ import annotations

from bisect import bisect_right
import json

from scripts import agent_timeframe_registry as tf

MODEL = "GTX_DECLARED_DAILY_CANDLE_CALENDAR_V1"
MAX_CALENDAR_BYTES = 512*1024
MAX_SESSIONS = 2048
MAX_COVERAGE_SECONDS = 5*366*86400


def reject_constant(_value):
    raise ValueError("nonfinite calendar constant")


def parse_calendar(raw, profile_raw, profile_sha256):
    """Bind exact calendar bytes to an existing seven-frame source profile."""
    profile = tf.parse_profile(profile_raw, profile_sha256)
    return _parse_calendar_from_profile(raw, profile)


def _parse_calendar_from_profile(raw, profile):
    """Private parser; profile must be freshly validated from pinned bytes."""
    if profile["profile"] != "SEVEN_FRAME_RESEARCH":
        raise ValueError("seven-frame profile required")
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_CALENDAR_BYTES:
        raise ValueError("calendar byte budget exceeded")
    if tf.digest(raw) != profile["calendar_sha256"]:
        raise ValueError("retained calendar digest mismatch")
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=tf.strict_object,
                         parse_constant=reject_constant)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("invalid calendar encoding") from exc
    tf.exact(obj, ("schema", "model", "source", "declared_at_utc",
                   "coverage_start_utc", "coverage_end_utc", "sessions"))
    if type(obj["schema"]) is not int or obj["schema"] != 1 or obj["model"] != MODEL:
        raise ValueError("unsupported calendar schema")
    if obj["source"] != profile["source"]:
        raise ValueError("calendar source identity mismatch")
    declared, first, last = (tf.integer(obj[k], 1, tf.MAX_TIMESTAMP-1)
                             for k in ("declared_at_utc", "coverage_start_utc",
                                       "coverage_end_utc"))
    if not 0 < last-first <= MAX_COVERAGE_SECONDS or declared >= last:
        raise ValueError("invalid calendar coverage")
    rows = obj["sessions"]
    if type(rows) is not list or not 1 <= len(rows) <= MAX_SESSIONS:
        raise ValueError("calendar session inventory outside budget")
    previous_end = first
    for row in rows:
        tf.exact(row, ("start_utc", "end_utc"))
        start, end = (tf.integer(row[k], 1, tf.MAX_TIMESTAMP-1)
                      for k in ("start_utc", "end_utc"))
        if (not previous_end <= start < end <= last
                or end-start > tf.MAX_DAILY_SECONDS):
            raise ValueError("overlapping, unordered or invalid daily session")
        previous_end = end
    return obj


def verify_daily_boundary(calendar_raw, profile_raw, profile_sha256, observation):
    """Require exact declared session membership and causal availability.

    Staleness is relative to the retained schedule only, not proof of
    an open market or complete history. Outside its coverage it is unknown.
    """
    profile = tf.parse_profile(profile_raw, profile_sha256)
    calendar = _parse_calendar_from_profile(calendar_raw, profile)
    return _verify_daily_from_context(calendar, profile, profile_sha256, observation)


def _verify_daily_from_context(calendar, profile, profile_sha256, observation):
    """Private evaluator for freshly validated, mutually bound inputs only."""
    boundary = tf._validate_boundary_from_profile(profile, profile_sha256, observation)
    if boundary["timeframe"] != "D1":
        raise ValueError("daily calendar verification requires D1")
    as_of = boundary["as_of_utc"]
    received = boundary["received_at_utc"]
    if calendar["declared_at_utc"] > received:
        raise ValueError("calendar declaration unavailable at receipt")
    sessions = calendar["sessions"]
    ends = [row["end_utc"] for row in sessions]
    index = bisect_right(ends, boundary["end_utc"])-1
    if (index < 0 or sessions[index]["end_utc"] != boundary["end_utc"]
            or sessions[index]["start_utc"] != boundary["start_utc"]):
        raise ValueError("daily boundary absent from retained calendar")
    in_coverage = calendar["coverage_start_utc"] <= as_of < calendar["coverage_end_utc"]
    latest_index = bisect_right(ends, as_of)-1
    latest = sessions[latest_index]["end_utc"] if in_coverage else None
    result = dict(boundary, model="GTX_RETAINED_DAILY_CANDLE_MEMBERSHIP_V1",
                  calendar_sha256=profile["calendar_sha256"],
                  calendar_declared_at_utc=calendar["declared_at_utc"],
                  calendar_membership_verified=True,
                  calendar_coverage_contains_cutoff=in_coverage,
                  latest_declared_closed_end_utc=latest,
                  stale_relative_to_declared_calendar=(latest > boundary["end_utc"]
                                                       if in_coverage else None),
                  calendar_authentication_verified=False,
                  calendar_completeness_verified=False,
                  historical_receipt_verified=False)
    result["report_sha256"] = tf.digest(tf.encoded(result))
    return result

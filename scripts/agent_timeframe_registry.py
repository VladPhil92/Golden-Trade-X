"""GTX 14.1: isolated, versioned timeframe acquisition contract.

This does not alter legacy perception, connect to MT5 or authorize acquisition.
A declared broker calendar is a pinned input, not independently verified evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import re
from types import MappingProxyType

MODEL = "GTX_TIMEFRAME_ACQUISITION_PROFILE_V1"
MAX_PROFILE_BYTES = 8192
MAX_TIMESTAMP = 2**40
MAX_DAILY_SECONDS = 48*3600
HASH = re.compile(r"[0-9a-f]{64}")
SYMBOL = re.compile(r"[A-Za-z0-9_.#-]{1,64}")


@dataclass(frozen=True)
class Frame:
    nominal_seconds: int
    boundary_kind: str
    initial_horizon_bars: int = 4


FRAMES = MappingProxyType({
    "M1": Frame(60, "FIXED_INTRADAY"),
    "M5": Frame(300, "FIXED_INTRADAY"),
    "M15": Frame(900, "FIXED_INTRADAY"),
    "M30": Frame(1800, "FIXED_INTRADAY"),
    "H1": Frame(3600, "FIXED_INTRADAY"),
    "H4": Frame(14400, "FIXED_INTRADAY"),
    "D1": Frame(86400, "EXPLICIT_BROKER_SESSION"),
})
PROFILES = MappingProxyType({
    "LEGACY_THREE_FRAME": ("M15", "H1", "H4"),
    "SEVEN_FRAME_RESEARCH": tuple(FRAMES),
})


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def strict_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate profile key")
        obj[key] = value
    return obj


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("invalid integer in timeframe contract")
    return value


def pin(value):
    if not isinstance(value, str) or not HASH.fullmatch(value) or value == "0"*64:
        raise ValueError("non-placeholder SHA-256 required")
    return value


def identity(value, limit):
    if not isinstance(value, str) or not 0 < len(value) <= limit or value != value.strip():
        raise ValueError("invalid source identity")
    return value


def exact(obj, keys):
    if type(obj) is not dict or set(obj) != set(keys):
        raise ValueError("unexpected timeframe contract fields")


def frame(name):
    if not isinstance(name, str) or name not in FRAMES:
        raise ValueError("unsupported timeframe")
    return FRAMES[name]


def parse_profile(raw, expected_sha256):
    """Validate exact pinned bytes and canonical timeframe inventory.

    Fixed UTC phases are explicit, not inferred from timestamps.
    Cadence is only a proposed observation interval, never a scheduler.
    """
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_PROFILE_BYTES:
        raise ValueError("invalid profile byte budget")
    if digest(raw) != pin(expected_sha256):
        raise ValueError("profile digest mismatch")
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=strict_object)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("invalid profile encoding") from exc
    exact(obj, ("schema", "model", "profile", "source", "frames",
                "observation_interval_seconds", "calendar_sha256"))
    if type(obj["schema"]) is not int or obj["schema"] != 1 or obj["model"] != MODEL:
        raise ValueError("unsupported profile schema")
    name = obj["profile"]
    if not isinstance(name, str) or name not in PROFILES:
        raise ValueError("unsupported profile")
    source = obj["source"]
    exact(source, ("server", "symbol", "account_binding_sha256", "clock_id"))
    identity(source["server"], 128)
    if not isinstance(source["symbol"], str) or not SYMBOL.fullmatch(source["symbol"]):
        raise ValueError("invalid symbol")
    pin(source["account_binding_sha256"])
    if source["clock_id"] != "UTC_UNIX_SECONDS":
        raise ValueError("unsupported clock")
    cadence = integer(obj["observation_interval_seconds"], 1, 900)
    if (name == "LEGACY_THREE_FRAME" and cadence != 900
            or name == "SEVEN_FRAME_RESEARCH" and cadence > 60):
        raise ValueError("observation cadence incompatible with profile")
    rows = obj["frames"]
    if type(rows) is not list or len(rows) != len(PROFILES[name]):
        raise ValueError("unexpected frame inventory")
    for row, expected in zip(rows, PROFILES[name], strict=True):
        exact(row, ("timeframe", "nominal_seconds", "boundary_kind",
                    "phase_seconds", "initial_horizon_bars"))
        spec = frame(expected)
        if (row["timeframe"] != expected or row["boundary_kind"] != spec.boundary_kind
                or type(row["nominal_seconds"]) is not int
                or row["nominal_seconds"] != spec.nominal_seconds
                or type(row["initial_horizon_bars"]) is not int
                or row["initial_horizon_bars"] != spec.initial_horizon_bars):
            raise ValueError("frame identity or geometry mismatch")
        if expected == "D1":
            if row["phase_seconds"] is not None:
                raise ValueError("daily phase must not imply a fixed UTC grid")
        else:
            integer(row["phase_seconds"], 0, spec.nominal_seconds-1)
    if name == "SEVEN_FRAME_RESEARCH":
        pin(obj["calendar_sha256"])
    elif obj["calendar_sha256"] is not None:
        raise ValueError("legacy profile must not claim a daily calendar")
    return obj


def validate_closed_boundary(raw, expected_sha256, observation):
    """Check one declared closed-bar identity against a pinned profile.

    D1 requires explicit session start/end and the same declared calendar
    pin. No claim that the supplied calendar is authentic or complete.
    No inferred closes, receipt timestamps, synthetic filling or trade signal.
    """
    profile = parse_profile(raw, expected_sha256)
    exact(observation, ("timeframe", "source", "start_utc", "end_utc",
                        "received_at_utc", "as_of_utc", "calendar_sha256"))
    name = observation["timeframe"]
    spec = frame(name)
    row = next((r for r in profile["frames"] if r["timeframe"] == name), None)
    if row is None:
        raise ValueError("frame not selected by profile")
    if observation["source"] != profile["source"]:
        raise ValueError("source identity mismatch")
    start, end, received, as_of = (integer(observation[k], 1, MAX_TIMESTAMP-1)
                                   for k in ("start_utc", "end_utc",
                                             "received_at_utc", "as_of_utc"))
    if not start < end <= received <= as_of:
        raise ValueError("bar not closed and available at cutoff")
    if name == "D1":
        if (observation["calendar_sha256"] != profile["calendar_sha256"]
                or end-start > MAX_DAILY_SECONDS):
            raise ValueError("daily session boundary or calendar mismatch")
        # A hash binds the declared calendar, not the actual session schedule.
        # A later adapter must verify membership in the retained schedule.
        stale = None
    else:
        if (observation["calendar_sha256"] is not None
                or start % spec.nominal_seconds != row["phase_seconds"]
                or end-start != spec.nominal_seconds):
            raise ValueError("intraday boundary or phase mismatch")
        stale = as_of-end >= spec.nominal_seconds
    return {"schema": 1, "model": "GTX_DECLARED_CLOSED_FRAME_BOUNDARY_V1",
            "profile_sha256": expected_sha256, "timeframe": name,
            "observation_sha256": digest(encoded(observation)),
            "start_utc": start, "end_utc": end, "received_at_utc": received,
            "as_of_utc": as_of, "nominal_stale": stale,
            "calendar_membership_verified": False, "source_authentication_verified": False,
            "acquisition_authorized": False, "new_order_authorized": False}

# A retained schedule declares exact daily bar intervals. It does not prove
# the broker supplied them, that gaps are holidays, or that it is complete.
CALENDAR_MODEL = "GTX_DECLARED_DAILY_BAR_CALENDAR_V1"
MAX_CALENDAR_BYTES = 512*1024
MAX_DAILY_INTERVALS = 4096


def parse_daily_calendar(profile_raw, profile_sha256, calendar_raw):
    profile = parse_profile(profile_raw, profile_sha256)
    if profile["profile"] != "SEVEN_FRAME_RESEARCH":
        raise ValueError("daily calendar requires seven-frame profile")
    if type(calendar_raw) is not bytes or not 0 < len(calendar_raw) <= MAX_CALENDAR_BYTES:
        raise ValueError("invalid calendar byte budget")
    if digest(calendar_raw) != profile["calendar_sha256"]:
        raise ValueError("retained calendar digest mismatch")
    try:
        calendar = json.loads(calendar_raw.decode("utf-8"), object_pairs_hook=strict_object)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("invalid calendar encoding") from exc
    exact(calendar, ("schema", "model", "source", "intervals"))
    if (type(calendar["schema"]) is not int or calendar["schema"] != 1
            or calendar["model"] != CALENDAR_MODEL
            or calendar["source"] != profile["source"]):
        raise ValueError("calendar schema or source mismatch")
    rows = calendar["intervals"]
    if type(rows) is not list or not 0 < len(rows) <= MAX_DAILY_INTERVALS:
        raise ValueError("invalid daily interval count")
    last_end = 0
    for row in rows:
        exact(row, ("start_utc", "end_utc"))
        start = integer(row["start_utc"], 1, MAX_TIMESTAMP-1)
        end = integer(row["end_utc"], 1, MAX_TIMESTAMP-1)
        if start < last_end or not 0 < end-start <= MAX_DAILY_SECONDS:
            raise ValueError("unordered, overlapping or invalid daily intervals")
        last_end = end
    return calendar


def validate_retained_daily_boundary(profile_raw, profile_sha256, calendar_raw, observation):
    """Verify exact membership without inferring missing days or calendar authenticity."""
    boundary = validate_closed_boundary(profile_raw, profile_sha256, observation)
    if boundary["timeframe"] != "D1":
        raise ValueError("retained daily boundary requires D1")
    calendar = parse_daily_calendar(profile_raw, profile_sha256, calendar_raw)
    pair = (boundary["start_utc"], boundary["end_utc"])
    rows = calendar["intervals"]
    index = next((i for i, row in enumerate(rows)
                  if (row["start_utc"], row["end_utc"]) == pair), None)
    if index is None:
        raise ValueError("daily boundary absent from retained calendar")
    # Report later *declared* closes at the observation cutoff, never
    # substitute an unobserved candle or interpret gaps as market closures.
    later = sum(row["end_utc"] <= boundary["as_of_utc"] for row in rows[index+1:])
    result = {**boundary, "model": "GTX_RETAINED_DAILY_FRAME_BOUNDARY_V1",
              "calendar_sha256": digest(calendar_raw),
              "calendar_membership_verified": True,
              "calendar_authenticity_verified": False,
              "calendar_completeness_verified": False,
              "declared_interval_index": index,
              "later_declared_closes_at_cutoff": later,
              "after_last_declared_close": boundary["as_of_utc"] > rows[-1]["end_utc"]}
    return result

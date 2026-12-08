"""Operator-invoked, one-shot, seven-frame MT5 DEMO read-only adapter.

No scheduler, initialization, login, orders, automatic migration or history
backfill. Caller supplies an already connected dedicated DEMO terminal.
"""
from __future__ import annotations

import math
import operator
import time

from scripts import agent_timeframe_registry as tf
from scripts import agent_daily_session_calendar as calendar
from scripts import agent_mt5_capture as legacy
from scripts import agent_report_publication as publication

MODEL = "GTX_NATIVE_MTF_CAPTURE_V1"


def account_binding(server, login):
    tf.identity(server, 128)
    tf.integer(login, 1, 2**63-1)
    # Identity pin, not a credential or cryptographic proof of account ownership.
    return tf.digest(tf.encoded({"server": server, "login": login}))


def native_integer(value, low, high):
    if isinstance(value, bool) or getattr(getattr(value, "dtype", None), "kind", None) == "b":
        raise ValueError("invalid native integer")
    return tf.integer(operator.index(value), low, high)


def price(value):
    if isinstance(value, (bool, str, bytes)) or getattr(getattr(value, "dtype", None), "kind", None) == "b":
        raise ValueError("invalid native price")
    p = float(value)
    if not math.isfinite(p) or not 0 < p <= 1e15:
        raise ValueError("invalid native price")
    return p


def native_bar(row):
    raw_start = native_integer(row["time"], 1, tf.MAX_TIMESTAMP-1)
    o, h, low, c = (price(row[k]) for k in ("open", "high", "low", "close"))
    if not low <= min(o, c) <= max(o, c) <= h:
        raise ValueError("invalid native OHLC")
    return {"raw_start": raw_start, "open": o, "high": h, "low": low, "close": c,
            **{k: native_integer(row[k], 0, 2**63-1)
               for k in ("tick_volume", "spread", "real_volume")}}


def capture(mt5, profile_raw, profile_sha256, calendar_raw, *,
            expected_server, expected_login, server_offset_seconds,
            clock_reference, clock=time.time, sleep=time.sleep):
    """Read at most one latest completed native bar per frame, preserving receipts.

    This is a bounded pilot and not a continuous capture or training dataset.
    The supplied fixed offset is checked against a fresh reference before and
    after the sweep, not independently attested for historical candles.
    """
    profile = tf.parse_profile(profile_raw, profile_sha256)
    if profile["profile"] != "SEVEN_FRAME_RESEARCH":
        raise ValueError("seven-frame research profile required")
    source = profile["source"]
    if (source["server"] != expected_server
            or source["account_binding_sha256"] != account_binding(expected_server, expected_login)):
        raise ValueError("profile account binding mismatch")
    tf.integer(server_offset_seconds, -50400, 50400)
    if server_offset_seconds % 900:
        raise ValueError("unsupported fixed clock offset")
    tf.identity(clock_reference, 64)
    declared = calendar.parse_calendar(calendar_raw, profile_raw, profile_sha256)
    daily_ends = {r["start_utc"]: r["end_utc"] for r in declared["sessions"]}
    native = {}
    for name in tf.FRAMES:
        native[name] = native_integer(getattr(mt5, "TIMEFRAME_"+name, None), 1, 2**31-1)
    if len(set(native.values())) != len(native):
        raise ValueError("ambiguous native timeframe constants")
    legacy.verify_terminal(mt5, expected_server, expected_login)
    previous = None

    def checked_clock():
        nonlocal previous
        now = tf.integer(int(clock()), 1, tf.MAX_TIMESTAMP-1)
        if previous is not None and now < previous:
            raise ValueError("host clock regressed during multiframe capture")
        previous = now
        return now

    before = legacy.capture_clock(mt5, server_offset_seconds, clock_reference,
                                  checked_clock, sleep, expected_server, expected_login)
    captured, rejected = {}, {}
    for name, spec in tf.FRAMES.items():
        # Read position 1 only; current forming candle (position 0) is forbidden.
        legacy.verify_terminal(mt5, expected_server, expected_login)
        rates = mt5.copy_rates_from_pos(source["symbol"], native[name], 1, 1)
        received = checked_clock()
        legacy.verify_terminal(mt5, expected_server, expected_login)
        if rates is None:
            rejected[name] = "NATIVE_CLOSED_BAR_UNAVAILABLE"
            continue
        try:
            if len(rates) != 1:
                rejected[name] = "NATIVE_CLOSED_BAR_UNAVAILABLE"
                continue
            bar = native_bar(rates[0])
            start = tf.integer(bar["raw_start"]-server_offset_seconds, 1, tf.MAX_TIMESTAMP-1)
            if received-start > 14*86400:
                raise ValueError("fixed-offset historical span exceeded")
            end = daily_ends.get(start) if name == "D1" else start+spec.nominal_seconds
            if end is None:
                raise ValueError("daily start absent from retained calendar")
            observation = {"timeframe": name, "source": dict(source), "start_utc": start,
                           "end_utc": end, "received_at_utc": received, "as_of_utc": received,
                           "calendar_sha256": profile["calendar_sha256"] if name == "D1" else None}
            # Verify actual availability at receipt, not merely at final cutoff.
            if name == "D1":
                calendar.verify_daily_boundary(calendar_raw, profile_raw, profile_sha256, observation)
            else:
                tf.validate_closed_boundary(profile_raw, profile_sha256, observation)
        except (KeyError, IndexError, ValueError, TypeError, OverflowError):
            rejected[name] = "INVALID_NATIVE_CLOSED_BAR_OR_BOUNDARY"
            continue
        captured[name] = {"native_timeframe": native[name], "bar": bar,
                          "observation": observation}
    after = legacy.capture_clock(mt5, server_offset_seconds, clock_reference,
                                 checked_clock, sleep, expected_server, expected_login)
    legacy.verify_terminal(mt5, expected_server, expected_login)
    cutoff = checked_clock()
    frames, stale = [], []
    for name in tf.FRAMES:
        if name not in captured:
            continue
        item = captured[name]
        observation = dict(item["observation"], as_of_utc=cutoff)
        if name == "D1":
            boundary = calendar.verify_daily_boundary(calendar_raw, profile_raw,
                                                      profile_sha256, observation)
            fresh = boundary["stale_relative_to_declared_calendar"] is False
        else:
            boundary = tf.validate_closed_boundary(profile_raw, profile_sha256, observation)
            fresh = boundary["nominal_stale"] is False
        if not fresh:
            stale.append(name)
        frames.append(dict(item, observation=observation, boundary=boundary,
                           fresh_relative_to_declared_geometry=fresh))
    complete = len(frames) == len(tf.FRAMES) and not stale
    report = {"schema": 1, "model": MODEL, "profile_sha256": profile_sha256,
              "calendar_sha256": tf.digest(calendar_raw), "source": dict(source),
              "server_offset_seconds": server_offset_seconds, "as_of_utc": cutoff,
              "clock_check_before": before, "clock_check_after": after,
              "frames": frames, "rejected": rejected, "stale_or_unknown_frames": stale,
              "status": "SEVEN_FRAME_PILOT_COMPLETE" if complete else "PARTIAL_OR_STALE_PILOT",
              "native_rows_per_frame_limit": 1, "historical_offsets_verified": False,
              "source_authentication_verified": False, "market_completeness_verified": False,
              "historical_receipt_verified": False, "training_authorized": False,
              "acquisition_authorized": False, "new_order_authorized": False}
    report["report_sha256"] = tf.digest(tf.encoded(report))
    return report


MAX_ARTIFACT_BYTES = 1024**2


def capture_to_file(output, mt5, profile_raw, profile_sha256, calendar_raw, **options):
    """Operator-invoked, exclusive publication of one complete evidence envelope.

    Preflight the output before reading MT5. Keep the original profile and
    calendar bytes (UTF-8, not reconstructed JSON) and the exact report.
    No automatic retry, background loop, backfill or replacement.
    """
    destination = publication.output_path(output, ())
    if not destination.parent.is_dir():
        raise FileNotFoundError("capture output directory unavailable")
    report = capture(mt5, profile_raw, profile_sha256, calendar_raw, **options)
    envelope = {"schema": 1, "model": "GTX_NATIVE_MTF_OBSERVATION_ARTIFACT_V1",
                "profile_utf8": profile_raw.decode("utf-8"),
                "profile_sha256": profile_sha256,
                "calendar_utf8": calendar_raw.decode("utf-8"),
                "calendar_sha256": tf.digest(calendar_raw),
                "capture": report,
                "training_authorized": False, "new_order_authorized": False}
    envelope["artifact_payload_sha256"] = tf.digest(tf.encoded(envelope))
    raw = tf.encoded(envelope)
    publication.publish_bytes(destination, raw, MAX_ARTIFACT_BYTES)
    return {"artifact_sha256": tf.digest(raw), "artifact_bytes": len(raw),
            "capture_sha256": report["report_sha256"], "status": report["status"],
            "training_authorized": False, "new_order_authorized": False}

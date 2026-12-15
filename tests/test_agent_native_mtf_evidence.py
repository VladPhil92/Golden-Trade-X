"""Independent synthetic envelopes; not a broker capture or training approval."""
import copy

import pytest

from scripts import agent_timeframe_registry as tf
from scripts import agent_daily_session_calendar as cal
from scripts import agent_native_mtf_evidence as ev
from tests.test_agent_daily_session_calendar import fixture, inputs, START


def pin(obj, field):
    obj[field] = tf.digest(tf.encoded({k: v for k, v in obj.items() if k != field}))


def synthetic():
    p, c = fixture()
    raw, pr, sha = inputs(p, c)
    now = c["sessions"][0]["end_utc"]+1
    clock = {"reference": "BTCUSD", "raw_tick_time": now, "host_utc": now,
             "corrected_tick_utc": now, "corrected_tick_age_seconds": 0}
    r = {"schema": 1, "model": ev.CAPTURE_MODEL, "profile_sha256": sha,
         "calendar_sha256": tf.digest(raw), "source": p["source"],
         "server_offset_seconds": 0, "as_of_utc": now,
         "clock_check_before": dict(clock), "clock_check_after": dict(clock),
         "frames": [], "rejected": {}, "stale_or_unknown_frames": [],
         "status": "SEVEN_FRAME_PILOT_COMPLETE", "native_rows_per_frame_limit": 1,
         **{k: False for k in ev.FALSE_FLAGS}}
    native_ids = {"M1": 1, "M5": 5, "M15": 15, "M30": 30,
                  "H1": 16385, "H4": 16388, "D1": 16408}
    for name, frame in tf.FRAMES.items():
        end = c["sessions"][0]["end_utc"] if name == "D1" else now//frame.nominal_seconds*frame.nominal_seconds
        start = START if name == "D1" else end-frame.nominal_seconds
        o = {"timeframe": name, "source": p["source"], "start_utc": start,
             "end_utc": end, "received_at_utc": now, "as_of_utc": now,
             "calendar_sha256": tf.digest(raw) if name == "D1" else None}
        boundary = (cal.verify_daily_boundary(raw, pr, sha, o) if name == "D1"
                    else tf.validate_closed_boundary(pr, sha, o))
        r["frames"].append({"native_timeframe": native_ids[name],
                            "bar": {"raw_start": start, "open": 100., "high": 102.,
                                    "low": 99., "close": 101., "tick_volume": 7,
                                    "spread": 2, "real_volume": 0},
                            "observation": o, "boundary": boundary,
                            "fresh_relative_to_declared_geometry": True})
    e = {"schema": 1, "model": ev.MODEL, "profile_utf8": pr.decode("utf-8"),
         "profile_sha256": sha, "calendar_utf8": raw.decode("utf-8"),
         "calendar_sha256": tf.digest(raw), "capture": r,
         "training_authorized": False, "new_order_authorized": False}
    return e


def pack(e):
    pin(e["capture"], "report_sha256")
    pin(e, "artifact_payload_sha256")
    raw = tf.encoded(e)
    return raw, tf.digest(raw), e["profile_sha256"], e["calendar_sha256"]


def test_seven_frames_replayed_and_no_authority():
    e = synthetic()
    r = ev.verify(*pack(e))
    assert r["verified_frame_count"] == 7 and r["structural_screen_passed"]
    assert [i["timeframe"] for i in r["identities"]] == list(tf.FRAMES)
    assert len({i["origin_sha256"] for i in r["identities"]}) == 7
    assert not r["training_authorized"] and not r["new_order_authorized"]
    assert not r["source_authentication_verified"]
    assert r == ev.verify(*pack(e))


def test_partial_replayed_without_upgrade():
    e = synthetic()
    r = e["capture"]
    r["frames"].pop(0)
    r["rejected"]["M1"] = "NATIVE_CLOSED_BAR_UNAVAILABLE"
    r["status"] = "PARTIAL_OR_STALE_PILOT"
    result = ev.verify(*pack(e))
    assert result["verified_frame_count"] == 6
    assert result["capture_status"] == "PARTIAL_OR_STALE_PILOT"


@pytest.mark.parametrize("change", ["ohlc", "receipt", "boundary", "authority", "status",
                                    "duplicate", "missing", "native", "clock", "raw_start",
                                    "fresh", "extra", "daily", "source"])
def test_repinned_inconsistent_artifact_rejected(change):
    e = synthetic()
    r = e["capture"]
    row = r["frames"][0]
    if change == "ohlc":
        row["bar"]["high"] = 1.
    elif change == "receipt":
        row["observation"]["received_at_utc"] += 1
    elif change == "boundary":
        row["boundary"]["new_order_authorized"] = True
    elif change == "authority":
        r["training_authorized"] = True
    elif change == "status":
        r["status"] = "PARTIAL_OR_STALE_PILOT"
    elif change == "duplicate":
        r["frames"][1] = copy.deepcopy(row)
    elif change == "missing":
        r["frames"].pop()
    elif change == "native":
        r["frames"][1]["native_timeframe"] = row["native_timeframe"]
    elif change == "clock":
        r["clock_check_after"]["corrected_tick_age_seconds"] = 1
    elif change == "raw_start":
        row["bar"]["raw_start"] += 1
    elif change == "fresh":
        row["fresh_relative_to_declared_geometry"] = False
    elif change == "extra":
        r["profitability_verified"] = True
    elif change == "daily":
        r["frames"][-1]["observation"]["end_utc"] -= 1
    else:
        row["observation"]["source"] = dict(row["observation"]["source"], symbol="OTHER")
    with pytest.raises(ValueError):
        ev.verify(*pack(e))


@pytest.mark.parametrize("first,second", [(0, 1), (4, 5), (5, 6)])
def test_repinned_distinct_native_identifiers_swapped_rejected(first, second):
    e = synthetic()
    rows = e["capture"]["frames"]
    rows[first]["native_timeframe"], rows[second]["native_timeframe"] = (
        rows[second]["native_timeframe"], rows[first]["native_timeframe"])
    with pytest.raises(ValueError, match="native timeframe identifier mismatch"):
        ev.verify(*pack(e))


@pytest.mark.parametrize("index", range(7))
def test_repinned_unknown_unique_native_identifier_rejected(index):
    e = synthetic()
    e["capture"]["frames"][index]["native_timeframe"] = 999
    with pytest.raises(ValueError, match="native timeframe identifier mismatch"):
        ev.verify(*pack(e))


def test_independent_pins_and_byte_budget(monkeypatch):
    raw, sha, p, c = pack(synthetic())
    for args in ((raw+b" ", sha, p, c), (raw, sha, "c"*64, c),
                 (raw, sha, p, "d"*64)):
        with pytest.raises(ValueError):
            ev.verify(*args)
    duplicate = raw[:-1]+b',"schema":1}'
    with pytest.raises(ValueError, match="duplicate"):
        ev.verify(duplicate, tf.digest(duplicate), p, c)
    monkeypatch.setattr(ev, "MAX_BYTES", 1)
    with pytest.raises(ValueError, match="byte budget"):
        ev.verify(raw, sha, p, c)


def test_stable_origin_separates_payload_revisions():
    e = synthetic()
    first = ev.verify(*pack(e))["identities"][0]
    e["capture"]["frames"][0]["bar"]["close"] = 100.5
    second = ev.verify(*pack(e))["identities"][0]
    assert first["origin_sha256"] == second["origin_sha256"]
    assert first["payload_sha256"] != second["payload_sha256"]


def test_inventory_operator_only():
    from pathlib import Path
    from scripts import agent_capability_contracts as contracts

    config = Path(ev.__file__).resolve().parents[1]/"config"/"intelligence"
    caps = contracts.registry((config/"capabilities.json").read_bytes())
    allowed = contracts.permissions((config/"permissions.json").read_bytes(), caps)
    assert [k for k, v in caps.items()
            if "scripts/agent_native_mtf_evidence.py" in v["modules"]] == ["capture"]
    assert caps["capture"]["mode"] == "operator_only"
    assert "capture" not in allowed


def test_profile_and_calendar_parsed_once_per_artifact():
    from unittest.mock import patch

    args = pack(synthetic())
    expected = ev.verify(*args)
    with patch.object(tf, "parse_profile", wraps=tf.parse_profile) as profiles:
        with patch.object(cal, "_parse_calendar_from_profile",
                          wraps=cal._parse_calendar_from_profile) as calendars:
            with patch.object(tf, "_validate_boundary_from_profile",
                              wraps=tf._validate_boundary_from_profile) as boundaries:
                assert ev.verify(*args) == expected
                assert profiles.call_count == calendars.call_count == 1
                assert boundaries.call_count == 7
                assert ev.verify(*args) == expected
                assert profiles.call_count == calendars.call_count == 2
                assert boundaries.call_count == 14


@pytest.mark.parametrize("delta", [0, 1, 60])
def test_distinct_temporal_boundaries_and_final_freshness(delta):
    from unittest.mock import patch

    e = synthetic()
    capture = e["capture"]
    received = capture["as_of_utc"]
    cutoff = received + delta
    capture["as_of_utc"] = cutoff
    profile_raw = e["profile_utf8"].encode("utf-8")
    calendar_raw = e["calendar_utf8"].encode("utf-8")
    profile_sha = e["profile_sha256"]
    stale = []
    expected_calls = []
    for row in capture["frames"]:
        observation = row["observation"]
        name = observation["timeframe"]
        observation["as_of_utc"] = cutoff
        if name == "D1":
            boundary = cal.verify_daily_boundary(
                calendar_raw, profile_raw, profile_sha, observation)
            fresh = boundary["stale_relative_to_declared_calendar"] is False
        else:
            boundary = tf.validate_closed_boundary(profile_raw, profile_sha, observation)
            fresh = boundary["nominal_stale"] is False
        row["boundary"] = boundary
        row["fresh_relative_to_declared_geometry"] = fresh
        if not fresh:
            stale.append(name)
        expected_calls.append((name, received))
        if delta:
            expected_calls.append((name, cutoff))
    capture["stale_or_unknown_frames"] = stale
    capture["status"] = "PARTIAL_OR_STALE_PILOT" if stale else "SEVEN_FRAME_PILOT_COMPLETE"
    args = pack(e)
    with patch.object(tf, "_validate_boundary_from_profile",
                      wraps=tf._validate_boundary_from_profile) as boundaries:
        result = ev.verify(*args)
    assert [(c.args[2]["timeframe"], c.args[2]["as_of_utc"])
            for c in boundaries.call_args_list] == expected_calls
    assert result["stale_or_unknown_frames"] == stale
    assert result["capture_status"] == capture["status"]
    assert tf.encoded(result) == tf.encoded(ev.verify(*args))
    assert not result["acquisition_authorized"] and not result["new_order_authorized"]
    if delta == 60:
        assert "M1" in stale
        capture["frames"][0]["fresh_relative_to_declared_geometry"] = True
        with pytest.raises(ValueError, match="freshness mismatch"):
            ev.verify(*pack(e))


@pytest.mark.parametrize("change", ["invalid_profile", "invalid_calendar", "calendar_without_d1"])
def test_repinned_context_revalidated_every_artifact(change):
    import json

    original = synthetic()
    assert ev.verify(*pack(original))["structural_screen_passed"]
    e = copy.deepcopy(original)
    p = json.loads(e["profile_utf8"])
    c = json.loads(e["calendar_utf8"])
    if change == "invalid_profile":
        p["frames"][0]["phase_seconds"] = 60
    else:
        c["sessions"].reverse()
        if change == "calendar_without_d1":
            e["capture"]["frames"].pop()
            e["capture"]["rejected"]["D1"] = "NATIVE_CLOSED_BAR_UNAVAILABLE"
            e["capture"]["status"] = "PARTIAL_OR_STALE_PILOT"
    calendar_raw = tf.encoded(c)
    p["calendar_sha256"] = tf.digest(calendar_raw)
    profile_raw = tf.encoded(p)
    e.update(profile_utf8=profile_raw.decode(), profile_sha256=tf.digest(profile_raw),
             calendar_utf8=calendar_raw.decode(), calendar_sha256=tf.digest(calendar_raw))
    e["capture"].update(profile_sha256=e["profile_sha256"], calendar_sha256=e["calendar_sha256"])
    with pytest.raises(ValueError, match="invalid integer|overlapping"):
        ev.verify(*pack(e))


def test_private_context_boundary_matches_pinned_public_wrappers():
    e = synthetic()
    profile_raw = e["profile_utf8"].encode()
    calendar_raw = e["calendar_utf8"].encode()
    sha = e["profile_sha256"]
    profile = tf.parse_profile(profile_raw, sha)
    daily = cal.parse_calendar(calendar_raw, profile_raw, sha)
    for row in e["capture"]["frames"]:
        for cutoff in (row["observation"]["received_at_utc"],
                       row["observation"]["received_at_utc"]+86400):
            obs = dict(row["observation"], as_of_utc=cutoff)
            if obs["timeframe"] == "D1":
                reference = cal.verify_daily_boundary(calendar_raw, profile_raw, sha, obs)
                actual = cal._verify_daily_from_context(daily, profile, sha, obs)
            else:
                reference = tf.validate_closed_boundary(profile_raw, sha, obs)
                actual = tf._validate_boundary_from_profile(profile, sha, obs)
            assert tf.encoded(actual) == tf.encoded(reference)

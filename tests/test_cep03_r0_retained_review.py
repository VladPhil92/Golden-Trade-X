import json

import pytest

from scripts import agent_native_mtf_campaign as campaign
from scripts import agent_native_mtf_operator as operator
from scripts import agent_timeframe_registry as tf
from scripts.cep03_r0_retained_review import MAX_REPORT_BYTES, review_retained_r0
from tests.test_agent_native_mtf_campaign import prepare_fixture


def fixture():
    pr, cr, options = prepare_fixture(slot_count=3)
    raw, _ = campaign.prepare_plan(pr, cr, **options)
    pins = {key: options[key] for key in
            ("expected_profile_sha256", "expected_calendar_sha256")}
    args = (raw, tf.digest(raw), pr, cr)
    now = options["declared_at_utc"]
    report = operator.review_preregistration(*args, **pins, as_of_utc=now)
    return args, pins, now, report


def check(args, pins, now, raw, **overrides):
    opts = dict(pins, report_raw=raw, expected_report_sha256=tf.digest(raw), as_of_utc=now)
    opts.update(overrides)
    return review_retained_r0(*args, **opts)


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16"])
def test_retained_r0_matches_without_authority(encoding, monkeypatch):
    args, pins, now, report = fixture()
    raw = json.dumps(report).encode(encoding)

    def forbidden(*args, **kwargs):
        pytest.fail("R0 review must not connect, acquire, or initialize")

    monkeypatch.setattr(operator.worker, "collect", forbidden)
    monkeypatch.setattr(operator, "lease_directory", forbidden)
    monkeypatch.setattr(operator.runtime, "initialize", forbidden)
    result = check(args, pins, now, raw)
    assert result["status"] == "R0_RETAINED_REPORT_MATCH_REVIEW_REQUIRED"
    assert result["retained_report_sha256"] == tf.digest(raw)
    assert result["canonical_report_sha256"] == report["report_sha256"]
    assert result["fresh_report_sha256"] == report["report_sha256"]
    assert result["seconds_until_start"] > 0
    assert not any(v for k, v in result.items()
                   if k.endswith(("_authorized", "_verified", "_accepted")))
    assert result == check(args, pins, now, raw)
    pin = result.pop("report_sha256")
    assert pin == tf.digest(tf.encoded(result))


@pytest.mark.parametrize("field,value", [
    ("acquisition_authorized", True),
    ("owner_authorization_verified", True),
    ("slot_count", 4),
    ("schema", True),
    ("schema", 1.0),
    ("plan_sha256", "a" * 64),
    ("status", "READY"),
    ("unexpected", False),
    ("report_sha256", "a" * 64),
])
def test_reject_semantically_changed_report_even_with_new_transport_pin(field, value):
    args, pins, now, report = fixture()
    report[field] = value
    if field != "report_sha256":
        report["report_sha256"] = tf.digest(tf.encoded(
            {k: v for k, v in report.items() if k != "report_sha256"}))
    with pytest.raises(ValueError):
        check(args, pins, now, tf.encoded(report))


@pytest.mark.parametrize("raw", [b"{}", b'{"schema":1,"schema":1}', b"[]", b"\xff", b" "])
def test_reject_invalid_or_duplicate_json(raw):
    args, pins, now, _ = fixture()
    with pytest.raises(ValueError):
        check(args, pins, now, raw)


def test_reject_external_pin_mismatch():
    args, pins, now, report = fixture()
    with pytest.raises(ValueError):
        check(args, pins, now, tf.encoded(report), expected_report_sha256="a" * 64)


@pytest.mark.parametrize("which", ["expected_profile_sha256", "expected_calendar_sha256"])
def test_reject_original_input_pin_mismatch(which):
    args, pins, now, report = fixture()
    with pytest.raises(ValueError):
        check(args, pins, now, tf.encoded(report), **{which: "a" * 64})


@pytest.mark.parametrize("clock", ["regression", "at_start", "after_start"])
def test_reject_nonprospective_or_regressed_clock(clock):
    args, pins, now, report = fixture()
    current = {"regression": now - 1, "at_start": report["start_utc"],
               "after_start": report["start_utc"] + 1}[clock]
    with pytest.raises(ValueError):
        check(args, pins, current, tf.encoded(report))


def test_reject_oversized_report():
    args, pins, now, _ = fixture()
    with pytest.raises(ValueError):
        check(args, pins, now, b" " * (MAX_REPORT_BYTES + 1))

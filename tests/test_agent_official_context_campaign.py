"""Synthetic CMI-02.1 checks; no network or broker."""
from datetime import datetime, timezone
from email.utils import format_datetime

import pytest

from scripts.agent_official_context import SOURCES, capture_snapshot
from scripts.agent_official_context_campaign import initialize, step, run_foreground

START = 1796520000


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def fixture_capture(folder, *, clock):
    def fetch(sid):
        stamp = format_datetime(datetime.fromtimestamp(clock()-1, timezone.utc))
        return (f"<rss version='2.0'><channel><item><title>Release</title>"
                f"<link>https://{SOURCES[sid][1]}/release</link>"
                f"<pubDate>{stamp}</pubDate></item></channel></rss>").encode()
    return capture_snapshot(folder, fetch=fetch, clock=clock)


def campaign(tmp_path, slots=3):
    folder = tmp_path / "campaign"
    clock = Clock(START-60)
    pin = initialize(folder, START, slots, clock=clock)
    return folder, pin, clock


def states(report):
    return [s["status"] for s in report["slots"]]


def test_schedule_foreground_and_replay(tmp_path):
    folder, pin, clock = campaign(tmp_path)
    report = run_foreground(folder, pin, clock=clock, sleep=clock.sleep,
                            capture=fixture_capture)
    assert states(report) == ["OBSERVED"] * 3
    assert all(len(s["evidence"]["source_status"]) == 3 for s in report["slots"])
    assert not report["coverage_complete"] and not report["training_authorized"]
    assert not report["new_order_authorized"]
    assert step(folder, pin, clock=clock, capture=lambda *a, **k: pytest.fail("duplicate read")) == report


def test_no_backfill_and_no_duplicate(tmp_path):
    folder, pin, clock = campaign(tmp_path)
    clock.now = START + 300
    assert states(step(folder, pin, clock=clock, capture=fixture_capture)) == ["MISSED", "OBSERVED", "FUTURE"]
    step(folder, pin, clock=clock, capture=lambda *a, **k: pytest.fail("duplicate read"))


def test_late_window_does_not_read(tmp_path):
    folder, pin, clock = campaign(tmp_path)
    clock.now = START + 181
    assert states(step(folder, pin, clock=clock, capture=lambda *a, **k: pytest.fail("late read"))) == ["OPEN", "FUTURE", "FUTURE"]


def test_incomplete_attempt_blocks(tmp_path):
    folder, pin, clock = campaign(tmp_path)
    clock.now = START
    def broken(*args, **kwargs):
        raise OSError("interrupted")
    with pytest.raises(OSError):
        step(folder, pin, clock=clock, capture=broken)
    clock.now += 300
    with pytest.raises(ValueError, match="incomplete"):
        step(folder, pin, clock=clock, capture=lambda *a, **k: pytest.fail("unsafe retry"))


def test_manifest_tampering_blocks(tmp_path):
    folder, pin, clock = campaign(tmp_path)
    clock.now = START
    step(folder, pin, clock=clock, capture=fixture_capture)
    manifest = folder / "slot-0000" / "snapshot" / "manifest.json"
    manifest.write_bytes(manifest.read_bytes() + b" ")
    with pytest.raises(ValueError, match="pin mismatch"):
        step(folder, pin, clock=clock, capture=fixture_capture)


def test_bad_pin_and_lock_block(tmp_path):
    folder, pin, clock = campaign(tmp_path)
    clock.now = START
    with pytest.raises(ValueError, match="identity"):
        step(folder, "0"*64, clock=clock, capture=fixture_capture)
    (folder / "campaign.lock").write_text("occupied")
    with pytest.raises(FileExistsError):
        step(folder, pin, clock=clock, capture=fixture_capture)


def test_clock_rollback_blocks(tmp_path):
    folder, pin, clock = campaign(tmp_path)
    clock.now = START
    step(folder, pin, clock=clock, capture=fixture_capture)
    clock.now = START-1
    with pytest.raises(ValueError, match="chronology"):
        step(folder, pin, clock=clock, capture=fixture_capture)


def test_capture_overrun_blocks(tmp_path):
    folder, pin, clock = campaign(tmp_path)
    clock.now = START
    def slow(folder, *, clock):
        fixture_capture(folder, clock=clock)
        clock.now += 121
    with pytest.raises(ValueError, match="exceeded"):
        step(folder, pin, clock=clock, capture=slow)
    with pytest.raises(ValueError, match="incomplete"):
        step(folder, pin, clock=clock, capture=fixture_capture)


def test_provider_failure_is_retained_not_absence(tmp_path):
    folder, pin, clock = campaign(tmp_path)
    clock.now = START
    def unavailable(folder, *, clock):
        def fail(sid):
            raise OSError("offline")
        return capture_snapshot(folder, fetch=fail, clock=clock)
    report = step(folder, pin, clock=clock, capture=unavailable)
    assert states(report)[0] == "OBSERVED"
    assert all(r["status"] == "UNAVAILABLE" for r in report["slots"][0]["evidence"]["source_status"])
    assert not report["coverage_complete"]


@pytest.mark.parametrize("start,slots", [(START+1, 1), (START, 0), (START, 145), (START, True)])
def test_invalid_plan(tmp_path, start, slots):
    with pytest.raises(ValueError):
        initialize(tmp_path / "bad", start, slots, clock=Clock(START-60))

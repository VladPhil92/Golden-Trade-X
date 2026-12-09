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


def test_terminal_rss_audit_reproducible_and_binds_ledger(tmp_path):
    from scripts.agent_official_context_campaign import audit_campaign
    from scripts.agent_official_publication_ledger import publish_ledger

    folder, pin, clock = campaign(tmp_path)
    run_foreground(folder, pin, clock=clock, sleep=clock.sleep, capture=fixture_capture)
    cutoff = START+900
    before = {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    result = audit_campaign(folder, pin, cutoff)
    assert result["status"] == "TERMINAL_STRUCTURAL_SCREEN_COMPLETE"
    assert result["observed_slots"] == 3 and result["missed_slots"] == 0
    assert all(v["CAPTURED"] == 3 for v in result["source_counts"].values())
    inputs = [(folder / f"slot-{i:04d}" / "snapshot", row["evidence"]["manifest_sha256"])
              for i, row in enumerate(result["schedule"]["slots"])]
    receipt = publish_ledger(inputs, cutoff, tmp_path/"ledger.json")
    assert receipt["report_sha256"] == result["publication_ledger_sha256"]
    assert result == audit_campaign(folder, pin, cutoff)
    assert not result["network_requests_performed"]
    assert not result["independent_acceptance_verified"]
    assert not result["new_order_authorized"]
    assert before == {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_terminal_rss_audit_missing_slots_and_provider_failure(tmp_path):
    from scripts.agent_official_context_campaign import audit_campaign

    folder, pin, clock = campaign(tmp_path)
    clock.now = START+300

    def unavailable(folder, *, clock):
        def fail(_sid):
            raise OSError("offline")
        return capture_snapshot(folder, fetch=fail, clock=clock)

    step(folder, pin, clock=clock, capture=unavailable)
    result = audit_campaign(folder, pin, START+900)
    assert result["status"] == "TERMINAL_REVIEW_REQUIRED"
    assert result["observed_slots"] == 1 and result["missed_slots"] == 2
    assert result["unique_publications"] == 0
    assert all(v["UNAVAILABLE"] == 1 and v["MISSED_SLOT"] == 2
               for v in result["source_counts"].values())
    assert not result["absence_of_news_verified"]


def test_terminal_rss_audit_empty_campaign(tmp_path):
    from scripts.agent_official_context_campaign import audit_campaign

    folder, pin, _ = campaign(tmp_path)
    result = audit_campaign(folder, pin, START+900)
    assert result["status"] == "TERMINAL_REVIEW_REQUIRED"
    assert result["publication_ledger_sha256"] is None
    assert result["observed_slots"] == 0 and result["missed_slots"] == 3
    assert result["unique_publications"] == 0


def test_terminal_rss_audit_empty_feed_is_not_outage(tmp_path):
    from scripts.agent_official_context_campaign import audit_campaign

    folder, pin, clock = campaign(tmp_path, slots=1)

    def empty(folder, *, clock):
        return capture_snapshot(folder, fetch=lambda _: b"<rss><channel/></rss>", clock=clock)

    run_foreground(folder, pin, clock=clock, sleep=clock.sleep, capture=empty)
    result = audit_campaign(folder, pin, START+300)
    assert result["status"] == "TERMINAL_STRUCTURAL_SCREEN_COMPLETE"
    assert all(v["NO_ITEMS"] == 1 and v["UNAVAILABLE"] == 0
               for v in result["source_counts"].values())
    assert not result["absence_of_news_verified"]


def test_terminal_rss_audit_partial_parse_requires_review(tmp_path):
    from scripts.agent_official_context_campaign import audit_campaign

    folder, pin, clock = campaign(tmp_path, slots=1)

    def partial(folder, *, clock):
        return capture_snapshot(folder, fetch=lambda _: b"<rss><channel><item/></channel></rss>",
                                clock=clock)

    run_foreground(folder, pin, clock=clock, sleep=clock.sleep, capture=partial)
    result = audit_campaign(folder, pin, START+300)
    assert result["status"] == "TERMINAL_REVIEW_REQUIRED"
    assert all(v["PARTIAL_PARSE"] == 1 and v["rejected_items"] == 1
               for v in result["source_counts"].values())


def test_terminal_rss_audit_rejects_early_cutoff_lock_and_tampering(tmp_path):
    from scripts.agent_official_context_campaign import audit_campaign

    folder, pin, clock = campaign(tmp_path, slots=1)
    with pytest.raises(ValueError, match="terminal"):
        audit_campaign(folder, pin, START)
    lock = folder/"campaign.lock"
    lock.write_text("occupied")
    with pytest.raises(FileExistsError):
        audit_campaign(folder, pin, START+300)
    assert lock.read_text() == "occupied"
    lock.unlink()
    run_foreground(folder, pin, clock=clock, sleep=clock.sleep, capture=fixture_capture)
    raw = folder/"slot-0000"/"snapshot"/"FED_MONETARY.rss"
    raw.write_bytes(raw.read_bytes()+b" ")
    with pytest.raises(ValueError, match="bytes/hash"):
        audit_campaign(folder, pin, START+300)
    assert not lock.exists()


@pytest.mark.parametrize("attempt_offset,completion_offset", [(0, 121), (181, 181)])
def test_terminal_rss_audit_rechecks_retained_capture_budget(
        tmp_path, attempt_offset, completion_offset):
    import hashlib
    import json

    from scripts.agent_official_context_campaign import audit_campaign

    folder, pin, clock = campaign(tmp_path, slots=1)
    slot = folder / "slot-0000"
    slot.mkdir()
    clock.now = START + attempt_offset
    attempt = {"slot": 0, "attempted_at": clock.now}
    attempt_raw = json.dumps(attempt).encode("utf-8")
    (slot / "attempt.json").write_bytes(attempt_raw)
    fixture_capture(slot / "snapshot", clock=clock)
    manifest_raw = (slot / "snapshot" / "manifest.json").read_bytes()
    receipt = {
        "slot": 0,
        "attempt_sha256": hashlib.sha256(attempt_raw).hexdigest(),
        "manifest_sha256": hashlib.sha256(manifest_raw).hexdigest(),
        "completed_at": START + completion_offset,
    }
    (slot / "receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
    before = {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    with pytest.raises(ValueError, match="retained capture exceeded observation window"):
        audit_campaign(folder, pin, START + 300)
    clock.now = START + 300
    with pytest.raises(ValueError, match="retained capture exceeded observation window"):
        step(folder, pin, clock=clock, capture=lambda *a, **k: pytest.fail("unexpected read"))
    assert before == {p.relative_to(folder): p.read_bytes()
                      for p in folder.rglob("*") if p.is_file()}


def test_persisted_rss_clock_blocks_reopening_unobserved_window(tmp_path):
    from scripts import agent_official_context_campaign as runtime

    folder, pin, clock = campaign(tmp_path)
    clock.now = START+300+181
    assert states(step(folder, pin, clock=clock, capture=lambda *a, **k: pytest.fail("late read"))) == [
        "MISSED", "OPEN", "FUTURE"]
    assert runtime.clock_store.clock_high_water(folder, pin, 1) == clock.now
    before = (folder/"clock.json").read_bytes()
    clock.now = START+300
    with pytest.raises(ValueError, match="retained high-water"):
        step(folder, pin, clock=clock, capture=lambda *a, **k: pytest.fail("reopened window"))
    assert before == (folder/"clock.json").read_bytes()
    assert not list(folder.glob("slot-*"))


@pytest.mark.parametrize("mode", ["missing", "wrong_pin"])
def test_rss_clock_checkpoint_required_before_acquisition(tmp_path, mode):
    from scripts import agent_official_context_campaign as runtime

    folder, pin, clock = campaign(tmp_path)
    checkpoint = folder/"clock.json"
    if mode == "missing":
        checkpoint.unlink()
    else:
        runtime.clock_store.advance_clock(folder, "a"*64, clock.now)
    clock.now = START
    with pytest.raises(ValueError, match="runtime"):
        step(folder, pin, clock=clock, capture=lambda *a, **k: pytest.fail("unsafe read"))
    assert not list(folder.glob("slot-*"))


def test_rss_clock_publication_failure_blocks_capture(tmp_path, monkeypatch):
    from scripts import agent_official_context_campaign as runtime

    folder, pin, clock = campaign(tmp_path)
    before = (folder/"clock.json").read_bytes()

    def fail(*args):
        raise OSError("checkpoint failure")

    monkeypatch.setattr(runtime.clock_store, "advance_clock", fail)
    clock.now = START
    with pytest.raises(OSError, match="checkpoint failure"):
        step(folder, pin, clock=clock, capture=lambda *a, **k: pytest.fail("unsafe read"))
    assert before == (folder/"clock.json").read_bytes()
    assert not list(folder.glob("slot-*"))
    assert not (folder/"campaign.lock").exists()


def test_rss_clock_precedes_no_committed_receipt(tmp_path):
    from scripts import agent_official_context_campaign as runtime

    folder, pin, clock = campaign(tmp_path, slots=1)
    clock.now = START
    step(folder, pin, clock=clock, capture=fixture_capture)
    runtime.clock_store.advance_clock(folder, pin, START-1)
    clock.now = START+300
    with pytest.raises(ValueError, match="precedes committed evidence"):
        runtime.audit_campaign(folder, pin, clock.now)
    with pytest.raises(ValueError, match="precedes committed evidence"):
        step(folder, pin, clock=clock, capture=lambda *a, **k: pytest.fail("unsafe read"))


def test_rss_audit_respects_retained_clock_without_advancing(tmp_path):
    from scripts import agent_official_context_campaign as runtime

    folder, pin, clock = campaign(tmp_path, slots=1)
    clock.now = START+600
    step(folder, pin, clock=clock, capture=lambda *a, **k: pytest.fail("elapsed"))
    before = (folder/"clock.json").read_bytes()
    with pytest.raises(ValueError, match="retained high-water"):
        runtime.audit_campaign(folder, pin, START+300)
    result = runtime.audit_campaign(folder, pin, START+900)
    assert result["plan_schema"] == 2 and result["persisted_clock_supported"]
    assert result["retained_clock_utc"] == START+600
    assert before == (folder/"clock.json").read_bytes()


def test_rss_legacy_plan_remains_readable_without_clock_claim(tmp_path):
    from scripts import agent_official_context_campaign as runtime

    folder = tmp_path/"legacy"
    folder.mkdir()
    raw = runtime._bytes(runtime._plan(START, 1, schema=1))
    (folder/"plan.json").write_bytes(raw)
    pin = runtime._sha(raw)
    clock = Clock(START)
    step(folder, pin, clock=clock, capture=fixture_capture)
    result = runtime.audit_campaign(folder, pin, START+300)
    assert result["observed_slots"] == 1
    assert result["plan_schema"] == 1 and not result["persisted_clock_supported"]
    assert result["retained_clock_utc"] is None
    assert not (folder/"clock.json").exists()


def test_isolated_rss_foreground_binds_each_slot_deadline(tmp_path):
    folder, pin, clock = campaign(tmp_path, slots=3)
    deadlines = []

    def isolated(folder, *, deadline_utc, clock):
        deadlines.append(deadline_utc)
        fixture_capture(folder, clock=clock)

    report = run_foreground(folder, pin, clock=clock, sleep=clock.sleep,
                            capture=lambda *a, **k: pytest.fail("legacy capture"),
                            isolated=True, isolated_capture=isolated)
    assert states(report) == ["OBSERVED"] * 3
    assert deadlines == [START+121, START+421, START+721]
    assert not report["new_order_authorized"]


def test_isolated_rss_failure_retains_attempt_and_blocks_resume(tmp_path):
    folder, pin, clock = campaign(tmp_path)
    clock.now = START
    calls = []

    def isolated(folder, *, deadline_utc, clock):
        calls.append(deadline_utc)
        fixture_capture(folder, clock=clock)
        raise ValueError("simulated isolated timeout")

    with pytest.raises(ValueError, match="timeout"):
        step(folder, pin, clock=clock, isolated=True, isolated_capture=isolated)
    slot = folder/"slot-0000"
    assert (slot/"attempt.json").is_file()
    assert (slot/"snapshot"/"manifest.json").is_file()
    assert not (slot/"receipt.json").exists()
    clock.now = START+300
    with pytest.raises(ValueError, match="incomplete"):
        step(folder, pin, clock=clock, isolated=True, isolated_capture=isolated)
    assert calls == [START+121]


def test_isolated_rss_late_boundary_and_verification_overrun(tmp_path, monkeypatch):
    from scripts import agent_official_context_campaign as runtime

    folder, pin, clock = campaign(tmp_path, slots=1)
    clock.now = START+180
    original = runtime.load_snapshot

    def isolated(folder, *, deadline_utc, clock):
        assert deadline_utc == START+300
        fixture_capture(folder, clock=clock)

    def late(*args):
        report = original(*args)
        clock.now = START+300
        return report

    monkeypatch.setattr(runtime, "load_snapshot", late)
    with pytest.raises(ValueError, match="verification budget"):
        step(folder, pin, clock=clock, isolated=True, isolated_capture=isolated)
    assert not (folder/"slot-0000"/"receipt.json").exists()


def test_isolated_rss_requires_versioned_clock(tmp_path):
    from scripts import agent_official_context_campaign as runtime

    folder = tmp_path/"legacy"
    folder.mkdir()
    raw = runtime._bytes(runtime._plan(START, 1, schema=1))
    (folder/"plan.json").write_bytes(raw)
    with pytest.raises(ValueError, match="schema-2"):
        step(folder, runtime._sha(raw), clock=Clock(START), isolated=True,
             isolated_capture=lambda *a, **k: pytest.fail("legacy launch"))
    assert not list(folder.glob("slot-*"))

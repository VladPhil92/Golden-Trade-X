"""Offline resource admission tests; no live provider or terminal."""
from types import SimpleNamespace

import pytest

from scripts import agent_official_resource_budget as budget
from tests.test_agent_official_context_campaign import START, campaign, fixture_capture, step


def inspect(folder, pin, as_of, cap=100_000_000, floor=0, free=100_000_000):
    return budget.screen(folder, pin, as_of, max_retained_bytes=cap,
                         min_free_bytes=floor,
                         disk_usage=lambda _: SimpleNamespace(free=free))


def test_storage_screen_reconstructs_bytes_and_next_slot(tmp_path):
    folder, pin, clock = campaign(tmp_path, slots=3)
    clock.now = START
    step(folder, pin, clock=clock, capture=fixture_capture)
    original = {p.relative_to(folder): p.read_bytes()
                for p in folder.rglob("*") if p.is_file()}
    report = inspect(folder, pin, START+300)
    assert report["status"] == "STORAGE_SCREEN_PASS"
    assert report["observed_slots"] == 1
    assert report["current_slot"] == 1
    assert report["eligible_unobserved_slots"] == [1, 2]
    assert report["retained_logical_bytes"] == sum(map(len, original.values()))
    assert report["projected_campaign_logical_bytes"] == (
        report["retained_logical_bytes"] + 2*budget.SLOT_BYTES)
    assert report["next_slot_budget_satisfied"]
    assert not report["disk_reserved"] and not report["new_order_authorized"]
    assert report == inspect(folder, pin, START+300)
    assert original == {p.relative_to(folder): p.read_bytes()
                        for p in folder.rglob("*") if p.is_file()}


def test_storage_screen_exact_limits_and_full_campaign_projection(tmp_path):
    folder, pin, _ = campaign(tmp_path, slots=3)
    used = inspect(folder, pin, START)["retained_logical_bytes"]
    cap = used+budget.SLOT_BYTES
    free = budget.SLOT_BYTES+budget.TEMP_BYTES+500
    result = inspect(folder, pin, START, cap=cap, floor=500, free=free)
    assert result["next_slot_budget_satisfied"]
    assert not result["remaining_campaign_budget_satisfied"]
    assert inspect(folder, pin, START, cap=cap-1, floor=500,
                   free=free)["status"] == "STORAGE_BUDGET_BLOCKED"
    assert inspect(folder, pin, START, cap=cap, floor=500,
                   free=free-1)["status"] == "STORAGE_BUDGET_BLOCKED"


def test_storage_screen_late_slots_are_not_backfilled(tmp_path):
    folder, pin, _ = campaign(tmp_path, slots=3)
    result = inspect(folder, pin, START+300+181)
    assert result["status"] == "NO_CURRENT_ELIGIBLE_SLOT"
    assert result["current_slot"] is None
    assert result["eligible_unobserved_slots"] == [2]
    assert not result["next_slot_budget_satisfied"]


def test_storage_screen_terminal_does_not_admit(tmp_path):
    folder, pin, _ = campaign(tmp_path, slots=1)
    report = inspect(folder, pin, START+300)
    assert report["status"] == "NO_CURRENT_ELIGIBLE_SLOT"
    assert report["eligible_unobserved_slots"] == []
    assert report["projected_campaign_logical_bytes"] == report["retained_logical_bytes"]


@pytest.mark.parametrize("cap,floor,free", [(0, 0, 1), (True, 0, 1), (1, -1, 1), (1, 0, -1)])
def test_invalid_resource_policy_rejected(tmp_path, cap, floor, free):
    folder, pin, _ = campaign(tmp_path)
    with pytest.raises(ValueError):
        inspect(folder, pin, START, cap=cap, floor=floor, free=free)
    assert not (folder/"campaign.lock").exists()


def test_storage_screen_rejects_lock_and_incomplete_evidence(tmp_path):
    folder, pin, _ = campaign(tmp_path)
    lock = folder/"campaign.lock"
    lock.write_text("occupied")
    with pytest.raises(FileExistsError):
        inspect(folder, pin, START)
    assert lock.read_text() == "occupied"
    lock.unlink()
    (folder/"slot-0000").mkdir()
    with pytest.raises(ValueError, match="incomplete"):
        inspect(folder, pin, START)
    assert not lock.exists()


def test_storage_screen_rejects_clock_rollback(tmp_path):
    folder, pin, clock = campaign(tmp_path)
    clock.now = START+181
    step(folder, pin, clock=clock, capture=lambda *a, **k: pytest.fail("late read"))
    with pytest.raises(ValueError, match="retained high-water"):
        inspect(folder, pin, START)

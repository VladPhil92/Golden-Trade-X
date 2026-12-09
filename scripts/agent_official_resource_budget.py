"""CMI-02: offline RSS campaign storage admission screen.

No acquisition, deletion, disk reservation, memory/CPU enforcement or
permission. Reuses the canonical campaign verifier; operator-owned copies
only. The measured free space is a point-in-time observation.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil

from scripts import agent_official_context_campaign as campaign
from scripts import agent_official_context as official
from scripts import agent_native_mtf_runtime as clock_store

MODEL = "GTX_RSS_STORAGE_SCREEN_V1"
# Three bounded metadata files (attempt, manifest, receipt), plus one
# original per enabled source. Include an extra temporary clock record
# for atomic replacement and a small lock allowance in the free-space test.
SLOT_BYTES = (3 + len(official.SOURCES)) * official.MAX_BYTES
TEMP_BYTES = clock_store.MAX_RECORD_BYTES + 64
MAX_POLICY_BYTES = 2**63 - 1


def _limit(value, name, minimum):
    if type(value) is not int or not minimum <= value <= MAX_POLICY_BYTES:
        raise ValueError("invalid " + name)
    return value


def _size(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("invalid retained resource file")
    size = path.stat().st_size
    if not 0 < size <= official.MAX_BYTES:
        raise ValueError("retained file exceeds storage bound")
    return size


def screen(directory, expected_pin, as_of, *, max_retained_bytes, min_free_bytes,
           disk_usage=shutil.disk_usage):
    """Reconstruct evidence before a conservative storage-budget screen.

    The report is an observation, not an atomic reservation or a live gate.
    Future eligible slots are projected at worst-case logical size; no
    elapsed slot is counted as an opportunity to backfill.
    """
    as_of = official.epoch(as_of)
    cap = _limit(max_retained_bytes, "retained-byte budget", 1)
    floor = _limit(min_free_bytes, "free-byte floor", 0)
    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("invalid campaign directory")
    plan = campaign._load_plan(root, expected_pin)
    if plan["schema"] != 2:
        raise ValueError("storage screen requires a schema-2 plan")
    lock = root / "campaign.lock"
    with lock.open("x", encoding="ascii") as handle:
        handle.write("offline-storage-screen\n")
    try:
        retained = campaign._check_clock(root, plan, expected_pin, as_of)
        seen = campaign._verify(root, plan, as_of)
        if any(row["completed_at"] > retained for row in seen.values()):
            raise ValueError("retained clock precedes committed evidence")
        paths = [root/"plan.json", root/"clock.json"]
        for index in sorted(seen):
            slot = root / f"slot-{index:04d}"
            paths.extend([slot/"attempt.json", slot/"receipt.json"])
            paths.extend(sorted((slot/"snapshot").iterdir()))
        used = sum(_size(path) for path in paths)
        free = _limit(disk_usage(root).free, "observed free bytes", 0)
        eligible = [i for i in range(plan["slots"]) if i not in seen
                    and as_of <= campaign._slot_start(plan, i) + campaign.PERIOD - campaign.MAX_RUNTIME]
        index = (as_of - plan["start_utc"]) // campaign.PERIOD
        current = index in eligible
        projected = used + len(eligible)*SLOT_BYTES
        required_next = SLOT_BYTES + TEMP_BYTES if current else 0
        cap_ok = used + (SLOT_BYTES if current else 0) <= cap
        disk_ok = free >= floor + required_next
        if not cap_ok or not disk_ok:
            status = "STORAGE_BUDGET_BLOCKED"
        elif not current:
            status = "NO_CURRENT_ELIGIBLE_SLOT"
        else:
            status = "STORAGE_SCREEN_PASS"
        report = {
            "schema": 1, "model": MODEL, "status": status,
            "plan_sha256": expected_pin, "as_of": as_of,
            "retained_clock_utc": retained,
            "observed_slots": len(seen), "eligible_unobserved_slots": eligible,
            "current_slot": index if current else None,
            "retained_logical_bytes": used, "retained_file_count": len(paths),
            "max_retained_bytes": cap, "min_free_bytes": floor,
            "observed_free_bytes": free, "worst_case_slot_bytes": SLOT_BYTES,
            "temporary_allowance_bytes": TEMP_BYTES,
            "projected_campaign_logical_bytes": projected,
            "next_slot_budget_satisfied": current and cap_ok and disk_ok,
            "remaining_campaign_budget_satisfied": (
                projected <= cap and free >= floor + len(eligible)*SLOT_BYTES
                + (TEMP_BYTES if eligible else 0)),
            "disk_reserved": False, "physical_allocation_verified": False,
            "cpu_memory_budget_enforced": False, "network_requests_performed": False,
            "resource_acquisition_authorized": False, "training_authorized": False,
            "new_order_authorized": False,
        }
        report["report_sha256"] = campaign._sha(campaign._bytes(report))
        return report
    finally:
        lock.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--expected-plan-sha256", required=True)
    parser.add_argument("--as-of", required=True, type=int)
    parser.add_argument("--max-retained-bytes", required=True, type=int)
    parser.add_argument("--min-free-bytes", required=True, type=int)
    args = parser.parse_args()
    try:
        result = screen(args.directory, args.expected_plan_sha256, args.as_of,
                        max_retained_bytes=args.max_retained_bytes,
                        min_free_bytes=args.min_free_bytes)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
        parser.exit(2, f"GTX RSS storage screen rejected: {exc}\n")


if __name__ == "__main__":
    main()

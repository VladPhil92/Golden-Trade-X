"""Offline cross-check of the R2 target against a preserved stopped copy."""
from dataclasses import replace

from scripts import agent_native_mtf_campaign as campaign
from scripts import agent_native_mtf_operator as operator
from scripts import agent_timeframe_registry as tf
from scripts import cep04_r2_launch_contract as contract
from scripts import cep04_stop_runner as stop


def _verified_prefix(actual, slots, target):
    rows = actual["reconciliation"]["slots"]
    if (actual["verified_triplets"] != target or actual["interrupted_slots"]
            or "interrupted_clock_publication" in actual
            or actual["absent_slots"] != list(range(target + 1, slots + 1))
            or any(row["status"] != "COMPLETE_ARTIFACT"
                   or row["verified_frame_count"] != len(tf.FRAMES) for row in rows[:target])
            or any(row["status"] != "NOT_DUE" for row in rows[target:])
            or any(frame["conflicted_origins"] for frame in actual["frame_counts"].values())):
        raise ValueError("expected exactly the first two complete, conflict-free observations"
                         if target == 2 else "expected only the first complete observation")
    return [actual["inventory"][f"slot-{i:03d}.receipt.json"]["sha256"]
            for i in range(1, target + 1)]


def review_target(root, plan_raw, plan_sha, profile_raw, calendar_raw, *,
                  report_raw, expected_report_sha256, marker_raw, expected_marker_sha256,
                  journal_raw, expected_journal_sha256, confirm_stopped_copy=False,
                  expected_inspection_sha256=None):
    """Check retained evidence only. Requires a trusted, exclusive stopped copy."""
    if confirm_stopped_copy is not True:
        raise ValueError("explicit stopped-copy confirmation required")
    plan = campaign.parse_plan(plan_raw, plan_sha, profile_raw, calendar_raw)
    slots = plan["slot_count"]
    if slots * campaign.CADENCE != contract.DURATION:
        raise ValueError("R2 requires a six-minute plan")
    if (type(journal_raw) is not bytes or not 0 < len(journal_raw) <= stop.MAX_BYTES
            or tf.digest(journal_raw) != tf.pin(expected_journal_sha256)):
        raise ValueError("stop journal pin or size mismatch")
    replay = stop.inspect_bytes(journal_raw, plan_sha)
    if (replay["status"] != "COMPLETE_REVIEW_REQUIRED"
            or replay["final"] != {"phase": "STOPPED_REVIEW_REQUIRED"}
            or replay["delivery_unknown"] or replay["uncommitted_tail_bytes"]):
        raise ValueError("controlled stop not established")

    inputs = (root, plan_raw, plan_sha, profile_raw, calendar_raw)
    incident = operator.review_stopped_incident(
        *inputs, report_raw=report_raw, expected_report_sha256=expected_report_sha256,
        marker_raw=marker_raw, expected_marker_sha256=expected_marker_sha256,
        confirm_stopped_copy=True)
    # Use the canonical inspector for the inventory, including PowerShell reports.
    # Never infer completion from the mere existence of three files.
    actual = operator.inspect_interruption(*inputs, confirm_stopped_copy=True)
    if actual["report_sha256"] != incident["reproduced_inspection_sha256"]:
        raise ValueError("stopped copy changed between inspections")
    if expected_inspection_sha256 is not None and actual["report_sha256"] != tf.pin(expected_inspection_sha256):
        raise ValueError("final inspection differs from the transition")
    target = contract.TARGET
    receipts = _verified_prefix(actual, slots, target)
    if receipts != replay["begin"]["receipts"]:
        raise ValueError("ordered receipt pins differ from stop journal")

    result = {
        "schema": 1, "model": "GTX_CEP04M_STOP_TARGET_V1",
        "status": "STOP_TARGET_MATCH_REVIEW_REQUIRED", "plan_sha256": plan_sha,
        "incident_sha256": incident["report_sha256"], "journal_sha256": expected_journal_sha256,
        "last_record_sha256": replay["last_record_sha256"], "receipt_sha256s": receipts,
        "complete_observations": target, "not_due": slots - target,
        "operator_process_exit_verified": False, "stop_timing_verified": False,
        "independent_acceptance_verified": False, "marker_release_authorized": False,
        "resume_authorized": False, "training_authorized": False,
        "acquisition_authorized": False, "new_order_authorized": False,
    }
    result["report_sha256"] = tf.digest(tf.encoded(result))
    return result


def review_transition(first_root, second_root, plan_raw, plan_sha, profile_raw, calendar_raw, *,
                      inspection_pins, samples, confirm_stopped_copies=False):
    """Replay the 1 -> 2 advisory decision on two frozen copies. Never deliver a signal."""
    if confirm_stopped_copies is not True:
        raise ValueError("explicit confirmation of stopped copies required")
    if (type(inspection_pins) is not tuple or len(inspection_pins) != 2
            or type(samples) is not tuple or len(samples) != 2):
        raise ValueError("two retained inspection pins and two samples required")
    inputs = (plan_raw, plan_sha, profile_raw, calendar_raw)
    plan = campaign.parse_plan(*inputs)
    slots = plan["slot_count"]
    if slots * campaign.CADENCE != contract.DURATION:
        raise ValueError("R2 requires a six-minute plan")
    state = contract.State(start=plan["start_utc"], phase="RUNNING")
    previous = {}
    for count, (root, pin, sample) in enumerate(zip(
            (first_root, second_root), inspection_pins, samples, strict=True), 1):
        actual = operator.inspect_interruption(root, *inputs, confirm_stopped_copy=True)
        if actual["report_sha256"] != tf.pin(pin):
            raise ValueError("retained inspection mismatch")
        receipts = _verified_prefix(actual, slots, count)
        inventory = actual["inventory"]
        if any(inventory.get(name) != row for name, row in previous.items()):
            raise ValueError("first observation changed between copies")
        previous = {name: row for name, row in inventory.items() if name.startswith("slot-001.")}
        if (type(sample) is not contract.Sample or type(sample.now) is not int
                or sample.now != actual["as_of_utc"]
                or any(type(v) is not int or v != 0 for v in (sample.complete, sample.partial, sample.missing))
                or sample.parent_exited is not False or sample.worker_exited is not False
                or sample.marker_preserved is not False
                or sample.controls_ok is not True or sample.owner_scope_ok is not True
                or sample.monitor_persisted is not True
                or type(sample.monitor_time) is not int or sample.monitor_time <= 0):
            raise ValueError("invalid replay sample")
        # Counts come exclusively from checked original triplets.
        try:
            state, action = contract.advance(state, replace(sample, complete=count))
        except OverflowError as exc:
            raise ValueError("resource sample outside numeric range") from exc
        expected = ("RUNNING", "OBSERVE", "") if count == 1 else ("STOP_REQUIRED", "REQUEST_STOP", "TARGET")
        if (state.phase, action, state.reason) != expected:
            raise ValueError("unexpected stop decision, preserve for review")
    return {
        "schema": 1, "model": "GTX_CEP04N_TRANSITION_V1", "status": "TRANSITION_REVIEW_REQUIRED",
        "plan_sha256": plan_sha, "inspection_sha256s": list(inspection_pins),
        "receipt_sha256s": receipts, "complete_observations": state.complete,
        "advisory_action": action, "reason": state.reason,
        "signal_sent": False, "host_verified": False, "operator_process_exit_verified": False,
        "acquisition_authorized": False, "training_authorized": False, "new_order_authorized": False,
    }

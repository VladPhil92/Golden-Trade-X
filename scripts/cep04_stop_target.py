"""Offline cross-check of the R2 target against a preserved stopped copy."""
from scripts import agent_native_mtf_campaign as campaign
from scripts import agent_native_mtf_operator as operator
from scripts import agent_timeframe_registry as tf
from scripts import cep04_r2_launch_contract as contract
from scripts import cep04_stop_runner as stop


def review_target(root, plan_raw, plan_sha, profile_raw, calendar_raw, *,
                  report_raw, expected_report_sha256, marker_raw, expected_marker_sha256,
                  journal_raw, expected_journal_sha256, confirm_stopped_copy=False):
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
    target = contract.TARGET
    rows = actual["reconciliation"]["slots"]
    if (actual["verified_triplets"] != target or actual["interrupted_slots"]
            or "interrupted_clock_publication" in actual
            or actual["absent_slots"] != list(range(target + 1, slots + 1))
            or any(row["status"] != "COMPLETE_ARTIFACT"
                   or row["verified_frame_count"] != len(tf.FRAMES) for row in rows[:target])
            or any(row["status"] != "NOT_DUE" for row in rows[target:])
            or any(frame["conflicted_origins"] for frame in actual["frame_counts"].values())):
        raise ValueError("expected exactly the first two complete, conflict-free observations")
    receipts = [actual["inventory"][f"slot-{i:03d}.receipt.json"]["sha256"]
                for i in range(1, target + 1)]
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

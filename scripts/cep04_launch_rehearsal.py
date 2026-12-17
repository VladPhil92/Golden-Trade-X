"""Offline rehearsal of the R0 -> monitor -> launch -> stop sequence. No actuators."""
from dataclasses import replace

from scripts import agent_native_mtf_campaign as campaign
from scripts import agent_timeframe_registry as tf
from scripts import cep03_r0_retained_review as r0
from scripts import cep04_monitor_adapter as monitor
from scripts import cep04_monitored_stop as monitored
from scripts import cep04_r2_launch_contract as contract
from scripts import cep04_resource_journal as storage


def _prefix(raw, plan_sha, pin, start, launch_utc):
    tf.pin(pin)
    try:
        report = storage.inspect_bytes(raw, plan_sha, expected_transport_sha256=pin)
    except (RecursionError, OverflowError) as exc:
        raise ValueError("invalid monitor prefix") from exc
    rows = report["samples"]
    if (report["status"] != "INCOMPLETE_REVIEW_REQUIRED" or report["uncommitted_tail_bytes"]
            or not rows or report["sample_count"] >= report["requested_samples"]):
        raise ValueError("expected committed pre-launch samples without a seal or torn tail")
    # Five-second schedule must nominally reach at least the second slot opening.
    if (report["requested_samples"] - 1) * 5 < contract.MONITOR_LEAD + campaign.CADENCE:
        raise ValueError("monitor budget cannot cover both observations")
    ns = monitored.NS
    lead = start - contract.MONITOR_LEAD
    previous = lead * ns
    for row in rows:
        stamp = row["utc_ns"]
        if (not previous <= stamp <= launch_utc * ns
                or stamp - previous > contract.MAX_SAMPLE_AGE * ns
                or not monitor._healthy(row)):
            raise ValueError("unhealthy, missing or mistimed pre-launch observation")
        previous = stamp
    if launch_utc * ns - previous > contract.MAX_SAMPLE_AGE * ns:
        raise ValueError("stale pre-launch monitor")
    return report


def _launch(plan_raw, plan_sha, profile_raw, calendar_raw, *,
            expected_profile_sha256, expected_calendar_sha256,
            r0_raw, expected_r0_sha256, review_utc, launch_utc,
            prefix_raw, expected_prefix_sha256, controls_ok, owner_scope_ok):
    """Walk the advisory model using only the bytes retained before simulated launch."""
    if controls_ok is not True or owner_scope_ok is not True:
        raise ValueError("explicit rehearsal controls required")
    inputs = (plan_raw, plan_sha, profile_raw, calendar_raw)
    plan = campaign.parse_plan(*inputs)
    profile = tf.parse_profile(profile_raw, expected_profile_sha256)
    if profile["source"]["symbol"] != "BTCUSD" or profile["source"]["server"] != "synthetic":
        raise ValueError("synthetic BTCUSD rehearsal only")
    start = plan["start_utc"]
    lead = start - contract.MONITOR_LEAD
    if (plan["slot_count"] * campaign.CADENCE != contract.DURATION
            or type(launch_utc) is not int or not start - contract.LAUNCH_LEAD <= launch_utc < start):
        raise ValueError("invalid rehearsal window")
    prereg = r0.review_retained_r0(
        *inputs, expected_profile_sha256=expected_profile_sha256,
        expected_calendar_sha256=expected_calendar_sha256, report_raw=r0_raw,
        expected_report_sha256=expected_r0_sha256, as_of_utc=review_utc)
    if not prereg["original_review_as_of_utc"] < review_utc < lead:
        raise ValueError("a distinct second R0 review must precede the monitor")
    # No monitor or resource observation exists at the request itself.
    initial = contract.Sample(lead, 0, 0, 0, 0, controls_ok, owner_scope_ok, False)
    state, action = contract.advance(contract.State(start), initial)
    if (state.phase, action) != ("MONITOR_REQUESTED", "REQUEST_MONITOR"):
        raise ValueError("monitor request refused")
    prefix = _prefix(prefix_raw, plan_sha, expected_prefix_sha256, start, launch_utc)
    last = prefix["samples"][-1]
    sample = contract.Sample(
        launch_utc, last["utc_ns"] // monitored.NS, last["cpu_percent"],
        last["memory_bytes"] / monitored.GIB, last["disk_bytes"] / monitored.GIB,
        controls_ok, owner_scope_ok, True)
    state, action = contract.advance(state, sample)
    if (state.phase, action) != ("RUNNING", "REQUEST_LAUNCH"):
        raise ValueError("launch rehearsal deferred")
    return state, {
        "schema": 1, "model": "GTX_CEP04P_LAUNCH_REHEARSAL_V1",
        "status": "SYNTHETIC_LAUNCH_REVIEW_REQUIRED", "plan_sha256": plan_sha,
        "r0_review_sha256": prereg["report_sha256"], "monitor_request_utc": lead,
        "launch_utc": launch_utc, "monitor_sequence": prefix["sample_count"],
        "prefix_sha256": expected_prefix_sha256, "sample_sha256": prefix["last_record_sha256"],
        "advisory_action": action, "process_started": False, "owner_authorization_verified": False,
        "acquisition_authorized": False, "training_authorized": False, "new_order_authorized": False,
    }


def rehearse_launch(plan_raw, plan_sha, profile_raw, calendar_raw, **evidence):
    """Return a proposed action only. Never launch a process or accept a supplied model state."""
    _, launch = _launch(plan_raw, plan_sha, profile_raw, calendar_raw, **evidence)
    return launch


def review_rehearsal(first_root, second_root, plan_raw, plan_sha, profile_raw, calendar_raw, *,
                     expected_profile_sha256, expected_calendar_sha256,
                     r0_raw, expected_r0_sha256, review_utc, launch_utc,
                     prefix_raw, expected_prefix_sha256, controls_ok, owner_scope_ok,
                     expected_launch_review_sha256, inspection_pins, cutoffs_utc,
                     monitor_journal_raw, expected_monitor_journal_sha256,
                     trace_raw, expected_trace_sha256, stop_journal_raw, expected_stop_journal_sha256,
                     report_raw, expected_report_sha256, marker_raw, expected_marker_sha256,
                     confirm_stopped_copies=False):
    """Cross-check the start decision against a complete retained synthetic rehearsal."""
    if confirm_stopped_copies is not True:
        raise ValueError("stopped copies required")
    inputs = (plan_raw, plan_sha, profile_raw, calendar_raw)
    state, launch = _launch(
        *inputs, expected_profile_sha256=expected_profile_sha256,
        expected_calendar_sha256=expected_calendar_sha256, r0_raw=r0_raw,
        expected_r0_sha256=expected_r0_sha256, review_utc=review_utc, launch_utc=launch_utc,
        prefix_raw=prefix_raw, expected_prefix_sha256=expected_prefix_sha256,
        controls_ok=controls_ok, owner_scope_ok=owner_scope_ok)
    if type(monitor_journal_raw) is not bytes or not monitor_journal_raw.startswith(prefix_raw):
        raise ValueError("sealed journal differs from launch prefix")
    journal, rows = monitored._read_monitor(plan_sha, monitor_journal_raw, expected_monitor_journal_sha256,
                                            trace_raw, expected_trace_sha256)
    if rows[0]["started_utc_ns"] != launch["monitor_request_utc"] * monitored.NS:
        raise ValueError("monitor trace not aligned with simulated request")
    sequence, _ = monitored._sample(journal, rows, launch_utc, controls_ok, owner_scope_ok)
    if sequence != launch["monitor_sequence"]:
        raise ValueError("launch must use exactly the last completed measurement")
    launch_pin = tf.digest(tf.encoded(launch))
    if launch_pin != tf.pin(expected_launch_review_sha256):
        raise ValueError("launch decision differs from retained review")
    stop = monitored.review_monitored_stop(
        first_root, second_root, *inputs, inspection_pins=inspection_pins, cutoffs_utc=cutoffs_utc,
        controls_ok=controls_ok, owner_scope_ok=owner_scope_ok, monitor_journal_raw=monitor_journal_raw,
        expected_monitor_journal_sha256=expected_monitor_journal_sha256,
        trace_raw=trace_raw, expected_trace_sha256=expected_trace_sha256,
        stop_journal_raw=stop_journal_raw, expected_stop_journal_sha256=expected_stop_journal_sha256,
        report_raw=report_raw, expected_report_sha256=expected_report_sha256,
        marker_raw=marker_raw, expected_marker_sha256=expected_marker_sha256,
        confirm_stopped_copies=True)
    # Replay counts only after CEP-04O has derived them from the two verified copies.
    actions = ["REQUEST_MONITOR", launch["advisory_action"]]
    for count, cutoff in enumerate(cutoffs_utc, 1):
        _, sample = monitored._sample(journal, rows, cutoff, controls_ok, owner_scope_ok)
        state, action = contract.advance(state, replace(sample, complete=count))
        actions.append(action)
    if (actions != ["REQUEST_MONITOR", "REQUEST_LAUNCH", "OBSERVE", "REQUEST_STOP"]
            or state.reason != "TARGET" or state.complete != stop["complete_observations"]):
        raise ValueError("inconsistent launch and stop decisions")
    result = {
        "schema": 1, "model": "GTX_CEP04P_REHEARSAL_V1",
        "status": "SYNTHETIC_REHEARSAL_REVIEW_REQUIRED", "plan_sha256": plan_sha,
        "launch_review_sha256": launch_pin, "stop_review_sha256": stop["report_sha256"],
        "actions": actions, "complete_observations": state.complete,
        "process_started": False, "signal_sent": False, "host_verified": False,
        "owner_authorization_verified": False, "launch_timing_verified": False,
        "stop_timing_verified": False, "operator_process_exit_verified": False,
        "acquisition_authorized": False, "training_authorized": False, "new_order_authorized": False,
        "resume_authorized": False, "marker_release_authorized": False,
    }
    result["report_sha256"] = tf.digest(tf.encoded(result))
    return result

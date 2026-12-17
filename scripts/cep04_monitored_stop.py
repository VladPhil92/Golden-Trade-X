"""Offline replay of a stopped R2 copy pair with a sealed host resource trace."""
import json

from scripts import agent_native_mtf_campaign as campaign
from scripts import agent_system_health as health
from scripts import agent_timeframe_registry as tf
from scripts import cep04_monitor_adapter as monitor
from scripts import cep04_r2_launch_contract as contract
from scripts import cep04_resource_journal as storage
from scripts import cep04_stop_target as target

NS = 10**9
GIB = 2**30


def _read_monitor(plan_sha, journal_raw, journal_pin, trace_raw, trace_pin):
    """Require both external pins and compare every retained metric and receipt."""
    tf.pin(journal_pin)
    tf.pin(trace_pin)
    try:
        journal = storage.inspect_bytes(journal_raw, plan_sha, expected_transport_sha256=journal_pin)
    except (RecursionError, OverflowError) as exc:
        raise ValueError("malformed monitor journal") from exc
    if journal["status"] != "SEALED_REVIEW_REQUIRED":
        raise ValueError("monitor journal not sealed")
    verified = health.verify_resource_trace(trace_raw, trace_pin)
    if (verified["interval_seconds"] != 5 or not verified["all_metrics_observed"]
            or verified["requested_samples"] != journal["sample_count"]):
        raise ValueError("monitor schedule or inventory mismatch")
    # The canonical verifier has checked bounds, duplicate keys, summary and digests.
    rows = json.loads(trace_raw.decode("utf-8"))["samples"]
    previous = None
    previous_stamp = None
    max_age = contract.MAX_SAMPLE_AGE * NS
    for entry, row in zip(journal["samples"], rows, strict=True):
        stamp = entry["utc_ns"]
        if not row["started_utc_ns"] <= stamp <= row["ended_utc_ns"]:
            raise ValueError("monitor receipt outside trace interval")
        projection = monitor._projection(row["cpu_used_percent"], row["memory"], row["volume"], stamp)
        if storage.encode(entry) != storage.encode(projection):
            raise ValueError("journal and trace disagree")
        if not monitor._healthy(entry):
            raise ValueError("resource alert in retained window")
        if (row["ended_utc_ns"] - row["started_utc_ns"] > max_age
                or row["end_elapsed_ns"] - row["start_elapsed_ns"] > max_age):
            raise ValueError("monitor observation too slow")
        # A bounded gap in each clock alone can still hide cumulative clock drift.
        wall_delta = row["ended_utc_ns"] - rows[0]["started_utc_ns"]
        elapsed_delta = row["end_elapsed_ns"] - rows[0]["start_elapsed_ns"]
        if abs(wall_delta - elapsed_delta) > max_age:
            raise ValueError("monitor clocks diverged")
        if previous is not None:
            if stamp - previous_stamp > max_age:
                raise ValueError("monitor receipt gap")
            # Invalid even when the two cutoffs themselves have fresh measurements.
            for key in ("started_utc_ns", "ended_utc_ns", "start_elapsed_ns", "end_elapsed_ns"):
                if not 0 < row[key] - previous[key] <= max_age:
                    raise ValueError("monitor gap or clock discontinuity")
        previous = row
        previous_stamp = stamp
    return journal, rows


def _sample(journal, rows, cutoff, controls_ok, owner_scope_ok):
    # A measurement still in progress at the cutoff cannot influence the decision.
    instant = cutoff * NS
    for index in reversed(range(len(rows))):
        if rows[index]["ended_utc_ns"] <= instant:
            entry = journal["samples"][index]
            if instant - entry["utc_ns"] > contract.MAX_SAMPLE_AGE * NS:
                break
            return index + 1, contract.Sample(
                now=cutoff, monitor_time=entry["utc_ns"] // NS, cpu=entry["cpu_percent"],
                ram_gib=entry["memory_bytes"] / GIB, disk_gib=entry["disk_bytes"] / GIB,
                controls_ok=controls_ok, owner_scope_ok=owner_scope_ok, monitor_persisted=True)
    raise ValueError("no completed fresh measurement at cutoff")


def review_monitored_transition(first_root, second_root, plan_raw, plan_sha, profile_raw, calendar_raw, *,
                                inspection_pins, cutoffs_utc, journal_raw, expected_journal_sha256,
                                trace_raw, expected_trace_sha256, controls_ok, owner_scope_ok,
                                confirm_stopped_copies=False):
    """Replay CEP-04N with retained metrics instead of accepting caller-provided samples."""
    if confirm_stopped_copies is not True or controls_ok is not True or owner_scope_ok is not True:
        raise ValueError("stopped copies and explicit review controls required")
    if (type(cutoffs_utc) is not tuple or len(cutoffs_utc) != 2
            or not all(type(t) is int for t in cutoffs_utc)):
        raise ValueError("expected two UTC cutoffs")
    plan = campaign.parse_plan(plan_raw, plan_sha, profile_raw, calendar_raw)
    start = plan["start_utc"]
    if not all(start + i * campaign.CADENCE <= t < start + (i + 1) * campaign.CADENCE
               for i, t in enumerate(cutoffs_utc)):
        raise ValueError("cutoffs outside the first two slots")
    journal, rows = _read_monitor(plan_sha, journal_raw, expected_journal_sha256,
                                  trace_raw, expected_trace_sha256)
    if (rows[0]["started_utc_ns"] < plan["declared_at_utc"] * NS
            or rows[0]["started_utc_ns"] > (start - contract.MONITOR_LEAD) * NS
            or rows[-1]["ended_utc_ns"] < cutoffs_utc[-1] * NS):
        raise ValueError("monitor does not span the required window")
    selected = [_sample(journal, rows, t, controls_ok, owner_scope_ok) for t in cutoffs_utc]
    decision = target.review_transition(
        first_root, second_root, plan_raw, plan_sha, profile_raw, calendar_raw,
        inspection_pins=inspection_pins, samples=tuple(sample for _, sample in selected),
        confirm_stopped_copies=True)
    result = {
        **decision, "model": "GTX_CEP04O_MONITORED_TRANSITION_V1",
        "status": "MONITORED_TRANSITION_REVIEW_REQUIRED",
        "monitor_journal_sha256": expected_journal_sha256, "trace_sha256": expected_trace_sha256,
        "monitor_seal_sha256": journal["last_record_sha256"],
        "monitor_sequences": [seq for seq, _ in selected], "sample_count": len(rows),
        "cutoffs_utc": list(cutoffs_utc), "continuous_coverage_verified": False,
        "source_authenticated": False, "resource_policy_approved": False,
    }
    result["report_sha256"] = storage.digest(storage.encode(result))
    return result


def review_monitored_stop(first_root, second_root, plan_raw, plan_sha, profile_raw, calendar_raw, *,
                          inspection_pins, cutoffs_utc, controls_ok, owner_scope_ok,
                          monitor_journal_raw, expected_monitor_journal_sha256,
                          trace_raw, expected_trace_sha256, stop_journal_raw, expected_stop_journal_sha256,
                          report_raw, expected_report_sha256, marker_raw, expected_marker_sha256,
                          confirm_stopped_copies=False):
    """Bind the monitored decision to the final inspection, marker and one-shot journal."""
    inputs = (plan_raw, plan_sha, profile_raw, calendar_raw)
    decision = review_monitored_transition(
        first_root, second_root, *inputs, inspection_pins=inspection_pins, cutoffs_utc=cutoffs_utc,
        journal_raw=monitor_journal_raw, expected_journal_sha256=expected_monitor_journal_sha256,
        trace_raw=trace_raw, expected_trace_sha256=expected_trace_sha256,
        controls_ok=controls_ok, owner_scope_ok=owner_scope_ok, confirm_stopped_copies=confirm_stopped_copies)
    reviewed = target.review_target(
        second_root, *inputs, report_raw=report_raw, expected_report_sha256=expected_report_sha256,
        marker_raw=marker_raw, expected_marker_sha256=expected_marker_sha256,
        journal_raw=stop_journal_raw, expected_journal_sha256=expected_stop_journal_sha256,
        confirm_stopped_copy=confirm_stopped_copies, expected_inspection_sha256=inspection_pins[1])
    if reviewed["receipt_sha256s"] != decision["receipt_sha256s"]:
        raise ValueError("decision and stop receipt pins differ")
    result = {
        **decision, "model": "GTX_CEP04O_MONITORED_STOP_V1", "status": "MONITORED_STOP_REVIEW_REQUIRED",
        "stop_review_sha256": reviewed["report_sha256"],
        "stop_journal_sha256": expected_stop_journal_sha256, "stop_timing_verified": False,
        "resume_authorized": False, "marker_release_authorized": False,
    }
    result["transition_sha256"] = result.pop("report_sha256")
    result["report_sha256"] = storage.digest(storage.encode(result))
    return result

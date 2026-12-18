"""Explicit Windows operator interface for bounded native MTF DEMO research.

Offline preflight/review-preregistration/init/status never connect. Run uses the isolated worker
only; no order, training, automatic initialization or credential entry.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from functools import partial
import getpass
import math
import os
from pathlib import Path
import re
import sys
import time

from scripts import agent_timeframe_registry as tf
from scripts import agent_daily_session_calendar as calendar
from scripts import agent_native_mtf_campaign as campaign
from scripts import agent_native_mtf_capture as capture
from scripts import agent_native_mtf_runtime as runtime
from scripts import agent_native_mtf_worker as worker
from scripts import cep04_resource_journal as journal
from scripts import cep04r_resource_guard as resource_guard

MODEL = "GTX_NATIVE_MTF_OPERATOR_V1"



# Scope is the previously reviewed local checkout, not the current main.
LOCAL_RESILIENCE_BASE = "573ce4f71dbe24fbd9da944ca92ce94f8c0cd4a8"
MAX_LOCAL_TEST_REPORT_BYTES = 256 * 1024
LOCAL_RESILIENCE_CASES = {
    "tests.test_agent_native_mtf_operator": (
        "test_windows_native_lease_mutual_exclusion[legacy-r1-session]",
        "test_windows_native_lease_mutual_exclusion[legacy-d1-orchestrator]",
        "test_windows_native_lease_mutual_exclusion[legacy-acquisition-runtime]",
        "test_windows_native_lease_abrupt_child_exit",
        "test_interruption_inspection_preserves_gap_lock_and_attempt",
        "test_interruption_inspection_orphan_artifact_not_adopted",
        "test_interruption_inspection_rejects_tampered_complete_triplet",
        "test_interruption_inspection_requires_explicit_copy_confirmation",
        "test_interruption_inspection_unexpected_file_fails_closed",
        "test_interruption_inspection_detects_inventory_change",
        "test_interruption_inspection_cli_no_prompt",
    ),
    "tests.test_agent_native_mtf_runtime": (
        "test_wait_capture_resume_no_duplicate_and_elapsed_gap",
        "test_spawn_timeout_stops_python_worker_without_retry",
        "test_spawn_timeout_during_native_read_preserves_prior_slot",
    ),
    "tests.test_agent_native_mtf_worker": (
        "test_foreground_isolated_timeout_stops_campaign_without_retry",
    ),
}


def _review_local_test_inventory(raw, expected_sha256, cases, *,
                                 max_bytes=MAX_LOCAL_TEST_REPORT_BYTES, aliases=None):
    """Shared bounded JUnit structure screen; no execution attestation."""
    from xml.etree import ElementTree as ET

    if type(raw) is not bytes or not 0 < len(raw) <= max_bytes:
        raise ValueError("local test report byte budget exceeded")
    if tf.digest(raw) != tf.pin(expected_sha256):
        raise ValueError("local test report digest mismatch")
    try:
        decoded = raw.decode("utf-8")
        # No DTD, entities, comments or other markup declarations needed.
        if "<!" in decoded or "\x00" in decoded:
            raise ValueError("local test report declarations rejected")
        root = ET.fromstring(decoded)
    except (UnicodeError, ET.ParseError) as exc:
        raise ValueError("invalid local test report XML") from exc
    if root.tag != "testsuites" or len(root) != 1 or root[0].tag != "testsuite":
        raise ValueError("expected one pytest test suite")
    suite = root[0]
    expected = {(module, case) for module, names in cases.items()
                for case in names}
    if (suite.get("tests") != str(len(expected))
            or any(suite.get(key) != "0" for key in ("failures", "errors", "skipped"))):
        raise ValueError("local test suite totals do not match preregistration")
    def check_properties(node):
        # Pytest properties contain only leaf property elements. Never
        # ignore an arbitrary subtree: it could hide tests or outcomes.
        if any(child.tag != "property" or len(child) for child in node):
            raise ValueError("unexpected nested local test metadata")

    seen = set()
    for case in suite:
        if case.tag == "properties":
            check_properties(case)
            continue
        if case.tag != "testcase":
            raise ValueError("unexpected local test suite element")
        identity = (case.get("classname"), case.get("name"))
        if aliases is not None:
            identity = aliases.get(identity, identity)
        if identity not in expected or identity in seen:
            raise ValueError("unexpected or duplicate local test identity")
        for child in case:
            if child.tag == "properties":
                check_properties(child)
            elif child.tag in ("system-out", "system-err"):
                if len(child):
                    raise ValueError("unexpected nested local test output")
            else:
                raise ValueError("local test did not report a passing outcome")
        seen.add(identity)
    if seen != expected:
        raise ValueError("local test inventory incomplete")
    return seen


def review_local_resilience_report(raw, expected_sha256, *, checkout_revision):
    """Inspect the exact preregistered pytest inventory, not test provenance.

    Only the local 15-case selection for LOCAL_RESILIENCE_BASE is supported.
    A caller-supplied revision and an XML digest cannot attest execution.
    Do not interpret this result as an operational gate or authorization.
    """
    if checkout_revision != LOCAL_RESILIENCE_BASE:
        raise ValueError("unsupported local resilience test revision")
    seen = _review_local_test_inventory(raw, expected_sha256, LOCAL_RESILIENCE_CASES)
    expected = {(module, case) for module, names in LOCAL_RESILIENCE_CASES.items()
                for case in names}
    report = {
        "schema": 1, "model": "GTX_LOCAL_RESILIENCE_REPORT_REVIEW_V1",
        "status": "TEST_REPORT_STRUCTURE_REVIEW_REQUIRED",
        "claimed_checkout_revision": checkout_revision,
        "junit_sha256": expected_sha256,
        "expected_cases": len(expected), "reported_passing_cases": len(seen),
        "reported_cases_by_group": {"R1": 4, "R2_R3": 11},
        "case_inventory_matches": True,
        "execution_provenance_verified": False,
        "operator_process_exit_verified": False,
        "windows_host_verified": False,
        "independent_acceptance_verified": False,
        "runtime_continuity_verified": False,
        "training_authorized": False, "acquisition_authorized": False,
        "new_order_authorized": False,
    }
    report["report_sha256"] = tf.digest(tf.encoded(report))
    return report



# Exact inventory for the separate 41-case local checkout of the #355 merge.
LOCAL_REGRESSION_BASE = "2a93680dc2b6595e298296ddfd4c2c33d0ce89f0"
LOCAL_REGRESSION_GROUPS = {
    "launch_guard": (
        "test_premature_run_rejected_before_runtime_prompt_and_lease[False-61]",
        "test_premature_run_rejected_before_runtime_prompt_and_lease[False-324]",
        "test_premature_run_rejected_before_runtime_prompt_and_lease[True-61]",
        "test_premature_run_rejected_before_runtime_prompt_and_lease[True-324]",
        "test_launch_window_rechecked_after_identity_prompt[60]",
        "test_launch_window_rechecked_after_identity_prompt[61]",
        "test_premature_launch_diagnostic_does_not_authorize_retry",
    ),
    "report_integrity": (
        "test_review_local_resilience_exact_inventory_is_not_acceptance",
        *(f"test_review_local_resilience_rejects_false_positive_inventory[{change}]"
          for change in ("wrong_case", "duplicate", "missing", "failure", "error",
                         "skipped", "counts", "extra_suite", "wrong_revision", "wrong_pin")),
        'test_review_local_resilience_rejects_unsafe_or_invalid_xml[<!DOCTYPE testsuites [<!ENTITY x "test">]><testsuites/>]',
        "test_review_local_resilience_rejects_unsafe_or_invalid_xml[<testsuites>]",
        r"test_review_local_resilience_rejects_unsafe_or_invalid_xml[\xff]",
        "test_review_local_resilience_rejects_unsafe_or_invalid_xml[raw3]",
        "test_review_local_resilience_accepts_leaf_pytest_metadata",
        *(f"test_review_local_resilience_rejects_hidden_test_metadata[{case}]"
          for case in ("suite_properties-testcase", "suite_properties-failure",
                       "case_properties-skipped", "case_properties-testsuite",
                       "suite_property-error", "case_property-testcase",
                       "system-out-failure", "system-err-testcase")),
    ),
    "campaign_pair": (
        "test_campaign_pair_keeps_reconciliations_and_deduplicates_origins",
        "test_campaign_pair_exposes_gap_and_partial_evidence",
        "test_campaign_pair_quarantines_shared_conflict",
        "test_campaign_pair_preserves_missing_evidence[first]",
        "test_campaign_pair_preserves_missing_evidence[both]",
        *(f"test_campaign_pair_rejects_invalid_inputs[{change}]"
          for change in ("duplicate", "swapped", "cutoff", "tamper", "budget")),
    ),
}
LOCAL_REGRESSION_CASES = {
    "tests.test_agent_native_mtf_operator":
        LOCAL_REGRESSION_GROUPS["launch_guard"] + LOCAL_REGRESSION_GROUPS["report_integrity"],
    "tests.test_agent_native_mtf_campaign": LOCAL_REGRESSION_GROUPS["campaign_pair"],
}


# pytest versions may serialize the oversized-bytes parameter literally
# instead of using the fallback raw3 ID. Admit only that exact alternative.
MAX_LOCAL_REGRESSION_REPORT_BYTES = 512 * 1024
_OVERSIZED_CASE_PREFIX = "test_review_local_resilience_rejects_unsafe_or_invalid_xml["


def _regression_identity_aliases():
    module = "tests.test_agent_native_mtf_operator"
    return {(module, _OVERSIZED_CASE_PREFIX + "x"*(256*1024+1) + "]"):
            (module, _OVERSIZED_CASE_PREFIX + "raw3]")}


def review_local_regression_report(raw, expected_sha256, *, checkout_revision,
                                   expected_marker_sha256, marker_before_sha256,
                                   marker_after_sha256):
    """Review the 41 declared outcomes and three independently supplied pins.

    Matching supplied strings cannot prove the original marker was observed,
    the checkout executed, or a Windows process exited. No filesystem or
    terminal access; no release, retry, acquisition or acceptance authority.
    """
    if checkout_revision != LOCAL_REGRESSION_BASE:
        raise ValueError("unsupported local regression test revision")
    marker_pin = tf.pin(expected_marker_sha256)
    if (tf.pin(marker_before_sha256) != marker_pin
            or tf.pin(marker_after_sha256) != marker_pin):
        raise ValueError("declared marker digests do not match expected pin")
    seen = _review_local_test_inventory(
        raw, expected_sha256, LOCAL_REGRESSION_CASES,
        max_bytes=MAX_LOCAL_REGRESSION_REPORT_BYTES, aliases=_regression_identity_aliases())
    report = {
        "schema": 1, "model": "GTX_LOCAL_REGRESSION_REPORT_REVIEW_V1",
        "status": "TEST_REPORT_STRUCTURE_REVIEW_REQUIRED",
        "claimed_checkout_revision": checkout_revision,
        "junit_sha256": expected_sha256,
        "expected_cases": 41, "reported_passing_cases": len(seen),
        "reported_cases_by_group": {k: len(v) for k, v in LOCAL_REGRESSION_GROUPS.items()},
        "case_inventory_matches": True,
        "declared_marker_sha256": marker_pin, "declared_marker_digests_match": True,
        "original_marker_observed": False,
        "execution_provenance_verified": False,
        "operator_process_exit_verified": False,
        "windows_host_verified": False,
        "independent_acceptance_verified": False,
        "runtime_continuity_verified": False,
        "marker_release_authorized": False, "resume_authorized": False,
        "training_authorized": False, "acquisition_authorized": False,
        "new_order_authorized": False,
    }
    report["report_sha256"] = tf.digest(tf.encoded(report))
    return report


def inputs(args):
    plan_raw = runtime.read(args.plan, campaign.MAX_PLAN_BYTES)
    profile_raw = runtime.read(args.profile, tf.MAX_PROFILE_BYTES)
    calendar_raw = runtime.read(args.calendar, calendar.MAX_CALENDAR_BYTES)
    plan = campaign.parse_plan(plan_raw, args.plan_sha256, profile_raw, calendar_raw)
    profile = tf.parse_profile(profile_raw, plan["profile_sha256"])
    return plan_raw, profile_raw, calendar_raw, plan, profile


def preflight(plan, profile):
    return {"schema": 1, "model": MODEL, "status": "OFFLINE_PLAN_VALID",
            "slot_count": plan["slot_count"], "start_utc": plan["start_utc"],
            "end_utc": plan["start_utc"]+plan["slot_count"]*campaign.CADENCE,
            "frames": list(tf.FRAMES), "symbol": profile["source"]["symbol"],
            "terminal_connected": False, "training_authorized": False,
            "new_order_authorized": False}


def review_preregistration(plan_raw, plan_sha, profile_raw, calendar_raw, *,
                           expected_profile_sha256, expected_calendar_sha256,
                           as_of_utc):
    """Offline R0 screen for a future campaign, not an execution permit."""
    plan = campaign.parse_plan(plan_raw, plan_sha, profile_raw, calendar_raw)
    canonical, prepared = campaign.prepare_plan(
        profile_raw, calendar_raw,
        expected_profile_sha256=expected_profile_sha256,
        expected_calendar_sha256=expected_calendar_sha256,
        server_offset_seconds=plan["server_offset_seconds"],
        declared_at_utc=plan["declared_at_utc"],
        start_utc=plan["start_utc"], slot_count=plan["slot_count"],
    )
    if canonical != plan_raw:
        raise ValueError("R0 requires original canonical plan bytes")
    reviewed = tf.integer(as_of_utc, 1, tf.MAX_TIMESTAMP-1)
    if not plan["declared_at_utc"] <= reviewed < plan["start_utc"]:
        raise ValueError("R0 review must follow declaration and precede first slot")
    report = dict(prepared, model="GTX_NATIVE_MTF_R0_REVIEW_V1",
                  status="R0_OFFLINE_REVIEW_REQUIRED",
                  review_as_of_utc=reviewed,
                  seconds_until_start=plan["start_utc"]-reviewed,
                  server_offset_seconds=plan["server_offset_seconds"],
                  source_authentication_verified=False,
                  independent_preregistration_verified=False,
                  independent_acceptance_verified=False,
                  external_clock_verified=False,
                  demo_identity_verified=False,
                  external_python_trading_block_verified=False,
                  cooperative_exclusion_verified=False,
                  windows_resource_validation_verified=False,
                  owner_authorization_verified=False)
    report["report_sha256"] = tf.digest(tf.encoded(report))
    return report


def status(root, plan_raw, plan_sha, profile_raw, calendar_raw, plan):
    """Inspect only at retained high-water cutoff; do not assert current coverage."""
    root = runtime.directory(root)
    with runtime.locked(root):
        cutoff = runtime.clock_high_water(root, plan_sha, plan["declared_at_utc"])
        entries, total = runtime.recover(root, plan, plan_sha, cutoff)
        report = campaign.reconcile(plan_raw, plan_sha, profile_raw, calendar_raw, entries, cutoff)
        return {"schema": 1, "model": MODEL, "status": "RETAINED_CHECKPOINT_ONLY",
                "retained_bytes": total, "reconciliation": report,
                "training_authorized": False, "new_order_authorized": False}



def audit_terminal(root, plan_raw, plan_sha, profile_raw, calendar_raw, plan):
    """Offline terminal evidence screen; no new acquisition or gate acceptance."""
    from scripts import agent_native_mtf_ledger as ledger

    root = runtime.directory(root)
    with runtime.locked(root):
        cutoff = runtime.clock_high_water(root, plan_sha, plan["declared_at_utc"])
        entries, total = runtime.recover(root, plan, plan_sha, cutoff)
        report = campaign.reconcile(plan_raw, plan_sha, profile_raw, calendar_raw,
                                    entries, cutoff)
        if not report["all_slots_elapsed"]:
            raise ValueError("retained campaign has not reached terminal cutoff")
        counts = {name: {"unique_origins": 0, "conflicted_origins": 0,
                         "witnesses": 0, "fresh_witnesses": 0,
                         "rejected_sweeps": 0, "stale_or_unknown_sweeps": 0}
                  for name in tf.FRAMES}
        ledger_sha = None
        if entries:
            result = ledger.consolidate([(raw, sha) for _, raw, sha in entries],
                                        plan["profile_sha256"], plan["calendar_sha256"], cutoff)
            ledger_sha = result["report_sha256"]
            for name in tf.FRAMES:
                counts[name].update(result["frame_counts"][name])
                counts[name]["rejected_sweeps"] = sum(
                    name in a["rejected"] for a in result["artifacts"])
                counts[name]["stale_or_unknown_sweeps"] = sum(
                    name in a["stale_or_unknown_frames"] for a in result["artifacts"])
            for row in result["origins"]:
                counts[row["timeframe"]]["fresh_witnesses"] += sum(
                    w["fresh"] is True for v in row["variants"] for w in v["witnesses"])
        complete = report["counts"]["COMPLETE_ARTIFACT"] == report["slot_count"]
        conflict = any(v["conflicted_origins"] for v in counts.values())
        status = ("TERMINAL_REVIEW_REQUIRED" if not complete or conflict
                  else "TERMINAL_STRUCTURAL_SCREEN_COMPLETE")
        audit = {
            "schema": 1, "model": "GTX_NATIVE_MTF_TERMINAL_AUDIT_V1",
            "status": status, "plan_sha256": plan_sha,
            "profile_sha256": plan["profile_sha256"],
            "calendar_sha256": plan["calendar_sha256"],
            "as_of_utc": cutoff, "retained_bytes": total,
            "reconciliation": report, "ledger_report_sha256": ledger_sha,
            "frame_counts": counts,
            "all_slots_complete_artifacts": complete,
            "conflict_detected": conflict,
            "operator_process_exit_verified": False,
            "source_authentication_verified": False,
            "historical_artifact_availability_verified": False,
            "market_completeness_verified": False,
            "windows_resource_validation_verified": False,
            "independent_acceptance_verified": False,
            "training_authorized": False, "acquisition_authorized": False,
            "new_order_authorized": False,
        }
        audit["audit_sha256"] = tf.digest(tf.encoded(audit))
        return audit



def inspect_interruption(root, plan_raw, plan_sha, profile_raw, calendar_raw, *,
                         confirm_stopped_copy=False):
    """Inspect a preserved, stopped copy; never make an interrupted runtime runnable."""
    from scripts import agent_native_mtf_evidence as evidence
    from scripts import agent_native_mtf_ledger as ledger

    if confirm_stopped_copy is not True:
        raise ValueError("explicit stopped-copy confirmation required")
    plan = campaign.parse_plan(plan_raw, plan_sha, profile_raw, calendar_raw)
    root = runtime.directory(root)
    limits = {"manifest.json": runtime.MAX_RECORD_BYTES,
              "clock.json": runtime.MAX_RECORD_BYTES,
              ".runtime.lock": runtime.MAX_RECORD_BYTES}
    for i in range(1, plan["slot_count"]+1):
        a, b, c = runtime.paths(root, i)
        limits.update({a.name: runtime.MAX_RECORD_BYTES, b.name: evidence.MAX_BYTES,
                       c.name: runtime.MAX_RECORD_BYTES})

    def inventory():
        rows = {}
        total = 0
        clock_temp_seen = False
        for path in sorted(root.iterdir()):
            if path.name not in limits:
                # A process exit can interrupt advance_clock before atomic
                # replacement. Inventory one CPython tempfile by bytes only.
                # This is not a recovery candidate or a source of clock truth.
                if (clock_temp_seen
                        or re.fullmatch(r"\.clock-[a-z0-9_]{8}\.tmp", path.name) is None):
                    raise ValueError("unexpected retained runtime entry; preserve for review")
                clock_temp_seen = True
                raw = runtime.read(path, runtime.MAX_RECORD_BYTES)
                rows[path.name] = {"bytes": len(raw), "sha256": tf.digest(raw)}
                continue
            raw = runtime.read(path, limits[path.name])
            total += len(raw)
            if total > campaign.MAX_INPUT_BYTES + (2*plan["slot_count"]+3)*runtime.MAX_RECORD_BYTES:
                raise ValueError("recovery inventory byte budget exceeded")
            rows[path.name] = {"bytes": len(raw), "sha256": tf.digest(raw)}
        return rows

    before = inventory()
    if not evidence.exact_bytes(runtime.load(root/"manifest.json"), runtime.manifest(plan_sha)):
        raise ValueError("runtime plan pin mismatch")
    cutoff = runtime.clock_high_water(root, plan_sha, plan["declared_at_utc"])
    entries, interrupted, absent = [], [], []
    total, last = 0, plan["declared_at_utc"]
    for i in range(1, plan["slot_count"]+1):
        names = [p.name for p in runtime.paths(root, i)]
        present = [name for name in names if name in before]
        if not present:
            absent.append(i)
        elif len(present) != 3:
            # Presence and exact bytes only; never adopt an orphan artifact.
            interrupted.append({"slot": i, "present": present,
                                "missing": [n for n in names if n not in before]})
        else:
            entry, last = runtime.verify_triplet(root, plan, plan_sha, i, cutoff, last,
                                                 campaign.MAX_INPUT_BYTES-total)
            entries.append(entry)
            total += len(entry[1])
    reconciliation = campaign.reconcile(plan_raw, plan_sha, profile_raw, calendar_raw,
                                        entries, cutoff)
    counts = {name: {"unique_origins": 0, "conflicted_origins": 0, "witnesses": 0}
              for name in tf.FRAMES}
    ledger_pin = None
    if entries:
        result = ledger.consolidate([(raw, sha) for _, raw, sha in entries],
                                    plan["profile_sha256"], plan["calendar_sha256"], cutoff)
        counts = result["frame_counts"]
        ledger_pin = result["report_sha256"]
    if inventory() != before:
        raise ValueError("retained inventory changed during inspection")
    report = {
        "schema": 1, "model": "GTX_NATIVE_MTF_INTERRUPTION_INSPECTION_V1",
        "status": "INTERRUPTION_REVIEW_REQUIRED",
        "plan_sha256": plan_sha, "profile_sha256": plan["profile_sha256"],
        "calendar_sha256": plan["calendar_sha256"], "as_of_utc": cutoff,
        "inventory": before, "retained_lock_present": ".runtime.lock" in before,
        "verified_triplets": len(entries), "verified_artifact_bytes": total,
        "interrupted_slots": interrupted, "absent_slots": absent,
        "reconciliation": reconciliation, "frame_counts": counts,
        "ledger_report_sha256": ledger_pin,
        "operator_process_exit_verified": False, "original_runtime_repaired": False,
        "resume_authorized": False, "independent_acceptance_verified": False,
        "historical_artifact_availability_verified": False,
        "source_authentication_verified": False, "market_completeness_verified": False,
        "training_authorized": False, "acquisition_authorized": False,
        "new_order_authorized": False,
    }
    clock_temps = [name for name in before if name not in limits]
    if clock_temps:
        report["interrupted_clock_publication"] = {
            "file": clock_temps[0], "status": "UNCOMMITTED_BYTES_ONLY",
            "checkpoint_adopted": False,
        }
    report["report_sha256"] = tf.digest(tf.encoded(report))
    return report



MAX_INTERRUPTION_REPORT_BYTES = 2 * 1024 * 1024


def review_stopped_incident(root, plan_raw, plan_sha, profile_raw, calendar_raw, *,
                            report_raw, expected_report_sha256, marker_raw,
                            expected_marker_sha256, confirm_stopped_copy=False):
    """Cross-check retained report bytes against a fresh offline copy inspection.

    No access to the live marker, no attestation of process exit, no file
    publication, no repair and no permission to archive or acquire.
    Pins must be retained independently of the submitted evidence.
    """
    import json

    if confirm_stopped_copy is not True:
        raise ValueError("explicit stopped-copy confirmation required")
    tf.pin(plan_sha)
    if (type(marker_raw) is not bytes
            or marker_raw not in (plan_sha.encode("ascii")+b"\n",
                                  plan_sha.encode("ascii")+b"\r\n")
            or tf.digest(marker_raw) != tf.pin(expected_marker_sha256)):
        raise ValueError("preserved native marker pin or identity mismatch")
    if (type(report_raw) is not bytes
            or not 0 < len(report_raw) <= MAX_INTERRUPTION_REPORT_BYTES
            or tf.digest(report_raw) != tf.pin(expected_report_sha256)):
        raise ValueError("retained inspection report bytes or pin mismatch")
    # Windows PowerShell can persist the JSON as BOM-tagged UTF-16LE.
    # Retain the digest of the original transport bytes, not transcoded data.
    try:
        encoding = "utf-16" if report_raw.startswith(b"\xff\xfe") else "utf-8-sig"
        recorded = json.loads(report_raw.decode(encoding),
                              object_pairs_hook=tf.strict_object,
                              parse_constant=calendar.reject_constant)
        recorded_canonical = tf.encoded(recorded)
    except (ValueError, UnicodeError, RecursionError, OverflowError) as exc:
        raise ValueError("invalid retained inspection report") from exc
    observed = inspect_interruption(
        root, plan_raw, plan_sha, profile_raw, calendar_raw,
        confirm_stopped_copy=True)
    # Canonical bytes, rather than Python equality, distinguish true/1
    # and prevent accepting modified flags or numeric representations.
    if recorded_canonical != tf.encoded(observed):
        raise ValueError("retained inspection differs from stopped copy")
    result = {
        "schema": 1, "model": "GTX_STOPPED_INCIDENT_CROSSCHECK_V1",
        "status": "STOPPED_COPY_MATCH_REVIEW_REQUIRED",
        "plan_sha256": plan_sha,
        "retained_report_sha256": expected_report_sha256,
        "reproduced_inspection_sha256": observed["report_sha256"],
        "preserved_marker_sha256": expected_marker_sha256,
        "verified_triplets": observed["verified_triplets"],
        "interrupted_slots": len(observed["interrupted_slots"]),
        "counts": observed["reconciliation"]["counts"],
        "stopped_copy_report_matches": True,
        "original_runtime_verified": False,
        "live_marker_observed": False,
        "operator_process_exit_verified": False,
        "independent_acceptance_verified": False,
        "marker_release_authorized": False, "resume_authorized": False,
        "training_authorized": False, "acquisition_authorized": False,
        "new_order_authorized": False,
    }
    result["report_sha256"] = tf.digest(tf.encoded(result))
    return result


def restore_stopped_evidence(root, destination, plan_raw, plan_sha, profile_raw,
                             calendar_raw, *, expected_inspection_sha256,
                             confirm_stopped_copy=False, confirm_offline_restore=False):
    """Restore retained bytes to a new, non-runnable evidence directory.

    A separate reviewer and owner must authorize any real use. Confirmations
    are caller assertions, not attestations. No live lease, clock update,
    repair, retry, or acquisition; preserve partial outputs on failure.
    """
    from scripts import agent_report_publication as publication

    if confirm_stopped_copy is not True or confirm_offline_restore is not True:
        raise ValueError("explicit stopped-copy and offline restore confirmations required")
    expected = tf.pin(expected_inspection_sha256)
    source = runtime.directory(root)
    target = publication.output_path(destination, (source,))
    before = inspect_interruption(source, plan_raw, plan_sha, profile_raw, calendar_raw,
                                  confirm_stopped_copy=True)
    if before["report_sha256"] != expected:
        raise ValueError("inspection pin mismatch before restore")
    # Exclusive creation, no overwrite or cleanup of a failed destination.
    # Retained names are prefixed so even a partial output lacks runtime
    # manifest/clock names and cannot be used as a native acquisition root.
    target.mkdir(mode=0o700, parents=False, exist_ok=False)
    target = runtime.directory(target)
    restored = {}
    for name, entry in before["inventory"].items():
        raw = runtime.read(source/name, entry["bytes"])
        if len(raw) != entry["bytes"] or tf.digest(raw) != entry["sha256"]:
            raise ValueError("source bytes changed during restore")
        out_name = "retained-"+name
        publication.publish_bytes(target/out_name, raw, entry["bytes"])
        restored[out_name] = dict(entry)
    for name, raw in (
            ("config-plan.json", plan_raw), ("config-profile.json", profile_raw),
            ("config-calendar.json", calendar_raw),
            ("inspection.json", tf.encoded(before))):
        publication.publish_bytes(target/name, raw, len(raw))
        restored[name] = {"bytes": len(raw), "sha256": tf.digest(raw)}
    after = inspect_interruption(source, plan_raw, plan_sha, profile_raw, calendar_raw,
                                 confirm_stopped_copy=True)
    if tf.encoded(after) != tf.encoded(before):
        raise ValueError("source inventory changed during restore")
    if {p.name for p in target.iterdir()} != set(restored):
        raise ValueError("unexpected restored evidence entry")
    for name, entry in restored.items():
        raw = runtime.read(target/name, entry["bytes"])
        if len(raw) != entry["bytes"] or tf.digest(raw) != entry["sha256"]:
            raise ValueError("restored evidence byte mismatch")
    result = {
        "schema": 1, "model": "GTX_OFFLINE_EVIDENCE_RESTORE_V1",
        "status": "OFFLINE_EVIDENCE_RESTORED_REVIEW_REQUIRED",
        "plan_sha256": plan_sha, "inspection_sha256": expected,
        "restored_inventory": restored,
        "verified_triplets": before["verified_triplets"],
        "interrupted_slots": before["interrupted_slots"],
        "retained_lock_present": before["retained_lock_present"],
        "restored_bytes_verified": True,
        "operator_process_exit_verified": False,
        "independent_acceptance_verified": False,
        "operational_restart_verified": False,
        "marker_release_authorized": False, "resume_authorized": False,
        "training_authorized": False, "acquisition_authorized": False,
        "new_order_authorized": False,
    }
    result["report_sha256"] = tf.digest(tf.encoded(result))
    seal = tf.encoded(result)
    # Only successful verification creates the completion record.
    publication.publish_bytes(target/"restore-complete.json", seal, len(seal))
    return result


def lease_directory():
    raw = os.environ.get("LOCALAPPDATA")
    if not raw or not Path(raw).is_absolute() or not Path(raw).is_dir():
        raise ValueError("Windows LOCALAPPDATA unavailable")
    root = Path(raw)/"GoldenTradeX"
    root.mkdir(exist_ok=True)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("invalid cooperative lease directory")
    return root


@contextmanager
def operator_lease(root, plan_sha):
    """One cooperating operator CLI campaign per Windows user.

    Retain the marker on every abnormal exit, including Ctrl+C. It is not
    a system-wide mutex or protection against non-cooperating collectors.
    """
    path = root/"native-mtf-campaign.lock"
    with path.open("x", encoding="ascii") as stream:
        stream.write(plan_sha+"\n")
        stream.flush()
        os.fsync(stream.fileno())
    try:
        yield
    except BaseException:
        # Do not clear potentially ambiguous process ownership automatically.
        raise
    else:
        path.unlink()


def is_windows():
    return sys.platform == "win32"



@contextmanager
def legacy_cli_lease(entrypoint):
    """Share the native Windows-user marker with supported legacy CLIs.

    Only top-level run commands acquire it; nested D1/R1 calls and worker
    subprocesses must not acquire it again. Non-Windows behavior remains
    unchanged. A legacy marker is a route label, not a native plan pin.
    """
    if type(entrypoint) is not str or entrypoint not in {
            "legacy-r1-session", "legacy-d1-orchestrator", "legacy-acquisition-runtime"}:
        raise ValueError("unknown cooperative acquisition entrypoint")
    if not is_windows():
        yield
        return
    with operator_lease(lease_directory(), entrypoint):
        yield


def read_monitor_snapshot(path):
    """Bounded read of the persistent monitor journal; no repair or adoption.

    A torn final line is a normal concurrent-append state, so it is dropped here;
    a dead monitor is still caught by the guard's ten second staleness limit.
    """
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("monitor journal missing or invalid")
    with path.open("rb") as stream:
        raw = stream.read(journal.MAX_BYTES+1)
    if not 0 < len(raw) <= journal.MAX_BYTES:
        raise ValueError("monitor journal byte budget")
    return raw[:raw.rfind(b"\n")+1]


def build_stop_check(args, plan_sha256, clock):
    """Latched resource stop for the R2 run; raises DiagnosticError on any fault."""
    guard = resource_guard.ResourceGuard(plan_sha256)

    def check():
        try:
            guard.check(read_monitor_snapshot(args.monitor_journal),
                        math.ceil(clock()*resource_guard.NS))
        except Exception:
            raise worker.DiagnosticError("OPERATOR_RESOURCE_STOP") from None
    return check


def r2_guard_options(args, plan, plan_sha256, clock):
    """Opt-in R2 supervision: the three controls are all required or all absent."""
    given = (args.max_observations is not None, args.stop_deadline_utc is not None,
             args.monitor_journal is not None)
    if not any(given):
        return {}
    if not all(given):
        raise ValueError("R2 supervision needs max-observations, stop-deadline-utc and monitor-journal together")
    return {"observation_limit": args.max_observations,
            "stop_deadline_utc": args.stop_deadline_utc,
            "stop_check": build_stop_check(args, plan_sha256, clock)}


def execute(args, *, clock=time.time, prompt=getpass.getpass, emit=print):
    plan_raw, pr, cr, p, profile = inputs(args)
    if args.command == "preflight":
        return preflight(p, profile)
    if args.command == "review-preregistration":
        return review_preregistration(
            plan_raw, args.plan_sha256, pr, cr,
            expected_profile_sha256=args.profile_sha256,
            expected_calendar_sha256=args.calendar_sha256,
            as_of_utc=int(clock()),
        )
    if args.command == "init":
        runtime.initialize(args.runtime, plan_raw, args.plan_sha256, pr, cr, now=int(clock()))
        return dict(preflight(p, profile), status="RUNTIME_INITIALIZED")
    if args.command == "status":
        return status(args.runtime, plan_raw, args.plan_sha256, pr, cr, p)
    if args.command == "audit":
        return audit_terminal(args.runtime, plan_raw, args.plan_sha256, pr, cr, p)
    if args.command == "inspect-interruption":
        return inspect_interruption(args.runtime, plan_raw, args.plan_sha256, pr, cr,
                                    confirm_stopped_copy=args.confirm_stopped_copy)
    if args.command == "restore-evidence":
        return restore_stopped_evidence(
            args.runtime, args.destination, plan_raw, args.plan_sha256, pr, cr,
            expected_inspection_sha256=args.inspection_sha256,
            confirm_stopped_copy=args.confirm_stopped_copy,
            confirm_offline_restore=args.confirm_offline_restore)
    if args.command != "run":
        raise ValueError("unknown operator action")
    if not is_windows() or not args.confirm_dedicated_demo:
        raise ValueError("run requires Windows and explicit dedicated DEMO confirmation")
    # Reject the known premature-launch case before touching runtime or lease.
    if p["start_utc"]-int(clock()) > campaign.CADENCE:
        raise worker.DiagnosticError("OPERATOR_START_TOO_EARLY")
    # Verify existing state before prompting or launching a native connector.
    status(args.runtime, plan_raw, args.plan_sha256, pr, cr, p)
    terminal = worker.terminal_path(args.terminal)
    server = profile["source"]["server"]
    login_text = prompt("DEMO account login (identity only, not password): ")
    if not login_text.isascii() or not login_text.isdigit() or len(login_text) > 19:
        raise ValueError("invalid DEMO login")
    login = tf.integer(int(login_text), 1, 2**63-1)
    if capture.account_binding(server, login) != profile["source"]["account_binding_sha256"]:
        raise ValueError("DEMO login does not match profile pin")
    tf.identity(args.clock_reference, 64)
    guard_options = r2_guard_options(args, p, args.plan_sha256, clock)

    def progress(outcome):
        r = outcome["reconciliation"]
        emit(tf.encoded({"status": outcome["status"], "as_of_utc": r["as_of_utc"],
                         "slot_count": r["slot_count"], "counts": r["counts"],
                         "new_order_authorized": False}).decode("utf-8"))

    # The clock can change during the identity prompt. Check again before
    # taking the lease; the runtime retains its own bounded wait guard.
    if p["start_utc"]-int(clock()) > campaign.CADENCE:
        raise worker.DiagnosticError("OPERATOR_START_TOO_EARLY")
    with operator_lease(lease_directory(), args.plan_sha256):
        return runtime.run_foreground(
            args.runtime, plan_raw, args.plan_sha256, pr, cr, None,
            expected_server=server, expected_login=login,
            clock_reference=args.clock_reference, clock=clock,
            collector=partial(worker.collect, terminal=terminal,
                              stop_check=guard_options.get("stop_check")), on_progress=progress,
            **guard_options)


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--plan-sha256", required=True)
    p.add_argument("--profile", type=Path, required=True)
    p.add_argument("--calendar", type=Path, required=True)
    commands = p.add_subparsers(dest="command", required=True)
    commands.add_parser("preflight")
    review = commands.add_parser("review-preregistration")
    review.add_argument("--profile-sha256", required=True)
    review.add_argument("--calendar-sha256", required=True)
    for name in ("init", "status", "audit", "inspect-interruption", "restore-evidence", "run"):
        sub = commands.add_parser(name)
        sub.add_argument("--runtime", type=Path, required=True)
        if name in ("inspect-interruption", "restore-evidence"):
            sub.add_argument("--confirm-stopped-copy", action="store_true", required=True)
        if name == "restore-evidence":
            sub.add_argument("--destination", type=Path, required=True)
            sub.add_argument("--inspection-sha256", required=True)
            sub.add_argument("--confirm-offline-restore", action="store_true", required=True)
        if name == "run":
            sub.add_argument("--terminal", type=Path, required=True)
            sub.add_argument("--clock-reference", required=True)
            sub.add_argument("--confirm-dedicated-demo", action="store_true")
            sub.add_argument("--max-observations", type=int, choices=[2])
            sub.add_argument("--stop-deadline-utc", type=int)
            sub.add_argument("--monitor-journal", type=Path)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        result = execute(args)
    except KeyboardInterrupt:
        print(tf.encoded(worker.failure_record("OPERATOR_INTERRUPTED")).decode("utf-8"), file=sys.stderr)
        return 130
    except runtime.ObservationLimitReached:
        print(tf.encoded(worker.failure_record("OPERATOR_OBSERVATION_LIMIT")).decode("utf-8"), file=sys.stderr)
        return 3
    except runtime.DeadlineReached:
        print(tf.encoded(worker.failure_record("OPERATOR_DEADLINE")).decode("utf-8"), file=sys.stderr)
        return 3
    except worker.DiagnosticError as exc:
        print(tf.encoded(worker.failure_record(exc.code)).decode("utf-8"), file=sys.stderr)
        return 3 if exc.code == "OPERATOR_RESOURCE_STOP" else 2
    except (ValueError, OSError, TypeError, OverflowError, RecursionError):
        # Redact account/path/worker error details; retain artifacts for inspection.
        print(tf.encoded(worker.failure_record("OPERATOR_REJECTED")).decode("utf-8"), file=sys.stderr)
        return 2
    except Exception:
        # Final CLI boundary only: unexpected failures must stop, not expose internals.
        # execute() has already unwound its lease/context managers; never retry here.
        print(tf.encoded(worker.failure_record("OPERATOR_UNEXPECTED")).decode("utf-8"), file=sys.stderr)
        return 2
    print(tf.encoded(result).decode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


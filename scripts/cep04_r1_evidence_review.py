"""Read-only R0/R1 evidence review for a prospective BTCUSD R2 plan."""
import argparse
import json
from pathlib import Path
import re

from scripts import agent_daily_session_calendar as calendar
from scripts import agent_native_mtf_campaign as campaign
from scripts import agent_native_mtf_operator as operator
from scripts import agent_native_mtf_runtime as runtime
from scripts import agent_timeframe_registry as tf
from scripts import cep03_r0_retained_review as r0
from scripts import cep04_r2_launch_contract as launch

MAX_CONTEXT_BYTES = 8192
CONTEXT_MODEL = "GTX_CEP04Q_R1_CONTEXT_V1"
R1_CASES = {"tests.test_agent_native_mtf_operator": (
    "test_windows_native_lease_mutual_exclusion[legacy-r1-session]",
    "test_windows_native_lease_mutual_exclusion[legacy-d1-orchestrator]",
    "test_windows_native_lease_mutual_exclusion[legacy-acquisition-runtime]",
    "test_windows_native_lease_abrupt_child_exit",
)}
CONTEXT_KEYS = (
    "schema", "model", "checkout_revision", "plan_sha256", "profile_sha256",
    "calendar_sha256", "r0_report_sha256", "r0_review_utc", "r1_started_utc",
    "r1_finished_utc", "r1_exit_code", "junit_sha256",
)


def _revision(value):
    if type(value) is not str or not re.fullmatch(r"[0-9a-f]{40}", value) or value == "0" * 40:
        raise ValueError("full non-placeholder checkout revision required")
    return value


def _context(raw, pin):
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_CONTEXT_BYTES or tf.digest(raw) != tf.pin(pin):
        raise ValueError("R1 context pin or byte budget mismatch")
    try:
        encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
        value = json.loads(raw.decode(encoding), object_pairs_hook=tf.strict_object)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("invalid R1 context transport") from exc
    tf.exact(value, CONTEXT_KEYS)
    if type(value["schema"]) is not int or value["schema"] != 1 or value["model"] != CONTEXT_MODEL:
        raise ValueError("unsupported R1 context")
    return value


def review_r1(plan_raw, profile_raw, calendar_raw, r0_raw, junit_raw, context_raw, *,
              expected_context_sha256, expected_checkout_revision, as_of_utc,
              expected_plan_sha256, expected_profile_sha256, expected_calendar_sha256,
              expected_r0_report_sha256):
    """Reproduce retained R0 and screen the four Windows lease test outcomes.

    All scope, times and checkout claims originate from the retained operator
    record. The context pin is held separately. This is a structural screen
    only and cannot authorize launch or attest host/market identity.
    """
    context = _context(context_raw, expected_context_sha256)
    revision = _revision(expected_checkout_revision)
    if _revision(context["checkout_revision"]) != revision:
        raise ValueError("R1 checkout revision mismatch")
    if type(context["r1_exit_code"]) is not int or context["r1_exit_code"] != 0:
        raise ValueError("R1 must report exit zero")
    pins = {
        "plan_sha256": expected_plan_sha256,
        "profile_sha256": expected_profile_sha256,
        "calendar_sha256": expected_calendar_sha256,
        "r0_report_sha256": expected_r0_report_sha256,
    }
    if any(context[key] != tf.pin(pin) for key, pin in pins.items()):
        raise ValueError("R1 context differs from separately retained R0 pins")
    plan_sha = expected_plan_sha256
    inputs = plan_raw, plan_sha, profile_raw, calendar_raw
    plan = campaign.parse_plan(*inputs)
    profile = tf.parse_profile(profile_raw, context["profile_sha256"])
    if (profile["source"]["symbol"] != "BTCUSD" or
            plan["slot_count"] * campaign.CADENCE != launch.DURATION):
        raise ValueError("expected prospective six-minute BTCUSD R2 plan")
    original = r0.review_retained_r0(
        *inputs, expected_profile_sha256=context["profile_sha256"],
        expected_calendar_sha256=context["calendar_sha256"], report_raw=r0_raw,
        expected_report_sha256=context["r0_report_sha256"], as_of_utc=context["r0_review_utc"])
    before, after, now = (
        tf.integer(t, 1, tf.MAX_TIMESTAMP - 1)
        for t in (context["r1_started_utc"], context["r1_finished_utc"], as_of_utc)
    )
    if not (original["original_review_as_of_utc"] < original["review_as_of_utc"]
            <= before < after <= now < plan["start_utc"] - launch.MONITOR_LEAD):
        raise ValueError("R0/R1 sequence is regressed, incomplete or outside prospective window")
    passing = operator._review_local_test_inventory(junit_raw, context["junit_sha256"], R1_CASES)
    fresh = r0.review_retained_r0(
        *inputs, expected_profile_sha256=context["profile_sha256"],
        expected_calendar_sha256=context["calendar_sha256"], report_raw=r0_raw,
        expected_report_sha256=context["r0_report_sha256"], as_of_utc=now)
    result = {
        "schema": 1, "model": "GTX_CEP04Q_R1_REVIEW_V1",
        "status": "R0_R1_STRUCTURE_REVIEW_REQUIRED",
        "plan_sha256": plan_sha, "claimed_checkout_revision": revision,
        "context_sha256": expected_context_sha256, "junit_sha256": context["junit_sha256"],
        "r0_review_sha256": original["report_sha256"], "fresh_r0_review_sha256": fresh["report_sha256"],
        "r1_started_utc": before, "r1_finished_utc": after, "review_as_of_utc": now,
        "seconds_until_monitor_request": plan["start_utc"] - launch.MONITOR_LEAD - now,
        "reported_passing_cases": len(passing), "case_inventory_matches": True,
        "checkout_identity_verified": False, "source_authenticated": False,
        "execution_provenance_verified": False, "windows_host_verified": False,
        "cooperative_exclusion_verified": False, "external_clock_verified": False,
        "owner_authorization_verified": False, "independent_acceptance_verified": False,
        "acquisition_authorized": False, "training_authorized": False,
        "new_order_authorized": False, "resume_authorized": False,
        "marker_release_authorized": False,
    }
    result["report_sha256"] = tf.digest(tf.encoded(result))
    return result


def main(argv=None):
    """Read retained regular files only and emit the derived JSON to stdout."""
    parser = argparse.ArgumentParser(description=__doc__)
    sources = {
        "plan": campaign.MAX_PLAN_BYTES, "profile": tf.MAX_PROFILE_BYTES,
        "calendar": calendar.MAX_CALENDAR_BYTES, "r0-report": r0.MAX_REPORT_BYTES,
        "junit": operator.MAX_LOCAL_TEST_REPORT_BYTES, "context": MAX_CONTEXT_BYTES,
    }
    for name in sources:
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("context", "plan", "profile", "calendar", "r0-report"):
        parser.add_argument("--" + name + "-sha256", required=True)
    parser.add_argument("--expected-checkout-revision", required=True)
    parser.add_argument("--as-of-utc", type=int, required=True)
    args = parser.parse_args(argv)
    try:
        raw = [runtime.read(getattr(args, name.replace("-", "_")), limit)
               for name, limit in sources.items()]
        result = review_r1(
            *raw, expected_context_sha256=args.context_sha256,
            expected_checkout_revision=args.expected_checkout_revision, as_of_utc=args.as_of_utc,
            expected_plan_sha256=args.plan_sha256, expected_profile_sha256=args.profile_sha256,
            expected_calendar_sha256=args.calendar_sha256, expected_r0_report_sha256=args.r0_report_sha256)
    except (ValueError, OSError, RecursionError, OverflowError):
        parser.exit(2, "R1_REVIEW_REJECTED: check retained files, pins, inventory and window\n")
    print(tf.encoded(result).decode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

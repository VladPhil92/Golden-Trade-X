"""CEP-03: isolated, prospective R0 retained-report cross-check.

No connector, runtime initialization, launch path or permission change.
The caller supplies independently retained pins and a review clock.
"""
import json

from scripts import agent_native_mtf_operator as operator
from scripts import agent_timeframe_registry as tf

MAX_REPORT_BYTES = 64 * 1024


def review_retained_r0(plan_raw, plan_sha, profile_raw, calendar_raw, *,
                       expected_profile_sha256, expected_calendar_sha256,
                       report_raw, expected_report_sha256, as_of_utc):
    """Replay a retained canonical R0 report and screen its prospective window."""
    if type(report_raw) is not bytes or not 0 < len(report_raw) <= MAX_REPORT_BYTES:
        raise ValueError("invalid R0 report byte budget")
    if tf.digest(report_raw) != tf.pin(expected_report_sha256):
        raise ValueError("retained R0 report pin mismatch")
    try:
        # Accept UTF-8 BOM and UTF-16 BOM transports used by Windows redirection.
        encoding = "utf-16" if report_raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
        report = json.loads(report_raw.decode(encoding), object_pairs_hook=tf.strict_object)
        if type(report) is not dict:
            raise ValueError("invalid R0 report object")
        canonical = tf.encoded(report)
    except (UnicodeError, RecursionError, OverflowError) as exc:
        raise ValueError("invalid R0 report transport") from exc
    original_time = tf.integer(report.get("review_as_of_utc"), 1, tf.MAX_TIMESTAMP - 1)
    current_time = tf.integer(as_of_utc, 1, tf.MAX_TIMESTAMP - 1)
    if current_time < original_time:
        raise ValueError("R0 review clock regression")
    pins = dict(expected_profile_sha256=expected_profile_sha256,
                expected_calendar_sha256=expected_calendar_sha256)
    replay = operator.review_preregistration(
        plan_raw, plan_sha, profile_raw, calendar_raw, as_of_utc=original_time, **pins)
    if canonical != tf.encoded(replay):
        raise ValueError("retained R0 report differs from canonical replay")
    fresh = operator.review_preregistration(
        plan_raw, plan_sha, profile_raw, calendar_raw, as_of_utc=current_time, **pins)
    result = {
        "schema": 1,
        "model": "GTX_CEP03_R0_RETAINED_REVIEW_V1",
        "status": "R0_RETAINED_REPORT_MATCH_REVIEW_REQUIRED",
        "plan_sha256": replay["plan_sha256"],
        "profile_sha256": replay["profile_sha256"],
        "calendar_sha256": replay["calendar_sha256"],
        "retained_report_sha256": expected_report_sha256,
        "canonical_report_sha256": replay["report_sha256"],
        "fresh_report_sha256": fresh["report_sha256"],
        "original_review_as_of_utc": original_time,
        "review_as_of_utc": current_time,
        "seconds_until_start": fresh["seconds_until_start"],
        "retained_report_matches": True,
        "external_clock_verified": False,
        "demo_identity_verified": False,
        "cooperative_exclusion_verified": False,
        "windows_resource_validation_verified": False,
        "external_python_trading_block_verified": False,
        "independent_preregistration_verified": False,
        "independent_acceptance_verified": False,
        "owner_authorization_verified": False,
        "acquisition_authorized": False,
        "training_authorized": False,
        "new_order_authorized": False,
    }
    result["report_sha256"] = tf.digest(tf.encoded(result))
    return result

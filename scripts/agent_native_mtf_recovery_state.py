"""Offline advisory recovery state reducer for bounded MT5 health reports.

No terminal I/O, retries, process control, clock mutation or authority.
A self-consistent digest is not authentication of broker or observer.
"""
from __future__ import annotations

from scripts.agent_mt5_capture import health_digest

MODEL = "GTX_MT5_RECOVERY_STATE_V1"
MAX_REPORTS = 128
BLOCKING = frozenset({
    "NON_DEMO_ACCOUNT", "PYTHON_TRADING_NOT_BLOCKED",
    "ACCOUNT_SERVER_MISMATCH", "ACCOUNT_LOGIN_MISMATCH", "HOST_CLOCK_REGRESSION",
})
DEGRADED = frozenset({
    "TERMINAL_OR_ACCOUNT_UNAVAILABLE", "REFERENCE_UNAVAILABLE",
    "REFERENCE_FUTURE_OR_OFFSET_MISMATCH", "REFERENCE_STALE_OR_OFFSET_MISMATCH",
    "REFERENCE_STALE_DURING_CHECK", "DIAGNOSTIC_READ_UNVERIFIED",
})
ALLOWED = BLOCKING | DEGRADED | {"TERMINAL_DISCONNECTED", "REFERENCE_FRESH"}
FALSE_FLAGS = (
    "internet_outage_verified", "root_cause_verified", "process_exit_verified",
    "continuous_availability_verified", "automatic_reconnect_authorized",
    "acquisition_authorized", "training_authorized", "new_order_authorized",
)
FIELDS = frozenset({
    "schema", "model", "status", "policy_sha256", "started_at_utc",
    "last_observed_utc", "clock_reference", "declared_offset_seconds",
    "reference_observed_at_utc", "corrected_tick_age_at_reference_seconds",
    "terminal_checks_completed", "demo_identity_and_api_block_observed",
    "fresh_reference_observed", "report_sha256", *FALSE_FLAGS,
})


def _integer(value, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError("invalid recovery integer")
    return value


def _pin(value):
    if type(value) is not str or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError("invalid recovery digest")
    return value


def _validate(report, expected_policy_sha256):
    if type(report) is not dict or set(report) != FIELDS:
        raise ValueError("unexpected health report fields")
    if type(report["schema"]) is not int or report["schema"] != 1 or report["model"] != "GTX_MT5_CONNECTION_HEALTH_V1":
        raise ValueError("unsupported health report")
    if _pin(report["policy_sha256"]) != expected_policy_sha256:
        raise ValueError("health policy mismatch")
    digest = _pin(report["report_sha256"])
    if digest != health_digest({k: v for k, v in report.items() if k != "report_sha256"}):
        raise ValueError("health report digest mismatch")
    status = report["status"]
    if type(status) is not str or status not in ALLOWED or any(report[k] is not False for k in FALSE_FLAGS):
        raise ValueError("invalid health status or authority")
    start = _integer(report["started_at_utc"], 1, 253402300799)
    end = _integer(report["last_observed_utc"], start, 253402300799)
    checks = _integer(report["terminal_checks_completed"], 0, 2)
    if report["demo_identity_and_api_block_observed"] is not (checks == 2):
        raise ValueError("inconsistent terminal check count")
    if report["fresh_reference_observed"] is not (status == "REFERENCE_FRESH"):
        raise ValueError("inconsistent reference freshness")
    if status == "REFERENCE_FRESH":
        if checks != 2:
            raise ValueError("fresh reference without terminal recheck")
        quote_at = _integer(report["reference_observed_at_utc"], start, end)
        age = _integer(report["corrected_tick_age_at_reference_seconds"], 0, 60)
        if age + end - quote_at > 60:
            raise ValueError("expired reference freshness")
    return status, start, end, digest


def evaluate(reports, *, expected_policy_sha256, min_spacing_seconds,
             max_observation_gap_seconds, as_of_utc):
    """Reconstruct advisory state from a bounded, ordered observation sequence.

    Two spaced fresh observations are required after startup or a disruption.
    A serious identity, permission or clock failure stays latched for the
    supplied sequence. A fresh observation never grants restart authority.
    """
    pin = _pin(expected_policy_sha256)
    spacing = _integer(min_spacing_seconds, 1, 60)
    max_gap = _integer(max_observation_gap_seconds, spacing, 300)
    as_of = _integer(as_of_utc, 1, 253402300799)
    if type(reports) is not list or not 1 <= len(reports) <= MAX_REPORTS:
        raise ValueError("bounded health report inventory required")
    previous_end = credited_at = None
    fresh_count = 0
    interrupted = blocked = False
    state = "UNVERIFIED"
    digests = []
    for report in reports:
        status, start, end, digest = _validate(report, pin)
        if end > as_of or (previous_end is not None and
                          (start < previous_end or end <= previous_end)):
            raise ValueError("overlapping, replayed, future or regressed health report")
        if digest in digests:
            raise ValueError("replayed health report")
        digests.append(digest)
        if previous_end is not None and end - previous_end > max_gap:
            interrupted = True
            fresh_count, credited_at = 0, None
        previous_end = end
        if status in BLOCKING:
            blocked = True
        if blocked:
            state = "BLOCKED"
            fresh_count, credited_at = 0, None
        elif status == "REFERENCE_FRESH":
            if credited_at is None or end - credited_at >= spacing:
                fresh_count = min(2, fresh_count + 1)
                credited_at = end
            if fresh_count < 2:
                state = "REVALIDATING"
            else:
                state = ("REVALIDATED_REVIEW_REQUIRED" if interrupted
                         else "CONNECTED_OBSERVED")
        else:
            interrupted = True
            fresh_count, credited_at = 0, None
            state = ("DISCONNECTED" if status == "TERMINAL_DISCONNECTED" else "DEGRADED")
    if not blocked and as_of - previous_end > max_gap:
        state = "OBSERVATION_EXPIRED"
        fresh_count = 0
    result = {
        "schema": 1, "model": MODEL, "state": state, "policy_sha256": pin,
        "as_of_utc": as_of, "last_observed_utc": previous_end,
        "min_spacing_seconds": spacing, "max_observation_gap_seconds": max_gap,
        "fresh_observations_credited": fresh_count,
        "disruption_observed_in_inventory": interrupted, "blocking_latched": blocked,
        "health_report_sha256s": digests,
        "original_evidence_repaired": False, "continuous_availability_verified": False,
        "source_authentication_verified": False, "automatic_reconnect_authorized": False,
        "resume_authorized": False, "acquisition_authorized": False,
        "training_authorized": False, "new_order_authorized": False,
    }
    result["report_sha256"] = health_digest(result)
    return result

"""Offline decision model for the R2 launch/stop contract.

No process, filesystem, clock, MT5, scheduling or trading integration.
The caller supplies synthetic observations; decisions are not permissions.
"""
from dataclasses import dataclass, replace
import math

MONITOR_LEAD = 80
LAUNCH_LEAD = 50
MAX_SAMPLE_AGE = 10
DURATION = 360
TARGET = 2


@dataclass(frozen=True)
class State:
    start: int
    phase: str = "PREPARE"
    last_time: int = 0
    complete: int = 0
    reason: str = ""


@dataclass(frozen=True)
class Sample:
    now: int
    monitor_time: int
    cpu: float
    ram_gib: float
    disk_gib: float
    controls_ok: bool
    owner_scope_ok: bool
    monitor_persisted: bool
    complete: int = 0
    partial: int = 0
    missing: int = 0
    parent_exited: bool = False
    worker_exited: bool = False
    marker_preserved: bool = False


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _valid_resources(sample):
    return (
        all(_number(v) for v in (sample.cpu, sample.ram_gib, sample.disk_gib))
        and 0 <= sample.cpu <= 85
        and sample.ram_gib >= 1.5
        and sample.disk_gib >= 5
        and type(sample.monitor_time) is int
        and 0 <= sample.now - sample.monitor_time <= MAX_SAMPLE_AGE
        and sample.monitor_persisted is True
    )


def _counts_valid(state, sample):
    values = (sample.complete, sample.partial, sample.missing)
    return (
        all(type(v) is int and 0 <= v <= 6 for v in values)
        and sum(values) <= 6
        and state.complete <= sample.complete <= state.complete + 1
    )


def advance(state, sample):
    """Return next model state and advisory action, never execute it."""
    if state.phase in ("DEFERRED", "STOPPED_REVIEW_REQUIRED"):
        return state, "NO_ACTION"

    time_ok = (
        type(state.start) is int
        and state.start > MONITOR_LEAD
        and type(sample.now) is int
        and sample.now >= state.last_time
    )
    if not time_ok:
        if state.phase in ("RUNNING", "STOP_REQUIRED"):
            return replace(state, phase="STOP_REQUIRED", reason="CLOCK"), "REQUEST_STOP"
        return replace(state, phase="DEFERRED", reason="CLOCK"), "NO_ACTION"

    def next_state(phase, action, reason=""):
        return replace(
            state, phase=phase, last_time=sample.now,
            complete=sample.complete if _counts_valid(state, sample) else state.complete,
            reason=reason,
        ), action

    if state.phase == "STOP_REQUIRED":
        violation = (
            state.reason != "TARGET"
            or not _counts_valid(state, sample)
            or sample.complete != TARGET
            or sample.partial != 0
            or sample.missing != 0
        )
        reason = "STOP_DEVIATION" if violation else "TARGET"
        if sample.parent_exited is True and sample.worker_exited is True:
            if not violation and sample.marker_preserved is True:
                return next_state("STOPPED_REVIEW_REQUIRED", "PRESERVE", reason)
            return next_state("DEFERRED", "PRESERVE", "STOP_EVIDENCE")
        return next_state("STOP_REQUIRED", "REQUEST_STOP", reason)

    controls = sample.controls_ok is True and sample.owner_scope_ok is True
    counts = _counts_valid(state, sample)
    healthy = _valid_resources(sample)
    if state.phase == "RUNNING":
        if not counts or sample.partial or sample.missing or sample.complete > TARGET:
            return next_state("STOP_REQUIRED", "REQUEST_STOP", "EVIDENCE_DEVIATION")
        if not controls or not healthy:
            return next_state("STOP_REQUIRED", "REQUEST_STOP", "CONTROL_LOST")
        if sample.now >= state.start + DURATION:
            return next_state("STOP_REQUIRED", "REQUEST_STOP", "DEADLINE")
        if sample.complete == TARGET:
            return next_state("STOP_REQUIRED", "REQUEST_STOP", "TARGET")
        return next_state("RUNNING", "OBSERVE")

    if state.phase not in ("PREPARE", "MONITOR_REQUESTED"):
        raise ValueError("unknown model phase")
    if not controls or not counts or sample.complete or sample.partial or sample.missing:
        return next_state("DEFERRED", "NO_ACTION", "PRECHECK")
    if sample.now >= state.start:
        return next_state("DEFERRED", "NO_ACTION", "WINDOW_EXPIRED")
    if state.phase == "PREPARE":
        if sample.now < state.start - MONITOR_LEAD:
            return next_state("PREPARE", "WAIT")
        if sample.now >= state.start - LAUNCH_LEAD:
            return next_state("DEFERRED", "NO_ACTION", "MONITOR_LATE")
        return next_state("MONITOR_REQUESTED", "REQUEST_MONITOR")
    if sample.now < state.start - LAUNCH_LEAD:
        return next_state("MONITOR_REQUESTED", "WAIT")
    if not healthy:
        return next_state("DEFERRED", "NO_ACTION", "MONITOR_NOT_READY")
    return next_state("RUNNING", "REQUEST_LAUNCH")

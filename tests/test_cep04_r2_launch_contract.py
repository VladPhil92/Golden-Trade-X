"""Synthetic-only checks for the R2 decision model."""
from dataclasses import replace

import pytest

from scripts.cep04_r2_launch_contract import Sample, State, advance


def sample(now, **changes):
    return replace(Sample(now, now, 20, 3, 100, True, True, True), **changes)


def running():
    state, action = advance(State(1000), sample(920))
    assert action == "REQUEST_MONITOR"
    state, action = advance(state, sample(950))
    assert action == "REQUEST_LAUNCH"
    return state


def test_wait_before_monitor():
    state, action = advance(State(1000), sample(900))
    assert state.phase == "PREPARE"
    assert action == "WAIT"


def test_normal_two_observations_and_stop():
    state = running()
    state, action = advance(state, sample(1002, complete=1))
    assert action == "OBSERVE"
    state, action = advance(state, sample(1062, complete=2))
    assert action == "REQUEST_STOP"
    assert state.reason == "TARGET"
    state, action = advance(state, sample(
        1063, complete=2, parent_exited=True, worker_exited=True,
        marker_preserved=True,
    ))
    assert state.phase == "STOPPED_REVIEW_REQUIRED"
    assert action == "PRESERVE"
    assert advance(state, sample(1200))[1] == "NO_ACTION"


@pytest.mark.parametrize("changes", [
    {"cpu": 91}, {"ram_gib": 0.4}, {"disk_gib": 4},
    {"cpu": float("nan")}, {"ram_gib": float("inf")},
    {"monitor_time": 939}, {"monitor_time": 951},
    {"monitor_persisted": False}, {"controls_ok": False},
    {"owner_scope_ok": False},
])
def test_launch_rejected(changes):
    state, _ = advance(State(1000), sample(920))
    state, action = advance(state, sample(950, **changes))
    assert state.phase == "DEFERRED"
    assert action == "NO_ACTION"


@pytest.mark.parametrize("now", [950, 1000, 1100])
def test_late_monitor_or_window(now):
    state, action = advance(State(1000), sample(now))
    assert state.phase == "DEFERRED"
    assert action == "NO_ACTION"


@pytest.mark.parametrize("changes", [
    {"ram_gib": 1}, {"cpu": 90}, {"partial": 1}, {"missing": 1},
    {"complete": 3}, {"controls_ok": False}, {"monitor_persisted": False},
])
def test_running_abnormality_requests_stop(changes):
    state, action = advance(running(), sample(1002, **changes))
    assert state.phase == "STOP_REQUIRED"
    assert action == "REQUEST_STOP"


def test_clock_regression_requests_stop():
    state, action = advance(running(), sample(949))
    assert action == "REQUEST_STOP"
    assert state.reason == "CLOCK"


def test_deadline_requests_stop():
    state, action = advance(running(), sample(1360))
    assert action == "REQUEST_STOP"
    assert state.reason == "DEADLINE"


def test_stop_not_confirmed_by_parent_only():
    state = running()
    state, _ = advance(state, sample(1002, complete=1))
    state, _ = advance(state, sample(1062, complete=2))
    state, action = advance(state, sample(1063, complete=2, parent_exited=True))
    assert state.phase == "STOP_REQUIRED"
    assert action == "REQUEST_STOP"


def test_extra_observation_invalidates_stop():
    state = running()
    state, _ = advance(state, sample(1002, complete=1))
    state, _ = advance(state, sample(1062, complete=2))
    state, action = advance(state, sample(
        1122, complete=3, parent_exited=True, worker_exited=True,
        marker_preserved=True,
    ))
    assert state.phase == "DEFERRED"
    assert action == "PRESERVE"


def test_missing_marker_invalidates_stop():
    state = running()
    state, _ = advance(state, sample(1002, complete=1))
    state, _ = advance(state, sample(1062, complete=2))
    state, action = advance(state, sample(
        1063, complete=2, parent_exited=True, worker_exited=True,
    ))
    assert state.phase == "DEFERRED"
    assert action == "PRESERVE"

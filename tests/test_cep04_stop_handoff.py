"""Synthetic process observations only; no OS process is launched or stopped."""
from dataclasses import replace

import pytest

from scripts.cep04_stop_handoff import GRACE_NS, Observation, advance, begin

PLAN, PARENT, SCOPE = "a" * 64, "b" * 64, "c" * 64
RECEIPTS = ("d" * 64, "e" * 64)
START = 100


def initial():
    return begin(PLAN, PARENT, SCOPE, START, RECEIPTS)


def obs(**changes):
    return replace(Observation(START, PLAN, PARENT, SCOPE, RECEIPTS, PLAN), **changes)


def requested():
    state, action = advance(initial(), obs())
    assert action == "REQUEST_STOP_ONCE"
    return state


def test_stop_once_and_verify_exit():
    state = requested()
    state, action = advance(state, obs(now_ns=101))
    assert action == "OBSERVE_ONLY"
    state, action = advance(state, obs(now_ns=102, delivery_confirmed=True,
                                      parent_exited=True, exit_code=130))
    assert action == "OBSERVE_ONLY"
    state, action = advance(state, obs(now_ns=103, delivery_confirmed=True,
                                      parent_exited=True, workers_exited=True,
                                      inventory_stable=True, exit_code=130))
    assert state.phase == "STOPPED_REVIEW_REQUIRED"
    assert action == "PRESERVE"
    assert advance(state, obs())[1] == "PRESERVE"


@pytest.mark.parametrize("changes", [
    {"now_ns": START-1}, {"now_ns": START+GRACE_NS},
    {"plan": "f"*64}, {"parent": "f"*64}, {"worker_scope": "f"*64},
    {"receipts": (RECEIPTS[0],)}, {"receipts": (*RECEIPTS, "f"*64)},
    {"marker_plan": None}, {"parent_exited": True}, {"exit_code": 130},
])
def test_invalid_observation_defers(changes):
    state, action = advance(requested(), obs(**changes))
    assert state.phase == "DEFERRED"
    assert action == "ISOLATE_AND_PRESERVE"
    assert advance(state, obs())[1] == "PRESERVE"


@pytest.mark.parametrize("changes", [
    {"inventory_stable": False}, {"exit_code": 0}, {"exit_code": True},
])
def test_invalid_exit_defers(changes):
    event = obs(delivery_confirmed=True, parent_exited=True, workers_exited=True,
                inventory_stable=True, exit_code=130)
    state, _ = advance(requested(), replace(event, **changes))
    assert state.phase == "DEFERRED"


@pytest.mark.parametrize("receipts", [(), ("d"*64,), ("d"*64,)*2, (*RECEIPTS, "f"*64)])
def test_invalid_target_rejected(receipts):
    with pytest.raises(ValueError):
        begin(PLAN, PARENT, SCOPE, START, receipts)


@pytest.mark.parametrize("changes", [
    {"delivery_confirmed": False}, {"parent_exited": False, "exit_code": None},
    {"parent_exited": 1},
])
def test_exit_or_delivery_regression_defers(changes):
    event = obs(delivery_confirmed=True, parent_exited=True, exit_code=130)
    state, _ = advance(requested(), event)
    state, _ = advance(state, replace(event, **changes))
    assert state.phase == "DEFERRED"


@pytest.mark.parametrize("stage", ["PENDING", "DELIVERY_REQUESTED"])
def test_worker_exit_before_acknowledged_stop_defers(stage):
    state = initial() if stage == "PENDING" else requested()
    state, action = advance(state, obs(workers_exited=True))
    assert state.phase == "DEFERRED"
    assert action == "ISOLATE_AND_PRESERVE"
    assert advance(state, obs(delivery_confirmed=True, parent_exited=True,
                              workers_exited=True, inventory_stable=True,
                              exit_code=130))[1] == "PRESERVE"


def test_worker_exit_after_acknowledgement_can_be_verified():
    state = requested()
    state, action = advance(state, obs(now_ns=101, delivery_confirmed=True,
                                      workers_exited=True))
    assert state.phase == "VERIFY_EXIT"
    assert action == "OBSERVE_ONLY"
    state, action = advance(state, obs(now_ns=102, delivery_confirmed=True,
                                      parent_exited=True, workers_exited=True,
                                      inventory_stable=True, exit_code=130))
    assert state.phase == "STOPPED_REVIEW_REQUIRED"
    assert action == "PRESERVE"


def test_worker_exit_regression_after_acknowledgement_defers():
    state, _ = advance(requested(), obs(now_ns=101, delivery_confirmed=True,
                                         workers_exited=True))
    state, action = advance(state, obs(now_ns=102, delivery_confirmed=True))
    assert state.phase == "DEFERRED"
    assert action == "ISOLATE_AND_PRESERVE"

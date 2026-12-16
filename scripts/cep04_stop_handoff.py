"""Pure R2 stop-delivery contract; never accesses or signals OS processes."""
from dataclasses import dataclass, replace

GRACE_NS = 5_000_000_000
TARGET = 2


def _pin(value):
    return (type(value) is str and len(value) == 64
            and all(c in "0123456789abcdef" for c in value))


def _identity(value):
    # Opaque session-scoped identity, not a PID or credential.
    return _pin(value)


@dataclass(frozen=True)
class Stop:
    plan: str
    parent: str
    worker_scope: str
    requested_ns: int
    receipts: tuple[str, str]
    phase: str = "PENDING"
    last_ns: int = 0
    parent_exit_seen: bool = False
    worker_exit_seen: bool = False


@dataclass(frozen=True)
class Observation:
    now_ns: int
    plan: str
    parent: str
    worker_scope: str
    receipts: tuple[str, ...]
    marker_plan: str | None
    parent_exited: bool = False
    workers_exited: bool = False
    inventory_stable: bool = False
    delivery_confirmed: bool = False
    exit_code: int | None = None


def begin(plan, parent, worker_scope, now_ns, receipts):
    """Bind supplied verified receipt pins to exactly one advisory stop request."""
    if (not all(_identity(x) for x in (plan, parent, worker_scope))
            or len({plan, parent, worker_scope}) != 3
            or type(now_ns) is not int or now_ns < 0
            or type(receipts) is not tuple or len(receipts) != TARGET
            or not all(_pin(x) for x in receipts) or len(set(receipts)) != TARGET):
        raise ValueError("invalid stop request")
    return Stop(plan, parent, worker_scope, now_ns, receipts, last_ns=now_ns)


def advance(state, observation):
    """Return next state and advisory action, never an actual signal or retry."""
    if state.phase in ("DEFERRED", "STOPPED_REVIEW_REQUIRED"):
        return state, "PRESERVE"
    if state.phase not in ("PENDING", "DELIVERY_REQUESTED", "VERIFY_EXIT"):
        raise ValueError("unknown stop phase")

    def defer():
        return replace(state, phase="DEFERRED"), "ISOLATE_AND_PRESERVE"

    now = observation.now_ns
    if (type(now) is not int or now < state.last_ns
            or now - state.requested_ns >= GRACE_NS
            or (observation.plan, observation.parent, observation.worker_scope)
            != (state.plan, state.parent, state.worker_scope)
            or observation.receipts != state.receipts
            or observation.marker_plan != state.plan
            or any(type(flag) is not bool for flag in (
                observation.delivery_confirmed, observation.parent_exited,
                observation.workers_exited, observation.inventory_stable))
            or (state.parent_exit_seen and not observation.parent_exited)
            or (state.worker_exit_seen and not observation.workers_exited)
            or (state.phase == "VERIFY_EXIT" and not observation.delivery_confirmed)
            or (observation.parent_exited and (type(observation.exit_code) is not int
                                               or observation.exit_code != 130))):
        return defer()
    if state.phase == "PENDING":
        if (observation.delivery_confirmed is not False
                or observation.parent_exited is not False
                or observation.workers_exited is not False
                or observation.exit_code is not None):
            return defer()
        return replace(state, phase="DELIVERY_REQUESTED", last_ns=now), "REQUEST_STOP_ONCE"
    if observation.delivery_confirmed is not True:
        # An exit before acknowledged delivery cannot establish controlled stop.
        if (observation.parent_exited is not False
                or observation.workers_exited is not False
                or observation.exit_code is not None):
            return defer()
        return replace(state, last_ns=now), "OBSERVE_ONLY"
    if observation.parent_exited is True and observation.workers_exited is True:
        if (observation.inventory_stable is not True
                or type(observation.exit_code) is not int or observation.exit_code != 130):
            return defer()
        return replace(state, phase="STOPPED_REVIEW_REQUIRED", last_ns=now), "PRESERVE"
    if observation.parent_exited is False and observation.exit_code is not None:
        return defer()
    return replace(state, phase="VERIFY_EXIT", last_ns=now,
                   parent_exit_seen=observation.parent_exited,
                   worker_exit_seen=observation.workers_exited), "OBSERVE_ONLY"

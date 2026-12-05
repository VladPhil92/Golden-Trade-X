"""Read-only economic/operational decision contract. Never submits broker orders.

The owner controls lifecycle. Financial viability can restrict resource use,
but never grants execution permissions or overrides shutdown.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum


class State(str, Enum):
    SHUTDOWN = "SHUTDOWN"
    EMERGENCY_STOP = "EMERGENCY_STOP"
    RESEARCH = "RESEARCH"
    HIBERNATION = "HIBERNATION"
    CAPITAL_PRESERVATION = "CAPITAL_PRESERVATION"
    CAUTIOUS = "CAUTIOUS"
    DEMO_ACTIVE = "DEMO_ACTIVE"


def finite(x: float) -> bool:
    return type(x) in (int, float) and math.isfinite(x)


@dataclass(frozen=True)
class FinancialSnapshot:
    # All amounts in one declared currency, one closed accounting period.
    currency: str
    period_days: int
    initial_capital: float
    equity: float
    net_trading_pnl: float  # Already net of brokerage and financing costs.
    infrastructure_cost: float
    authorized_operating_reserve: float
    high_water_equity: float
    observed_at: int

    def metrics(self) -> dict:
        amounts = (self.initial_capital, self.equity, self.net_trading_pnl,
                   self.infrastructure_cost, self.authorized_operating_reserve, self.high_water_equity)
        if (not isinstance(self.currency, str) or len(self.currency) != 3 or
                not all(finite(x) for x in amounts) or type(self.period_days) is not int or
                self.period_days <= 0 or type(self.observed_at) is not int or self.observed_at <= 0 or
                self.initial_capital <= 0 or self.high_water_equity <= 0 or
                self.equity < 0 or self.high_water_equity < self.equity or
                self.infrastructure_cost < 0 or self.authorized_operating_reserve < 0):
            raise ValueError("invalid accounting snapshot")
        daily_cost = self.infrastructure_cost / self.period_days
        return {"net_operating_profit": self.net_trading_pnl - self.infrastructure_cost,
                "cost_coverage_ratio": self.net_trading_pnl / self.infrastructure_cost
                if self.infrastructure_cost else None,
                "runway_days_cost_only": self.authorized_operating_reserve / daily_cost
                if daily_cost else None,
                "capital_preservation_ratio": self.equity / self.initial_capital,
                "drawdown_pct": 100 * (1 - self.equity / self.high_water_equity)}


@dataclass(frozen=True)
class OwnerPolicy:
    max_drawdown_pct: float
    caution_drawdown_pct: float
    min_runway_days: float
    max_snapshot_age_seconds: int
    demo_authorized: bool = False

    def validate(self) -> None:
        if (not all(finite(x) for x in (self.max_drawdown_pct, self.caution_drawdown_pct,
                                        self.min_runway_days)) or
                not 0 < self.caution_drawdown_pct < self.max_drawdown_pct <= 100 or
                self.min_runway_days < 0 or type(self.max_snapshot_age_seconds) is not int or
                self.max_snapshot_age_seconds <= 0 or type(self.demo_authorized) is not bool):
            raise ValueError("invalid owner policy")


@dataclass(frozen=True)
class ControlDecision:
    state: State
    reason: str
    new_order_authorized: bool = False
    resource_acquisition_authorized: bool = False


def evaluate_state(snapshot: FinancialSnapshot, policy: OwnerPolicy, *, now: int,
                   owner_shutdown: bool, emergency: bool, evidence_ready: bool,
                   previous: State = State.RESEARCH) -> ControlDecision:
    # This evaluator cannot grant order permission, even in DEMO_ACTIVE.
    if owner_shutdown or previous == State.SHUTDOWN:
        return ControlDecision(State.SHUTDOWN, "OWNER_STOP_LATCHED")
    if emergency or previous == State.EMERGENCY_STOP:
        return ControlDecision(State.EMERGENCY_STOP, "EMERGENCY_LATCHED")
    if previous in (State.HIBERNATION, State.CAPITAL_PRESERVATION):
        return ControlDecision(previous, "OWNER_REVIEW_REQUIRED")
    try:
        policy.validate()
        m = snapshot.metrics()
        if type(now) is not int or not 0 <= now - snapshot.observed_at <= policy.max_snapshot_age_seconds:
            raise ValueError("stale or future snapshot")
        if any(v is not None and not finite(v) for v in m.values()):
            raise ValueError("nonfinite metric")
    except (ValueError, OverflowError, ZeroDivisionError):
        return ControlDecision(State.RESEARCH, "INVALID_OR_STALE_EVIDENCE")
    # Conservative tolerance absorbs floating-point cancellation at exact limits.
    dd = m["drawdown_pct"]
    if dd >= policy.max_drawdown_pct or math.isclose(dd, policy.max_drawdown_pct, rel_tol=0, abs_tol=1e-10):
        return ControlDecision(State.CAPITAL_PRESERVATION, "DRAWDOWN_LIMIT")
    runway = m["runway_days_cost_only"]
    if runway is not None and runway < policy.min_runway_days:
        return ControlDecision(State.HIBERNATION, "OPERATING_RESERVE_INSUFFICIENT")
    if (dd >= policy.caution_drawdown_pct or
            math.isclose(dd, policy.caution_drawdown_pct, rel_tol=0, abs_tol=1e-10) or
            m["net_operating_profit"] < 0):
        return ControlDecision(State.CAUTIOUS, "FINANCIAL_DETERIORATION")
    if evidence_ready is not True or not policy.demo_authorized:
        return ControlDecision(State.RESEARCH, "DEMO_OR_EVIDENCE_NOT_AUTHORIZED")
    return ControlDecision(State.DEMO_ACTIVE, "DEMO_STATUS_ONLY_NOT_ORDER_PERMISSION")

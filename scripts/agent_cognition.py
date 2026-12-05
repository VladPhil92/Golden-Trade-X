"""Research cognition contracts. No broker access, orders or permission escalation."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence


def valid_number(value: float) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


@dataclass(frozen=True)
class MarketFact:
    fact_id: str
    source: str
    symbol: str
    published_at: int
    received_at: int
    expires_at: int
    value: float
    unit: str

    def available_at(self, decision_at: int) -> bool:
        return (all(isinstance(v, str) and v.strip() for v in
                    (self.fact_id, self.source, self.symbol, self.unit)) and
                all(type(t) is int for t in
                    (self.published_at, self.received_at, self.expires_at, decision_at)) and
                0 < self.published_at <= self.received_at <= decision_at < self.expires_at and
                valid_number(self.value))


@dataclass(frozen=True)
class PayoffScenario:
    scenario_id: str
    probability: float
    gross_r: float


@dataclass(frozen=True)
class ResearchCandidate:
    candidate_id: str
    strategy_id: str
    symbol: str
    direction: int
    decision_at: int
    expires_at: int
    evidence_id: str
    fact_ids: tuple[str, ...]
    scenarios: tuple[PayoffScenario, ...]
    expected_cost_r: float
    uncertainty_penalty_r: float
    tail_penalty_r: float

    def evaluate(self, facts: Sequence[MarketFact], now: int) -> dict:
        """Rank supplied research assumptions; never attest model calibration."""
        if (not all(isinstance(x, str) and x.strip() for x in
                    (self.candidate_id, self.strategy_id, self.symbol, self.evidence_id)) or
                type(self.direction) is not int or self.direction not in (-1, 1) or
                not all(type(t) is int for t in (self.decision_at, self.expires_at, now)) or
                not 0 < self.decision_at <= now < self.expires_at or
                not self.fact_ids or len(set(self.fact_ids)) != len(self.fact_ids)):
            raise ValueError("invalid candidate identity or expiry")
        by_id = {f.fact_id: f for f in facts}
        if len(by_id) != len(facts):
            raise ValueError("duplicate fact identity")
        if any(k not in by_id or not by_id[k].available_at(self.decision_at)
               or not by_id[k].available_at(now) for k in self.fact_ids):
            raise ValueError("missing, future or stale fact")
        if (not self.scenarios or len({s.scenario_id for s in self.scenarios}) != len(self.scenarios) or
                any(not s.scenario_id or not valid_number(s.probability) or
                    not 0 <= s.probability <= 1 or not valid_number(s.gross_r) for s in self.scenarios)):
            raise ValueError("invalid scenario distribution")
        if not math.isclose(sum(s.probability for s in self.scenarios), 1.0, abs_tol=1e-9, rel_tol=0):
            raise ValueError("scenario probabilities do not sum to one")
        if any(not valid_number(v) or v < 0 for v in
               (self.expected_cost_r, self.uncertainty_penalty_r, self.tail_penalty_r)):
            raise ValueError("invalid cost or penalty")
        gross = sum(s.probability * s.gross_r for s in self.scenarios)
        net = gross - self.expected_cost_r
        utility = net - self.uncertainty_penalty_r - self.tail_penalty_r
        if not all(valid_number(v) for v in (gross, net, utility)):
            raise ValueError("nonfinite utility")
        return {"candidate_id": self.candidate_id, "strategy_id": self.strategy_id,
                "symbol": self.symbol, "direction": self.direction, "decision_at": self.decision_at,
                "evidence_id": self.evidence_id, "fact_ids": list(self.fact_ids),
                "expected_gross_r": gross, "expected_net_r": net, "research_utility_r": utility,
                "status": "RESEARCH_ASSUMPTIONS_ONLY", "calibration_verified": False,
                "new_order_authorized": False}


def rank_candidates(candidates: Sequence[ResearchCandidate], facts: Sequence[MarketFact], now: int) -> list[dict]:
    if len({c.candidate_id for c in candidates}) != len(candidates):
        raise ValueError("duplicate candidate identity")
    results = [c.evaluate(facts, now) for c in candidates]
    return sorted(results, key=lambda r: (-r["research_utility_r"], r["candidate_id"]))

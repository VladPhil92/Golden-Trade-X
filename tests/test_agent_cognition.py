from dataclasses import replace

import pytest

from scripts.agent_cognition import MarketFact, PayoffScenario, ResearchCandidate, rank_candidates


def example():
    fact = MarketFact("f1", "broker", "GOLD", 100, 102, 200, 2000, "USD")
    candidate = ResearchCandidate("c1", "BREAKOUT", "GOLD", 1, 110, 150, "research-v1",
                                  ("f1",), (PayoffScenario("win", 0.6, 2),
                                            PayoffScenario("loss", 0.4, -1)), 0.1, 0.2, 0.1)
    return fact, candidate


def test_candidate_utility_does_not_authorize_orders():
    f, c = example()
    result = c.evaluate([f], 120)
    assert result["expected_net_r"] == pytest.approx(0.7)
    assert result["research_utility_r"] == pytest.approx(0.4)
    assert not result["calibration_verified"] and not result["new_order_authorized"]


def test_event_time_and_expiry():
    f, c = example()
    for bad in (replace(f, received_at=111), replace(f, expires_at=119), replace(f, value=float("nan"))):
        with pytest.raises(ValueError, match="fact"):
            c.evaluate([bad], 120)
    with pytest.raises(ValueError, match="expiry"):
        c.evaluate([f], 150)


def test_probability_and_penalty_validation():
    f, c = example()
    with pytest.raises(ValueError, match="sum"):
        replace(c, scenarios=(PayoffScenario("win", 0.5, 1),)).evaluate([f], 120)
    with pytest.raises(ValueError, match="penalty"):
        replace(c, expected_cost_r=-1).evaluate([f], 120)
    with pytest.raises(ValueError, match="duplicate candidate"):
        rank_candidates([c, c], [f], 120)


def test_deterministic_ranking():
    f, c = example()
    better = replace(c, candidate_id="c2", expected_cost_r=0)
    assert [r["candidate_id"] for r in rank_candidates([c, better], [f], 120)] == ["c2", "c1"]

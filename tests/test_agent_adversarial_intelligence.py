"""Synthetic adversarial diagnostics: fixed choices, paired replay and ambiguity."""
import copy

import pytest

from scripts import agent_adversarial_intelligence as adv
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_intelligence as scenario
from scripts import agent_strategy_selection as selection
from scripts.agent_memory import Journal
from scripts.strategy_shadow_replay import parse_observations, parse_ticks
from tests.test_agent_semantic_memory import NOW, archive, payload
from tests.test_agent_strategy_ensemble import dataset, START
from tests.test_agent_strategy_selection import matched_training, pin, plan_for


def test_exact_total_variation_transfer():
    keys = scenario.OUTCOMES
    p = dict(zip(keys, (.1, .2, .3, .4), strict=True))
    v = dict(zip(keys, (-2., -1., 1., 3.), strict=True))
    result = adv.worst_distribution(p, v, .15)
    assert result["adversarial_distribution"][keys[0]] == pytest.approx(.25)
    assert result["adversarial_distribution"][keys[-1]] == pytest.approx(.25)
    assert result["total_variation_used"] == pytest.approx(.15)
    assert result["worst_expectation_r"] == pytest.approx(sum(p[k]*v[k] for k in keys)-.75)
    assert adv.worst_distribution(p, v, 1.)["worst_expectation_r"] == pytest.approx(-2)
    assert adv.worst_distribution(p, v, 0.)["adversarial_distribution"] == p
    assert p[keys[0]] == .1


def test_ambiguity_invalid_distribution_and_monotonicity():
    p = dict.fromkeys(scenario.OUTCOMES, .25)
    v = dict(zip(scenario.OUTCOMES, (-2., -1., 1., 3.), strict=True))
    results = [adv.worst_distribution(p, v, r)["worst_expectation_r"] for r in adv.RADII]
    assert results == sorted(results, reverse=True)
    with pytest.raises(ValueError):
        adv.worst_distribution(dict.fromkeys(scenario.OUTCOMES, .3), v, .1)
    with pytest.raises(ValueError):
        adv.worst_distribution(p, v, 1.1)


def test_ambiguity_preserves_frozen_arm_and_abstention():
    train = matched_training()
    fitted = prob.fit([r["origin"] for r in train["rows"]])
    payoffs = selection.payoff_fit(train)
    before = copy.deepcopy((fitted, payoffs))
    arm, scores = selection.choose("UP:ALIGNED_UP", fitted, payoffs)
    result = adv.ambiguity("UP:ALIGNED_UP", arm, fitted, payoffs, True)
    assert result["nominal_utility_r"] == pytest.approx(scores[arm])
    abstention = adv.ambiguity("UP:ALIGNED_UP", selection.ABSTAIN, fitted, payoffs, True)
    assert all(x["worst_expectation_r"] == 0 for x in abstention["radii"])
    assert (fitted, payoffs) == before


def replay_fixture():
    obs, ticks, policy, provenance, *_ = dataset()
    plan = {"source": {"server": "XM-DEMO", "symbol": "BTCUSD", "offset_seconds": 0}, "clock_id": "TEST"}
    p, groups, _ = selection.replay_inputs(obs, ticks, policy, provenance, plan)
    group = groups[START]
    vals = {a: selection.opportunity_value(o, outcome, p)[0] for a,(o,outcome) in group.items()}
    vals[selection.ABSTAIN] = 0.
    ledger = [{"decision_utc": START, "conditional_arm": selection.STRATEGIES[0],
               "marginal_arm": selection.ABSTAIN, "matched_net_r": vals,
               "directions": {a: o.direction for a,(o,_) in group.items()}}]
    return ledger, parse_observations(obs)[0], parse_ticks(ticks, "XM-DEMO")["BTCUSD"], p


def test_original_quote_replay_cost_and_spread_stress():
    ledger, obs, ticks, p = replay_fixture()
    paths = adv.stress_paths(ticks, p)
    assert set(paths) == set(adv.STRESSES)
    widened = paths["SPREAD_3X_COST"][0]
    assert [t.time_ms for t in widened] == [t.time_ms for t in ticks]
    assert widened[0].ask-widened[0].bid == pytest.approx(3*(ticks[0].ask-ticks[0].bid))
    assert widened[0].ask+widened[0].bid == pytest.approx(ticks[0].ask+ticks[0].bid)
    result = adv.compare_stress(ledger, obs, paths, 0)
    for stress in result.values():
        assert stress["policies"]["MARGINAL_POLICY"]["paired_stressed"]["mean_net_r"] == 0
        assert stress["policies"]["MARGINAL_POLICY"]["complete_path"]
    assert result["MODERATE_COST"]["policies"]["CONDITIONAL_POLICY"]["paired_mean_change_r"] < 0


def test_missing_stressed_path_is_not_zero():
    ledger, obs, _, p = replay_fixture()
    result = adv.compare_stress(ledger, obs, {"OUTAGE": ([], p)}, 0)
    a = result["OUTAGE"]["policies"]["CONDITIONAL_POLICY"]
    assert a["unresolved"] == 1
    assert a["paired_stressed"]["mean_net_r"] is None
    assert a["paired_baseline"]["mean_net_r"] is None
    assert a["review_flags"] == ["STRESS_MISSING_OUTCOMES"]


def test_class_shift_keeps_choices_fixed():
    ledger = []
    for i, label in enumerate(scenario.OUTCOMES):
        ledger.append({"observed_label": label, "conditional_arm": selection.STRATEGIES[0],
                       "marginal_arm": selection.ABSTAIN,
                       "matched_net_r": {selection.STRATEGIES[0]: float(i-1), selection.ABSTAIN: 0.}})
    before = copy.deepcopy(ledger)
    result = adv.distribution_diagnostics(ledger)
    assert result["CONDITIONAL_POLICY"]["radii"][-1]["worst_expectation_r"] < .5
    assert result["MARGINAL_POLICY"]["radii"][-1]["worst_expectation_r"] == 0
    assert ledger == before


def test_full_insufficient_report_no_stress_or_permission(tmp_path):
    j = Journal(tmp_path / "memory.sqlite")
    j.initialize({"agent_id": "test"}, NOW-100)
    archive(j, "a", payload(NOW, server="XM-DEMO"))
    archive(j, "b", payload(NOW+4500, server="XM-DEMO"))
    train = pin(j)
    archive(j, "c", payload(NOW+86400+9000, server="XM-DEMO"))
    plan = scenario.encoded(plan_for(j, train))
    obs, ticks, policy, provenance, *_ = dataset()
    events = j.history()
    result = adv.report(events, plan, obs, ticks, policy, provenance)
    assert result["status"] == "INSUFFICIENT_EVIDENCE"
    assert result["diagnostics"] is None
    assert not result["policy_reselected"]
    assert not result["new_order_authorized"]
    assert not result["profitability_verified"]
    assert result == adv.report(events, plan, obs, ticks, policy, provenance)
    assert j.history() == events


def test_work_budget_precedes_replay(tmp_path, monkeypatch):
    j = Journal(tmp_path / "memory.sqlite")
    j.initialize({"agent_id": "test"}, NOW-100)
    archive(j, "a", payload(NOW, server="XM-DEMO"))
    train = pin(j)
    archive(j, "b", payload(NOW+4500, server="XM-DEMO"))
    plan = scenario.encoded(plan_for(j, train))
    obs, ticks, policy, provenance, *_ = dataset()
    monkeypatch.setattr(adv, "MAX_AGGREGATE_WORK", 1)
    with pytest.raises(ValueError, match="aggregate work budget"):
        adv.report(j.history(), plan, obs, ticks, policy, provenance)

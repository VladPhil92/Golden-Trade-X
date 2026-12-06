"""Frozen contextual directional research; synthetic evidence only."""
import copy

import pytest

from scripts import agent_regime_adaptation as qrl
from scripts.agent_memory import Journal
from tests.test_agent_semantic_memory import NOW, archive, payload

KEY = ("TEST", "BTCUSD", 0)


def row(i, regime, actual, strategy_a, strategy_b):
    as_of = NOW+i*3600
    start = (as_of//900+1)*900
    candidates = dict.fromkeys(qrl.ALL_STRATEGIES, 0)
    candidates[qrl.ALL_STRATEGIES[0]] = strategy_a
    candidates[qrl.ALL_STRATEGIES[1]] = strategy_b
    return {"server": KEY[0], "symbol": KEY[1], "offset": KEY[2],
            "event_id": str(i), "event_hash": str(i), "as_of": as_of, "archived_at": as_of,
            "target_start": start, "target_end": start+900, "outcome_available_at": start+910,
            "status": "RESOLVED", "observed_direction": actual, "candidates": candidates,
            "regimes": {"M15": regime, "H1": "TREND_UP", "H4": "TREND_DOWN"}}


def training():
    rows = []
    for i in range(240):
        actual = 1 if i % 2 else -1
        if i < 160:
            rows.append(row(i, "TREND_UP", actual, actual, -actual))
        else:
            rows.append(row(i, "RANGE_OR_TRANSITION", actual, -actual, actual))
    return rows


def test_context_override_uses_same_opportunities():
    model = qrl.fit_group(KEY, training())
    assert model["static_strategy"] == qrl.ALL_STRATEGIES[0]
    bucket = "RANGE_OR_TRANSITION/TREND_UP/TREND_DOWN"
    assert model["contexts"][bucket]["override"] == qrl.ALL_STRATEGIES[1]
    assert model["contexts"]["TREND_UP/TREND_UP/TREND_DOWN"]["override"] is None


def test_unknown_context_falls_back_to_frozen_static():
    model = qrl.fit_group(KEY, training())
    r = row(250, "VOLATILITY_SPIKE", 1, -1, 1)
    p = qrl.decide(model, r)
    assert p["selected_strategy"] == model["static_strategy"] and not p["context_override"]
    # Future outcomes cannot alter selection.
    del r["observed_direction"]
    del r["outcome_available_at"]
    assert qrl.decide(model, r) == p


def test_independent_holdout_comparison_and_abstention():
    model = qrl.fit_group(KEY, training())
    rows = [row(300+i*2, "RANGE_OR_TRANSITION", 1 if i % 2 else -1,
                -1 if i % 2 else 1, 1 if i % 2 else -1) for i in range(100)]
    result = qrl.assess_group(model, rows, rows[-1]["outcome_available_at"])
    m = result["metrics"]
    assert result["status"] == "DESCRIPTIVE_HOLDOUT_COMPARISON"
    assert m["adaptive"]["mean_directional_utility"] == 1
    assert m["static"]["mean_directional_utility"] == -1
    assert m["baseline"]["directional_accuracy"] is None
    assert m["baseline"]["abstentions"] == 100
    assert m["adaptive_minus_static_utility"] == 2


def test_small_or_single_class_does_not_train():
    rows = training()
    assert qrl.fit_group(KEY, rows[:20])["static_strategy"] is None
    for r in rows:
        r["observed_direction"] = 1
    assert qrl.fit_group(KEY, rows)["static_strategy"] is None


def test_insufficient_holdout_withholds_metrics():
    model = qrl.fit_group(KEY, training())
    rows = training()[:10]
    result = qrl.assess_group(model, rows, rows[-1]["outcome_available_at"])
    assert result["metrics"] is None
    assert result["status"] == "INSUFFICIENT_HOLDOUT_EVIDENCE"


def test_actual_journal_freeze_evaluate_no_mutation(tmp_path):
    j = Journal(tmp_path/"research.sqlite")
    j.initialize({"agent_id": "test"}, NOW-100)
    for i in range(3):
        archive(j, str(i), payload(NOW+i*900))
    early = j.history()
    model = qrl.freeze(early, qrl.checkpoint(early))
    assert model["status"] == "INSUFFICIENT_TRAINING_EVIDENCE"
    archive(j, "later", payload(NOW+1800+qrl.EMBARGO))
    events = j.history()
    report = qrl.evaluate(events, model, qrl.checkpoint(events))
    assert report["training_rows_reconciled"] == 1
    assert report["eligible_holdout_windows"] == 1
    assert not report["new_order_authorized"] and not report["profitability_verified"]
    assert j.history() == events
    tampered = copy.deepcopy(model)
    tampered["training_cutoff"] += 1
    with pytest.raises(ValueError, match="does not reproduce"):
        qrl.evaluate(events, tampered, qrl.checkpoint(events))


def test_later_conflicting_training_outcome_stops_evaluation(tmp_path):
    j = Journal(tmp_path/"research.sqlite")
    j.initialize({"agent_id": "test"}, NOW-100)
    archive(j, "a", payload(NOW))
    archive(j, "b", payload(NOW+1800))
    early = j.history()
    model = qrl.freeze(early, qrl.checkpoint(early))
    archive(j, "c", payload(NOW+2700, change_target=True))
    events = j.history()
    with pytest.raises(ValueError, match="training evidence changed"):
        qrl.evaluate(events, model, qrl.checkpoint(events))


def test_duplicate_resolved_target_rejected():
    r = training()[0]
    duplicate = dict(r, event_id="duplicate")
    with pytest.raises(ValueError, match="duplicate resolved target"):
        qrl.resolved([r, duplicate], r["outcome_available_at"])

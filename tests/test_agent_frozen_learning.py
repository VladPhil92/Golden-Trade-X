"""Offline frozen-prefix benchmark regression tests."""
import copy

import pytest

from scripts.agent_memory import Journal
from scripts import agent_frozen_learning as learning

NOW = 1700000000
CUTOFF = NOW + 210*3600
END = CUTOFF + 86400 + 110*7200


def row(i, when, expected, observed, server="XM-DEMO", offset=7200):
    return {"server": server, "symbol": "BTCUSD", "offset": offset,
            "event_id": "observation-"+str(i), "event_hash": "hash-"+str(i),
            "as_of": when, "archived_at": when+1, "target_start": when+60,
            "target_end": when+960, "outcome_available_at": when+970,
            "outcome_event_id": "result-"+str(i), "status": "RESOLVED",
            "expected_direction": expected, "observed_direction": observed,
            "directional_hit": expected == observed,
            "regimes": {"H1": "TREND_UP" if expected == 1 else "TREND_DOWN",
                        "H4": "TREND_UP" if expected == 1 else "TREND_DOWN"}}


@pytest.fixture
def experiment(monkeypatch):
    train = [row(i, NOW+i*3600, 1 if i%2 else -1, 1 if i%2 else -1)
             for i in range(200)]
    test = [row(i+200, CUTOFF+86400+i*7200, 1 if i%2 else -1, 1 if i%2 else -1)
            for i in range(100)]
    # A training observation whose outcome is not available before freeze.
    late = row(400, CUTOFF-100, 1, -1)
    embargo = row(401, CUTOFF+3600, 1, -1)
    other = row(402, CUTOFF+86400, 1, 1, server="OTHER")
    def evidence(journal):
        events = journal.history()
        rows = train + [late] if len(events) == 2 else train + [late, embargo, other] + test
        return {"outcomes": rows, "status_counts": {"RESOLVED": len(rows)},
                "rejected_archives": []}
    monkeypatch.setattr(learning, "evidence_report", evidence)
    events = [{"seq": 1, "event_hash": "genesis", "event_time": NOW-1},
              {"seq": 2, "event_hash": "train", "event_time": CUTOFF},
              {"seq": 3, "event_hash": "test", "event_time": END}]
    return events, learning.checkpoint(events[:2]), learning.checkpoint(events)


def test_frozen_model_and_heldout_baselines(experiment):
    events, train, test = experiment
    model = learning.freeze(events, train)
    assert model["status"] == "FROZEN_RESEARCH_MODEL"
    group = model["groups"][0]
    assert group["sample"]["resolved"] == 200
    assert group["base_probability_up"] == .5
    assert group["conditional"]["UP:2"]["probability_up"] == 110/120
    result = learning.evaluate(events, model, test)
    main = next(g for g in result["groups"] if g["server"] == "XM-DEMO")
    assert main["sample"]["resolved"] == 100
    assert main["status"] == "DESCRIPTIVE_HOLDOUT_SCORES"
    assert main["metrics"]["conditional"]["brier"] < main["metrics"]["neutral"]["brier"]
    assert main["metrics"]["neutral"]["brier"] == .25
    assert main["metrics"]["hypothesis_direction_accuracy"] == 1
    other = next(g for g in result["groups"] if g["server"] == "OTHER")
    assert other["status"] == "NO_FROZEN_MODEL" and other["metrics"] is None
    assert len(result["predictions"]) == 100
    assert result["training_rows_rechecked"] == 200
    assert not result["calibration_verified"] and not result["new_order_authorized"]


def test_frozen_prefix_does_not_depend_on_later_events(experiment):
    events, train, _ = experiment
    assert learning.freeze(events, train) == learning.freeze(events[:2], train)


def test_tampered_model_and_wrong_checkpoint_rejected(experiment):
    events, train, test = experiment
    model = learning.freeze(events, train)
    bad = copy.deepcopy(model)
    bad["groups"][0]["base_probability_up"] = .99
    with pytest.raises(ValueError, match="does not reproduce"):
        learning.evaluate(events, bad, test)
    with pytest.raises(ValueError, match="checkpoint hash"):
        learning.freeze(events, {"seq": 2, "event_hash": "wrong"})
    with pytest.raises(ValueError, match="must follow"):
        learning.evaluate(events, model, train)


def test_minimum_count_class_and_span():
    tiny = [row(1, NOW, -1, -1)]
    assert learning.fit_groups(tiny)[0]["status"] == "INSUFFICIENT_TRAINING_EVIDENCE"
    one_class = [row(i, NOW+i*3600, -1, -1) for i in range(200)]
    assert not learning.fit_groups(one_class)[0]["sample"]["passes_minimum"]
    short = [row(i, NOW+i*900, 1, 1 if i%2 else -1) for i in range(200)]
    assert not learning.fit_groups(short)[0]["sample"]["passes_minimum"]


def test_label_availability_and_retrospective_exclusions():
    valid = row(1, NOW, 1, 1)
    late = row(2, NOW, 1, -1)
    late["archived_at"] = late["target_start"]
    pending = row(3, NOW, 1, -1)
    pending["status"] = "PENDING"
    unavailable = row(4, NOW, 1, -1)
    unavailable["outcome_available_at"] = NOW+2000
    assert learning.resolved([valid, late, pending, unavailable], NOW+1000) == [valid]


def test_real_empty_journal_read_only(tmp_path):
    j = Journal(tmp_path/"agent.sqlite")
    j.initialize({"agent_id": "test"}, NOW)
    events = j.history()
    model = learning.freeze(events, learning.checkpoint(events))
    assert model["status"] == "INSUFFICIENT_TRAINING_EVIDENCE"
    assert model["groups"] == []
    assert len(j.history()) == 1
    assert not model["new_order_authorized"]


@pytest.mark.parametrize("revision", ["conflict", "changed_direction", "missing", "changed_receipt"])
def test_later_revision_invalidates_frozen_evaluation(experiment, monkeypatch, revision):
    events, train, test = experiment
    model = learning.freeze(events, train)
    original = learning.evidence_report

    def revised(journal):
        report = copy.deepcopy(original(journal))
        if len(journal.history()) == 3:
            row = report["outcomes"][0]
            if revision == "conflict":
                row["status"] = "CONFLICTING_OUTCOME"
            elif revision == "changed_direction":
                row["observed_direction"] *= -1
            elif revision == "changed_receipt":
                row["outcome_available_at"] += 1
            else:
                report["outcomes"].pop(0)
        return report

    monkeypatch.setattr(learning, "evidence_report", revised)
    with pytest.raises(ValueError, match="training evidence changed"):
        learning.evaluate(events, model, test)

"""Deterministic predictive drift diagnostics; no broker or live data."""
import copy

import pytest

from scripts.agent_memory import Journal
from scripts.agent_frozen_learning import checkpoint, freeze
from scripts import agent_predictive_drift as drift

START = 1700000000
REF_END = START+101*7200
MON_START = REF_END+drift.SEPARATION
MON_END = MON_START+101*7200


def rows(start, count=100, poor=False, fallback=False, server="XM-DEMO"):
    result = []
    for i in range(count):
        stamp = start+i*7200
        y = i%2
        p = .9 if y else .1
        if poor:
            p = 1-p
        result.append({"server": server, "symbol": "BTCUSD", "offset": 7200,
                       "event_id": str(stamp), "event_hash": "hash-"+str(stamp),
                       "as_of": stamp, "target_start": stamp+60, "target_end": stamp+960,
                       "outcome_available_at": stamp+970, "outcome_event_id": "label-"+str(stamp),
                       "observed_up": y, "probability_up": p, "base_probability_up": .5,
                       "unseen_feature_fallback": fallback})
    return result


def test_stable_windows():
    report = drift.compare_windows(rows(START), rows(MON_START))
    assert report["status"] == "NO_HEURISTIC_ALERT"
    assert report["alerts"] == []
    assert report["deltas"]["brier"] == 0


def test_deterioration_and_baseline_alerts():
    report = drift.compare_windows(rows(START), rows(MON_START, poor=True))
    assert report["status"] == "REVIEW_REQUIRED"
    assert set(report["alerts"]) == {"BRIER_DETERIORATION", "LOG_LOSS_DETERIORATION",
                                     "NO_BRIER_ADVANTAGE_OVER_SIMPLE_BASELINES"}
    assert report["deltas"]["brier"] == pytest.approx(.8)


def test_fallback_and_class_shift():
    recent = rows(MON_START, fallback=True)
    for r in recent[:40]:
        r["observed_up"] = 1
    report = drift.compare_windows(rows(START), recent)
    assert "HIGH_UNSEEN_FEATURE_FALLBACK" in report["alerts"]
    assert "OBSERVED_CLASS_RATE_SHIFT" in report["alerts"]


def test_insufficient_count_balance_or_span():
    a = rows(START)
    short = rows(MON_START, count=20)
    one_class = rows(MON_START)
    for r in one_class:
        r["observed_up"] = 0
    compressed = rows(MON_START)
    for i, r in enumerate(compressed):
        r["as_of"] = MON_START+i
    for b in (short, one_class, compressed, []):
        report = drift.compare_windows(a, b)
        assert report["status"] == "INSUFFICIENT_WINDOW_EVIDENCE"
        assert report["monitor"]["scores"] is None and report["alerts"] == []


@pytest.fixture
def experiment(monkeypatch):
    reference = rows(START)
    current = reference+rows(MON_START, poor=True)+rows(REF_END+1, count=1)
    current += rows(MON_START, count=2, server="OTHER")
    pins = ({"seq": 2, "event_hash": "ref"}, {"seq": 3, "event_hash": "monitor"})
    model = {"training_checkpoint": {"seq": 1, "event_hash": "train"},
             "groups": [{"server": "XM-DEMO", "symbol": "BTCUSD", "offset": 7200}]}
    def evaluate(events, frozen, pin):
        is_ref = pin["seq"] == 2
        return {"predictions": copy.deepcopy(reference if is_ref else current),
                "evaluation_checkpoint": pin,
                "evaluation_cutoff": REF_END if is_ref else MON_END,
                "rejected_evaluation_archives": 0}
    monkeypatch.setattr(drift, "evaluate", evaluate)
    return model, pins, reference, current


def test_diagnostic_excludes_embargo_and_isolates_sources(experiment):
    model, pins, _, _ = experiment
    report = drift.diagnostic([], model, *pins)
    xm = next(g for g in report["segments"] if g["server"] == "XM-DEMO")
    other = next(g for g in report["segments"] if g["server"] == "OTHER")
    assert xm["reference"]["resolved"] == xm["monitor"]["resolved"] == 100
    assert xm["status"] == report["status"] == "REVIEW_REQUIRED"
    assert other["status"] == "INSUFFICIENT_WINDOW_EVIDENCE"
    assert report["reference_predictions_rechecked"] == 100
    assert not report["automatic_retraining_authorized"]
    assert not report["new_order_authorized"]


@pytest.mark.parametrize("revision", ["missing", "changed_label", "changed_probability"])
def test_reference_revision_rejected(experiment, revision):
    model, pins, _, current = experiment
    # The fixture lists shared row objects, so replace the current row, not mutate.
    if revision == "missing":
        current.pop(0)
    else:
        current[0] = dict(current[0], **({"observed_up": 1-current[0]["observed_up"]}
                                       if revision == "changed_label" else {"probability_up": .3}))
    with pytest.raises(ValueError, match="reference prediction evidence changed"):
        drift.diagnostic([], model, *pins)


def test_invalid_prediction_and_duplicate():
    a = rows(START, count=1)
    with pytest.raises(ValueError, match="duplicate"):
        drift.index_predictions(a+a)
    bad = dict(a[0], probability_up=float("nan"))
    with pytest.raises(ValueError, match="probability"):
        drift.index_predictions([bad])
    with pytest.raises(ValueError, match="chronology"):
        drift.index_predictions([dict(a[0], outcome_available_at=START)])


def test_checkpoint_order(experiment):
    model, pins, _, _ = experiment
    with pytest.raises(ValueError, match="must follow"):
        drift.diagnostic([], model, pins[1], pins[0])


def test_actual_journal_insufficient_evidence(tmp_path):
    j = Journal(tmp_path/"memory.sqlite")
    j.initialize({"agent_id": "test"}, START)
    original = j.history()
    model = freeze(original, checkpoint(original))
    def no_trade(config, previous):
        return {"state": "RESEARCH", "action": "NO_TRADE", "reason": "TEST",
                "new_order_authorized": False, "resource_acquisition_authorized": False}
    j.transact("reference", "CYCLE", REF_END, {}, no_trade)
    reference = checkpoint(j.history())
    j.transact("monitor", "CYCLE", MON_END, {}, no_trade)
    events = j.history()
    report = drift.diagnostic(events, model, reference, checkpoint(events))
    assert report["status"] == "INSUFFICIENT_WINDOW_EVIDENCE"
    assert report["segments"] == []
    assert j.history() == events

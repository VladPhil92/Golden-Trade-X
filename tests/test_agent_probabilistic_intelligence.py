"""Frozen scenario benchmark: synthetic archives and mathematical contracts."""
import copy
import math

import pytest

from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_cohort as cohort
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from scripts.agent_perception import build_world
from tests.test_agent_semantic_memory import NOW, archive, payload

SOURCE = {"server": "TEST-DEMO", "symbol": "BTCUSD", "offset_seconds": 0}


@pytest.fixture
def journal(tmp_path):
    j = Journal(tmp_path / "memory.sqlite")
    j.initialize({"agent_id": "test"}, NOW-100)
    return j


def pin(j):
    last = j.history()[-1]
    return {"seq": last["seq"], "event_hash": last["event_hash"]}


def test_resolve_only_from_later_archive(journal):
    archive(journal, "a", payload(NOW))
    first = cohort.collect(journal.history(), SOURCE)
    assert first["rows"][0]["status"] == "UNRESOLVED"
    archive(journal, "b", payload(NOW+4500))
    later = cohort.collect(journal.history(), SOURCE)
    row = later["rows"][0]
    assert row["status"] == "RESOLVED"
    assert row["outcome_available_at"] == NOW+4500
    assert len(row["outcome_evidence"]) == 4
    assert all(e["seq"] > row["seq"] for e in row["outcome_evidence"])
    assert not later["prospective_commitment_verified"]


def test_nonoverlap_reserved_before_outcome(journal):
    archive(journal, "a", payload(NOW))
    archive(journal, "b", payload(NOW+900))
    result = cohort.collect(journal.history(), SOURCE)
    assert len(result["rows"]) == 1
    assert result["rows"][0]["status"] == "UNRESOLVED"
    assert result["exclusions"]["OVERLAPPING_HORIZON"] == 1


def test_later_conflicting_archive_rejected(journal):
    archive(journal, "a", payload(NOW))
    data = payload(NOW+900)
    data["perception"]["series"][0]["bars"][-2]["tick_volume"] += 1
    data["original_report"] = build_world(data["perception"], NOW+900)
    data["capture_manifest"]["bundle_sha256"] = data["original_report"]["input_sha256"]
    archive(journal, "b", data)
    with pytest.raises(ValueError, match="conflicting closed bars"):
        cohort.collect(journal.history(), SOURCE)


def test_freeze_unchanged_by_later_events_and_holdout_insufficient(journal):
    archive(journal, "a", payload(NOW))
    archive(journal, "b", payload(NOW+4500))
    train = pin(journal)
    frozen = prob.freeze(journal.history(), train, SOURCE)
    archive(journal, "c", payload(NOW+86400+9000))
    assert frozen == prob.freeze(journal.history(), train, SOURCE)
    result = prob.evaluate(journal.history(), frozen, pin(journal))
    assert result["status"] == "INSUFFICIENT_EVIDENCE"
    assert result["conditional"] is None
    assert result["baseline"] is None
    assert not result["calibration_verified"]
    assert not result["new_order_authorized"]
    assert result["earliest_test_decision"] == frozen["training_cutoff"]+prob.EMBARGO


def test_modified_model_rejected(journal):
    archive(journal, "a", payload(NOW))
    frozen = prob.freeze(journal.history(), pin(journal), SOURCE)
    archive(journal, "b", payload(NOW+4500))
    altered = copy.deepcopy(frozen)
    altered["fit"]["status"] = "FROZEN_RESEARCH_MODEL"
    with pytest.raises(ValueError, match="does not reproduce"):
        prob.evaluate(journal.history(), altered, pin(journal))


def test_bad_checkpoint_rejected(journal):
    archive(journal, "a", payload(NOW))
    bad = {"seq": 2, "event_hash": "0"*64}
    with pytest.raises(ValueError, match="checkpoint hash mismatch"):
        prob.freeze(journal.history(), bad, SOURCE)


def synthetic_rows(count):
    return [{"label": scenario.OUTCOMES[i % 4], "volatility_expansion": i % 2 == 0,
             "decision_at": NOW + i*7200, "contract": {
                 "momentum_direction": "UP" if i % 2 == 0 else "DOWN",
                 "alignment": "ALIGNED_UP" if i % 2 == 0 else "ALIGNED_DOWN"}}
            for i in range(count)]


def test_fit_shrinkage_normalized_and_comparative_metrics():
    rows = synthetic_rows(200)
    model = prob.fit(rows)
    assert model["status"] == "FROZEN_RESEARCH_MODEL"
    assert math.isclose(sum(model["baseline"]["primary"].values()), 1)
    assert all(math.isclose(sum(p["primary"].values()), 1) for p in model["conditional"].values())
    base = prob.metrics(rows, model, False)
    cond = prob.metrics(rows, model, True)
    assert cond["multiclass_brier"] < base["multiclass_brier"]
    assert cond["multiclass_log_loss"] < base["multiclass_log_loss"]
    assert cond["expansion_brier"] < base["expansion_brier"]
    assert sum(b["count"] for b in cond["top_label_reliability"]) == 200


def test_class_floor_and_unseen_bucket():
    rows = synthetic_rows(200)
    deficient = [dict(r, label=scenario.OUTCOMES[0]) for r in rows]
    assert prob.fit(deficient)["status"] == "INSUFFICIENT_TRAINING_EVIDENCE"
    assert prob.fit(rows[:100])["baseline"] is None
    model = prob.fit(rows)
    unseen = [dict(rows[0], contract={"momentum_direction": "FLAT", "alignment": "INCOMPLETE"})]
    assert prob.metrics(unseen, model, True) == prob.metrics(unseen, model, False)


def test_cli_exclusive_output(journal, tmp_path, monkeypatch):
    archive(journal, "a", payload(NOW))
    request = tmp_path / "train.json"
    request.write_bytes(scenario.encoded({"source": SOURCE, "training_checkpoint": pin(journal)}))
    output = tmp_path / "model.json"
    monkeypatch.setattr("sys.argv", ["prob", "--db", str(journal.path), "--request", str(request),
                        "--output", str(output), "freeze"])
    prob.main()
    first = output.read_bytes()
    with pytest.raises(SystemExit) as exc:
        prob.main()
    assert exc.value.code == 2
    assert output.read_bytes() == first

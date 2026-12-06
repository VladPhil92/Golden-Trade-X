"""Fixed benchmark regression tests; all samples are synthetic."""
import copy

import pytest

from scripts import agent_ml_benchmark as ml
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from tests.test_agent_historical_training_dataset import setup
from tests.test_agent_semantic_memory import NOW, archive, payload


def sample(count,start,prefix):
    return [{"row_id":f"{prefix}-{i}","decision_at":start+i*7200,
             "label":ml.CLASSES[i%4],"volatility_expansion":bool(i%2),
             "contract":{"momentum_direction":("UP","DOWN","FLAT","UP")[i%4],
                         "alignment":"ALIGNED_UP"},
             "x":[float(i%4),float(i%2),float(i%7)]} for i in range(count)]


def test_six_fixed_models_common_holdout_and_unchanged_training(monkeypatch):
    train = sample(200,NOW,"train")
    evaluation = sample(100,NOW+200*7200+86400,"eval")
    monitor = sample(100,NOW+300*7200+2*86400,"monitor")
    before = copy.deepcopy((train,evaluation,monitor))
    original = ml.fit_candidates
    calls = []
    def counted(rows):
        calls.append(scenario.sha(rows))
        return original(rows)
    monkeypatch.setattr(ml,"fit_candidates",counted)
    result = ml.benchmark(train,evaluation,monitor)
    assert calls == [scenario.sha(train)]
    assert result["training_rows_sha256"] == scenario.sha(train)
    assert result["frozen_reference_sha256"] == scenario.sha(prob.fit(train))
    for window,rows in (("evaluation",evaluation),("monitor",monitor)):
        report = result["windows"][window]
        assert set(report["metrics"]) == set(ml.MODELS)
        assert report["row_ids"] == [r["row_id"] for r in rows]
        for name,predictions in report["predictions"].items():
            assert len(predictions) == 100
            assert all(sum(p["primary"].values()) == pytest.approx(1) for p in predictions)
            assert all(0<=p["expansion"]<=1 for p in predictions)
            assert report["metrics"][name]["count"] == 100
        expected = prob.metrics(rows,prob.fit(train),True)
        for metric in ("multiclass_brier","multiclass_log_loss","expansion_brier","expansion_log_loss"):
            assert report["metrics"]["GTX_CONDITIONAL"][metric] == pytest.approx(expected[metric])
    assert (train,evaluation,monitor) == before


def test_future_labels_do_not_change_predictions():
    train = sample(200,NOW,"train")
    evaluation = sample(100,NOW+200*7200+86400,"eval")
    baseline,fitted = ml.fit_candidates(train)
    original = ml.predictions(evaluation,baseline,fitted)
    for row in evaluation:
        row["label"] = ml.CLASSES[(ml.CLASSES.index(row["label"])+1)%4]
        row["volatility_expansion"] = not row["volatility_expansion"]
    assert ml.predictions(evaluation,baseline,fitted) == original


def test_perfect_and_uniform_probability_scores():
    rows = sample(4,NOW,"test")
    perfect = [([float(k==r["label"]) for k in ml.CLASSES],float(r["volatility_expansion"])) for r in rows]
    result = ml.scores(rows,perfect)
    assert result["multiclass_brier"] == 0
    assert result["multiclass_log_loss"] == 0
    assert result["accuracy"] == 1
    assert result["balanced_accuracy"] == 1
    assert result["top_label_ece"] == 0
    uniform = ml.scores(rows,[([.25]*4,.5)]*4)
    assert uniform["multiclass_brier"] == pytest.approx(.75)
    assert uniform["expansion_brier"] == pytest.approx(.25)
    assert uniform["balanced_accuracy"] == .25


@pytest.mark.parametrize("bad", [[.3]*4,[float("nan"),0,0,1],[-.1,.1,0,1],[1,0]])
def test_bad_probability_distribution_rejected(bad):
    with pytest.raises(ValueError,match="distribution"):
        ml.normalized(bad,4)


def test_join_resolved_rows_and_reject_duplicate_identity():
    part = {"cutoff_utc":NOW+100,"features":[
        {"row_id":"a","decision_at_utc":NOW,"features":{"momentum_direction":"UP","timeframe_alignment":"ALIGNED_UP"}},
        {"row_id":"b","decision_at_utc":NOW+1,"features":{}}],
        "labels":[{"row_id":"a","status":"RESOLVED","primary_class":ml.CLASSES[0],
                   "volatility_expansion":False,"label_available_at_utc":NOW+50},
                  {"row_id":"b","status":"UNRESOLVED"}],
        "matrix":[{"row_id":"b","values":[4.]},{"row_id":"a","values":[2.]}]}
    result = ml.resolved_rows(part,["feature"])
    assert len(result) == 1 and result[0]["x"] == [2.]
    part["matrix"].append(copy.deepcopy(part["matrix"][0]))
    with pytest.raises(ValueError,match="identity mismatch"):
        ml.resolved_rows(part,["feature"])


def test_overlap_rejected_before_fit():
    train = sample(200,NOW,"train")
    evaluation = sample(100,NOW+200*7200+86400,"eval")
    evaluation[0]["row_id"] = train[0]["row_id"]
    with pytest.raises(ValueError,match="identity overlap"):
        ml.benchmark(train,evaluation)


def test_insufficient_real_pipeline_read_only(tmp_path,monkeypatch):
    journal = Journal(tmp_path/"memory.sqlite")
    journal.initialize({"agent_id":"test"},NOW-100)
    req = setup(journal)
    raw = scenario.encoded(req)
    before = journal.history()
    def forbidden(*args):
        raise AssertionError("must not fit insufficient evidence")
    monkeypatch.setattr(ml,"fit_candidates",forbidden)
    result = ml.report(journal.path,raw)
    assert result["status"] == "INSUFFICIENT_SAMPLE_EVIDENCE"
    assert result["comparison"] is None
    assert not result["model_training_performed"]
    assert not result["new_order_authorized"]
    assert result["model_selected"] is None
    assert journal.history() == before
    archive(journal,"later",payload(NOW+3*86400+18000))
    assert ml.report(journal.path,raw) == result
    digest = result.pop("report_sha256")
    assert digest == scenario.sha(result)


def test_cli_exclusive_output(tmp_path,monkeypatch):
    journal = Journal(tmp_path/"memory.sqlite")
    journal.initialize({"agent_id":"test"},NOW-100)
    req = tmp_path/"request.json"
    req.write_bytes(scenario.encoded(setup(journal)))
    out = tmp_path/"benchmark.json"
    monkeypatch.setattr("sys.argv",["benchmark","--db",str(journal.path),"--request",str(req),"--output",str(out)])
    ml.main()
    before = out.read_bytes()
    with pytest.raises(SystemExit) as err:
        ml.main()
    assert err.value.code == 2
    assert out.read_bytes() == before

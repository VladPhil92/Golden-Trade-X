"""Nested walk-forward regression tests using explicitly synthetic data."""
import copy

import pytest

from scripts import agent_advanced_feature_engineering as eng
from scripts import agent_walk_forward as wf
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from tests.test_agent_semantic_memory import NOW, archive, payload
from tests.test_agent_probabilistic_intelligence import SOURCE, pin


def sample(count,start,prefix):
    rows = []
    for i in range(count):
        t = start+i*7200
        rid = f"{prefix}-{i}"
        values = dict.fromkeys((*eng.NUMERIC,*eng.CATEGORICAL))
        values[eng.NUMERIC[0]] = float(i%4)
        values["momentum_direction"] = ("UP","DOWN","FLAT","UP")[i%4]
        values["timeframe_alignment"] = "ALIGNED_UP"
        rows.append({"row_id":rid,"decision_at":t,"horizon_start":t+100,"horizon_end":t+3600,"available_at":t+3700,
                     "label":wf.ml.CLASSES[i%4],"volatility_expansion":bool(i%2),
                     "raw":{"row_id":rid,"features":values}})
    return rows


def windows():
    a = sample(200,NOW,"train")
    first = a[-1]["available_at"]
    b = sample(100,first+86400,"inner")
    second = b[-1]["available_at"]
    c = sample(100,second+86400,"outer")
    third = c[-1]["available_at"]
    return a,a+b,a+b+c,(first,second,third)


def test_nested_fit_and_outer_label_isolation(monkeypatch):
    a,b,c,times = windows()
    original = wf.prepare_fit
    calls = []
    def counted(rows):
        calls.append(scenario.sha(rows))
        return original(rows)
    monkeypatch.setattr(wf,"prepare_fit",counted)
    result = wf.fold(a,b,c,times)
    assert calls == [scenario.sha(a),scenario.sha(b)]
    assert result["status"] == "HISTORICAL_OUTER_FOLD_SCORED"
    assert set(result["inner_search"]) == set(wf.CANDIDATES)
    assert set(result["outer_metrics"]) == set(wf.POLICIES)
    assert result["selected_inner_candidate"] == min(wf.CANDIDATES,key=lambda k:(result["inner_search"][k]["objective"],k))
    changed = copy.deepcopy(c)
    for row in changed[len(b):]:
        row["label"] = wf.ml.CLASSES[(wf.ml.CLASSES.index(row["label"])+1)%4]
        row["volatility_expansion"] = not row["volatility_expansion"]
    later = wf.fold(a,b,changed,times)
    assert later["selected_inner_candidate"] == result["selected_inner_candidate"]
    assert later["inner_search"] == result["inner_search"]
    assert later["expanded_preprocessor_sha256"] == result["expanded_preprocessor_sha256"]
    assert [r["probabilities"] for r in later["outer_predictions"]] == [r["probabilities"] for r in result["outer_predictions"]]
    assert later["outer_metrics"] != result["outer_metrics"]


def test_fold_insufficiency_does_not_fit(monkeypatch):
    a,b,c,times = windows()
    def forbidden(*args):
        raise AssertionError("insufficient fold must not fit")
    monkeypatch.setattr(wf,"prepare_fit",forbidden)
    result = wf.fold(a,b,c[:-50],times)
    assert result["status"] == "INSUFFICIENT_FOLD_EVIDENCE"
    assert result["inner_search"] is None
    assert result["outer_predictions"] is None


def test_late_labels_and_overlaps_rejected():
    a,b,c,times = windows()
    bad = copy.deepcopy(a)
    bad[-1]["available_at"] = times[0]+1
    with pytest.raises(ValueError,match="label unavailable"):
        wf.fold(bad,b,c,times)
    bad = copy.deepcopy(a)
    bad[0]["horizon_end"] = bad[1]["horizon_start"]+1
    bad[0]["available_at"] = bad[0]["horizon_end"]
    with pytest.raises(ValueError,match="overlapping"):
        wf.fold(bad,b,c,times)


def test_revised_training_rejected():
    a,b,c,times = windows()
    bad = copy.deepcopy(b)
    bad[0]["label"] = wf.ml.CLASSES[1]
    with pytest.raises(ValueError,match="revised"):
        wf.fold(a,bad,c,times)


def test_pooled_metrics_and_duplicate_outer_rejected():
    rows = []
    for i,k in enumerate(wf.ml.CLASSES):
        rows.append({"row_id":str(i),"decision_at":NOW+i*7200,"label":k,
                     "volatility_expansion":bool(i%2),
                     "probabilities":{n:{"primary":dict.fromkeys(wf.ml.CLASSES,.25),"expansion":.5} for n in wf.POLICIES}})
    folds = [{"outer_predictions":rows[:2]},{"outer_predictions":rows[2:]},{"outer_predictions":None}]
    result = wf.aggregate(folds)
    assert result["count"] == 4 and result["scored_fold_count"] == 2
    assert result["metrics"]["NESTED_SELECTED"]["multiclass_brier"] == pytest.approx(.75)
    with pytest.raises(ValueError,match="reuse"):
        wf.aggregate(folds+folds[:1])


def test_pinned_pipeline_insufficient_and_exclusive_output(tmp_path,monkeypatch):
    j = Journal(tmp_path/"memory.sqlite")
    j.initialize({"agent_id":"test"},NOW-100)
    pins = []
    for i in range(4):
        archive(j,f"archive-{i}",payload(NOW+i*2*86400))
        pins.append(pin(j))
    req = {"schema":1,"source":SOURCE,"checkpoints":pins}
    raw = scenario.encoded(req)
    before = j.history()
    result = wf.report(j.path,raw)
    assert result["status"] == "INSUFFICIENT_FOLD_EVIDENCE"
    assert len(result["folds"]) == 2 and result["pooled_outer"] is None
    assert not result["model_training_performed"]
    assert not result["new_order_authorized"]
    assert j.history() == before
    archive(j,"later",payload(NOW+8*86400))
    assert wf.report(j.path,raw) == result
    path = tmp_path/"request.json"
    path.write_bytes(raw)
    out = tmp_path/"walk-forward.json"
    monkeypatch.setattr("sys.argv",["walk-forward","--db",str(j.path),"--request",str(path),"--output",str(out)])
    wf.main()
    saved = out.read_bytes()
    with pytest.raises(SystemExit) as exc:
        wf.main()
    assert exc.value.code == 2 and out.read_bytes() == saved
    with pytest.raises(ValueError,match="four to seven"):
        wf.request(scenario.encoded(dict(req,checkpoints=pins[:3])))
    with pytest.raises(ValueError,match="strictly increasing"):
        wf.request(scenario.encoded(dict(req,checkpoints=list(reversed(pins)))))

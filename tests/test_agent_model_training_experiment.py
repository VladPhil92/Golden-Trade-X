"""Three-window model experiment regression tests with synthetic evidence."""
import copy

import pytest

from scripts import agent_model_training_experiment as exp
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from tests.test_agent_backup_integrity import CONFIG
from tests.test_agent_capture_evidence_preservation import req
from tests.test_agent_historical_training_dataset import setup
from tests.test_agent_ml_benchmark import sample
from tests.test_agent_probabilistic_intelligence import SOURCE, pin
from tests.test_agent_semantic_memory import NOW, archive, payload


def rows():
    return (sample(200,NOW,"train"),sample(100,NOW+200*7200+86400,"validation"),
            sample(100,NOW+300*7200+2*86400,"final"))


def test_actual_fits_and_final_label_isolation(monkeypatch):
    train,val,final=rows()
    before=copy.deepcopy((train,val,final))
    original=exp.ml.fit_candidates
    calls=[]
    def counted(r):
        calls.append(scenario.sha(r))
        return original(r)
    monkeypatch.setattr(exp.ml,"fit_candidates",counted)
    result=exp.compare(train,val,final)
    assert calls==[scenario.sha(train)]
    selection=result["selection"]
    assert set(selection["objective_by_model"])==set(exp.ml.MODELS)
    chosen=selection["candidate"]
    assert chosen==min(exp.ml.MODELS,key=lambda k:(selection["objective_by_model"][k],exp.ml.MODELS.index(k)))
    assert set(result["final_metrics"])==set((*exp.REFERENCES,chosen))
    assert len(result["final_predictions"])==100
    assert (train,val,final)==before
    for row in final:
        row["label"]=exp.ml.CLASSES[(exp.ml.CLASSES.index(row["label"])+1)%4]
        row["volatility_expansion"]=not row["volatility_expansion"]
    altered=exp.compare(train,val,final)
    assert altered["selection"]==selection
    assert altered["final_predictions"]==result["final_predictions"]
    assert altered["final_metrics"]!=result["final_metrics"]


def test_overlap_and_temporal_boundary_rejected():
    train,val,final=rows()
    final[0]["row_id"]=train[0]["row_id"]
    with pytest.raises(ValueError,match="origin reuse"):
        exp.compare(train,val,final)
    train,val,final=rows()
    final[0]["decision_at"]=val[-1]["decision_at"]+1
    with pytest.raises(ValueError,match="chronological"):
        exp.compare(train,val,final)


def test_insufficient_samples_do_not_fit(monkeypatch):
    def forbidden(*args):
        raise AssertionError("unexpected fit")
    monkeypatch.setattr(exp.ml,"fit_candidates",forbidden)
    train,val,final=rows()
    with pytest.raises(ValueError,match="sample floor"):
        exp.compare(train,val,final[:50])


def make_experiment_evidence(tmp_path):
    j=Journal(tmp_path/"source.sqlite")
    j.initialize(CONFIG,NOW-100)
    request=setup(j)
    archive(j,"e",payload(NOW+3*86400+18000))
    archive(j,"f",payload(NOW+3*86400+22500))
    request["monitor_checkpoint"]=pin(j)
    folder=tmp_path/"evidence"
    _,sha=preserve.create(j.path,folder,req(SOURCE),NOW+4*86400)
    return folder,sha,request


@pytest.fixture
def evidence(tmp_path):
    return make_experiment_evidence(tmp_path)


def test_preserved_insufficient_experiment(evidence,monkeypatch):
    folder,sha,request=evidence
    raw=scenario.encoded(request)
    before={p.name:p.read_bytes() for p in folder.iterdir()}
    def forbidden(*args):
        raise AssertionError("unexpected fit")
    monkeypatch.setattr(exp.ml,"fit_candidates",forbidden)
    result=exp.report(folder,sha,raw,preserve.digest(raw))
    assert result["status"]=="INSUFFICIENT_THREE_WINDOW_EVIDENCE"
    assert result["comparison"] is None
    assert not result["model_training_performed"]
    assert not result["new_order_authorized"]
    assert result["model_selected"] is None
    assert before=={p.name:p.read_bytes() for p in folder.iterdir()}
    assert exp.report(folder,sha,raw,preserve.digest(raw))==result
    assert result.pop("report_sha256")==scenario.sha(result)


def test_request_digest_and_third_checkpoint(evidence):
    folder,sha,request=evidence
    raw=scenario.encoded(request)
    with pytest.raises(ValueError,match="request digest"):
        exp.report(folder,sha,raw,"0"*64)
    raw=scenario.encoded(dict(request,monitor_checkpoint=None))
    with pytest.raises(ValueError,match="third checkpoint"):
        exp.report(folder,sha,raw,preserve.digest(raw))
    raw=scenario.encoded(dict(request,source=dict(SOURCE,server="OTHER")))
    with pytest.raises(ValueError,match="source mismatch"):
        exp.report(folder,sha,raw,preserve.digest(raw))


def test_cli_exclusive(evidence,tmp_path,monkeypatch):
    folder,sha,request=evidence
    raw=scenario.encoded(request)
    path=tmp_path/"request.json"
    path.write_bytes(raw)
    out=tmp_path/"experiment.json"
    monkeypatch.setattr("sys.argv",["experiment","--bundle",str(folder),
                      "--expected-manifest-sha256",sha,"--dataset-request",str(path),
                      "--expected-request-sha256",preserve.digest(raw),"--output",str(out)])
    exp.main()
    saved=out.read_bytes()
    with pytest.raises(SystemExit) as err:
        exp.main()
    assert err.value.code==2 and out.read_bytes()==saved

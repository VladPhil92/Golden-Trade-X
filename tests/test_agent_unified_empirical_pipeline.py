"""Unified pipeline tests using preserved synthetic journals only."""
import json

import pytest

from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_historical_training_dataset as dataset
from scripts import agent_advanced_feature_engineering as eng
from scripts import agent_ml_benchmark as ml
from scripts import agent_unified_empirical_pipeline as pipe
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from scripts.agent_perception import build_world
from tests.test_agent_backup_integrity import CONFIG
from tests.test_agent_historical_training_dataset import setup
from tests.test_agent_probabilistic_intelligence import SOURCE, pin
from tests.test_agent_semantic_memory import NOW, archive, payload
from tests.test_agent_capture_evidence_preservation import req


@pytest.fixture
def journal(tmp_path):
    j=Journal(tmp_path/"source.sqlite")
    j.initialize(CONFIG,NOW-100)
    return j


def bundle(j,tmp_path):
    folder=tmp_path/"evidence"
    _,sha=preserve.create(j.path,folder,req(SOURCE),NOW+100)
    return folder,sha


def test_verified_pilot_without_experiment_requests(journal,tmp_path):
    archive(journal,"a",payload(NOW))
    folder,sha=bundle(journal,tmp_path)
    before={p.name:p.read_bytes() for p in folder.iterdir()}
    dest=tmp_path/"research"
    result,digest=pipe.create(folder,sha,dest)
    assert result["status"]=="PIPELINE_RESEARCH_ONLY"
    assert set(p.name for p in dest.iterdir())=={pipe.AUDIT,pipe.READINESS,pipe.MANIFEST}
    assert all(v["status"]=="NOT_PROVIDED" for v in result["stages"].values())
    assert result["assessment_sections"]["predictive"]["status"]=="NOT_PROVIDED"
    assert pipe.verify(dest,digest)==result
    assert {p.name:p.read_bytes() for p in folder.iterdir()}==before
    assert not result["new_order_authorized"]
    assert not result["same_policy_end_to_end_verified"]


def test_shared_stages_match_original_reports(journal,tmp_path,monkeypatch):
    request=setup(journal)
    raw=scenario.encoded(request)
    folder,sha=bundle(journal,tmp_path)
    expected=[dataset.report(journal.path,raw),eng.report(journal.path,raw),ml.report(journal.path,raw)]
    calls=[]
    original=dataset.build
    def counted(*args):
        calls.append(1)
        return original(*args)
    monkeypatch.setattr(dataset,"build",counted)
    result,artifacts=pipe.build(folder,sha,dataset_raw=raw)
    assert calls==[1]
    for name,report in zip((pipe.DATASET,pipe.FEATURES,pipe.BENCHMARK),expected,strict=True):
        assert artifacts[name]==preserve.encoded(report)
    assert result["stages"]["benchmark"]["status"]=="INSUFFICIENT_SAMPLE_EVIDENCE"
    assert not json.loads(artifacts[pipe.BENCHMARK])["model_training_performed"]
    assert result["input_hashes"]["dataset_request"]==preserve.digest(raw)


def test_walk_forward_scopes_from_same_anchor(journal,tmp_path):
    pins=[]
    for i in range(4):
        archive(journal,f"archive-{i}",payload(NOW+i*2*86400))
        pins.append(pin(journal))
    folder,sha=bundle(journal,tmp_path)
    raw=scenario.encoded({"schema":1,"source":SOURCE,"checkpoints":pins})
    result,artifacts=pipe.build(folder,sha,walk_raw=raw)
    assert result["assessment_sections"]["predictive"]["status"]=="INSUFFICIENT_FOLD_EVIDENCE"
    assert result["assessment_sections"]["statistical"]["status"]=="INSUFFICIENT_PRIMARY_BLOCK_EVIDENCE"
    assessment=json.loads(artifacts[pipe.READINESS])
    assert assessment["anchor"]["checkpoint"]==result["checkpoint"]


def test_source_and_future_checkpoint_rejected(journal,tmp_path):
    request=setup(journal)
    folder,sha=bundle(journal,tmp_path)
    with pytest.raises(ValueError,match="source mismatch"):
        pipe.build(folder,sha,dataset_raw=scenario.encoded(dict(request,source=dict(SOURCE,server="OTHER"))))
    archive(journal,"later",payload(NOW+5*86400))
    with pytest.raises(ValueError):
        pipe.build(folder,sha,dataset_raw=scenario.encoded(dict(request,monitor_checkpoint=pin(journal))))


def test_conflicting_anchor_blocks_experiment(journal,tmp_path):
    archive(journal,"a",payload(NOW))
    train=pin(journal)
    bad=payload(NOW+900)
    bad["perception"]["series"][0]["bars"][-2]["tick_volume"]+=1
    bad["original_report"]=build_world(bad["perception"],NOW+900)
    bad["capture_manifest"]["bundle_sha256"]=bad["original_report"]["input_sha256"]
    archive(journal,"bad",bad)
    archive(journal,"later",payload(NOW+2*86400))
    folder,sha=bundle(journal,tmp_path)
    raw=scenario.encoded({"schema":1,"source":SOURCE,"training_checkpoint":train,
                          "evaluation_checkpoint":pin(journal),"monitor_checkpoint":None})
    result,artifacts=pipe.build(folder,sha,dataset_raw=raw)
    assert result["preservation_status"]=="PRESERVED_REVIEW_REQUIRED"
    assert all(v["status"]=="BLOCKED_BY_ANCHOR_AUDIT" for v in result["stages"].values())
    assert pipe.DATASET not in artifacts


def test_tampered_inputs_and_output_never_accepted(journal,tmp_path):
    archive(journal,"a",payload(NOW))
    folder,sha=bundle(journal,tmp_path)
    dest=tmp_path/"research"
    _,digest=pipe.create(folder,sha,dest)
    with pytest.raises(FileExistsError):
        pipe.create(folder,sha,dest)
    with pytest.raises(ValueError,match="outside preserved evidence"):
        pipe.create(folder,sha,folder/"research")
    file=dest/pipe.AUDIT
    file.write_bytes(file.read_bytes()+b" ")
    with pytest.raises(ValueError,match="artifact digest mismatch"):
        pipe.verify(dest,digest)
    (folder/preserve.AUDIT).write_bytes(b"{}")
    with pytest.raises(ValueError,match="does not reproduce"):
        pipe.create(folder,sha,tmp_path/"rejected")
    assert not (tmp_path/"rejected").exists()


def test_incomplete_groups_and_cli(journal,tmp_path,monkeypatch):
    archive(journal,"a",payload(NOW))
    folder,sha=bundle(journal,tmp_path)
    with pytest.raises(ValueError,match="incomplete research input"):
        pipe.build(folder,sha,capital_inputs=(b"{}",))
    dest=tmp_path/"research"
    monkeypatch.setattr("sys.argv",["pipeline","create","--bundle",str(folder),
                        "--expected-manifest-sha256",sha,"--destination",str(dest)])
    pipe.main()
    digest=preserve.digest((dest/pipe.MANIFEST).read_bytes())
    monkeypatch.setattr("sys.argv",["pipeline","verify","--directory",str(dest),
                        "--expected-manifest-sha256",digest])
    pipe.main()

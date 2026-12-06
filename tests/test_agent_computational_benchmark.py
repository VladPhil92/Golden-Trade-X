"""Computational benchmark tests using only synthetic research inputs."""
import tracemalloc

import pytest

from scripts import agent_computational_benchmark as perf
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from scripts.agent_perception import build_world
from tests.test_agent_backup_integrity import CONFIG
from tests.test_agent_capture_evidence_preservation import req
from tests.test_agent_historical_training_dataset import setup
from tests.test_agent_probabilistic_intelligence import SOURCE, pin
from tests.test_agent_semantic_memory import NOW, archive, payload
from tests.test_agent_strategy_ensemble import dataset


def test_replay_measured_and_exact_equivalence():
    result=perf.report(replay_inputs=dataset()[:4],repeats=2,memory=True)
    replay=result["replay"]
    assert replay["reference_equivalence_checked"]
    assert replay["source_type"]=="synthetic"
    assert replay["workload"]["unique_replay_calls"]<replay["workload"]["observations"]
    assert replay["median_wall_speed_ratio_reference_over_indexed"]>0
    for item in replay["measurements"].values():
        assert len(item["timed_trials"])==2
        assert item["wall_ns"]["min"]>0
        assert item["process_cpu_ns"]["min"]>=0
        assert item["traced_python_peak_bytes"]>0
    assert not tracemalloc.is_tracing()
    assert not result["native_memory_measured"]
    assert not result["new_order_authorized"]
    digest=result.pop("report_sha256")
    assert digest==scenario.sha(result)


def test_aggregate_work_and_provenance_rejected(monkeypatch):
    inputs=dataset()[:4]
    with pytest.raises(ValueError,match="provenance digest mismatch"):
        perf.report(replay_inputs=(inputs[0],inputs[1]+b" ",*inputs[2:]))
    monkeypatch.setattr(perf,"MAX_REPLAY_WORK",1)
    with pytest.raises(ValueError,match="aggregate benchmark"):
        perf.report(replay_inputs=inputs)


def test_nonreproducible_and_unequal_results_rejected(monkeypatch):
    store={}
    perf.record(store,"test",{"status":"first"},{"wall_ns":1,"process_cpu_ns":1})
    with pytest.raises(ValueError,match="nonreproducible"):
        perf.record(store,"test",{"status":"changed"},{"wall_ns":1,"process_cpu_ns":1})
    original=perf.indexed.report
    def altered(*args):
        result=original(*args)
        result["reference_report"]["outcomes"][0]["status"]="ALTERED"
        return result
    monkeypatch.setattr(perf.indexed,"report",altered)
    with pytest.raises(ValueError,match="differs from reference"):
        perf.report(replay_inputs=dataset()[:4])


def test_research_stages_preserve_original_and_no_fake_training(tmp_path):
    journal=Journal(tmp_path/"source.sqlite")
    journal.initialize(CONFIG,NOW-100)
    request=setup(journal)
    bundle=tmp_path/"evidence"
    _,sha=preserve.create(journal.path,bundle,req(SOURCE),NOW+100)
    before={p.name:p.read_bytes() for p in bundle.iterdir()}
    result=perf.report(bundle=bundle,expected=sha,dataset_raw=scenario.encoded(request),repeats=2)
    research=result["research"]
    assert research["status"]=="INSUFFICIENT_SAMPLE_EVIDENCE"
    assert not research["model_training_performed"]
    assert research["workload"]["matrix_columns"] is None
    assert set(research["measurements"])=={"preservation_verify","dataset","features","ml_benchmark"}
    assert all(len(v["timed_trials"])==2 for v in research["measurements"].values())
    assert all(v["traced_python_peak_bytes"] is None for v in research["measurements"].values())
    assert before=={p.name:p.read_bytes() for p in bundle.iterdir()}


def test_conflicting_anchor_blocks_stages(tmp_path):
    journal=Journal(tmp_path/"source.sqlite")
    journal.initialize(CONFIG,NOW-100)
    archive(journal,"a",payload(NOW))
    train=pin(journal)
    bad=payload(NOW+900)
    bad["perception"]["series"][0]["bars"][-2]["tick_volume"]+=1
    bad["original_report"]=build_world(bad["perception"],NOW+900)
    bad["capture_manifest"]["bundle_sha256"]=bad["original_report"]["input_sha256"]
    archive(journal,"bad",bad)
    archive(journal,"later",payload(NOW+2*86400))
    bundle=tmp_path/"evidence"
    _,sha=preserve.create(journal.path,bundle,req(SOURCE),NOW+100)
    raw=scenario.encoded({"schema":1,"source":SOURCE,"training_checkpoint":train,
                          "evaluation_checkpoint":pin(journal),"monitor_checkpoint":None})
    result=perf.report(bundle=bundle,expected=sha,dataset_raw=raw,repeats=2,memory=True)["research"]
    assert result["status"]=="BLOCKED_BY_ANCHOR_AUDIT"
    assert set(result["measurements"])=={"preservation_verify"}
    assert len(result["measurements"]["preservation_verify"]["timed_trials"])==2
    assert result["measurements"]["preservation_verify"]["traced_python_peak_bytes"]>0


def test_configuration_and_trace_cleanup():
    with pytest.raises(ValueError,match="at least one"):
        perf.report()
    with pytest.raises(ValueError,match="complete preservation"):
        perf.report(bundle="missing")
    with pytest.raises(ValueError,match="configuration"):
        perf.report(replay_inputs=dataset()[:4],repeats=4)
    def fail():
        raise ValueError("test")
    with pytest.raises(ValueError,match="test"):
        perf.measure(fail,True)
    assert not tracemalloc.is_tracing()


def test_cli_exclusive_output(tmp_path,monkeypatch):
    args=[]
    for name,raw in zip(perf.REPLAY_NAMES,dataset()[:4],strict=True):
        path=tmp_path/name
        path.write_bytes(raw)
        args.extend(["--"+name,str(path)])
    out=tmp_path/"perf.json"
    monkeypatch.setattr("sys.argv",["perf",*args,"--output",str(out)])
    perf.main()
    saved=out.read_bytes()
    with pytest.raises(SystemExit) as err:
        perf.main()
    assert err.value.code==2 and out.read_bytes()==saved

"""Research worker guard regressions; all evidence is synthetic."""
import subprocess

import pytest

from scripts import agent_research_worker_guard as guard
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_unified_empirical_pipeline as pipeline
from scripts.agent_memory import Journal
from tests.test_agent_backup_integrity import CONFIG
from tests.test_agent_capture_evidence_preservation import req
from tests.test_agent_probabilistic_intelligence import SOURCE
from tests.test_agent_semantic_memory import NOW, archive, payload


@pytest.fixture
def evidence(tmp_path):
    journal=Journal(tmp_path/"source.sqlite")
    journal.initialize(CONFIG,NOW-100)
    archive(journal,"a",payload(NOW))
    folder=tmp_path/"evidence"
    _,sha=preserve.create(journal.path,folder,req(SOURCE),NOW+1)
    return folder,sha


def test_real_worker_and_verified_publication(evidence,tmp_path):
    folder,sha=evidence
    before={p.name:p.read_bytes() for p in folder.iterdir()}
    destination=tmp_path/"attempt"
    result,digest=guard.run(folder,sha,destination,timeout=120)
    assert result["status"]=="VERIFIED_RESEARCH_OUTPUT"
    assert result["worker_exit_code"]==0
    assert result["worker_elapsed_ns"]>0
    assert not result["new_order_authorized"]
    assert not result["os_security_sandbox_enforced"]
    assert guard.verify(destination,digest)==result
    assert before=={p.name:p.read_bytes() for p in folder.iterdir()}
    assert set(p.name for p in destination.iterdir())=={guard.REPORT,guard.RESULTS}
    with pytest.raises(FileExistsError):
        guard.run(folder,sha,destination)
    artifact=destination/guard.RESULTS/pipeline.AUDIT
    artifact.write_bytes(artifact.read_bytes()+b" ")
    with pytest.raises(ValueError,match="artifact digest mismatch"):
        guard.verify(destination,digest)


def test_timeout_does_not_publish_or_retry(evidence,tmp_path,monkeypatch):
    folder,sha=evidence
    calls=[]
    def expire(args,**kwargs):
        calls.append(kwargs)
        raise subprocess.TimeoutExpired(args,kwargs["timeout"])
    monkeypatch.setattr(guard.subprocess,"run",expire)
    dest=tmp_path/"timeout"
    result,digest=guard.run(folder,sha,dest,timeout=1)
    assert result["status"]=="WORKER_TIMEOUT"
    assert result["pipeline_manifest_sha256"] is None
    assert len(calls)==1 and calls[0]["timeout"]==1
    assert calls[0]["shell"] is False
    assert set(p.name for p in dest.iterdir())=={guard.REPORT}
    with pytest.raises(ValueError,match="did not publish"):
        guard.verify(dest,digest)


def test_nonzero_and_missing_output_fail_closed(evidence,tmp_path,monkeypatch):
    folder,sha=evidence
    monkeypatch.setattr(guard.subprocess,"run",lambda *a,**k:subprocess.CompletedProcess(a,2))
    result,_=guard.run(folder,sha,tmp_path/"failed")
    assert result["status"]=="WORKER_FAILED" and result["worker_exit_code"]==2
    monkeypatch.setattr(guard.subprocess,"run",lambda *a,**k:subprocess.CompletedProcess(a,0))
    result,_=guard.run(folder,sha,tmp_path/"missing")
    assert result["status"]=="OUTPUT_REJECTED"
    assert not (tmp_path/"missing"/guard.RESULTS).exists()


def test_tampered_evidence_blocks_before_worker(evidence,tmp_path,monkeypatch):
    folder,sha=evidence
    (folder/preserve.AUDIT).write_bytes(b"{}")
    def forbidden(*args,**kwargs):
        raise AssertionError("worker must not start")
    monkeypatch.setattr(guard.subprocess,"run",forbidden)
    dest=tmp_path/"blocked"
    result,_=guard.run(folder,sha,dest)
    assert result["status"]=="BLOCKED_INPUT"
    assert result["worker_elapsed_ns"] is None
    assert not result["worker_process_isolation"]
    assert not (dest/guard.RESULTS).exists()


def test_fixed_command_environment_and_preflight(evidence,tmp_path,monkeypatch):
    folder,sha=evidence
    monkeypatch.setenv("GTX_TEST_SENSITIVE_ENV","synthetic")
    env=guard.worker_env(tmp_path)
    assert "GTX_TEST_SENSITIVE_ENV" not in env
    assert "PYTHONPATH" not in env
    assert env["OMP_NUM_THREADS"]=="1"
    args=guard.command(folder,sha,tmp_path/"out",{})
    assert args[1:4]==["-I","-B","-c"]
    with pytest.raises(ValueError,match="timeout"):
        guard.run(folder,sha,tmp_path/"bad",timeout=0)
    with pytest.raises(ValueError,match="outside preserved"):
        guard.run(folder,sha,folder/"nested")
    monkeypatch.setattr(guard,"MIN_FREE",10**30)
    with pytest.raises(ValueError,match="disk headroom"):
        guard.run(folder,sha,tmp_path/"low")
    assert not (tmp_path/"low").exists()


def test_cli_failure_and_no_overwrite(evidence,tmp_path,monkeypatch):
    folder,sha=evidence
    dest=tmp_path/"failed"
    monkeypatch.setattr(guard.subprocess,"run",lambda *a,**k:subprocess.CompletedProcess(a,1))
    monkeypatch.setattr("sys.argv",["guard","run","--bundle",str(folder),"--expected-manifest-sha256",sha,
                                   "--destination",str(dest)])
    with pytest.raises(SystemExit) as error:
        guard.main()
    assert error.value.code==2
    before=(dest/guard.REPORT).read_bytes()
    with pytest.raises(SystemExit) as error:
        guard.main()
    assert error.value.code==2 and (dest/guard.REPORT).read_bytes()==before

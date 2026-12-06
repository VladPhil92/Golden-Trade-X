"""Institutional research assessment regressions; synthetic evidence only."""
import copy

import pytest

from scripts import agent_institutional_readiness as ready
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from scripts.agent_perception import build_world
from tests.test_agent_probabilistic_intelligence import SOURCE, pin
from tests.test_agent_semantic_memory import NOW, archive, payload
from tests.test_agent_execution_intelligence import request as execution_request


@pytest.fixture
def journal(tmp_path):
    j = Journal(tmp_path/"memory.sqlite")
    j.initialize({"agent_id":"test"},NOW-100)
    return j


def audit_request(j):
    return scenario.encoded({"schema":1,"source":SOURCE,"checkpoint":pin(j),"legacy_schedule":None})


def test_inventory_only_never_approves():
    result = ready.build()
    assert result["status"]=="RESEARCH_ONLY_NOT_READY_FOR_EXECUTION"
    assert result["anchor"] is None
    assert result["sections"]["technical"]["details"]["registered_modules"]>=74
    assert all(v["status"]=="NOT_PROVIDED" for k,v in result["sections"].items() if k!="technical")
    assert all(result[k] is False for k in ready.DENIED)
    assert len(result["outstanding_independent_requirements"])==8
    assert result["actual_account_pnl"] is None
    digest = result.pop("report_sha256")
    assert digest==scenario.sha(result)


def test_anchor_shared_predictive_and_synthetic_scopes(journal):
    pins = []
    for i in range(4):
        archive(journal,f"a{i}",payload(NOW+i*2*86400))
        pins.append(pin(journal))
    raw = audit_request(journal)
    walk = scenario.encoded({"schema":1,"source":SOURCE,"checkpoints":pins})
    before = journal.history()
    result = ready.build(journal.path,audit_raw=raw,walk_raw=walk,
                         execution_raw=scenario.encoded(execution_request()))
    sections = result["sections"]
    assert sections["data"]["details"]["unique_m15_observations"]==4
    assert sections["predictive"]["status"]=="INSUFFICIENT_FOLD_EVIDENCE"
    assert sections["statistical"]["status"]=="INSUFFICIENT_PRIMARY_BLOCK_EVIDENCE"
    assert sections["statistical"]["details"]["walk_forward_report_sha256"]==sections["predictive"]["report_sha256"]
    assert sections["execution"]["status"]=="SYNTHETIC_DRILLS_COMPLETE"
    assert not result["same_policy_end_to_end_verified"]
    assert journal.history()==before
    archive(journal,"later",payload(NOW+8*86400))
    assert ready.build(journal.path,audit_raw=raw,walk_raw=walk,
                       execution_raw=scenario.encoded(execution_request()))==result


def test_conflicting_anchor_blocks_requested_downstream(journal):
    archive(journal,"a",payload(NOW))
    bad = payload(NOW+900)
    bad["perception"]["series"][0]["bars"][-2]["tick_volume"] += 1
    bad["original_report"] = build_world(bad["perception"],NOW+900)
    bad["capture_manifest"]["bundle_sha256"] = bad["original_report"]["input_sha256"]
    archive(journal,"b",bad)
    result = ready.build(journal.path,audit_raw=audit_request(journal),walk_raw=b"{}")
    assert result["sections"]["data"]["status"]=="EVIDENCE_REVIEW_REQUIRED"
    assert result["sections"]["predictive"]["status"]=="BLOCKED_BY_ANCHOR_AUDIT"
    assert result["sections"]["statistical"]["status"]=="BLOCKED_BY_ANCHOR_AUDIT"


def test_source_and_checkpoint_mismatch(journal):
    archive(journal,"a",payload(NOW))
    p = pin(journal)
    with pytest.raises(ValueError,match="source mismatch"):
        ready.bound_prefix(journal.history(),p,dict(SOURCE,server="OTHER"),SOURCE)
    before = journal.history()
    archive(journal,"b",payload(NOW+4500))
    with pytest.raises(ValueError):
        ready.bound_prefix(before,pin(journal),SOURCE,SOURCE)


def test_digest_and_authority_validation():
    report = {"new_order_authorized":False,"profitability_verified":False,"status":"TEST"}
    report["report_sha256"] = scenario.sha(report)
    assert ready.bind(report)==report["report_sha256"]
    changed = dict(report,status="ALTERED")
    with pytest.raises(ValueError,match="digest mismatch"):
        ready.bind(changed)
    changed = copy.deepcopy(report)
    changed["new_order_authorized"] = True
    with pytest.raises(ValueError,match="unexpected component authority"):
        ready.bind(changed)


def test_incomplete_groups_rejected(journal):
    with pytest.raises(ValueError,match="audit anchor"):
        ready.build(walk_raw=b"{}")
    with pytest.raises(ValueError,match="supplied together"):
        ready.build(journal.path)
    with pytest.raises(ValueError,match="capital input group"):
        ready.build(journal.path,audit_raw=audit_request(journal),capital_inputs=(b"{}",))
    with pytest.raises(ValueError,match="forward input group"):
        ready.build(journal.path,audit_raw=audit_request(journal),registration_sha256="a"*64)


def test_exclusive_output(tmp_path,monkeypatch):
    out = tmp_path/"readiness.json"
    monkeypatch.setattr("sys.argv",["readiness","--output",str(out)])
    ready.main()
    before = out.read_bytes()
    with pytest.raises(SystemExit) as err:
        ready.main()
    assert err.value.code==2 and out.read_bytes()==before


def test_economic_and_forward_groups_recompute_insufficient(journal):
    from scripts import agent_prospective_demo_validation as forward
    from tests.test_agent_capital_efficiency_validation import config
    from tests.test_agent_strategy_ensemble import dataset
    from tests.test_agent_strategy_selection import plan_for

    source = dict(SOURCE,server="XM-DEMO")
    archive(journal,"a",payload(NOW,server="XM-DEMO"))
    train = pin(journal)
    request = scenario.encoded({"schema":1,"source":source,"declared_source_type":"SYNTHETIC",
                  "training_checkpoint":train,"registration_checkpoint":train,
                  "window_start_utc":NOW+86400,"window_end_utc":NOW+30*86400})
    reg = forward.encoded(forward.registration(journal.history(),request))
    archive(journal,"b",payload(NOW+4500,server="XM-DEMO"))
    archive(journal,"c",payload(NOW+86400+9000,server="XM-DEMO"))
    anchor = scenario.encoded({"schema":1,"source":source,"checkpoint":pin(journal),"legacy_schedule":None})
    plan = scenario.encoded(plan_for(journal,train))
    result = ready.build(journal.path,audit_raw=anchor,
                         capital_inputs=(plan,*dataset()[:4],scenario.encoded(config())),
                         forward_inputs=(request,reg,b"[]",scenario.encoded(pin(journal))),
                         registration_sha256=forward.digest(reg))
    assert result["sections"]["economic"]["status"]=="INSUFFICIENT_ECONOMIC_EVIDENCE"
    assert result["sections"]["economic"]["details"]["cells"]==[]
    assert result["sections"]["prospective"]["status"]=="INCOMPLETE_FORWARD_EVIDENCE"
    assert result["sections"]["prospective"]["details"]["matched_receipts"]==0
    assert not result["new_order_authorized"]

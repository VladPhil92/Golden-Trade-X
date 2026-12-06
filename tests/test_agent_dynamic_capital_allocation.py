"""Synthetic rolling capital allocation and reconstructed matrix regression tests."""
import copy

import pytest

from scripts import agent_dynamic_capital_allocation as alloc
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from tests.test_agent_multi_asset_intelligence import pilot as pilot


def synthetic():
    start=1440000
    end=start+14*86400
    rows=[]
    for i,a in enumerate(range(start,end,900)):
        rows.append({"start_close_utc":a,"end_close_utc":a+900,"available_at_utc":a+910,
                     "log_returns":{"A":((i%5)-2)*.001,"B":((i%7)-3)*.004}})
    matrix={"start_utc":start,"end_utc":end,"as_of_utc":end+120,
            "evidence":{"A":{},"B":{}},"matrix":{"return_ledger":rows,"return_ledger_sha256":scenario.sha(rows)}}
    req={"schema":1,"matrix_report_sha256":"a"*64,"training_cutoff_utc":start+4*86400,
         "minimum_cash_bps":1000,"maximum_asset_bps":6000}
    return matrix,req


def test_capped_weights_and_cash_residue():
    w=alloc.weights({"A":10.,"B":1.},1000,6000)
    assert w["assets"]==pytest.approx({"A":.6,"B":.3})
    assert w["cash"]==pytest.approx(.1)
    w=alloc.weights({"A":10.,"B":1.},1000,3000)
    assert w["assets"]==pytest.approx({"A":.3,"B":.3})
    assert w["cash"]==pytest.approx(.4)
    assert alloc.weights({"A":1.,"B":1.},10000,6000)["cash"]==1.


def test_rolling_comparison_and_constraint_enforcement():
    matrix,req=synthetic()
    result=alloc.compare(matrix,req)
    assert result["status"]=="HISTORICAL_DYNAMIC_ALLOCATION_COMPARISON"
    assert result["matched_outcomes"]==result["scheduled_decisions"]
    assert result["decisions_sha256"]==scenario.sha(result["decisions"])
    d=result["decisions"][0]
    assert d["dynamic"]["assets"]["A"]>d["dynamic"]["assets"]["B"]
    assert d["baseline"]["assets"]==pytest.approx({"A":.45,"B":.45})
    for row in result["decisions"]:
        for k in ("dynamic","baseline"):
            w=row[k]
            assert sum(w["assets"].values())+w["cash"]==pytest.approx(1.)
            assert max(w["assets"].values())<=.6+1e-12
            assert w["cash"]>=.1-1e-12
    assert result["metrics"] is not None


def test_availability_and_future_return_isolation():
    matrix,req=synthetic()
    before=alloc.compare(matrix,req)
    first=before["decisions"][0]
    altered=copy.deepcopy(matrix)
    rows=altered["matrix"]["return_ledger"]
    for row in rows:
        if row["available_at_utc"]>first["decision_cutoff_utc"]:
            row["log_returns"]["A"]*=10
    altered["matrix"]["return_ledger_sha256"]=scenario.sha(rows)
    after=alloc.compare(altered,req)
    assert first==after["decisions"][0]
    assert before["matched_ledger"][0]!=after["matched_ledger"][0]
    assert before["decisions"][-1]!=after["decisions"][-1]
    cutoff=first["decision_cutoff_utc"]
    assert all(r["available_at_utc"]<=cutoff for r in alloc.history_at(rows,cutoff))


def test_missing_outcomes_and_degenerate_history():
    matrix,req=synthetic()
    rows=matrix["matrix"]["return_ledger"]
    start=req["training_cutoff_utc"]+alloc.EMBARGO
    matrix["matrix"]["return_ledger"]=[r for r in rows if r["start_close_utc"]!=start]
    matrix["matrix"]["return_ledger_sha256"]=scenario.sha(matrix["matrix"]["return_ledger"])
    result=alloc.compare(matrix,req)
    assert result["unmatched_outcomes"]==1
    assert result["decisions"][0]["start_close_utc"]==start
    assert result["matched_ledger"][0]["start_close_utc"]==start+900
    h=alloc.history_at(rows,req["training_cutoff_utc"])
    for row in h:
        row["log_returns"]["A"]=0.
    d=alloc.allocate(("A","B"),h,req)
    assert d["status"]=="DEGENERATE_VOLATILITY" and d["dynamic"]["cash"]==1.
    assert alloc.allocate(("A","B"),[],req)["dynamic"]["cash"]==1.


def arguments(pilot):
    raw,digest,bundles=pilot
    model=alloc.multi.report(raw,digest,bundles)
    req={"schema":1,"matrix_report_sha256":model["report_sha256"],
         "training_cutoff_utc":model["start_utc"]+900,"minimum_cash_bps":1000,"maximum_asset_bps":6000}
    data=scenario.encoded(req)
    return raw,digest,bundles,data,preserve.digest(data)


def test_reconstructed_insufficient_matrix_and_digest(pilot):
    args=arguments(pilot)
    result=alloc.report(*args)
    assert result["status"]=="BLOCKED_BY_MULTI_ASSET_MATRIX"
    assert result["comparison"] is None
    assert not result["capital_allocation_authorized"]
    assert not result["new_order_authorized"]
    assert result.pop("report_sha256")==scenario.sha(result)
    req=alloc.request(args[-2],args[-1])
    req["matrix_report_sha256"]="0"*64
    raw=scenario.encoded(req)
    with pytest.raises(ValueError,match="matrix report digest"):
        alloc.report(*args[:3],raw,preserve.digest(raw))
    req["maximum_asset_bps"]=0
    raw=scenario.encoded(req)
    with pytest.raises(ValueError,match="constraints"):
        alloc.request(raw,preserve.digest(raw))


def test_cli_exclusive(pilot,tmp_path,monkeypatch):
    raw,digest,bundles,data,expected=arguments(pilot)
    a,b=tmp_path/"matrix.json",tmp_path/"request.json"
    a.write_bytes(raw)
    b.write_bytes(data)
    out=tmp_path/"allocation.json"
    args=["alloc","--matrix-request",str(a),"--expected-matrix-request-sha256",digest,
          "--request",str(b),"--expected-request-sha256",expected,"--output",str(out)]
    for s,p in bundles.items():
        args.extend(["--asset",s,str(p)])
    monkeypatch.setattr("sys.argv",args)
    alloc.main()
    before=out.read_bytes()
    with pytest.raises(SystemExit) as error:
        alloc.main()
    assert error.value.code==2 and out.read_bytes()==before

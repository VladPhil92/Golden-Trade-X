"""Common-return correlation research, causal risk and preserved evidence tests."""
import copy

import pytest

from scripts import agent_portfolio_correlation_intelligence as corr
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from tests.test_agent_dynamic_capital_allocation import arguments, synthetic
from tests.test_agent_multi_asset_intelligence import pilot as pilot


def paired(sign=1):
    start=1440000
    return [{"start_close_utc":start+i*900,"end_close_utc":start+(i+1)*900,
             "available_at_utc":start+(i+1)*900+10,
             "log_returns":{"A":((i%5)-2)*.001,"B":sign*((i%5)-2)*.002}}
            for i in range(400)]


def test_covariance_perfect_dependence_and_shift():
    a=corr.estimate(paired(),("A","B"))
    b=corr.estimate(paired(-1),("A","B"))
    assert a["status"]=="DESCRIPTIVE_DEPENDENCE_ESTIMATED"
    assert a["covariance"]["A"]["A"]==pytest.approx(2e-6)
    assert a["covariance"]["A"]["B"]==pytest.approx(4e-6)
    assert a["covariance"]["B"]["A"]==a["covariance"]["A"]["B"]
    assert a["correlation"]["A"]["B"]==pytest.approx(1.)
    assert b["correlation"]["A"]["B"]==pytest.approx(-1.)
    assert len(a["high_absolute_correlation_pairs"])==1
    shift=corr.shift(a,b,("A","B"))[0]
    assert shift["delta"]==pytest.approx(-2.)
    assert shift["review_required"]


def test_signed_risk_contribution_and_cash():
    est=corr.estimate(paired(-1),("A","B"))
    weights={"assets":{"A":.6,"B":.2},"cash":.2}
    result=corr.risk(weights,est)
    assert result["status"]=="DESCRIPTIVE_RISK_DECOMPOSITION"
    assert result["portfolio_variance_proxy"]==pytest.approx(8e-8)
    assert result["variance_contributions"]["B"]<0
    assert sum(result["variance_contribution_shares"].values())==pytest.approx(1.)
    assert result["effective_risky_asset_count"]==pytest.approx(1.6)
    assert result["diversification_ratio"]==pytest.approx(5.)
    cancel=corr.risk({"assets":{"A":.4,"B":.2},"cash":.4},est)
    assert cancel["status"]=="NEAR_ZERO_VARIANCE"
    assert cancel["diversification_ratio"] is None
    cash=corr.risk({"assets":{"A":0.,"B":0.},"cash":1.},est)
    assert cash["status"]=="ALL_CASH" and cash["portfolio_variance_proxy"]==0
    assert cash["effective_risky_asset_count"] is None


def test_sample_and_degenerate_gates():
    insufficient=corr.estimate(paired()[:20],("A","B"))
    assert insufficient["correlation"] is None
    rows=paired()
    for row in rows:
        row["log_returns"]["B"]=0.
    degenerate=corr.estimate(rows,("A","B"))
    assert degenerate["status"]=="DEGENERATE_ASSET_VARIANCE"
    assert degenerate["correlation"] is None
    assert corr.risk({"assets":{"A":.4,"B":.4},"cash":.2},degenerate)["portfolio_variance_proxy"] is None
    assert corr.shift(insufficient,degenerate,("A","B")) is None


def test_rolling_history_and_future_isolation():
    matrix,req=synthetic()
    # Trim to a bounded synthetic evaluation; original cutoff still has four days.
    matrix["end_utc"]=matrix["start_utc"]+6*86400
    rows=matrix["matrix"]["return_ledger"]
    rows=[r for r in rows if r["end_close_utc"]<=matrix["end_utc"]]
    matrix["matrix"]["return_ledger"]=rows
    matrix["matrix"]["return_ledger_sha256"]=scenario.sha(rows)
    def allocation(m):
        return {"constraints":req,"comparison":corr.alloc.compare(m,req)}
    original=allocation(matrix)
    result=corr.compare(matrix,original)
    first=result["risk_ledger"][0]
    assert first["dependence_status"]=="DESCRIPTIVE_DEPENDENCE_ESTIMATED"
    assert result["risk_ledger_sha256"]==scenario.sha(result["risk_ledger"])
    altered=copy.deepcopy(matrix)
    for row in altered["matrix"]["return_ledger"]:
        if row["available_at_utc"]>first["decision_cutoff_utc"]:
            row["log_returns"]["A"]*=20
    altered["matrix"]["return_ledger_sha256"]=scenario.sha(altered["matrix"]["return_ledger"])
    after=corr.compare(altered,allocation(altered))
    assert first==after["risk_ledger"][0]
    assert result["risk_ledger"][-1]!=after["risk_ledger"][-1]
    with pytest.raises(ValueError,match="history binding"):
        corr.compare(altered,original)


def test_reconstructed_blocked_evidence_and_digest(pilot):
    args=arguments(pilot)
    original=corr.alloc.report(*args)
    req={"schema":1,"allocation_report_sha256":original["report_sha256"]}
    raw=scenario.encoded(req)
    result=corr.report(*args,raw,preserve.digest(raw))
    assert result["status"]=="BLOCKED_BY_ALLOCATION_EVIDENCE"
    assert result["comparison"] is None
    assert not result["automatic_reweighting_authorized"]
    assert not result["new_order_authorized"]
    assert result.pop("report_sha256")==scenario.sha(result)
    wrong=scenario.encoded(dict(req,allocation_report_sha256="0"*64))
    with pytest.raises(ValueError,match="allocation report digest"):
        corr.report(*args,wrong,preserve.digest(wrong))
    with pytest.raises(ValueError,match="request digest"):
        corr.request(raw,"0"*64)


def test_cli_exclusive(pilot,tmp_path,monkeypatch):
    args=arguments(pilot)
    original=corr.alloc.report(*args)
    raw=scenario.encoded({"schema":1,"allocation_report_sha256":original["report_sha256"]})
    out=tmp_path/"correlation.json"
    cli=["corr","--output",str(out)]
    for name,data,digest in (("matrix-request",args[0],args[1]),("allocation-request",args[3],args[4]),
                             ("request",raw,preserve.digest(raw))):
        path=tmp_path/(name+".json")
        path.write_bytes(data)
        cli.extend(["--"+name,str(path),"--expected-"+name+"-sha256",digest])
    for s,p in args[2].items():
        cli.extend(["--asset",s,str(p)])
    monkeypatch.setattr("sys.argv",cli)
    corr.main()
    before=out.read_bytes()
    with pytest.raises(SystemExit) as error:
        corr.main()
    assert error.value.code==2 and out.read_bytes()==before

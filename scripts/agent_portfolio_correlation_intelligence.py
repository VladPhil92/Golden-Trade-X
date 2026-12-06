"""Retrospective common-return covariance and causal allocation risk diagnostics."""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
from pathlib import Path
from statistics import mean

from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_dynamic_capital_allocation as alloc
from scripts import agent_evidence_gateway as gateway
from scripts import agent_institutional_readiness as ready
from scripts import agent_multi_asset_intelligence as multi
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario

MODEL = "GTX_PORTFOLIO_CORRELATION_RESEARCH_V1"
MAX_OUTPUT = 16*1024**2
POLICY = {"estimator":"COMMON_CASE_POPULATION_LOG_RETURN_COVARIANCE",
          "lookback_seconds":alloc.LOOKBACK,"minimum_returns":alloc.MIN_ROWS,
          "minimum_span_seconds":alloc.MIN_SPAN,"volatility_floor":alloc.VOL_FLOOR,
          "high_absolute_correlation":.8,"correlation_shift_review_threshold":.25,
          "variance_floor":1e-16,"cash_return_variance":0,
          "forecast_validation":False,"automatic_reweighting":False}


def request(raw,expected):
    if not isinstance(raw,bytes) or preserve.digest(raw)!=expected:
        raise ValueError("retained correlation request digest mismatch")
    obj=forward.parse(raw,16384)
    if (not isinstance(obj,dict) or set(obj)!={"schema","allocation_report_sha256"}
            or type(obj["schema"]) is not int or obj["schema"]!=1):
        raise ValueError("invalid correlation request")
    digest=obj["allocation_report_sha256"]
    if not isinstance(digest,str) or not gateway.HASH.fullmatch(digest):
        raise ValueError("invalid retained allocation digest")
    return obj


def estimate(rows,symbols):
    span=rows[-1]["end_close_utc"]-rows[0]["start_close_utc"] if rows else 0
    result={"status":"INSUFFICIENT_COMMON_HISTORY","count":len(rows),"span_seconds":span,
            "history_sha256":scenario.sha(rows),"covariance":None,"correlation":None,
            "volatility":None,"high_absolute_correlation_pairs":[]}
    if len(rows)<POLICY["minimum_returns"] or span<POLICY["minimum_span_seconds"]:
        return result
    cols={s:[r["log_returns"][s] for r in rows] for s in symbols}
    centers={s:mean(v) for s,v in cols.items()}
    centered={s:[v-centers[s] for v in cols[s]] for s in symbols}
    covariance={s:{} for s in symbols}
    for i,s in enumerate(symbols):
        for t in symbols[i:]:
            value=math.fsum(a*b for a,b in zip(centered[s],centered[t],strict=True))/len(rows)
            covariance[s][t]=value
            covariance[t][s]=value
    vol={s:math.sqrt(covariance[s][s]) for s in symbols}
    result.update(covariance=covariance,volatility=vol,status="DEGENERATE_ASSET_VARIANCE")
    if any(v<POLICY["volatility_floor"] for v in vol.values()):
        return result
    corr={s:{t:(1. if s==t else max(-1.,min(1.,covariance[s][t]/(vol[s]*vol[t]))))
             for t in symbols} for s in symbols}
    pairs=[{"left":s,"right":t,"pearson":corr[s][t]} for i,s in enumerate(symbols)
           for t in symbols[i+1:] if abs(corr[s][t])>=POLICY["high_absolute_correlation"]]
    result.update(status="DESCRIPTIVE_DEPENDENCE_ESTIMATED",correlation=corr,
                  high_absolute_correlation_pairs=pairs)
    return result


def risk(weights,estimate_record):
    w=weights["assets"]
    symbols=tuple(sorted(w))
    cash=weights["cash"]
    if (any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1
            for v in (*w.values(),cash)) or not math.isclose(math.fsum(w.values())+cash,1.,abs_tol=1e-12)):
        raise ValueError("invalid retained portfolio weights")
    gross=math.fsum(w.values())
    hhi=math.fsum((w[s]/gross)**2 for s in symbols) if gross else None
    out={"gross_weight":gross,"cash_weight":cash,"risky_weight_hhi":hhi,
         "effective_risky_asset_count":1/hhi if hhi else None,
         "portfolio_variance_proxy":None,"portfolio_volatility_proxy":None,
         "variance_contributions":None,"variance_contribution_shares":None,
         "diversification_ratio":None,"status":"DEPENDENCE_NOT_ESTIMATED"}
    if not gross:
        out.update(status="ALL_CASH",portfolio_variance_proxy=0.,portfolio_volatility_proxy=0.,
                   variance_contributions=dict.fromkeys(symbols,0.))
        return out
    if estimate_record["status"]!="DESCRIPTIVE_DEPENDENCE_ESTIMATED":
        return out
    cov=estimate_record["covariance"]
    contributions={s:w[s]*math.fsum(cov[s][t]*w[t] for t in symbols) for s in symbols}
    variance=math.fsum(contributions.values())
    if variance < -POLICY["variance_floor"]:
        raise ValueError("negative covariance quadratic form")
    variance=max(0.,variance)
    out.update(portfolio_variance_proxy=variance,portfolio_volatility_proxy=math.sqrt(variance),
               variance_contributions=contributions,status="NEAR_ZERO_VARIANCE")
    if variance>POLICY["variance_floor"]:
        shares={s:v/variance for s,v in contributions.items()}
        out.update(status="DESCRIPTIVE_RISK_DECOMPOSITION",variance_contribution_shares=shares,
                   diversification_ratio=math.fsum(w[s]*estimate_record["volatility"][s] for s in symbols)/math.sqrt(variance))
    return out


def shift(a,b,symbols):
    if a["correlation"] is None or b["correlation"] is None:
        return None
    return [{"left":s,"right":t,"training_pearson":a["correlation"][s][t],
             "evaluation_pearson":b["correlation"][s][t],
             "delta":b["correlation"][s][t]-a["correlation"][s][t],
             "review_required":abs(b["correlation"][s][t]-a["correlation"][s][t])>=POLICY["correlation_shift_review_threshold"]}
            for i,s in enumerate(symbols) for t in symbols[i+1:]]


def compare(matrix,allocation):
    rows=matrix["matrix"]["return_ledger"]
    if scenario.sha(rows)!=matrix["matrix"]["return_ledger_sha256"]:
        raise ValueError("matrix return ledger mismatch")
    comp=allocation["comparison"]
    decisions=comp["decisions"]
    if scenario.sha(decisions)!=comp["decisions_sha256"]:
        raise ValueError("allocation decision ledger mismatch")
    symbols=tuple(sorted(matrix["evidence"]))
    split=allocation["constraints"]["training_cutoff_utc"]
    train=estimate(alloc.history_at(rows,split),symbols)
    # Descriptive disjoint evaluation window; not used in historical decisions.
    evaluation_rows=[r for r in rows if r["start_close_utc"]>=split+alloc.EMBARGO]
    evaluation=estimate(evaluation_rows,symbols)
    ledger=[]
    for d in decisions:
        cutoff=d["decision_cutoff_utc"]
        history=alloc.history_at(rows,cutoff)
        if scenario.sha(history)!=d["history_sha256"] or len(history)!=d["history_count"]:
            raise ValueError("allocation history binding mismatch")
        est=estimate(history,symbols)
        if d["volatility"] is not None and (est["volatility"] is None or
                any(not math.isclose(est["volatility"][s],d["volatility"][s],rel_tol=1e-10,abs_tol=1e-12)
                    for s in symbols)):
            raise ValueError("allocation volatility binding mismatch")
        ledger.append({"target_start_utc":d["start_close_utc"],"decision_cutoff_utc":cutoff,
                       "decision_sha256":scenario.sha(d),"history_sha256":est["history_sha256"],
                       "history_count":est["count"],"dependence_status":est["status"],
                       "covariance_sha256":None if est["covariance"] is None else scenario.sha(est["covariance"]),
                       "high_absolute_correlation_pairs":est["high_absolute_correlation_pairs"],
                       "dynamic":risk(d["dynamic"],est),"baseline":risk(d["baseline"],est)})
    shifts=shift(train,evaluation,symbols)
    return {"status":"HISTORICAL_PORTFOLIO_DEPENDENCE_REVIEW" if shifts is not None
            else "INSUFFICIENT_DEPENDENCE_EVIDENCE",
            "symbols":list(symbols),"training":train,"evaluation":evaluation,
            "evaluation_correlation_used_for_decisions":False,"pair_shifts":shifts,
            "rolling_decisions":len(ledger),"rolling_dependence_estimated":sum(
                r["dependence_status"]=="DESCRIPTIVE_DEPENDENCE_ESTIMATED" for r in ledger),
            "risk_ledger":ledger,"risk_ledger_sha256":scenario.sha(ledger)}


def report(matrix_raw,matrix_digest,bundles,allocation_raw,allocation_digest,raw,expected):
    req=request(raw,expected)
    # Reconstruct the matrix once, and independently reconstruct the allocation
    # through its public report contract. Bind both to exact original hashes.
    matrix=multi.report(matrix_raw,matrix_digest,bundles)
    allocation=alloc.report(matrix_raw,matrix_digest,bundles,allocation_raw,allocation_digest)
    if ready.bind(allocation)!=req["allocation_report_sha256"]:
        raise ValueError("retained allocation report digest mismatch")
    if ready.bind(matrix)!=allocation["matrix_report_sha256"]:
        raise ValueError("reconstructed matrix lineage mismatch")
    body={"status":"BLOCKED_BY_ALLOCATION_EVIDENCE","comparison":None}
    if allocation["status"]=="HISTORICAL_DYNAMIC_ALLOCATION_COMPARISON":
        comparison=compare(matrix,allocation)
        body.update(status=comparison["status"],comparison=comparison)
    result={"schema":1,"model":MODEL,**body,"policy":POLICY,"request_sha256":expected,
            "matrix_request_sha256":matrix_digest,"matrix_report_sha256":matrix["report_sha256"],
            "allocation_request_sha256":allocation_digest,"allocation_report_sha256":allocation["report_sha256"],
            "allocation_status":allocation["status"],"evidence":matrix["evidence"],
            "actual_portfolio_variance_verified":False,"statistical_dependence_verified":False,
            "automatic_reweighting_authorized":False,"capital_allocation_authorized":False,
            **dict.fromkeys(ready.DENIED,False),
            "limitations":["Population covariance of common observed M15 log returns, not currency-converted account returns.",
                           "Seven-day rolling history uses only returns available by original decision cutoff.",
                           "Signed variance contributions can be negative and are not loss budgets.",
                           "Correlation shifts and high-correlation flags are descriptive thresholds, not significance tests.",
                           "No tail dependence, covariance shrinkage, allocation modification or execution."]}
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("correlation report exceeds budget")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("matrix_request","allocation_request","request","output"):
        parser.add_argument("--"+name.replace("_","-"),type=Path,required=True)
    for name in ("expected_matrix_request_sha256","expected_allocation_request_sha256","expected_request_sha256"):
        parser.add_argument("--"+name.replace("_","-"),required=True)
    parser.add_argument("--asset",nargs=2,action="append",required=True,metavar=("SYMBOL","BUNDLE"))
    args=parser.parse_args()
    try:
        bundles={s:Path(p) for s,p in args.asset}
        if len(bundles)!=len(args.asset):
            raise ValueError("duplicate asset input")
        if (args.output.suffix.lower()!=".json" or args.output.exists()
                or any(p.resolve() in args.output.resolve().parents for p in bundles.values())):
            raise ValueError("new JSON outside preserved evidence required")
        result=report(preserve.read(args.matrix_request,16384),args.expected_matrix_request_sha256,bundles,
                      preserve.read(args.allocation_request,16384),args.expected_allocation_request_sha256,
                      preserve.read(args.request,16384),args.expected_request_sha256)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],"new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError) as exc:
        parser.exit(2,"Correlation research rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()

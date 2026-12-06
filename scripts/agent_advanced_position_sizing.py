"""Offline synthetic batch sizing against a reconstructed allocation decision."""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
from fractions import Fraction
from pathlib import Path

from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_dynamic_capital_allocation as alloc
from scripts import agent_evidence_gateway as gateway
from scripts import agent_institutional_readiness as ready
from scripts import agent_multi_asset_intelligence as multi
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario

MODEL = "GTX_SYNTHETIC_PORTFOLIO_POSITION_SIZING_V1"
MAX_INPUT = 32768
MAX_OUTPUT = 2*1024**2
MAX_AMOUNT = 10**12
POLICY = {"arithmetic":"INTEGER_CENTS_AND_VOLUME_QUANTA",
          "priority":"LEXICAL_SYMBOL","risk_scenario":"DECLARED_STRESS_STOP_LOSS",
          "allocation":"DYNAMIC_13_2_LONG_ONLY_NOTIONAL_SLEEVES",
          "volume_rounding":"FLOOR_TO_GRID_OR_ZERO","existing_breach":"BLOCK_ALL_ADDITIONS",
          "margin_modeled":False,"currency_conversion_modeled":False}


def integer(v,name,minimum=0,maximum=MAX_AMOUNT):
    if type(v) is not int or not minimum<=v<=maximum:
        raise ValueError("invalid sizing integer: "+name)
    return v


def request(raw,expected):
    if not isinstance(raw,bytes) or preserve.digest(raw)!=expected:
        raise ValueError("retained sizing request digest mismatch")
    obj=forward.parse(raw,MAX_INPUT)
    fields={"schema","source_type","allocation_report_sha256","target_start_utc",
            "equity_cents","currency","limits","existing","candidates"}
    if (not isinstance(obj,dict) or set(obj)!=fields or type(obj["schema"]) is not int
            or obj["schema"]!=1 or obj["source_type"]!="SYNTHETIC"):
        raise ValueError("synthetic sizing contract required")
    digest=obj["allocation_report_sha256"]
    if not isinstance(digest,str) or not gateway.HASH.fullmatch(digest):
        raise ValueError("invalid retained allocation digest")
    t=integer(obj["target_start_utc"],"target_start",1,4102444800)
    if t%multi.PERIOD:
        raise ValueError("invalid target grid")
    integer(obj["equity_cents"],"equity",1)
    currency=obj["currency"]
    if not isinstance(currency,str) or len(currency)!=3 or not currency.isascii() or not currency.isalpha() or not currency.isupper():
        raise ValueError("invalid synthetic currency")
    limits=obj["limits"]
    if not isinstance(limits,dict) or set(limits)!={"position_risk_bps","symbol_risk_bps","portfolio_risk_bps"}:
        raise ValueError("invalid sizing limits")
    p,s,g=(integer(limits[k],k,1,10000) for k in ("position_risk_bps","symbol_risk_bps","portfolio_risk_bps"))
    if not p<=s<=g:
        raise ValueError("inconsistent sizing risk limits")
    existing=obj["existing"]
    if not isinstance(existing,dict) or not 2<=len(existing)<=multi.MAX_ASSETS:
        raise ValueError("invalid existing sleeve inventory")
    for symbol,row in existing.items():
        if not isinstance(symbol,str) or not symbol or not isinstance(row,dict) or set(row)!={"notional_cents","stress_risk_cents"}:
            raise ValueError("invalid existing sleeve")
        for k,v in row.items():
            integer(v,k)
        if row["notional_cents"]==0 and row["stress_risk_cents"]!=0:
            raise ValueError("existing risk without exposure")
    candidates=obj["candidates"]
    if not isinstance(candidates,list) or not 1<=len(candidates)<=len(existing):
        raise ValueError("invalid sizing candidate count")
    seen=set()
    fields={"symbol","entry_ticks","stop_ticks","tick_value_cents_per_unit","min_units","max_units","step_units",
            "requested_max_units","base_cost_cents_per_unit","stress_cost_cents_per_unit","stress_gap_ticks"}
    for c in candidates:
        if not isinstance(c,dict) or set(c)!=fields or not isinstance(c["symbol"],str) or c["symbol"] not in existing or c["symbol"] in seen:
            raise ValueError("invalid or duplicate sizing candidate")
        seen.add(c["symbol"])
        for k in fields-{"symbol"}:
            integer(c[k],k,0 if k in ("base_cost_cents_per_unit","stress_cost_cents_per_unit","stress_gap_ticks") else 1)
        if c["stop_ticks"]>=c["entry_ticks"] or c["stress_cost_cents_per_unit"]<c["base_cost_cents_per_unit"]:
            raise ValueError("invalid long stop or stress cost")
        step=c["step_units"]
        if not step<=c["min_units"]<=c["max_units"] or any(c[k]%step for k in ("min_units","max_units")):
            raise ValueError("invalid volume grid")
    return obj


def floor_fraction(equity,weight):
    return int(equity*Fraction(str(weight)))


def sleeves(decision,req,constraints):
    w=decision["dynamic"]
    symbols=set(req["existing"])
    if set(w["assets"])!=symbols:
        raise ValueError("allocation sleeve mismatch")
    all_weights=[*w["assets"].values(),w["cash"]]
    if (any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1 for v in all_weights)
            or not math.isclose(math.fsum(all_weights),1.,rel_tol=0,abs_tol=1e-12)
            or w["cash"]<constraints["minimum_cash_bps"]/10000-1e-12
            or any(v>constraints["maximum_asset_bps"]/10000+1e-12 for v in w["assets"].values())):
        raise ValueError("invalid allocation weights")
    if decision["status"] not in ("DYNAMIC_RISK_WEIGHTS","INSUFFICIENT_ROLLING_HISTORY","DEGENERATE_VOLATILITY"):
        raise ValueError("unknown allocation decision status")
    if decision["status"]!="DYNAMIC_RISK_WEIGHTS" and any(w["assets"].values()):
        raise ValueError("nonzero risk weights under cash fallback")
    equity=req["equity_cents"]
    max_asset=equity*constraints["maximum_asset_bps"]//10000
    caps={s:min(max_asset,floor_fraction(equity,v)) for s,v in w["assets"].items()}
    # Round reserve UP, cap each sleeve DOWN; never use float rounding to exceed a budget.
    cash_floor=max((equity*constraints["minimum_cash_bps"]+9999)//10000,
                   math.ceil(equity*Fraction(str(w["cash"]))))
    gross_cap=min(sum(caps.values()),equity-cash_floor)
    return caps,gross_cap,cash_floor


def size_batch(decision,req,constraints):
    caps,gross_cap,cash_floor=sleeves(decision,req,constraints)
    equity=req["equity_cents"]
    risk_caps={k:equity*v//10000 for k,v in req["limits"].items()}
    notionals={s:v["notional_cents"] for s,v in req["existing"].items()}
    risks={s:v["stress_risk_cents"] for s,v in req["existing"].items()}
    breaches=[]
    if sum(notionals.values())>gross_cap:
        breaches.append("EXISTING_GROSS_EXPOSURE_EXCEEDED")
    if sum(risks.values())>risk_caps["portfolio_risk_bps"]:
        breaches.append("EXISTING_PORTFOLIO_RISK_EXCEEDED")
    for s in sorted(caps):
        if notionals[s]>caps[s]:
            breaches.append("EXISTING_SLEEVE_EXCEEDED:"+s)
        if risks[s]>risk_caps["symbol_risk_bps"]:
            breaches.append("EXISTING_SYMBOL_RISK_EXCEEDED:"+s)
    ledger=[]
    for c in sorted(req["candidates"],key=lambda c:c["symbol"]):
        s=c["symbol"]
        distance=c["entry_ticks"]-c["stop_ticks"]
        notional=c["entry_ticks"]*c["tick_value_cents_per_unit"]
        base=distance*c["tick_value_cents_per_unit"]+c["base_cost_cents_per_unit"]
        stressed=(distance+c["stress_gap_ticks"])*c["tick_value_cents_per_unit"]+c["stress_cost_cents_per_unit"]
        bounds={"requested":c["requested_max_units"],"instrument_max":c["max_units"],
                "position_risk":risk_caps["position_risk_bps"]//stressed,
                "symbol_risk":max(0,risk_caps["symbol_risk_bps"]-risks[s])//stressed,
                "portfolio_risk":max(0,risk_caps["portfolio_risk_bps"]-sum(risks.values()))//stressed,
                "asset_sleeve":max(0,caps[s]-notionals[s])//notional,
                "gross_exposure":max(0,gross_cap-sum(notionals.values()))//notional}
        ceiling=min(bounds.values())
        units=ceiling//c["step_units"]*c["step_units"]
        status="SYNTHETIC_GRID_SIZE"
        if breaches:
            units=0
            status="BLOCKED_BY_EXISTING_BREACH"
        elif units<c["min_units"]:
            units=0
            status="BELOW_MINIMUM_VOLUME"
        loss=units*stressed
        exposure=units*notional
        notionals[s]+=exposure
        risks[s]+=loss
        ledger.append({"symbol":s,"status":status,"volume_units":units,"unit_bounds":bounds,
                       "binding_limits":sorted(k for k,v in bounds.items() if v==ceiling),
                       "notional_per_unit_cents":notional,"base_loss_per_unit_cents":base,
                       "stress_loss_per_unit_cents":stressed,"notional_cents":exposure,
                       "base_stop_loss_cents":units*base,"stress_stop_loss_cents":loss,
                       "portfolio_reserved_stress_risk_cents":sum(risks.values()),
                       "portfolio_gross_notional_cents":sum(notionals.values())})
    if not breaches and (sum(notionals.values())>gross_cap or sum(risks.values())>risk_caps["portfolio_risk_bps"]
                         or any(notionals[s]>caps[s] or risks[s]>risk_caps["symbol_risk_bps"] for s in caps)):
        raise ValueError("post-sizing invariant violation")
    return {"status":"BLOCKED_BY_EXISTING_BREACH" if breaches else "SYNTHETIC_SIZING_COMPLETE",
            "existing_breaches":breaches,"sleeve_caps_cents":caps,"gross_cap_cents":gross_cap,
            "minimum_cash_reserve_cents":cash_floor,"risk_caps_cents":risk_caps,
            "ledger":ledger,"ledger_sha256":scenario.sha(ledger),
            "ending_notional_cents":notionals,"ending_stress_risk_cents":risks,
            "unallocated_reference_equity_cents":equity-sum(notionals.values())}


def report(matrix_raw,matrix_digest,bundles,allocation_raw,allocation_digest,raw,expected):
    req=request(raw,expected)
    allocation=alloc.report(matrix_raw,matrix_digest,bundles,allocation_raw,allocation_digest)
    if ready.bind(allocation)!=req["allocation_report_sha256"]:
        raise ValueError("retained allocation report digest mismatch")
    if set(req["existing"])!=set(allocation["evidence"]):
        raise ValueError("existing inventory must cover exact allocation assets")
    result={"schema":1,"model":MODEL,"source_type":"SYNTHETIC","policy":POLICY,
            "status":"BLOCKED_BY_ALLOCATION_EVIDENCE","request_sha256":expected,
            "allocation_report_sha256":allocation["report_sha256"],"allocation_status":allocation["status"],
            "matrix_report_sha256":allocation["matrix_report_sha256"],"target_start_utc":req["target_start_utc"],
            "currency":req["currency"],"sizing":None,"decision_sha256":None,
            "actual_margin_verified":False,"actual_risk_reserved":False,"actual_position_size_recommended":None,
            "capital_allocation_authorized":False,"position_sizing_authorized":False,
            **dict.fromkeys(ready.DENIED,False),
            "limitations":["Only synthetic declared linear long exposures in one currency.",
                           "Risk includes declared stop gap and costs; losses beyond stress are possible.",
                           "Existing inventory and contracts are operator assumptions, not broker reconciled.",
                           "No margin, leverage, FX, executable lot conversion or actual position advice.",
                           "Lexical priority is deterministic, not utility optimization. No outcomes used to size."]}
    if allocation["status"]=="HISTORICAL_DYNAMIC_ALLOCATION_COMPARISON":
        comp=allocation["comparison"]
        if scenario.sha(comp["decisions"])!=comp["decisions_sha256"]:
            raise ValueError("allocation decision ledger mismatch")
        matches=[d for d in comp["decisions"] if d["start_close_utc"]==req["target_start_utc"]]
        if len(matches)!=1:
            raise ValueError("target absent from allocation decision ledger")
        decision=matches[0]
        sized=size_batch(decision,req,allocation["constraints"])
        result.update(status=sized["status"],sizing=sized,decision_sha256=scenario.sha(decision),
                      decision_cutoff_utc=decision["decision_cutoff_utc"])
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("sizing report exceeds budget")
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
                      preserve.read(args.request,MAX_INPUT),args.expected_request_sha256)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],
                          "new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError) as exc:
        parser.exit(2,"Sizing research rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()

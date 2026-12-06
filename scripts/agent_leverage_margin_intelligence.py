"""Synthetic collateral and leverage stress screen over reconstructed GTX 13.3 sizing."""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from scripts import agent_advanced_position_sizing as sizing
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_evidence_gateway as gateway
from scripts import agent_institutional_readiness as ready
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario

MODEL = "GTX_SYNTHETIC_MARGIN_STRESS_V1"
MAX_INPUT = 16384
MAX_OUTPUT = 2*1024**2
SCENARIOS = (("BASE",0,10000),("MODERATE",500,15000),
             ("SEVERE",1500,20000),("EXTREME",3000,30000))
POLICY = {"scenarios":[{"name":n,"adverse_price_bps":s,"margin_multiplier_bps":m} for n,s,m in SCENARIOS],
          "margin_basis":"UNCHANGED_ENTRY_NOTIONAL","netting_credit":False,
          "arithmetic":"INTEGER_CENTS_CONSERVATIVE_ROUNDING",
          "admission":"ALL_SCENARIOS_MUST_PASS","automatic_resizing":False}


def ceildiv(a,b):
    return (a+b-1)//b


def request(raw,expected):
    if not isinstance(raw,bytes) or preserve.digest(raw)!=expected:
        raise ValueError("retained margin request digest mismatch")
    obj=forward.parse(raw,MAX_INPUT)
    fields={"schema","source_type","sizing_report_sha256","margin_rates_bps","minimum_free_margin_bps",
            "minimum_margin_level_bps","maximum_gross_leverage_bps","stress_cost_bps"}
    if (not isinstance(obj,dict) or set(obj)!=fields or type(obj["schema"]) is not int
            or obj["schema"]!=1 or obj["source_type"]!="SYNTHETIC"):
        raise ValueError("synthetic margin contract required")
    digest=obj["sizing_report_sha256"]
    if not isinstance(digest,str) or not gateway.HASH.fullmatch(digest):
        raise ValueError("invalid retained sizing digest")
    rates=obj["margin_rates_bps"]
    if not isinstance(rates,dict) or not 2<=len(rates)<=8:
        raise ValueError("invalid margin rate inventory")
    for symbol,rate in rates.items():
        if not isinstance(symbol,str) or not symbol:
            raise ValueError("invalid margin symbol")
        sizing.integer(rate,"margin rate",1,10000)
    sizing.integer(obj["minimum_free_margin_bps"],"free margin",0,10000)
    sizing.integer(obj["minimum_margin_level_bps"],"margin level",10000,1000000)
    sizing.integer(obj["maximum_gross_leverage_bps"],"leverage",1,1000000)
    sizing.integer(obj["stress_cost_bps"],"stress cost",0,10000)
    return obj


def screen(notionals,equity,req):
    if set(notionals)!=set(req["margin_rates_bps"]):
        raise ValueError("margin symbol inventory mismatch")
    gross=sum(notionals.values())
    floor=ceildiv(equity*req["minimum_free_margin_bps"],10000)
    ledger=[]
    for name,shock,multiplier in SCENARIOS:
        margin={s:ceildiv(v*req["margin_rates_bps"][s]*multiplier,10000**2)
                for s,v in sorted(notionals.items())}
        used=sum(margin.values())
        # Separate mark-loss scenario; do not add the 13.3 stop-loss reserve again.
        mark_loss=sum(ceildiv(v*shock,10000) for v in notionals.values())
        cost=sum(ceildiv(v*req["stress_cost_bps"],10000) for v in notionals.values()) if shock else 0
        stressed=equity-mark_loss-cost
        free=stressed-used
        level=stressed*10000//used if used else None
        leverage=ceildiv(gross*10000,stressed) if stressed>0 else None
        flags=[]
        if stressed<=0:
            flags.append("NONPOSITIVE_STRESSED_EQUITY")
        if free<floor:
            flags.append("FREE_MARGIN_BELOW_FLOOR")
        if level is not None and level<req["minimum_margin_level_bps"]:
            flags.append("MARGIN_LEVEL_BELOW_FLOOR")
        if leverage is None or leverage>req["maximum_gross_leverage_bps"]:
            flags.append("GROSS_LEVERAGE_LIMIT")
        ledger.append({"scenario":name,"gross_entry_notional_cents":gross,"mark_loss_cents":mark_loss,
                       "additional_stress_cost_cents":cost,"stressed_equity_cents":stressed,
                       "margin_by_symbol_cents":margin,"used_margin_cents":used,"free_margin_cents":free,
                       "minimum_free_margin_cents":floor,"margin_level_bps":level,
                       "gross_leverage_bps":leverage,"flags":flags})
    return {"all_scenarios_pass":all(not r["flags"] for r in ledger),"scenarios":ledger,
            "scenario_ledger_sha256":scenario.sha(ledger)}


def assess(sized,sizing_request,req):
    existing={s:v["notional_cents"] for s,v in sizing_request["existing"].items()}
    if set(existing)!=set(req["margin_rates_bps"]):
        raise ValueError("margin rates must cover exact sizing assets")
    if scenario.sha(sized["ledger"])!=sized["ledger_sha256"]:
        raise ValueError("sizing ledger digest mismatch")
    candidate=dict(existing)
    seen=set()
    for row in sized["ledger"]:
        s=row["symbol"]
        if s not in candidate or s in seen or type(row["notional_cents"]) is not int or row["notional_cents"]<0:
            raise ValueError("invalid sizing ledger exposure")
        seen.add(s)
        candidate[s]+=row["notional_cents"]
    if candidate!=sized["ending_notional_cents"]:
        raise ValueError("sizing ending exposure mismatch")
    equity=sizing_request["equity_cents"]
    before=screen(existing,equity,req)
    after=screen(candidate,equity,req)
    additions=sum(candidate.values())-sum(existing.values())
    status="SYNTHETIC_MARGIN_SCREEN_COMPLETE"
    if sized["status"]!="SYNTHETIC_SIZING_COMPLETE":
        status="BLOCKED_BY_SIZING_RISK"
    elif not before["all_scenarios_pass"]:
        status="BLOCKED_BY_EXISTING_MARGIN_STRESS"
    elif not additions:
        status="NO_NEW_SYNTHETIC_EXPOSURE"
    elif not after["all_scenarios_pass"]:
        status="BLOCKED_BY_PROPOSED_MARGIN_STRESS"
    return {"status":status,"existing":before,"proposed":after,"incremental_notional_cents":additions,
            "batch_passes_synthetic_screen":status=="SYNTHETIC_MARGIN_SCREEN_COMPLETE",
            "resized_volume":None,"actual_margin_verified":False}


def report(matrix_raw,matrix_digest,bundles,allocation_raw,allocation_digest,sizing_raw,sizing_digest,raw,expected):
    req=request(raw,expected)
    size_req=sizing.request(sizing_raw,sizing_digest)
    if set(req["margin_rates_bps"])!=set(size_req["existing"]):
        raise ValueError("margin rates must cover exact sizing assets")
    original=sizing.report(matrix_raw,matrix_digest,bundles,allocation_raw,allocation_digest,sizing_raw,sizing_digest)
    if ready.bind(original)!=req["sizing_report_sha256"]:
        raise ValueError("retained sizing report digest mismatch")
    body={"status":"BLOCKED_BY_SIZING_EVIDENCE","comparison":None}
    if original["sizing"] is not None:
        comparison=assess(original["sizing"],size_req,req)
        body.update(status=comparison["status"],comparison=comparison)
    result={"schema":1,"model":MODEL,"source_type":"SYNTHETIC",**body,"policy":POLICY,
            "request_sha256":expected,"sizing_request_sha256":sizing_digest,
            "sizing_report_sha256":original["report_sha256"],"sizing_status":original["status"],
            "allocation_report_sha256":original["allocation_report_sha256"],
            "matrix_report_sha256":original["matrix_report_sha256"],"target_start_utc":original["target_start_utc"],
            "currency":size_req["currency"],"assumptions":req,
            "actual_margin_verified":False,"actual_liquidation_price":None,"actual_account_equity":None,
            "leverage_change_authorized":False,"position_sizing_authorized":False,"margin_reservation_authorized":False,
            **dict.fromkeys(ready.DENIED,False),
            "limitations":["Synthetic fixed linear margin rates and long-only exposures in a single currency.",
                           "Margin is calculated on unchanged entry notional, not broker-specific marked notional.",
                           "Adverse shocks and margin multipliers are fixed illustrative scenarios, not probabilities.",
                           "No netting, tiered margin, actual stop-out simulation, financing or broker reconciliation.",
                           "No automatic resizing or leverage increase; losses may exceed the modeled shocks."]}
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("margin report exceeds budget")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("matrix_request","allocation_request","sizing_request","request","output"):
        parser.add_argument("--"+name.replace("_","-"),type=Path,required=True)
    for name in ("expected_matrix_request_sha256","expected_allocation_request_sha256",
                 "expected_sizing_request_sha256","expected_request_sha256"):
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
                      preserve.read(args.sizing_request,sizing.MAX_INPUT),args.expected_sizing_request_sha256,
                      preserve.read(args.request,MAX_INPUT),args.expected_request_sha256)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],"new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError) as exc:
        parser.exit(2,"Margin research rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()

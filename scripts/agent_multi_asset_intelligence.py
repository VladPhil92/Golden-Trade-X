"""Read-only multi-asset alignment of individually preserved broker observations."""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import tempfile
from collections import Counter
from pathlib import Path

from scripts import agent_backup_integrity as backup
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_evidence_gateway as gateway
from scripts import agent_institutional_readiness as ready
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from scripts.agent_semantic_memory import archived_observations

MODEL = "GTX_MULTI_ASSET_OBSERVATION_MATRIX_V1"
PERIOD = 900
MAX_ASSETS = 8
MAX_SLOTS = 31*96
MAX_OUTPUT = 16*1024**2
MAX_SKEW = 120
MIN_RETURNS = 100
POLICY = {"period_seconds":PERIOD,"maximum_assets":MAX_ASSETS,"maximum_slots":MAX_SLOTS,
          "maximum_archive_skew_seconds":MAX_SKEW,"maximum_archive_age_seconds":gateway.MAX_ARCHIVE_AGE,
          "minimum_common_returns":MIN_RETURNS,"minimum_span_seconds":7*86400,
          "missing_price_policy":"NO_IMPUTATION","return_type":"LOG_CLOSE_TO_CLOSE_ADJACENT_COMMON_SLOTS"}


def request(raw,expected):
    if not isinstance(raw,bytes) or preserve.digest(raw)!=expected:
        raise ValueError("retained multi-asset request digest mismatch")
    obj=forward.parse(raw,16384)
    if (not isinstance(obj,dict) or set(obj)!={"schema","start_utc","end_utc","as_of_utc","assets"}
            or type(obj["schema"]) is not int or obj["schema"]!=1):
        raise ValueError("invalid multi-asset request")
    start,end,asof=(obj[k] for k in ("start_utc","end_utc","as_of_utc"))
    if (any(type(v) is not int for v in (start,end,asof)) or not 0<start<end<=asof<=4102444800
            or start%PERIOD or end%PERIOD or (end-start)//PERIOD>MAX_SLOTS):
        raise ValueError("invalid multi-asset time window")
    assets=obj["assets"]
    if not isinstance(assets,list) or not 2<=len(assets)<=MAX_ASSETS:
        raise ValueError("two to eight assets required")
    seen=set()
    brokers=set()
    for a in assets:
        if not isinstance(a,dict) or set(a)!={"source","checkpoint","manifest_sha256"}:
            raise ValueError("invalid multi-asset input")
        source=prob.source_contract(a["source"])
        forward.pin_check(a["checkpoint"])
        digest=a["manifest_sha256"]
        if not isinstance(digest,str) or not gateway.HASH.fullmatch(digest):
            raise ValueError("invalid asset manifest digest")
        if source["symbol"].casefold() in seen:
            raise ValueError("duplicate asset symbol")
        seen.add(source["symbol"].casefold())
        brokers.add((source["server"],source["offset_seconds"]))
    if len(brokers)!=1:
        raise ValueError("same broker and clock offset required in V1")
    return obj


def extract(events,source,start,end,asof):
    observations,bad=archived_observations(events)
    if bad:
        raise ValueError("invalid archived observation")
    selected={}
    exclusions=Counter()
    last=None
    for o in observations:
        if (o["server"],o["symbol"],o["offset"])!=(source["server"],source["symbol"],source["offset_seconds"]):
            continue
        if o["archived_at"]>asof:
            exclusions["AFTER_AS_OF"]+=1
            continue
        close=o["frame"]["last_closed_at"]
        if not start<close<=end:
            continue
        if o["archived_at"]-o["as_of"]>gateway.MAX_ARCHIVE_AGE:
            exclusions["LATE_ARCHIVE"]+=1
            continue
        bar=o["bars"][-1]
        if (bar["end"]!=close or bar["start"]!=close-PERIOD or close%PERIOD
                or not close<=bar["received_at"]<=o["as_of"]<=o["archived_at"]
                or not math.isfinite(bar["close"]) or bar["close"]<=0):
            raise ValueError("invalid observed close")
        digest=scenario.sha({k:v for k,v in bar.items() if k!="received_at"})
        if last is not None and close<last:
            raise ValueError("regressive observed close")
        last=close
        if close in selected:
            if selected[close]["bar_value_sha256"]!=digest:
                raise ValueError("conflicting duplicate observed close")
            exclusions["DUPLICATE_CLOSE"]+=1
            continue
        selected[close]={"close":bar["close"],"close_utc":close,
                         "captured_at_utc":o["as_of"],"archived_at_utc":o["archived_at"],
                         "origin_checkpoint":{"seq":o["seq"],"event_hash":o["event_hash"]},
                         "bar_value_sha256":digest,"regimes":o["regimes"]}
    return selected,dict(sorted(exclusions.items()))


def align(observations,start,end):
    symbols=tuple(sorted(observations))
    grid=range(start+PERIOD,end+1,PERIOD)
    ledger=[]
    returns=[]
    previous=None
    coverage={s:0 for s in symbols}
    states=Counter()
    for close in grid:
        row={s:observations[s].get(close) for s in symbols}
        missing=[s for s in symbols if row[s] is None]
        times=[v["archived_at_utc"] for v in row.values() if v is not None]
        for s in symbols:
            coverage[s]+=row[s] is not None
        skew=max(times)-min(times) if times else None
        status="MISSING_ASSET" if missing else "ARCHIVE_SKEW_EXCEEDED" if skew>MAX_SKEW else "SYNCHRONIZED"
        states[status]+=1
        record={"close_utc":close,"assets":row,"missing_assets":missing,"archive_skew_seconds":skew,
                "available_at_utc":max(times) if status=="SYNCHRONIZED" else None,"status":status}
        ledger.append(record)
        if status=="SYNCHRONIZED" and previous is not None and previous["status"]=="SYNCHRONIZED":
            values={s:math.log(row[s]["close"])-math.log(previous["assets"][s]["close"]) for s in symbols}
            returns.append({"start_close_utc":previous["close_utc"],"end_close_utc":close,
                            "available_at_utc":max(record["available_at_utc"],previous["available_at_utc"]),
                            "log_returns":values})
        previous=record
    span=returns[-1]["end_close_utc"]-returns[0]["start_close_utc"] if returns else 0
    return {"scheduled_closes":len(grid),"observed_closes":coverage,
            "slot_status_counts":dict(sorted(states.items())),"synchronized_closes":states["SYNCHRONIZED"],
            "common_adjacent_returns":len(returns),"return_span_seconds":span,
            "sample_floor_passed":len(returns)>=MIN_RETURNS and span>=POLICY["minimum_span_seconds"],
            "observation_ledger":ledger,"observation_ledger_sha256":scenario.sha(ledger),
            "return_ledger":returns,"return_ledger_sha256":scenario.sha(returns)}


def report(raw,expected,bundles):
    req=request(raw,expected)
    assets=req["assets"]
    if set(bundles)!={a["source"]["symbol"] for a in assets}:
        raise ValueError("exact asset bundle set required")
    evidence={}
    observations={}
    blocked=[]
    for a in assets:
        source=a["source"]
        symbol=source["symbol"]
        path=bundles[symbol]
        digest=a["manifest_sha256"]
        manifest=preserve.verify(path,digest)
        anchor=manifest["snapshot"]["checkpoint"]
        bound=(manifest["snapshot"]["db_bytes"],manifest["snapshot"]["db_sha256"])
        with tempfile.TemporaryDirectory(prefix="gtx-multi-asset-") as folder:
            private=Path(folder)/preserve.DB
            backup.copy_bounded(Path(path)/preserve.DB,private)
            if backup.digest_file(private)!=bound:
                raise ValueError("asset evidence changed")
            events=Journal(private).history((anchor["seq"],anchor["event_hash"]))
            if len(events)!=anchor["seq"]:
                raise ValueError("asset snapshot tip mismatch")
            prefix=ready.bound_prefix(events,a["checkpoint"],source,manifest["source"])
            if prefix[-1]["event_time"]<req["as_of_utc"]:
                raise ValueError("asset checkpoint does not cover common as-of time")
            exclusions=None
            if manifest["status"]=="PRESERVED_REVIEW_REQUIRED":
                blocked.append(symbol)
            else:
                observations[symbol],exclusions=extract(prefix,source,req["start_utc"],req["end_utc"],req["as_of_utc"])
            if backup.digest_file(private)!=bound:
                raise ValueError("private asset evidence changed")
        evidence[symbol]={"source":source,"manifest_sha256":digest,"checkpoint":a["checkpoint"],
                          "anchor_status":manifest["status"],"exclusions":exclusions}
    matrix=None if blocked else align(observations,req["start_utc"],req["end_utc"])
    status=("BLOCKED_BY_ASSET_AUDIT" if blocked else "HISTORICAL_MULTI_ASSET_MATRIX"
            if matrix["sample_floor_passed"] else "INSUFFICIENT_COMMON_ASSET_EVIDENCE")
    result={"schema":1,"model":MODEL,"status":status,"policy":POLICY,"request_sha256":expected,
            "start_utc":req["start_utc"],"end_utc":req["end_utc"],"as_of_utc":req["as_of_utc"],
            "evidence":evidence,"blocked_assets":sorted(blocked),"matrix":matrix,
            "portfolio_weights":None,"portfolio_pnl":None,"portfolio_allocation_authorized":False,
            "cross_asset_prediction_verified":False,"market_calendar_verified":False,
            **dict.fromkeys(ready.DENIED,False),
            "limitations":["Separate preserved observations, same broker and clock offset; no new capture.",
                           "Missing slots include closures and capture failures; no exchange calendar classification.",
                           "Common adjacent observed returns are descriptive price returns, not executable or currency-converted returns.",
                           "Archive synchronization is bounded by recorded times, not independent timestamps.",
                           "Complete-case selection can bias downstream portfolio research. No allocation or orders."]}
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("multi-asset matrix exceeds budget")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request",type=Path,required=True)
    parser.add_argument("--expected-request-sha256",required=True)
    parser.add_argument("--asset",nargs=2,action="append",required=True,metavar=("SYMBOL","BUNDLE"))
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    try:
        bundles={s:Path(p) for s,p in args.asset}
        if len(bundles)!=len(args.asset):
            raise ValueError("duplicate asset input")
        if (args.output.suffix.lower()!=".json" or args.output.exists()
                or any(p.resolve() in args.output.resolve().parents for p in bundles.values())):
            raise ValueError("new JSON outside preserved evidence required")
        result=report(preserve.read(args.request,16384),args.expected_request_sha256,bundles)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],"new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError) as exc:
        parser.exit(2,"Multi-asset research rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()

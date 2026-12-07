"""Offline liquidity diagnostics on retained DEMO bid/ask quote projections."""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
from pathlib import Path

from scripts import agent_broker_ticks as broker
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_evidence_gateway as gateway
from scripts import agent_institutional_readiness as ready
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario
from scripts import strategy_shadow_replay as replay

MODEL = "GTX_RETAINED_QUOTE_LIQUIDITY_SCREEN_V1"
MAX_BYTES = 64*1024**2
MAX_TOTAL_BYTES = 128*1024**2
MAX_OUTPUT = 8*1024**2
MAX_MANIFEST = 32768
GRID_MS = 5000
MIN_QUOTES = 100
MIN_COVERAGE = .95
POLICY = {"sampling_grid_ms":GRID_MS,"minimum_unique_quote_timestamps":MIN_QUOTES,
          "minimum_grid_coverage":MIN_COVERAGE,"quantile":"NEAREST_RANK",
          "clock_basis":"UNVERIFIED_UTC_CANDIDATE","quote_carry":"BOUNDED_AGE_ONLY",
          "cost_proxy":"QUOTED_SPREAD_PLUS_DECLARED_ROUNDTRIP_COSTS"}


def request(raw,expected):
    if not isinstance(raw,bytes) or preserve.digest(raw)!=expected:
        raise ValueError("retained liquidity request digest mismatch")
    obj=forward.parse(raw,16384)
    fields={"schema","start_utc_candidate","end_utc_candidate","assets","maximum_quote_age_ms",
            "maximum_spread_bps","assumed_slippage_bps_per_side","assumed_commission_bps_roundtrip"}
    if (not isinstance(obj,dict) or set(obj)!=fields or type(obj["schema"]) is not int or obj["schema"]!=1):
        raise ValueError("invalid liquidity request")
    a,b=obj["start_utc_candidate"],obj["end_utc_candidate"]
    if (type(a) is not int or type(b) is not int or not 0<a<b<=4102444800
            or not 60<=b-a<=broker.MAX_WINDOW or (b-a)%5):
        raise ValueError("invalid common quote window")
    for k,low,high in (("maximum_quote_age_ms",1,60000),("maximum_spread_bps",1,10000),
                       ("assumed_slippage_bps_per_side",0,1000),("assumed_commission_bps_roundtrip",0,1000)):
        v=obj[k]
        if type(v) is not int or not low<=v<=high:
            raise ValueError("invalid liquidity assumption: "+k)
    assets=obj["assets"]
    if not isinstance(assets,list) or not 1<=len(assets)<=8:
        raise ValueError("one to eight quote sources required")
    sources=set()
    symbols=set()
    for asset in assets:
        if not isinstance(asset,dict) or set(asset)!={"source","manifest_sha256"}:
            raise ValueError("invalid quote source")
        s=prob.source_contract(asset["source"])
        d=asset["manifest_sha256"]
        if not isinstance(d,str) or not gateway.HASH.fullmatch(d) or s["symbol"].casefold() in symbols:
            raise ValueError("duplicate symbol or invalid manifest digest")
        symbols.add(s["symbol"].casefold())
        sources.add((s["server"],s["offset_seconds"]))
    if len(sources)!=1:
        raise ValueError("common broker and clock offset required")
    return obj


def clock_check(c,offset):
    for k in ("raw_tick_time","host_utc","corrected_tick_utc","corrected_tick_age_seconds"):
        if type(c[k]) is not int:
            raise ValueError("invalid clock check")
    if (not isinstance(c["reference"],str) or not c["reference"] or c["raw_tick_time"]<=0
            or c["raw_tick_time"]-offset!=c["corrected_tick_utc"]
            or c["host_utc"]-c["corrected_tick_utc"]!=c["corrected_tick_age_seconds"]
            or not 0<=c["corrected_tick_age_seconds"]<=60):
        raise ValueError("invalid clock check")
    return c["host_utc"]


def verify(asset,req,manifest_raw,raw,replay_raw):
    if (not isinstance(manifest_raw,bytes) or preserve.digest(manifest_raw)!=asset["manifest_sha256"]
            or not isinstance(raw,bytes) or len(raw)>MAX_BYTES):
        raise ValueError("retained quote artifact digest or size mismatch")
    m=forward.parse(manifest_raw,MAX_MANIFEST)
    s=asset["source"]
    a,b=req["start_utc_candidate"],req["end_utc_candidate"]
    offset=s["offset_seconds"]
    if (type(m["schema"]) is not int or m["schema"]!=1 or m["source"]!="MT5_DEMO_COPY_TICKS_ALL"
            or m["clock_id"]!="MT5_RAW_SERVER_EPOCH_MILLISECONDS"
            or (m["server"],m["symbol"],m["server_offset_seconds"])!=(s["server"],s["symbol"],offset)
            or type(m["server_offset_seconds"]) is not int
            or (m["requested_start_utc_candidate"],m["requested_end_utc_candidate"])!=(a,b)
            or m["raw_sha256"]!=preserve.digest(raw)):
        raise ValueError("quote manifest source, window or raw digest mismatch")
    for k in ("historical_offsets_verified","historical_receipt_times_verified","tick_completeness_verified",
              "broker_clock_alignment_verified","source_authentication_verified","new_order_authorized",
              "resource_acquisition_authorized"):
        if m.get(k) is not False:
            raise ValueError("unexpected quote manifest authority")
    before=clock_check(m["clock_check_before"],offset)
    after=clock_check(m["clock_check_after"],offset)
    if before<b+60 or before-a>broker.MAX_LOOKBACK or after<before:
        raise ValueError("invalid export chronology")
    reader=csv.reader(io.StringIO(raw.decode("utf-8"),newline=""),strict=True)
    if next(reader,None)!=broker.RAW_HEADER:
        raise ValueError("unexpected raw quote schema")
    rows=[]
    duplicate=ambiguous=invalid=0
    lower,upper=(a+offset)*1000,(b+offset)*1000
    for r in reader:
        if len(r)!=7 or len(rows)>=broker.MAX_ROWS or r[:2]!=[s["server"],s["symbol"]]:
            raise ValueError("invalid quote projection row")
        ms,bid,ask,flags,utc=(replay.integer(r[2]),replay.number(r[3]),replay.number(r[4]),
                              replay.integer(r[5]),replay.integer(r[6]))
        if not lower<=ms<upper or utc!=ms-offset*1000 or flags<0 or ms<=0:
            raise ValueError("quote timestamp or flags mismatch")
        if rows and ms<rows[-1][0]:
            raise ValueError("unordered quote projection")
        if rows and ms==rows[-1][0]:
            if (bid,ask)==rows[-1][1:3]:
                duplicate+=1
            else:
                ambiguous+=1
        if not 0<bid<=ask:
            invalid+=1
        rows.append((ms,bid,ask,r[:5]))
    chunks=m["chunks"]
    starts=list(range(a,b,broker.CHUNK))
    if not isinstance(chunks,list) or len(chunks)!=len(starts):
        raise ValueError("invalid chunk inventory")
    counts=[0]*len(starts)
    for ms,*_ in rows:
        counts[(ms-lower)//(broker.CHUNK*1000)]+=1
    for i,(c,start) in enumerate(zip(chunks,starts,strict=True)):
        end=min(start+broker.CHUNK,b)
        if ((c["start_utc_candidate"],c["end_utc_candidate"],c["query_start_raw"],c["query_end_raw"])
                !=(start,end,start+offset,end+offset) or type(c["retained_rows"]) is not int
                or c["retained_rows"]!=counts[i] or type(c["received_at_utc"]) is not int
                or not before<=c["received_at_utc"]<=after
                or type(c["excluded_end_boundary_rows"]) is not int or c["excluded_end_boundary_rows"]<0):
            raise ValueError("quote chunk mismatch")
    issues=sorted((["EMPTY_CHUNK"] if not all(counts) else [])+(["NO_TICKS"] if not rows else [])
                  +(["AMBIGUOUS_SAME_MILLISECOND_QUOTES"] if ambiguous else [])
                  +(["INVALID_BID_ASK"] if invalid else []))
    metrics={"raw_rows":len(rows),"same_millisecond_same_quote_rows":duplicate,
             "ambiguous_same_millisecond_rows":ambiguous,"invalid_quote_rows":invalid,
             "first_raw_time_msc":rows[0][0] if rows else None,"last_raw_time_msc":rows[-1][0] if rows else None,
             "start_gap_ms":rows[0][0]-lower if rows else None,"end_gap_ms":upper-rows[-1][0] if rows else None,
             "max_internal_gap_ms":max((y[0]-x[0] for x,y in zip(rows,rows[1:])),default=None)}
    if any(m[k]!=v for k,v in metrics.items()) or m["issues"]!=issues:
        raise ValueError("quote manifest diagnostics mismatch")
    if issues:
        if m["status"]!="DIAGNOSTIC_ONLY" or m["replay_sha256"] is not None or replay_raw is not None:
            raise ValueError("diagnostic quote artifact has unexpected replay")
        return m,None
    if (m["status"]!="REPLAY_SCHEMA_COMPATIBLE_UNVERIFIED" or not isinstance(replay_raw,bytes)
            or len(replay_raw)>MAX_BYTES or preserve.digest(replay_raw)!=m["replay_sha256"]
            or broker.csv_bytes(replay.TICK_HEADER,(r[3] for r in rows))!=replay_raw):
        raise ValueError("quote replay projection mismatch")
    series=replay.parse_ticks(replay_raw,s["server"])
    if set(series)!={s["symbol"]}:
        raise ValueError("quote replay symbol mismatch")
    return m,series[s["symbol"]]


def distribution(values):
    if not values:
        return None
    ordered=sorted(values)
    n=len(ordered)
    return {"count":n,"mean":math.fsum(ordered)/n,"p50":ordered[(50*n+99)//100-1],
            "p95":ordered[(95*n+99)//100-1],"p99":ordered[(99*n+99)//100-1],"maximum":ordered[-1]}


def screen(ticks,req,offset):
    a,b=(req[k]*1000 for k in ("start_utc_candidate","end_utc_candidate"))
    grid=range(a,b,GRID_MS)
    samples=[]
    i=-1
    spreads=[]
    costs=[]
    moves=[]
    previous=None
    for stamp in grid:
        while i+1<len(ticks) and ticks[i+1].time_ms-offset*1000<=stamp:
            i+=1
        age=stamp-(ticks[i].time_ms-offset*1000) if i>=0 else None
        if age is None or age>req["maximum_quote_age_ms"]:
            samples.append({"time_utc_candidate_ms":stamp,"status":"NO_FRESH_QUOTE"})
            previous=None
            continue
        q=ticks[i]
        mid=q.bid+(q.ask-q.bid)/2
        spread=(q.ask-q.bid)/mid*10000
        cost=spread+2*req["assumed_slippage_bps_per_side"]+req["assumed_commission_bps_roundtrip"]
        spreads.append(spread)
        costs.append(cost)
        if previous is not None:
            moves.append(abs(math.log(mid)-math.log(previous))*10000)
        previous=mid
        samples.append({"time_utc_candidate_ms":stamp,"quote_raw_time_ms":q.time_ms,"quote_age_ms":age,
                        "spread_bps":spread,"cost_proxy_bps":cost,
                        "status":"SPREAD_ABOVE_LIMIT" if spread>req["maximum_spread_bps"] else "QUOTE_SCREEN_PASS"})
    coverage=len(spreads)/len(grid)
    passed=sum(r["status"]=="QUOTE_SCREEN_PASS" for r in samples)
    gaps=[ticks[0].time_ms-offset*1000-a,
          *[y.time_ms-x.time_ms for x,y in zip(ticks,ticks[1:])],b-(ticks[-1].time_ms-offset*1000)]
    enough=len(ticks)>=MIN_QUOTES and coverage>=MIN_COVERAGE
    return {"status":"DESCRIPTIVE_QUOTE_SCREEN" if enough else "INSUFFICIENT_QUOTE_COVERAGE",
            "unique_quote_timestamps":len(ticks),"grid_count":len(grid),"fresh_quote_fraction":coverage,
            "passing_grid_fraction":passed/len(grid),"maximum_quote_gap_ms":max(gaps),
            "spread_bps":distribution(spreads),"declared_cost_proxy_bps":distribution(costs),
            "adjacent_fresh_grid_absolute_log_mid_move_bps":distribution(moves),
            "grid_ledger":samples,"grid_ledger_sha256":scenario.sha(samples)}


def report(raw,expected,artifacts):
    req=request(raw,expected)
    if set(artifacts)!={a["source"]["symbol"] for a in req["assets"]}:
        raise ValueError("exact quote artifact inventory required")
    if sum(len(v) for triplet in artifacts.values() for v in triplet if v is not None)>MAX_TOTAL_BYTES:
        raise ValueError("quote artifact aggregate budget exceeded")
    results={}
    for asset in req["assets"]:
        s=asset["source"]
        symbol=s["symbol"]
        m,ticks=verify(asset,req,*artifacts[symbol])
        results[symbol]={"source":s,"manifest_sha256":asset["manifest_sha256"],
                         "raw_sha256":m["raw_sha256"],"replay_sha256":m["replay_sha256"],
                         "capture_status":m["status"],"issues":m["issues"],
                         "screen":None if ticks is None else screen(ticks,req,s["offset_seconds"])}
    grid_count=(req["end_utc_candidate"]-req["start_utc_candidate"])*1000//GRID_MS
    common=None
    if all(v["screen"] is not None for v in results.values()):
        ledgers=[v["screen"]["grid_ledger"] for v in results.values()]
        common=sum(all(r["status"]=="QUOTE_SCREEN_PASS" for r in rows)
                   for rows in zip(*ledgers,strict=True))/grid_count
    status=("BLOCKED_BY_QUOTE_DIAGNOSTICS" if common is None else
            "HISTORICAL_QUOTE_LIQUIDITY_REVIEW" if all(v["screen"]["status"]=="DESCRIPTIVE_QUOTE_SCREEN"
                                                     for v in results.values()) else "INSUFFICIENT_QUOTE_COVERAGE")
    result={"schema":1,"model":MODEL,"status":status,"policy":POLICY,"request_sha256":expected,
            "assumptions":req,"assets":results,"common_passing_grid_fraction":common,
            "market_depth_verified":False,"actual_slippage_verified":False,"actual_fill_probability_verified":False,
            "historical_receipt_times_verified":False,"historical_clock_alignment_verified":False,
            "liquidity_capacity_verified":False,"execution_costs_verified":False,
            **dict.fromkeys(ready.DENIED,False),
            "limitations":["Retained historical bid/ask projections, not authenticated tick completeness or receipt times.",
                           "Five-second grid uses bounded quote age; no future quote or interpolated price.",
                           "Spread and declared cost proxies do not measure actual fills, slippage, depth or capacity.",
                           "A shared candidate UTC grid does not prove independently synchronized broker clocks.",
                           "No inference of market closures, portfolio admission, execution or new capture."]}
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("liquidity report exceeds budget")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request",type=Path,required=True)
    parser.add_argument("--expected-request-sha256",required=True)
    parser.add_argument("--asset",nargs=2,action="append",required=True,metavar=("SYMBOL","EXPORT_FOLDER"))
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    try:
        raw=preserve.read(args.request,16384)
        req=request(raw,args.expected_request_sha256)
        folders={s:Path(p) for s,p in args.asset}
        if len(folders)!=len(args.asset) or set(folders)!={a["source"]["symbol"] for a in req["assets"]}:
            raise ValueError("exact quote artifact inventory required")
        if (args.output.suffix.lower()!=".json" or args.output.exists()
                or any(p.resolve() in args.output.resolve().parents for p in folders.values())):
            raise ValueError("new JSON outside quote artifacts required")
        artifacts={}
        remaining=MAX_TOTAL_BYTES
        for s,p in folders.items():
            manifest=preserve.read(p/"tick-manifest.json",min(MAX_MANIFEST,remaining))
            remaining-=len(manifest)
            projection=preserve.read(p/"raw-quote-projection.csv",min(MAX_BYTES,remaining))
            remaining-=len(projection)
            tick_path=p/"ticks.csv"
            ticks=preserve.read(tick_path,min(MAX_BYTES,remaining)) if tick_path.exists() else None
            remaining-=len(ticks) if ticks is not None else 0
            artifacts[s]=(manifest,projection,ticks)
        result=report(raw,args.expected_request_sha256,artifacts)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],"new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,OverflowError,RecursionError,csv.Error) as exc:
        parser.exit(2,"Liquidity research rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()

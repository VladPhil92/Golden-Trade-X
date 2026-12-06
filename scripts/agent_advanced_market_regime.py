"""Causal multiaxis market regime screen on preserved archive observations."""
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
from scripts import agent_dynamic_world as dynamic
from scripts import agent_evidence_gateway as gateway
from scripts import agent_institutional_readiness as ready
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from scripts.agent_perception import TIMEFRAMES, build_world, describe, parse_series
from scripts.agent_semantic_memory import archived_observations

MODEL = "GTX_MULTIAXIS_MARKET_REGIME_V1"
MAX_OUTPUT = 16*1024**2
MIN_FRAME_COUNT = 30
MIN_SPAN = 7*86400
CONFIRM = 2
PERIOD = 900
POLICY = {"minimum_unique_frame_closes":MIN_FRAME_COUNT,"minimum_span_seconds":MIN_SPAN,
          "volatility_quantiles":[.25,.75],"quantile_method":"NEAREST_RANK",
          "directional_efficiency_floor":.55,"trend_atr_floor":.5,
          "shock_true_range_ratio":3.,"confirmation_consecutive_m15_closes":CONFIRM,
          "embargo_seconds":prob.EMBARGO}


def request(raw):
    obj=forward.parse(raw,16384)
    if (not isinstance(obj,dict) or set(obj)!={"schema","source","training_checkpoint","evaluation_checkpoint"}
            or type(obj["schema"]) is not int or obj["schema"]!=1):
        raise ValueError("invalid regime request")
    prob.source_contract(obj["source"])
    a,b=(forward.pin_check(obj[k+"_checkpoint"]) for k in ("training","evaluation"))
    if a["seq"]>=b["seq"]:
        raise ValueError("regime checkpoints must increase")
    return obj


def extract(events,source):
    """Internal adapter over a verified audited prefix, with no future labels."""
    observations,bad=archived_observations(events)
    if bad:
        raise ValueError("invalid archived observations")
    rows=[]
    exclusions=Counter()
    last=None
    for row in observations:
        if (row["server"],row["symbol"],row["offset"])!=(source["server"],source["symbol"],source["offset_seconds"]):
            continue
        event=events[row["seq"]-1]
        now=row["archived_at"]
        if now-row["as_of"]>gateway.MAX_ARCHIVE_AGE:
            exclusions["LATE_ARCHIVE"]+=1
            continue
        bundle=event["input"]["perception"]
        world=build_world(bundle,now)
        if world["status"]!="DESCRIPTIVE_ONLY" or world["rejected"]:
            exclusions["STALE_AT_ARCHIVE"]+=1
            continue
        close=row["frame"]["last_closed_at"]
        if last is not None and close<last:
            raise ValueError("regressive archived close")
        if last==close:
            exclusions["DUPLICATE_M15_CLOSE"]+=1
            continue
        base=next(s["frames"] for s in world["symbols"] if s["symbol"]==source["symbol"])
        frames={}
        for series in bundle["series"]:
            if series["symbol"]!=source["symbol"]:
                continue
            _,tf,_,bars=parse_series(series,now,bundle["schema"]==2)
            frame=dynamic.frame_features(bars,base[tf],now)
            contiguous=frame["quality"]["contiguous_tail_bars"]>=31
            desc=describe(bars[-31:]) if contiguous else {}
            frames[tf]={"close_utc":frame["last_closed_at"],
                        "contiguous_tail_bars":frame["quality"]["contiguous_tail_bars"],
                        "momentum20_bps":frame["momentum_log_bps"]["20"] if contiguous else None,
                        "efficiency20":frame["directional_efficiency20"] if contiguous else None,
                        "volatility10_bps":frame["recent_std10_bps"] if contiguous else None,
                        "trend_atr":desc.get("trend_atr"),"true_range_ratio":desc.get("true_range_ratio")}
        if set(frames)!=set(TIMEFRAMES):
            raise ValueError("incomplete regime frame set")
        rows.append({"origin_checkpoint":{"seq":row["seq"],"event_hash":row["event_hash"]},
                     "decision_at_utc":now,"m15_close_utc":close,
                     "bundle_sha256":scenario.sha(bundle),"frames":frames})
        last=close
    return rows,dict(sorted(exclusions.items()))


def fit(rows):
    """Fit only descriptive volatility levels on unique observed frame closes."""
    levels={}
    for tf in TIMEFRAMES:
        samples={}
        for row in rows:
            f=row["frames"][tf]
            v=f["volatility10_bps"]
            if v is None:
                continue
            if not math.isfinite(v) or v<0:
                raise ValueError("invalid historical volatility")
            t=f["close_utc"]
            if t in samples and samples[t]!=v:
                raise ValueError("inconsistent repeated frame volatility")
            samples[t]=v
        values=sorted(samples.values())
        n=len(values)
        span=max(samples)-min(samples) if n else 0
        lo,hi=(values[math.ceil(n*q)-1] for q in (.25,.75)) if n else (None,None)
        sufficient=n>=MIN_FRAME_COUNT and span>=MIN_SPAN and lo<hi
        levels[tf]={"unique_closes":n,"span_seconds":span,"status":"FROZEN_LEVELS" if sufficient else "INSUFFICIENT_OR_DEGENERATE",
                    "low_boundary_bps":lo if sufficient else None,"high_boundary_bps":hi if sufficient else None}
    body={"status":"FROZEN_REGIME_LEVELS" if all(v["status"]=="FROZEN_LEVELS" for v in levels.values())
          else "INSUFFICIENT_REGIME_REFERENCE","levels":levels,"training_rows_sha256":scenario.sha(rows)}
    body["fit_sha256"]=scenario.sha(body)
    return body


def classify(frame,level):
    values=[frame[k] for k in ("momentum20_bps","efficiency20","volatility10_bps","trend_atr","true_range_ratio")]
    if any(v is not None and not math.isfinite(v) for v in values):
        raise ValueError("nonfinite regime features")
    if any(v is None for v in values):
        return {"direction":"UNKNOWN","volatility":"UNKNOWN"}
    momentum,efficiency,vol,trend,shock=values
    direction="RANGE_OR_TRANSITION"
    if efficiency>=POLICY["directional_efficiency_floor"]:
        if trend>=POLICY["trend_atr_floor"] and momentum>0:
            direction="TREND_UP"
        elif trend<=-POLICY["trend_atr_floor"] and momentum<0:
            direction="TREND_DOWN"
    if shock>=POLICY["shock_true_range_ratio"]:
        volatility="SHOCK"
    elif level["status"]!="FROZEN_LEVELS":
        volatility="UNKNOWN"
    elif vol<=level["low_boundary_bps"]:
        volatility="LOW"
    elif vol>=level["high_boundary_bps"]:
        volatility="HIGH"
    else:
        volatility="NORMAL"
    return {"direction":direction,"volatility":volatility}


def screen(rows,frozen):
    ledger=[]
    last=None
    pending=None
    count=0
    stable=None
    confirmed=0
    for row in rows:
        t=row["m15_close_utc"]
        if last is not None and t<=last:
            raise ValueError("non-increasing regime observation")
        gap=last is not None and t-last!=PERIOD
        if gap:
            pending,stable,count=None,None,0
        axes={tf:classify(row["frames"][tf],frozen["levels"][tf]) for tf in TIMEFRAMES}
        dirs=[a["direction"] for a in axes.values()]
        vols=[a["volatility"] for a in axes.values()]
        if "UNKNOWN" in dirs or "UNKNOWN" in vols:
            raw=None
        else:
            direction=("ALIGNED_UP" if all(d=="TREND_UP" for d in dirs)
                       else "ALIGNED_DOWN" if all(d=="TREND_DOWN" for d in dirs)
                       else "DIVERGENT" if "TREND_UP" in dirs and "TREND_DOWN" in dirs
                       else "MIXED_OR_RANGE")
            volatility=("SHOCK" if "SHOCK" in vols else "HIGH" if "HIGH" in vols
                        else "LOW" if all(v=="LOW" for v in vols) else "NORMAL_OR_MIXED")
            raw=direction+"/"+volatility
        transition=False
        if raw is None:
            pending,stable,count=None,None,0
        else:
            if pending==raw:
                count+=1
            else:
                pending,count=raw,1
            # Shock is immediate; exit and ordinary transitions need two consecutive closes.
            if count>=CONFIRM or raw.endswith("/SHOCK"):
                transition=stable is not None and stable!=raw
                stable=raw
                confirmed+=int(transition)
        ledger.append({**row,"frame_axes":axes,"raw_context":raw,"confirmed_context":stable,
                       "transition_pending":raw is not None and raw!=stable,
                       "confirmed_transition":transition,"observation_gap_reset":gap})
        last=t
    return {"observations":len(ledger),"confirmed_transitions":confirmed,
            "gap_resets":sum(r["observation_gap_reset"] for r in ledger),
            "unconfirmed_observations":sum(r["confirmed_context"] is None for r in ledger),
            "raw_context_counts":dict(sorted(Counter(r["raw_context"] or "UNKNOWN" for r in ledger).items())),
            "confirmed_context_counts":dict(sorted(Counter(r["confirmed_context"] or "UNKNOWN" for r in ledger).items())),
            "ledger":ledger,"ledger_sha256":scenario.sha(ledger)}


def report(bundle,expected,raw,expected_request):
    if not isinstance(expected_request,str) or not gateway.HASH.fullmatch(expected_request) or preserve.digest(raw)!=expected_request:
        raise ValueError("retained regime request digest mismatch")
    req=request(raw)
    manifest=preserve.verify(bundle,expected)
    anchor=manifest["snapshot"]["checkpoint"]
    bound=(manifest["snapshot"]["db_bytes"],manifest["snapshot"]["db_sha256"])
    with tempfile.TemporaryDirectory(prefix="gtx-regime-") as folder:
        private=Path(folder)/preserve.DB
        backup.copy_bounded(Path(bundle)/preserve.DB,private)
        if backup.digest_file(private)!=bound:
            raise ValueError("preserved evidence database changed")
        events=Journal(private).history((anchor["seq"],anchor["event_hash"]))
        if len(events)!=anchor["seq"]:
            raise ValueError("snapshot does not end at anchor")
        train=ready.bound_prefix(events,req["training_checkpoint"],req["source"],manifest["source"])
        later=ready.bound_prefix(events,req["evaluation_checkpoint"],req["source"],manifest["source"])
        cutoff=train[-1]["event_time"]
        if manifest["status"]=="PRESERVED_REVIEW_REQUIRED":
            body={"status":"BLOCKED_BY_ANCHOR_AUDIT","frozen_reference":None,"evaluation":None}
        else:
            train_rows,train_excluded=extract(train,req["source"])
            later_rows,later_excluded=extract(later,req["source"])
            if [r for r in later_rows if r["origin_checkpoint"]["seq"]<=len(train)]!=train_rows:
                raise ValueError("training regime history changed")
            frozen=fit(train_rows)
            eligible=[r for r in later_rows if r["origin_checkpoint"]["seq"]>len(train)
                      and r["decision_at_utc"]>=cutoff+prob.EMBARGO and r["m15_close_utc"]>=cutoff+prob.EMBARGO]
            body={"status":"DESCRIPTIVE_REGIME_SCREEN" if frozen["status"]=="FROZEN_REGIME_LEVELS" and eligible
                  else "INSUFFICIENT_REGIME_EVIDENCE","frozen_reference":frozen,
                  "training_exclusions":train_excluded,"evaluation_prefix_exclusions":later_excluded,
                  "evaluation":screen(eligible,frozen)}
        if backup.digest_file(private)!=bound:
            raise ValueError("private evidence changed")
    result={"schema":1,"model":MODEL,**body,"source":req["source"],"evidence_manifest_sha256":expected,
            "request_sha256":expected_request,"training_checkpoint":req["training_checkpoint"],
            "evaluation_checkpoint":req["evaluation_checkpoint"],"policy":POLICY,
            "training_cutoff_utc":cutoff,"evaluation_eligible_from_utc":cutoff+prob.EMBARGO,
            "automatic_retraining_authorized":False,"regime_predictive_accuracy_verified":False,
            "regime_probabilities_calibrated":False,**dict.fromkeys(ready.DENIED,False),
            "limitations":["Descriptive fixed rules and training-only empirical volatility quartiles, not a latent-state model.",
                           "Unique observed closes are not independent samples or complete capture.",
                           "No future labels, invented bars, economic evaluation, strategy changes or orders.",
                           "Observation gaps reset persistence; shock entry is immediate, other changes require two consecutive closes."]}
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("regime report exceeds budget")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("bundle","request","output"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--expected-manifest-sha256",required=True)
    parser.add_argument("--expected-request-sha256",required=True)
    args=parser.parse_args()
    try:
        if args.output.suffix.lower()!=".json" or args.output.exists() or args.bundle.resolve() in args.output.resolve().parents:
            raise ValueError("new JSON output outside preserved evidence required")
        result=report(args.bundle,args.expected_manifest_sha256,preserve.read(args.request,16384),args.expected_request_sha256)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],"new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError) as exc:
        parser.exit(2,"Market regime screen rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()

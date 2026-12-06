"""Paired later-window champion/challenger review; no automatic model promotion."""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import tempfile
from collections import defaultdict
from pathlib import Path

from scripts import agent_advanced_feature_engineering as eng
from scripts import agent_backup_integrity as backup
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_evidence_gateway as gateway
from scripts import agent_historical_training_dataset as dataset
from scripts import agent_institutional_readiness as ready
from scripts import agent_ml_benchmark as ml
from scripts import agent_model_training_experiment as experiment
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario
from scripts import agent_statistical_robustness as stats
from scripts.agent_memory import Journal

MODEL = "GTX_CHAMPION_CHALLENGER_RESEARCH_V1"
MAX_OUTPUT = 16*1024**2
MIN_BLOCKS = 10
BLOCK_SECONDS = 2*86400
MIN_JOINT_GAIN = .02
MAX_COMPONENT_DEGRADATION = .01
MIN_POSITIVE_BLOCK_FRACTION = .7
POLICY = {"champion":"ORIGINAL_11_5_VALIDATION_WINNER","challenger":"ORIGINAL_VALIDATION_RUNNER_UP",
          "minimum_joint_log_loss_gain":MIN_JOINT_GAIN,"maximum_component_loss_increase":MAX_COMPONENT_DEGRADATION,
          "block_seconds":BLOCK_SECONDS,"minimum_occupied_blocks":MIN_BLOCKS,
          "minimum_positive_block_fraction":MIN_POSITIVE_BLOCK_FRACTION,
          "require_positive_leave_one_block_out":True,"embargo_seconds":prob.EMBARGO}


def contract(raw,expected):
    if not isinstance(expected,str) or not gateway.HASH.fullmatch(expected) or preserve.digest(raw)!=expected:
        raise ValueError("retained comparison request digest mismatch")
    obj=forward.parse(raw,16384)
    if (not isinstance(obj,dict) or set(obj)!={"schema","experiment_report_sha256","comparison_checkpoint"}
            or type(obj["schema"]) is not int or obj["schema"]!=1):
        raise ValueError("invalid champion challenger contract")
    if not isinstance(obj["experiment_report_sha256"],str) or not gateway.HASH.fullmatch(obj["experiment_report_sha256"]):
        raise ValueError("invalid retained experiment report digest")
    forward.pin_check(obj["comparison_checkpoint"])
    return obj


def select(selection):
    scores=selection["objective_by_model"]
    if set(scores)!=set(ml.MODELS) or any(not math.isfinite(x) or x<0 for x in scores.values()):
        raise ValueError("invalid original validation objectives")
    order=sorted(ml.MODELS,key=lambda k:(scores[k],ml.MODELS.index(k)))
    if selection["candidate"]!=order[0]:
        raise ValueError("original champion selection mismatch")
    body={"champion":order[0],"challenger":order[1],"original_selection_sha256":selection["selection_sha256"],
          "original_validation_objectives":scores,"rule":"ORIGINAL_VALIDATION_ORDER"}
    body["pair_sha256"]=scenario.sha(body)
    return body


def paired_review(rows,predictions,pair):
    if not rows or len(rows)>ml.MAX_ROWS:
        raise ValueError("invalid comparison sample")
    ids=[r["row_id"] for r in rows]
    times=[r["decision_at"] for r in rows]
    if len(set(ids))!=len(ids) or any(a>=b for a,b in zip(times,times[1:])):
        raise ValueError("duplicate or unordered comparison origins")
    names=(pair["champion"],pair["challenger"])
    if len(set(names))!=2 or any(n not in ml.MODELS for n in names):
        raise ValueError("invalid champion challenger pair")
    normalized={}
    for name in names:
        if len(predictions[name])!=len(rows):
            raise ValueError("comparison prediction count mismatch")
        normalized[name]=[(ml.normalized(p,len(ml.CLASSES)),ml.normalized([1-e,e],2)[1])
                          for p,e in predictions[name]]
    ledger=[]
    groups=defaultdict(list)
    for i,row in enumerate(rows):
        entry={"row_id":row["row_id"],"decision_at_utc":row["decision_at"],"label":row["label"],
               "volatility_expansion":row["volatility_expansion"],
               "probabilities":{n:{"primary":dict(zip(ml.CLASSES,normalized[n][i][0],strict=True)),
                                  "expansion":normalized[n][i][1]} for n in names}}
        a,b=(stats.losses(entry,n) for n in names)
        delta=[x-y for x,y in zip(a,b,strict=True)]
        gain=delta[1]+delta[3]
        groups[row["decision_at"]//BLOCK_SECONDS].append(gain)
        ledger.append({**entry,"loss_reductions":dict(zip(stats.METRICS,delta,strict=True)),
                       "joint_log_loss_reduction":gain})
    metrics={n:ml.scores(rows,normalized[n]) for n in names}
    gains={k:metrics[names[0]][k]-metrics[names[1]][k] for k in stats.METRICS}
    joint=gains["multiclass_log_loss"]+gains["expansion_log_loss"]
    blocks=[{"utc_block_start":k*BLOCK_SECONDS,"count":len(v),"sum_gain":math.fsum(v),
             "mean_gain":math.fsum(v)/len(v)} for k,v in sorted(groups.items())]
    total=math.fsum(b["sum_gain"] for b in blocks)
    leave=[(total-b["sum_gain"])/(len(rows)-b["count"]) for b in blocks if b["count"]<len(rows)]
    positive=sum(b["mean_gain"]>0 for b in blocks)/len(blocks)
    checks={"minimum_joint_gain":joint>=MIN_JOINT_GAIN,
            "no_material_component_deterioration":all(v>=-MAX_COMPONENT_DEGRADATION for v in gains.values()),
            "minimum_occupied_blocks":len(blocks)>=MIN_BLOCKS,
            "positive_block_fraction":positive>=MIN_POSITIVE_BLOCK_FRACTION,
            "leave_one_block_out_positive":bool(leave) and min(leave)>0}
    sample=prob.summary(rows,prob.MIN_TEST,prob.MIN_TEST_CLASS)
    checks["sample_floor"]=sample["passes_minimum"]
    return {"status":"CHALLENGER_REVIEW_CANDIDATE" if all(checks.values()) else "CHALLENGER_REVIEW_CRITERIA_NOT_MET",
            "sample":sample,"metrics":metrics,"loss_reductions":gains,"joint_log_loss_reduction":joint,
            "block_diagnostics":{"blocks":blocks,"positive_fraction":positive,
                                 "leave_one_block_out_min":min(leave) if leave else None,
                                 "largest_block_fraction":max(b["count"] for b in blocks)/len(rows)},
            "review_checks":checks,"paired_ledger":ledger,"paired_ledger_sha256":scenario.sha(ledger)}


def report(original_bundle,original_digest,later_bundle,later_digest,dataset_raw,dataset_digest,raw,expected):
    plan=contract(raw,expected)
    req=dataset.request(dataset_raw)
    if req["monitor_checkpoint"] is None or plan["comparison_checkpoint"]["seq"]<=req["monitor_checkpoint"]["seq"]:
        raise ValueError("comparison checkpoint must follow original monitor")
    original,diag=experiment.report_with_diagnostics(original_bundle,original_digest,dataset_raw,dataset_digest)
    if ready.bind(original)!=plan["experiment_report_sha256"]:
        raise ValueError("retained experiment digest mismatch")
    pair=select(original["comparison"]["selection"]) if diag is not None else None
    first=preserve.verify(original_bundle,original_digest)
    manifest=preserve.verify(later_bundle,later_digest)
    anchor=manifest["snapshot"]["checkpoint"]
    bound=(manifest["snapshot"]["db_bytes"],manifest["snapshot"]["db_sha256"])
    source=req["source"]
    with tempfile.TemporaryDirectory(prefix="gtx-champion-challenger-") as folder:
        private=Path(folder)/preserve.DB
        backup.copy_bounded(Path(later_bundle)/preserve.DB,private)
        if backup.digest_file(private)!=bound:
            raise ValueError("later evidence database changed")
        events=Journal(private).history((anchor["seq"],anchor["event_hash"]))
        if len(events)!=anchor["seq"]:
            raise ValueError("later snapshot tip mismatch")
        original_anchor=first["snapshot"]["checkpoint"]
        ready.bound_prefix(events,original_anchor,source,manifest["source"])
        prefix=ready.bound_prefix(events,plan["comparison_checkpoint"],source,manifest["source"])
        if len(prefix)<=original_anchor["seq"]:
            raise ValueError("comparison must extend original preserved snapshot")
        previous=ready.bound_prefix(events,req["monitor_checkpoint"],source,manifest["source"])
        earliest=max(previous[-1]["event_time"],events[original_anchor["seq"]-1]["event_time"])+prob.EMBARGO
        if prefix[-1]["event_time"]<earliest:
            raise ValueError("comparison violates chronological embargo")
        body={"status":"BLOCKED_BY_ORIGINAL_EXPERIMENT","pair":pair,"comparison":None,"sample":None}
        if manifest["status"]=="PRESERVED_REVIEW_REQUIRED":
            body["status"]="BLOCKED_BY_LATER_AUDIT"
        elif diag is not None:
            old=dataset.checked_cohort(previous,source)
            new=dataset.checked_cohort(prefix,source)
            dataset.reconcile(old,new)
            part=dataset.partition("monitor",new,plan["comparison_checkpoint"],earliest)
            body.update(status="INSUFFICIENT_CHALLENGER_EVIDENCE",sample=part["sample"],
                        comparison_partition_sha256=part["partition_sha256"],unresolved=part["unresolved"],
                        eligible_origins=len(part["features"]))
            if part["sample"]["passes_minimum"]:
                fitted=diag["features"]["preprocessor"]
                features=[eng.extract(prefix[f["origin_seq"]-1],f,source) for f in part["features"]]
                transformed={"features":features,"labels":part["labels"],"cutoff_utc":part["cutoff_utc"],
                             "matrix":[{"row_id":f["row_id"],"values":eng.transform(f["features"],fitted)} for f in features]}
                rows=ml.resolved_rows(transformed,fitted["columns"])
                old_ids={f["row_id"] for p in diag["features"]["partitions"].values() for f in p["features"]}
                if any(r["row_id"] in old_ids or r["decision_at"]<earliest for r in rows):
                    raise ValueError("comparison overlaps original experiment")
                names=(pair["champion"],pair["challenger"])
                predictions=ml.predictions(rows,diag["frozen_baseline"],
                                           {n:diag["fitted_candidates"][n] for n in names if n in diag["fitted_candidates"]})
                comparison=paired_review(rows,predictions,pair)
                body.update(status=comparison["status"],comparison=comparison,
                            frozen_preprocessor_sha256=scenario.sha(fitted))
        if backup.digest_file(private)!=bound:
            raise ValueError("private later evidence changed")
    result={"schema":1,"model":MODEL,**body,"policy":POLICY,"source":source,
            "original_evidence_manifest_sha256":original_digest,"later_evidence_manifest_sha256":later_digest,
            "original_evidence_checkpoint":original_anchor,"comparison_checkpoint":plan["comparison_checkpoint"],
            "comparison_earliest_utc":earliest,"original_experiment_report_sha256":plan["experiment_report_sha256"],
            "original_experiment_status":original["status"],"dataset_request_sha256":dataset_digest,
            "comparison_request_sha256":expected,"comparison_used_for_pair_selection":False,
            "comparison_used_for_fit":False,"automatic_model_promotion_authorized":False,
            "challenger_promoted":False,"statistical_superiority_verified":False,**dict.fromkeys(ready.DENIED,False),
            "limitations":["Champion is a historical research candidate, not a deployed model.",
                           "Reconstructs original training fits; no new training on comparison evidence.",
                           "Comparison is retrospective and conditional on resolved origins; no preregistration proof.",
                           "Block stability and loss thresholds are descriptive review criteria, not significance tests.",
                           "No economic comparison, production model artifact or trading authority."]}
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("champion challenger report exceeds budget")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("original_bundle","later_bundle","dataset_request","comparison_request","output"):
        parser.add_argument("--"+name.replace("_","-"),type=Path,required=True)
    for name in ("original_sha256","later_sha256","dataset_request_sha256","comparison_request_sha256"):
        parser.add_argument("--"+name.replace("_","-"),required=True)
    args=parser.parse_args()
    try:
        if (args.output.suffix.lower()!=".json" or args.output.exists()
                or any(p.resolve() in args.output.resolve().parents for p in (args.original_bundle,args.later_bundle))):
            raise ValueError("new JSON output outside preserved bundles required")
        result=report(args.original_bundle,args.original_sha256,args.later_bundle,args.later_sha256,
                      preserve.read(args.dataset_request,16384),args.dataset_request_sha256,
                      preserve.read(args.comparison_request,16384),args.comparison_request_sha256)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],
                          "new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError,ImportError,Warning) as exc:
        parser.exit(2,"Champion challenger research rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()

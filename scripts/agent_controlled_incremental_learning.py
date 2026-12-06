"""Controlled incremental sufficient-statistic learning, with frozen retention and final tests."""
from __future__ import annotations

import argparse
import copy
import json
import sqlite3
import tempfile
from pathlib import Path

from scripts import agent_backup_integrity as backup
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_historical_training_dataset as dataset
from scripts import agent_institutional_readiness as ready
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario
from scripts import agent_memory

MODEL = "GTX_INCREMENTAL_CONDITIONAL_COUNTS_V1"
PINS = ("training_checkpoint","retention_checkpoint","update_checkpoint","evaluation_checkpoint")
MAX_ROWS = 10000
MAX_OUTPUT = 16*1024**2
METRICS = ("multiclass_brier","multiclass_log_loss","expansion_brier","expansion_log_loss")
MAX_RETENTION_LOSS = .01
MIN_FINAL_JOINT_GAIN = .02
POLICY = {"sample_policy":prob.policy(),"update_minimum":prob.MIN_TEST,
          "update_per_class":prob.MIN_TEST_CLASS,"maximum_retention_component_increase":MAX_RETENTION_LOSS,
          "minimum_final_joint_log_loss_gain":MIN_FINAL_JOINT_GAIN,
          "maximum_final_component_increase":MAX_RETENTION_LOSS,"prior_count_decay":False,
          "update_method":"EXACT_ADDITIVE_SUFFICIENT_STATISTICS"}


def request(raw):
    obj=forward.parse(raw,16384)
    if (not isinstance(obj,dict) or set(obj)!={"schema","source",*PINS}
            or type(obj["schema"]) is not int or obj["schema"]!=1):
        raise ValueError("invalid incremental request")
    prob.source_contract(obj["source"])
    pins=[forward.pin_check(obj[k]) for k in PINS]
    if any(a["seq"]>=b["seq"] for a,b in zip(pins,pins[1:])):
        raise ValueError("incremental checkpoints must increase")
    return obj


def empty():
    return {"count":0,"class_counts":dict.fromkeys(scenario.OUTCOMES,0),"expansion_count":0}


def add(bucket,row):
    bucket["count"]+=1
    bucket["class_counts"][row["label"]]+=1
    bucket["expansion_count"]+=int(row["volatility_expansion"])


def accumulate(previous,rows):
    """Internal copy-on-update adapter. Original counts are never mutated."""
    state=copy.deepcopy(previous) if previous is not None else {
        "global":empty(),"contexts":{},"origin_ids":[],"first_decision_at":None,"last_decision_at":None}
    used=set(state["origin_ids"])
    for row in rows:
        rid,t=row["event_hash"],row["decision_at"]
        if (not isinstance(rid,str) or not rid or type(t) is not int or t<0
                or rid in used or (state["last_decision_at"] is not None and t<=state["last_decision_at"])):
            raise ValueError("duplicate or unordered incremental origin")
        if (row["status"]!="RESOLVED" or row["label"] not in scenario.OUTCOMES
                or type(row["volatility_expansion"]) is not bool):
            raise ValueError("invalid incremental label")
        if len(used)>=MAX_ROWS:
            raise ValueError("incremental origin budget exceeded")
        add(state["global"],row)
        add(state["contexts"].setdefault(prob.features(row),empty()),row)
        state["origin_ids"].append(rid)
        used.add(rid)
        if state["first_decision_at"] is None:
            state["first_decision_at"]=t
        state["last_decision_at"]=t
    return state


def distribution(state):
    g=state["global"]
    n=g["count"]
    prior={k:(g["class_counts"][k]+1)/(n+len(scenario.OUTCOMES)) for k in scenario.OUTCOMES}
    expansion=(g["expansion_count"]+1)/(n+2)
    conditional={}
    for key,b in sorted(state["contexts"].items()):
        denom=b["count"]+prob.SHRINKAGE
        conditional[key]={"count":b["count"],
                          "primary":{k:(b["class_counts"][k]+prob.SHRINKAGE*prior[k])/denom for k in scenario.OUTCOMES},
                          "expansion":(b["expansion_count"]+prob.SHRINKAGE*expansion)/denom}
    return {"baseline":{"primary":prior,"expansion":expansion},"conditional":conditional}


def compare(rows,old,new):
    before=prob.metrics(rows,old,True)
    after=prob.metrics(rows,new,True)
    changes={k:after[k]-before[k] for k in METRICS}
    ledger=[]
    for row in rows:
        key=prob.features(row)
        ledger.append({"row_id":row["event_hash"],"decision_at_utc":row["decision_at"],
                       "label":row["label"],"volatility_expansion":row["volatility_expansion"],
                       "frozen_prediction":old["conditional"].get(key,old["baseline"]),
                       "updated_prediction":new["conditional"].get(key,new["baseline"])})
    return {"frozen_metrics":before,"updated_metrics":after,"loss_changes":changes,
            "joint_log_loss_gain":-changes["multiclass_log_loss"]-changes["expansion_log_loss"],
            "paired_ledger":ledger,"paired_ledger_sha256":scenario.sha(ledger)}


def learn(windows):
    """Internal adapter: all four windows have already been validated at own pins."""
    train,retention,update,final=windows
    seen=set()
    previous=None
    for rows in windows:
        ids={r["event_hash"] for r in rows}
        times=[r["decision_at"] for r in rows]
        if len(ids)!=len(rows) or ids&seen or any(a>=b for a,b in zip(times,times[1:])):
            raise ValueError("incremental window origin reuse or order violation")
        if times and previous is not None and times[0]<previous+prob.EMBARGO:
            raise ValueError("incremental chronological separation violated")
        if times:
            previous=times[-1]
        seen.update(ids)
    if len(seen)>MAX_ROWS:
        raise ValueError("incremental origin budget exceeded")
    samples={name:prob.summary(rows,prob.MIN_TRAIN if name=="training" else prob.MIN_TEST,
                               prob.MIN_TRAIN_CLASS if name=="training" else prob.MIN_TEST_CLASS)
             for name,rows in zip(("training","retention","update","evaluation"),windows,strict=True)}
    result={"status":"INSUFFICIENT_INCREMENTAL_EVIDENCE","samples":samples,
            "frozen_state":None,"updated_state":None,"retention":None,"evaluation":None,"review_checks":None}
    if not all(samples[n]["passes_minimum"] for n in ("training","retention","update")):
        return result
    frozen=accumulate(None,train)
    original=distribution(frozen)
    reference=prob.fit(train)
    if any(original[k]!=reference[k] for k in ("baseline","conditional")):
        raise ValueError("initial count model disagrees with GTX conditional fit")
    updated=accumulate(frozen,update)
    candidate=distribution(updated)
    # Both versions are frozen before reading test labels for metrics.
    versions={"frozen_state_sha256":scenario.sha(frozen),"updated_state_sha256":scenario.sha(updated),
              "frozen_probability_sha256":scenario.sha(original),"updated_probability_sha256":scenario.sha(candidate)}
    result.update(frozen_state=frozen,updated_state=updated,**versions,
                  update_rows_sha256=scenario.sha(update),retention=compare(retention,original,candidate))
    if not samples["evaluation"]["passes_minimum"]:
        return result
    evaluation=compare(final,original,candidate)
    checks={"retention_no_material_component_degradation":all(v<=MAX_RETENTION_LOSS for v in result["retention"]["loss_changes"].values()),
            "final_no_material_component_degradation":all(v<=MAX_RETENTION_LOSS for v in evaluation["loss_changes"].values()),
            "final_joint_gain":evaluation["joint_log_loss_gain"]>=MIN_FINAL_JOINT_GAIN}
    result.update(status="INCREMENTAL_REVIEW_CANDIDATE" if all(checks.values()) else "INCREMENTAL_REVIEW_CRITERIA_NOT_MET",
                  evaluation=evaluation,review_checks=checks)
    return result


def report(bundle,expected,raw,expected_request):
    if not isinstance(raw,bytes) or preserve.digest(raw)!=expected_request:
        raise ValueError("retained incremental request digest mismatch")
    req=request(raw)
    manifest=preserve.verify(bundle,expected)
    anchor=manifest["snapshot"]["checkpoint"]
    bound=(manifest["snapshot"]["db_bytes"],manifest["snapshot"]["db_sha256"])
    source=req["source"]
    with tempfile.TemporaryDirectory(prefix="gtx-incremental-") as folder:
        private=Path(folder)/preserve.DB
        backup.copy_bounded(Path(bundle)/preserve.DB,private)
        if backup.digest_file(private)!=bound:
            raise ValueError("preserved evidence changed")
        events=agent_memory.Journal(private).history((anchor["seq"],anchor["event_hash"]))
        if len(events)!=anchor["seq"]:
            raise ValueError("snapshot tip mismatch")
        prefixes=[ready.bound_prefix(events,req[k],source,manifest["source"]) for k in PINS]
        body={"status":"BLOCKED_BY_ANCHOR_AUDIT","comparison":None,"partitions":None}
        if manifest["status"]!="PRESERVED_REVIEW_REQUIRED":
            windows=[]
            partitions={}
            previous=None
            for key,prefix in zip(PINS,prefixes,strict=True):
                current=dataset.checked_cohort(prefix,source)
                earliest=0 if previous is None else previous["cutoff"]+prob.EMBARGO
                if current["cutoff"]<earliest:
                    raise ValueError("incremental windows violate embargo")
                if previous is not None:
                    dataset.reconcile(previous,current)
                part=dataset.partition("training" if key==PINS[0] else "monitor",current,req[key],earliest)
                rows=[r for r in prob.resolved(current) if r["decision_at"]>=earliest]
                if len(rows)!=part["sample"]["count"]:
                    raise ValueError("incremental resolved partition mismatch")
                windows.append(rows)
                partitions[key]={"partition_sha256":part["partition_sha256"],"checkpoint":req[key],
                                 "earliest_decision_utc":earliest,"cutoff_utc":part["cutoff_utc"],
                                 "eligible_origins":len(part["features"]),"unresolved":part["unresolved"]}
                previous=current
            comparison=learn(windows)
            body.update(status=comparison["status"],comparison=comparison,partitions=partitions)
        if backup.digest_file(private)!=bound:
            raise ValueError("private evidence changed")
    result={"schema":1,"model":MODEL,**body,"policy":POLICY,"source":source,
            "evidence_manifest_sha256":expected,"request_sha256":expected_request,
            "checkpoints":{k:req[k] for k in PINS},"retention_used_for_update":False,
            "evaluation_used_for_update":False,"automatic_model_promotion_authorized":False,
            "automatic_retraining_authorized":False,"model_artifact_deployed":False,**dict.fromkeys(ready.DENIED,False),
            "limitations":["Incremental GTX 9.6 count model only, not the GTX 11.5 ML champion.",
                           "Historical four-window experiment, no independently certified preregistration.",
                           "Retention comparison measures selected historical holdout loss, not proof against all forgetting.",
                           "Fixed review thresholds are descriptive, not statistical significance or economic validation.",
                           "No executable model serialization, live updates or trading authority."]}
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("incremental report exceeds budget")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("bundle","request","output"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--expected-manifest-sha256",required=True)
    parser.add_argument("--expected-request-sha256",required=True)
    args=parser.parse_args()
    try:
        if (args.output.suffix.lower()!=".json" or args.output.exists()
                or args.bundle.resolve() in args.output.resolve().parents):
            raise ValueError("new JSON output outside preserved evidence required")
        result=report(args.bundle,args.expected_manifest_sha256,preserve.read(args.request,16384),args.expected_request_sha256)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],"new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError) as exc:
        parser.exit(2,"Incremental research rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()

"""Task-level selection of conditional learning rules on disjoint chronological episodes."""
from __future__ import annotations

import argparse
import json
import sqlite3
import tempfile
from pathlib import Path

from scripts import agent_backup_integrity as backup
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_controlled_incremental_learning as inc
from scripts import agent_historical_training_dataset as dataset
from scripts import agent_institutional_readiness as ready
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal

MODEL = "GTX_EPISODIC_LEARNING_RULE_RESEARCH_V1"
PINS = ("training_checkpoint","meta_update_1_checkpoint","meta_test_1_checkpoint",
        "meta_update_2_checkpoint","meta_test_2_checkpoint","final_update_checkpoint","final_test_checkpoint")
METHODS = ("CUMULATIVE","FROZEN_HISTORY","RECENT_ONLY","BALANCED_BLEND")
MAX_OUTPUT = 16*1024**2
POLICY = {"methods":list(METHODS),"meta_episodes":2,"final_episodes":1,
          "selection_objective":"EQUAL_EPISODE_MEAN_JOINT_LOG_LOSS",
          "tie_break":"CUMULATIVE_THEN_DECLARED_ORDER","blend_recent_weight":.5,
          "sample_policy":prob.policy(),"test_labels_used_for_state":False}


def request(raw):
    obj=forward.parse(raw,16384)
    if (not isinstance(obj,dict) or set(obj)!={"schema","source",*PINS}
            or type(obj["schema"]) is not int or obj["schema"]!=1):
        raise ValueError("invalid meta-learning request")
    prob.source_contract(obj["source"])
    pins=[forward.pin_check(obj[k]) for k in PINS]
    if any(a["seq"]>=b["seq"] for a,b in zip(pins,pins[1:])):
        raise ValueError("meta-learning checkpoints must increase")
    return obj


def blend(a,b):
    def mix(x,y):
        return {"primary":{k:.5*x["primary"][k]+.5*y["primary"][k] for k in scenario.OUTCOMES},
                "expansion":.5*x["expansion"]+.5*y["expansion"]}
    return {"baseline":mix(a["baseline"],b["baseline"]),
            "conditional":{k:mix(a["conditional"].get(k,a["baseline"]),b["conditional"].get(k,b["baseline"]))
                           for k in sorted(set(a["conditional"])|set(b["conditional"]))}}


def candidates(history,updates):
    recent=inc.accumulate(None,updates)
    cumulative=inc.accumulate(history,updates)
    old,new=inc.distribution(history),inc.distribution(recent)
    models={"CUMULATIVE":inc.distribution(cumulative),"FROZEN_HISTORY":old,
            "RECENT_ONLY":new,"BALANCED_BLEND":blend(old,new)}
    return cumulative,models


def predictions(rows,model):
    return [{"row_id":r["event_hash"],"decision_at_utc":r["decision_at"],
             "probability":model["conditional"].get(prob.features(r),model["baseline"])}
            for r in rows]


def evaluate(rows,models,names):
    ledger={name:predictions(rows,models[name]) for name in names}
    metrics={name:prob.metrics(rows,models[name],True) for name in names}
    return {"metrics":metrics,"joint_log_loss":{k:v["multiclass_log_loss"]+v["expansion_log_loss"]
                                                for k,v in metrics.items()},
            "predictions":ledger,"predictions_sha256":scenario.sha(ledger),
            "outcomes":[{"row_id":r["event_hash"],"label":r["label"],
                         "volatility_expansion":r["volatility_expansion"]} for r in rows]}


def learn(windows):
    if len(windows)!=len(PINS):
        raise ValueError("seven meta-learning windows required")
    seen=set()
    last=None
    samples={}
    for i,(key,rows) in enumerate(zip(PINS,windows,strict=True)):
        ids={r["event_hash"] for r in rows}
        times=[r["decision_at"] for r in rows]
        if (len(ids)!=len(rows) or ids&seen or any(a>=b for a,b in zip(times,times[1:]))
                or (times and last is not None and times[0]<last+prob.EMBARGO)):
            raise ValueError("meta-learning origin reuse or chronology violation")
        if any(r["status"]!="RESOLVED" or r["label"] not in scenario.OUTCOMES
               or type(r["volatility_expansion"]) is not bool for r in rows):
            raise ValueError("invalid meta-learning label")
        seen.update(ids)
        if times:
            last=times[-1]
        samples[key]=prob.summary(rows,prob.MIN_TRAIN if i==0 else prob.MIN_TEST,
                                   prob.MIN_TRAIN_CLASS if i==0 else prob.MIN_TEST_CLASS)
    if len(seen)>inc.MAX_ROWS:
        raise ValueError("meta-learning origin budget exceeded")
    result={"status":"INSUFFICIENT_META_LEARNING_EVIDENCE","samples":samples,
            "meta_episodes":[],"selection":None,"final":None}
    if not all(samples[k]["passes_minimum"] for k in PINS[:5]):
        return result
    history=inc.accumulate(None,windows[0])
    for i in (1,3):
        before=scenario.sha(history)
        history,models=candidates(history,windows[i])
        result["meta_episodes"].append({"update_checkpoint_name":PINS[i],"test_checkpoint_name":PINS[i+1],
                                        "prior_state_sha256":before,"updated_state_sha256":scenario.sha(history),
                                        "model_sha256":{k:scenario.sha(v) for k,v in models.items()},
                                        **evaluate(windows[i+1],models,METHODS)})
    objectives={k:sum(e["joint_log_loss"][k] for e in result["meta_episodes"])/2 for k in METHODS}
    chosen=min(METHODS,key=lambda k:(objectives[k],METHODS.index(k)))
    selection={"method":chosen,"objectives":objectives,
               "meta_episodes_sha256":scenario.sha(result["meta_episodes"])}
    selection["selection_sha256"]=scenario.sha(selection)
    result["selection"]=selection
    if not all(samples[k]["passes_minimum"] for k in PINS[5:]):
        return result
    # The rule is selected before applying the final update and scoring the final test.
    before=scenario.sha(history)
    history,models=candidates(history,windows[5])
    names=tuple(dict.fromkeys((chosen,"CUMULATIVE","FROZEN_HISTORY")))
    final={"prior_state_sha256":before,"updated_state_sha256":scenario.sha(history),
           "model_sha256":{k:scenario.sha(models[k]) for k in names},
           **evaluate(windows[6],models,names)}
    final["selected_minus_cumulative_joint_loss"]=final["joint_log_loss"][chosen]-final["joint_log_loss"]["CUMULATIVE"]
    final["selected_minus_frozen_joint_loss"]=final["joint_log_loss"][chosen]-final["joint_log_loss"]["FROZEN_HISTORY"]
    result.update(status="HISTORICAL_META_LEARNING_COMPARISON",final=final)
    return result


def report(bundle,expected,raw,expected_request):
    if not isinstance(raw,bytes) or preserve.digest(raw)!=expected_request:
        raise ValueError("retained meta-learning request digest mismatch")
    req=request(raw)
    manifest=preserve.verify(bundle,expected)
    anchor=manifest["snapshot"]["checkpoint"]
    bound=(manifest["snapshot"]["db_bytes"],manifest["snapshot"]["db_sha256"])
    source=req["source"]
    with tempfile.TemporaryDirectory(prefix="gtx-meta-learning-") as folder:
        private=Path(folder)/preserve.DB
        backup.copy_bounded(Path(bundle)/preserve.DB,private)
        if backup.digest_file(private)!=bound:
            raise ValueError("preserved evidence changed")
        events=Journal(private).history((anchor["seq"],anchor["event_hash"]))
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
                    raise ValueError("meta-learning windows violate embargo")
                if previous is not None:
                    dataset.reconcile(previous,current)
                part=dataset.partition("training" if key==PINS[0] else "monitor",current,req[key],earliest)
                rows=[r for r in prob.resolved(current) if r["decision_at"]>=earliest]
                if len(rows)!=part["sample"]["count"]:
                    raise ValueError("meta-learning resolved partition mismatch")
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
            "checkpoints":{k:req[k] for k in PINS},
            "test_labels_used_for_state":False,"final_test_used_for_method_selection":False,
            "automatic_learning_rule_change_authorized":False,"automatic_model_promotion_authorized":False,
            "meta_learning_generalization_verified":False,**dict.fromkeys(ready.DENIED,False),
            "limitations":["Single-source historical episodic learning-rule selection, not neural meta-learning.",
                           "All methods start from the same cumulative history of update batches only.",
                           "Two meta episodes and one final episode are descriptive, not proof of cross-market transfer.",
                           "Resolved-origin selection and repeated model comparison can bias apparent improvement.",
                           "No independent prospective validation, economic evaluation, deployed models or orders."]}
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("meta-learning report exceeds budget")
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
        parser.exit(2,"Meta-learning research rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()

"""Preserved-evidence three-window model experiment with locked final comparison."""
from __future__ import annotations

import argparse
import json
import sqlite3
import tempfile
from pathlib import Path
from importlib.metadata import version
import platform

from scripts import agent_advanced_feature_engineering as eng
from scripts import agent_backup_integrity as backup
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_evidence_gateway as gateway
from scripts import agent_historical_training_dataset as dataset
from scripts import agent_institutional_readiness as ready
from scripts import agent_ml_benchmark as ml
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal

MODEL = "GTX_THREE_WINDOW_MODEL_EXPERIMENT_V1"
MAX_OUTPUT = 16*1024**2
REFERENCES = ("LAPLACE","GTX_CONDITIONAL")
POLICY = {"candidates":list(ml.MODELS),
          "selection_objective":"MULTICLASS_LOG_LOSS_PLUS_EXPANSION_LOG_LOSS",
          "tie_break":"FIXED_CANDIDATE_ORDER",
          "refit_after_selection":False,
          "sample_policy":prob.policy()}


def compare_with_diagnostics(train,validation,final):
    """Internal adapter over freshly reconstructed resolved matrix rows."""
    seen=set()
    previous=None
    for i,rows in enumerate((train,validation,final)):
        if not rows or len(rows)>ml.MAX_ROWS:
            raise ValueError("invalid experiment row count")
        ids={r["row_id"] for r in rows}
        if len(ids)!=len(rows) or ids&seen:
            raise ValueError("experiment origin reuse")
        seen.update(ids)
        times=[r["decision_at"] for r in rows]
        if any(a>=b for a,b in zip(times,times[1:])) or (
                previous is not None and times[0]<previous+prob.EMBARGO):
            raise ValueError("experiment chronological separation violated")
        previous=times[-1]
        minimum,per_class=(prob.MIN_TRAIN,prob.MIN_TRAIN_CLASS) if i==0 else (prob.MIN_TEST,prob.MIN_TEST_CLASS)
        if not prob.summary(rows,minimum,per_class)["passes_minimum"]:
            raise ValueError("experiment sample floor not met")
    baseline,fitted=ml.fit_candidates(train)
    predicted=ml.predictions(validation,baseline,fitted)
    metrics={k:ml.scores(validation,predicted[k]) for k in ml.MODELS}
    objective={k:metrics[k]["multiclass_log_loss"]+metrics[k]["expansion_log_loss"] for k in ml.MODELS}
    chosen=min(ml.MODELS,key=lambda k:(objective[k],ml.MODELS.index(k)))
    # Freeze the historical candidate before requesting any final predictions.
    selection={"candidate":chosen,"objective_by_model":objective,"validation_metrics":metrics,
               "training_rows_sha256":scenario.sha(train),"validation_rows_sha256":scenario.sha(validation),
               "reference_fit_sha256":scenario.sha(baseline),
               "candidate_parameters":{k:{"primary":ml.settings(k,len(ml.CLASSES)),
                                          "expansion":ml.settings(k,2)} for k in ml.MODELS[2:]}}
    selection["selection_sha256"]=scenario.sha(selection)
    final_predictions=ml.predictions(final,baseline,{chosen:fitted[chosen]} if chosen in fitted else {})
    policies=tuple(dict.fromkeys((*REFERENCES,chosen)))
    scores={k:ml.scores(final,final_predictions[k]) for k in policies}
    ledger=[{"row_id":r["row_id"],"decision_at_utc":r["decision_at"],
             "probabilities":{k:{"primary":dict(zip(ml.CLASSES,final_predictions[k][i][0],strict=True)),
                                 "expansion":final_predictions[k][i][1]} for k in policies}}
            for i,r in enumerate(final)]
    body={"selection":selection,"final_metrics":scores,"final_predictions":ledger,
            "final_predictions_sha256":scenario.sha(ledger),
            "final_resolved_rows_sha256":scenario.sha(final),
            "final_loss_reduction_vs_references":{k:{metric:scores[k][metric]-scores[chosen][metric]
                for metric in ("multiclass_brier","multiclass_log_loss","expansion_brier","expansion_log_loss")}
                for k in REFERENCES},
            "environment":{"python":platform.python_version(),
                           **{p:version(p) for p in ("numpy","scikit-learn","xgboost")}}}

    return body,{"reference_predictions":predicted[chosen],"monitor_predictions":final_predictions[chosen],
                 "frozen_baseline":baseline,"fitted_candidates":fitted}


def compare(train,validation,final):
    return compare_with_diagnostics(train,validation,final)[0]


def experiment_with_diagnostics(base,features,req):
    if features["base_dataset_body_sha256"]!=scenario.sha(base):
        raise ValueError("dataset feature binding mismatch")
    parts=features["partitions"]
    samples={k:parts[k]["sample"] for k in dataset.PARTITIONS}
    sufficient=features["preprocessor"] is not None and all(s["passes_minimum"] for s in samples.values())
    result={"status":"INSUFFICIENT_THREE_WINDOW_EVIDENCE","samples":samples,
            "dataset_body_sha256":scenario.sha(base),"feature_body_sha256":scenario.sha(features),
            "preprocessor":features["preprocessor"],"comparison":None,
            "model_training_performed":False}
    if not sufficient:
        return result,None
    columns=features["preprocessor"]["columns"]
    rows=[ml.resolved_rows(parts[k],columns) for k in dataset.PARTITIONS]
    comparison,diagnostics=compare_with_diagnostics(*rows)
    # Bind each prediction to the original causal scenario horizon and later label
    # without putting that metadata or label into the model input matrix.
    origins={r["row_id"]:r for r in base["partitions"]["monitor"]["features"]}
    labels={r["row_id"]:r for r in base["partitions"]["monitor"]["labels"]}
    witnesses=[]
    for pred in comparison["final_predictions"]:
        rid=pred["row_id"]
        origin,label=origins[rid],labels[rid]
        if pred["decision_at_utc"]!=origin["decision_at_utc"] or label["status"]!="RESOLVED":
            raise ValueError("final prediction origin binding mismatch")
        witnesses.append({"row_id":rid,"origin_seq":origin["origin_seq"],
                          "horizon_start_utc":origin["horizon_start_utc"],
                          "horizon_end_utc":origin["horizon_end_utc"],
                          "origin_contract_sha256":origin["origin_contract_sha256"],
                          "label":label})
    comparison["final_outcome_witnesses"]=witnesses
    comparison["final_outcome_witnesses_sha256"]=scenario.sha(witnesses)
    comparison["checkpoints"]={k:req[k+"_checkpoint"] for k in dataset.PARTITIONS}
    result.update(status="HISTORICAL_THREE_WINDOW_EXPERIMENT_SCORED",comparison=comparison,
                  model_training_performed=True)
    return result,{**diagnostics,"reference_rows":rows[1],"monitor_rows":rows[2]}


def experiment(base,features,req):
    return experiment_with_diagnostics(base,features,req)[0]


def report_with_diagnostics(bundle,expected,raw,expected_request):
    if (not isinstance(expected_request,str) or not gateway.HASH.fullmatch(expected_request)
            or not isinstance(raw,bytes) or preserve.digest(raw)!=expected_request):
        raise ValueError("retained dataset request digest mismatch")
    req=dataset.request(raw)
    if req["monitor_checkpoint"] is None:
        raise ValueError("explicit third checkpoint required")
    manifest=preserve.verify(bundle,expected)
    pin=manifest["snapshot"]["checkpoint"]
    bound=(manifest["snapshot"]["db_bytes"],manifest["snapshot"]["db_sha256"])
    with tempfile.TemporaryDirectory(prefix="gtx-model-experiment-") as folder:
        private=Path(folder)/preserve.DB
        backup.copy_bounded(Path(bundle)/preserve.DB,private)
        if backup.digest_file(private)!=bound:
            raise ValueError("verified evidence database changed")
        events=Journal(private).history((pin["seq"],pin["event_hash"]))
        if len(events)!=pin["seq"]:
            raise ValueError("snapshot does not end at anchor")
        for name in dataset.PARTITIONS:
            ready.bound_prefix(events,req[name+"_checkpoint"],req["source"],manifest["source"])
        diagnostics=None
        if manifest["status"]=="PRESERVED_REVIEW_REQUIRED":
            body={"status":"BLOCKED_BY_ANCHOR_AUDIT","samples":None,"comparison":None,
                  "model_training_performed":False}
        else:
            prefix=ready.bound_prefix(events,req["monitor_checkpoint"],req["source"],manifest["source"])
            base=dataset.build(prefix,req)
            features=eng.build_from_dataset(prefix,req,base)
            body,diagnostics=experiment_with_diagnostics(base,features,req)
            if diagnostics is not None:
                diagnostics["features"]=features
        if backup.digest_file(private)!=bound:
            raise ValueError("private research database changed")
    result={"schema":1,"model":MODEL,**body,
            "evidence_manifest_sha256":expected,"dataset_request_sha256":expected_request,
            "experiment_identity_sha256":scenario.sha({"model":MODEL,"evidence":expected,
                                                        "request":expected_request,"policy":POLICY}),
            "source":req["source"],"checkpoints":{k:req[k+"_checkpoint"] for k in dataset.PARTITIONS},
            "policy":POLICY,"model_artifact_saved":False,"model_selected":None,
            "final_window_used_for_fit":False,"final_window_used_for_candidate_selection":False,
            "validation_used_for_fit":False,"independent_timestamp_verified":False,
            "prospective_commitment_verified":False,"profitability_verified":False,
            "source_authentication_verified":False,"calibration_verified":False,"official_oos":False,
            "strategy_promotion_authorized":False,"new_order_authorized":False,
            "resource_acquisition_authorized":False,"journal_mutation_authorized":False,
            "limitations":["Historical experiment; retained digests do not prove preregistration time.",
                           "Final sample floor gates the experiment; final scores never rank or refit candidates.",
                           "All fitted estimators remain in memory; no executable serialization or deployment model.",
                           "Resolved complete-case origins only; no inference for omitted or unresolved origins.",
                           "Identity binds logical experiment inputs and policy, not an attested release.",
                           "Probabilities are not economic returns or independent prospective validation."]}
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("model experiment output exceeds budget")
    return result,diagnostics


def report(bundle,expected,raw,expected_request):
    return report_with_diagnostics(bundle,expected,raw,expected_request)[0]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("bundle","dataset_request","output"):
        parser.add_argument("--"+name.replace("_","-"),type=Path,required=True)
    for name in ("expected_manifest_sha256","expected_request_sha256"):
        parser.add_argument("--"+name.replace("_","-"),required=True)
    args=parser.parse_args()
    try:
        if (args.output.suffix.lower()!=".json" or args.output.exists()
                or args.bundle.resolve() in args.output.resolve().parents):
            raise ValueError("new JSON output outside preserved evidence required")
        result=report(args.bundle,args.expected_manifest_sha256,
                      preserve.read(args.dataset_request,dataset.MAX_REQUEST),args.expected_request_sha256)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],
                          "new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError,ImportError,Warning) as exc:
        parser.exit(2,"Model experiment rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()

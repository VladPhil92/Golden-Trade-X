"""Local forward shadow prediction commitments; never authorizes DEMO orders."""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from pathlib import Path

from scripts import agent_evidence_gateway as gateway
from scripts import agent_historical_training_dataset as dataset
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal, strict_json

MODEL = "GTX_FORWARD_SHADOW_COMMITMENT_V1"
MAX_REG = 128*1024
MAX_RECEIPTS = 1024
MAX_OUTPUT = 8*1024**2


def parse(raw, maximum):
    if not isinstance(raw,bytes) or not 0<len(raw)<=maximum:
        raise ValueError("commitment input byte budget exceeded")
    return strict_json(raw.decode("utf-8"))


def pin_check(pin):
    if (not isinstance(pin,dict) or set(pin)!={"seq","event_hash"}
            or type(pin["seq"]) is not int or not 1<=pin["seq"]<=10000
            or not isinstance(pin["event_hash"],str) or not gateway.HASH.fullmatch(pin["event_hash"])):
        raise ValueError("invalid checkpoint")
    return pin


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(obj):
    return scenario.encoded(obj)+b"\n"


def authority():
    return dict(new_order_authorized=False, resource_acquisition_authorized=False,
                journal_mutation_authorized=False, strategy_promotion_authorized=False,
                actual_demo_trades_verified=False, source_authentication_verified=False,
                independent_timestamp_verified=False, prospective_commitment_verified=False,
                profitability_verified=False, calibration_verified=False, official_oos=False)


def registration(events,raw):
    req = parse(raw,16384)
    if (not isinstance(req,dict) or set(req)!={"schema","source","declared_source_type",
            "training_checkpoint","registration_checkpoint","window_start_utc","window_end_utc"}
            or type(req["schema"]) is not int or req["schema"]!=1
            or req["declared_source_type"] not in ("DEMO_SHADOW","SYNTHETIC")):
        raise ValueError("invalid forward registration")
    source = prob.source_contract(req["source"])
    train_pin,reg_pin = map(pin_check,(req["training_checkpoint"],req["registration_checkpoint"]))
    if train_pin["seq"]>reg_pin["seq"]:
        raise ValueError("registration predates training")
    train = prob.pinned(events,train_pin)
    prefix = prob.pinned(events,reg_pin)
    train_data = dataset.checked_cohort(train,source)
    reg_data = dataset.checked_cohort(prefix,source)
    dataset.reconcile(train_data,reg_data)
    start,end = req["window_start_utc"],req["window_end_utc"]
    cutoff = prefix[-1]["event_time"]
    if (type(start) is not int or type(end) is not int or not cutoff<start
            or start<train[-1]["event_time"]+prob.EMBARGO
            or not 7*86400<=end-start<=90*86400):
        raise ValueError("invalid future window or embargo")
    frozen = prob.freeze(train,train_pin,source)
    return {"schema":1,"model":MODEL,"status":"LOCAL_PROTOCOL_FROZEN" if
            frozen["fit"]["status"]=="FROZEN_RESEARCH_MODEL" else "INSUFFICIENT_TRAINING_EVIDENCE",
            "request":req,"request_sha256":digest(raw),"registration_cutoff_utc":cutoff,
            "frozen_model":frozen,"registration_cohort_sha256":scenario.sha(reg_data),
            "policy":{"eligibility":"ALL_GREEDY_NONOVERLAPPING_ORIGINS_FULLY_INSIDE_WINDOW",
                      "require_all_commitments":True,"require_all_labels_resolved":True,
                      "sample_floor":prob.policy(),"max_commitments":MAX_RECEIPTS},
            **authority()}


def check_registration(events,raw,reg_raw,expected):
    if not isinstance(expected,str) or not gateway.HASH.fullmatch(expected):
        raise ValueError("externally retained registration digest required")
    parse(reg_raw,MAX_REG)
    if digest(reg_raw)!=expected:
        raise ValueError("registration digest mismatch")
    reg = registration(events,raw)
    if encoded(reg)!=reg_raw:
        raise ValueError("registration does not reproduce")
    return reg


def eligible(row,reg):
    req = reg["request"]
    horizon = row["contract"]["horizon"]
    return (row["seq"]>req["registration_checkpoint"]["seq"]
            and req["window_start_utc"]<=row["decision_at"]<horizon["start_utc"]
            <horizon["end_utc"]<=req["window_end_utc"])


def prediction(row,reg,registration_sha):
    """Only causal origin fields and frozen training distributions enter commitment."""
    if reg["status"]!="LOCAL_PROTOCOL_FROZEN":
        raise ValueError("training evidence insufficient for prediction")
    if not eligible(row,reg):
        raise ValueError("origin outside registered window")
    fit = reg["frozen_model"]["fit"]
    key = prob.features(row)
    conditional = fit["conditional"].get(key,fit["baseline"])
    def distribution(p):
        return {"primary":p["primary"],"expansion":p["expansion"]}
    return {"schema":1,"model":MODEL,"status":"LOCAL_PREDICTION_COMMITMENT",
            "registration_sha256":registration_sha,"model_sha256":reg["frozen_model"]["model_sha256"],
            "origin_checkpoint":{"seq":row["seq"],"event_hash":row["event_hash"]},
            "decision_at_utc":row["decision_at"],"horizon":row["contract"]["horizon"],
            "contract_sha256":scenario.sha(row["contract"]),"feature_bucket":key,
            "baseline":distribution(fit["baseline"]),"conditional":distribution(conditional),
            **authority()}


def commit(events,raw,reg_raw,expected,pin):
    reg = check_registration(events,raw,reg_raw,expected)
    prefix = prob.pinned(events,pin_check(pin))
    data = dataset.checked_cohort(prefix,reg["request"]["source"])
    rows = [r for r in data["rows"] if r["seq"]==pin["seq"]]
    if len(rows)!=1 or rows[0]["status"]!="UNRESOLVED" or data["cutoff"]>=rows[0]["contract"]["horizon"]["start_utc"]:
        raise ValueError("checkpoint is not an eligible pre-horizon origin")
    return prediction(rows[0],reg,expected)


def receipts(raw):
    obj = parse(raw,MAX_OUTPUT)
    if not isinstance(obj,list) or len(obj)>MAX_RECEIPTS:
        raise ValueError("invalid receipt list")
    result = {}
    previous = 0
    for row in obj:
        if not isinstance(row,dict) or set(row)!={"origin_checkpoint","prediction_sha256"}:
            raise ValueError("invalid prediction receipt")
        pin = pin_check(row["origin_checkpoint"])
        value = row["prediction_sha256"]
        if pin["seq"]<=previous or not isinstance(value,str) or not gateway.HASH.fullmatch(value):
            raise ValueError("unordered or invalid prediction receipt")
        result[pin["seq"]] = row
        previous = pin["seq"]
    return result


def reconcile(data,reg,expected,retained):
    rows = [r for r in data["rows"] if eligible(r,reg)]
    if len(rows)>MAX_RECEIPTS:
        raise ValueError("eligible origin budget exceeded")
    if set(retained)-{r["seq"] for r in rows}:
        raise ValueError("unexpected receipt origin")
    ledger = []
    matched = []
    for row in rows:
        receipt = retained.get(row["seq"])
        if receipt is not None:
            artifact = prediction(row,reg,expected)
            if (receipt["origin_checkpoint"]!=artifact["origin_checkpoint"]
                    or receipt["prediction_sha256"]!=digest(encoded(artifact))):
                raise ValueError("prediction commitment mismatch")
            matched.append(row)
        ledger.append({"origin_checkpoint":{"seq":row["seq"],"event_hash":row["event_hash"]},
                       "decision_at_utc":row["decision_at"],"commitment_status":"DIGEST_MATCH" if
                       receipt is not None else "MISSING_RECEIPT",
                       "outcome_status":row["status"],"primary_class":row["label"],
                       "volatility_expansion":row["volatility_expansion"],
                       "outcome_available_at":row["outcome_available_at"],
                       "outcome_evidence":row["outcome_evidence"]})
    resolved = [r for r in matched if r["status"]=="RESOLVED"]
    stats = prob.summary(resolved,prob.MIN_TEST,prob.MIN_TEST_CLASS)
    ended = data["cutoff"]>=reg["request"]["window_end_utc"]
    ready = (reg["status"]=="LOCAL_PROTOCOL_FROZEN" and ended and
             len(rows)==len(matched)==len(resolved) and stats["passes_minimum"])
    flags = []
    if not ended:
        flags.append("WINDOW_NOT_COMPLETE")
    if len(matched)!=len(rows):
        flags.append("MISSING_PREDICTION_RECEIPTS")
    if len(resolved)!=len(matched):
        flags.append("UNRESOLVED_COMMITTED_OUTCOMES")
    if not stats["passes_minimum"]:
        flags.append("INSUFFICIENT_SAMPLE")
    if reg["status"]!="LOCAL_PROTOCOL_FROZEN":
        flags.append("INSUFFICIENT_TRAINING")
    return {"status":"LOCAL_COMMITMENTS_RECONCILED_AND_SCORED" if ready else "INCOMPLETE_FORWARD_EVIDENCE",
            "eligible_origins":len(rows),"matched_receipts":len(matched),
            "resolved_committed":len(resolved),"sample":stats,"window_elapsed_at_checkpoint":ended,
            "ledger":ledger,"review_flags":flags,
            "conditional":prob.metrics(resolved,reg["frozen_model"]["fit"],True) if ready else None,
            "baseline":prob.metrics(resolved,reg["frozen_model"]["fit"],False) if ready else None}


def evaluate(events,raw,reg_raw,expected,receipt_raw,pin):
    reg = check_registration(events,raw,reg_raw,expected)
    prefix = prob.pinned(events,pin_check(pin))
    if pin["seq"]<=reg["request"]["registration_checkpoint"]["seq"]:
        raise ValueError("evaluation must follow registration")
    source = reg["request"]["source"]
    original = dataset.checked_cohort(prob.pinned(events,reg["request"]["registration_checkpoint"]),source)
    later = dataset.checked_cohort(prefix,source)
    dataset.reconcile(original,later)
    result = {"schema":1,"model":MODEL,**reconcile(later,reg,expected,receipts(receipt_raw)),
              "registration_sha256":expected,"receipts_sha256":digest(receipt_raw),
              "evaluation_checkpoint":pin,"evaluation_cohort_sha256":scenario.sha(later),
              "evaluation_exclusions":later["exclusions"],"declared_source_type":reg["request"]["declared_source_type"],
              **authority(),
              "limitations":["Local digest agreement does not prove independent receipt timestamps or broker identity.",
                             "No assertion that every actual capture opportunity was observed; cohort exclusions remain.",
                             "Model and predictions are reconstructible retrospectively; externally witnessed timing remains required.",
                             "Price-path labels only; no DEMO execution, actual P&L or prospective profitability."]}
    result["report_sha256"] = scenario.sha(result)
    if len(encoded(result))>MAX_OUTPUT:
        raise ValueError("forward report byte budget exceeded")
    return result


def read(path,limit):
    with path.open("rb") as stream:
        return stream.read(limit+1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action",required=True)
    for action in ("register","commit","evaluate"):
        p = sub.add_parser(action)
        for key in ("db","request","output"):
            p.add_argument("--"+key,type=Path,required=True)
        if action!="register":
            p.add_argument("--registration",type=Path,required=True)
            p.add_argument("--expected-sha256",required=True)
            p.add_argument("--checkpoint",type=Path,required=True)
        if action=="evaluate":
            p.add_argument("--receipts",type=Path,required=True)
    args = parser.parse_args()
    try:
        if args.output.suffix.lower()!=".json":
            raise ValueError("new JSON output required")
        raw = read(args.request,16384)
        req = parse(raw,16384)
        pin = pin_check(req["registration_checkpoint"] if args.action=="register" else
                        parse(read(args.checkpoint,16384),16384))
        events = Journal(args.db).history((pin["seq"],pin["event_hash"]))[:pin["seq"]]
        if args.action=="register":
            result = registration(events,raw)
        elif args.action=="commit":
            result = commit(events,raw,read(args.registration,MAX_REG),args.expected_sha256,pin)
        else:
            result = evaluate(events,raw,read(args.registration,MAX_REG),args.expected_sha256,
                              read(args.receipts,MAX_OUTPUT),pin)
        data = encoded(result)
        if len(data)>(MAX_OUTPUT if args.action=="evaluate" else MAX_REG):
            raise ValueError("artifact byte budget exceeded")
        with args.output.open("xb") as stream:
            stream.write(data)
        print(json.dumps({"status":result["status"],"artifact_sha256":digest(data),"new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError) as exc:
        parser.exit(2,"Forward shadow protocol rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()

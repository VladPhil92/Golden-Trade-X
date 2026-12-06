"""Signed shadow campaign reconciliation over preserved, pinned evidence.

No orders, live capture, actual witnessing or trusted clock certification.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import tempfile
from pathlib import Path

from scripts import agent_backup_integrity as backup
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_evidence_gateway as gateway
from scripts import agent_historical_training_dataset as dataset
from scripts import agent_independent_evidence_attestation as attest
from scripts import agent_institutional_readiness as ready
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal

MODEL = "GTX_SIGNED_SHADOW_CAMPAIGN_V1"
MAX_INDEX = 8*1024**2
MAX_OUTPUT = 16*1024**2


def campaign(raw,expected):
    obj=forward.parse(raw,16384)
    if not isinstance(expected,str) or not gateway.HASH.fullmatch(expected) or preserve.digest(raw)!=expected:
        raise ValueError("retained campaign digest mismatch")
    if (not isinstance(obj,dict) or set(obj)!={"schema","registration_sha256","trust_policy_sha256"}
            or type(obj["schema"]) is not int or obj["schema"]!=1):
        raise ValueError("invalid campaign contract")
    for name in ("registration_sha256","trust_policy_sha256"):
        if not isinstance(obj[name],str) or not gateway.HASH.fullmatch(obj[name]):
            raise ValueError("invalid campaign component digest")
    return obj


def index(raw):
    obj=forward.parse(raw,MAX_INDEX)
    if not isinstance(obj,list) or len(obj)>forward.MAX_RECEIPTS:
        raise ValueError("invalid signed prediction index")
    result={}
    previous=0
    for row in obj:
        if not isinstance(row,dict) or set(row)!={"origin_checkpoint","prediction_sha256","receipts"}:
            raise ValueError("invalid signed prediction entry")
        pin=forward.pin_check(row["origin_checkpoint"])
        if (pin["seq"]<=previous or not isinstance(row["prediction_sha256"],str)
                or not gateway.HASH.fullmatch(row["prediction_sha256"])
                or not isinstance(row["receipts"],list) or len(row["receipts"])>attest.MAX_WITNESSES
                or len(scenario.encoded(row["receipts"]))>attest.MAX_RECEIPTS):
            raise ValueError("invalid or unordered signed prediction entry")
        result[pin["seq"]]=row
        previous=pin["seq"]
    return result


def reconcile(data,reg,reg_raw,plan,policy_raw,registration_receipts,index_raw,*,events):
    reg_sha=plan["registration_sha256"]
    policy_sha=plan["trust_policy_sha256"]
    entries=index(index_raw)
    attest.trust_policy(policy_raw,policy_sha)
    if preserve.digest(reg_raw)!=reg_sha or forward.encoded(reg)!=reg_raw:
        raise ValueError("campaign registration binding mismatch")
    rows=[r for r in data["rows"] if forward.eligible(r,reg)]
    if len(rows)>forward.MAX_RECEIPTS or set(entries)-{r["seq"] for r in rows}:
        raise ValueError("unexpected signed prediction origin or origin budget exceeded")
    if reg["status"]!="LOCAL_PROTOCOL_FROZEN":
        if entries or forward.parse(registration_receipts,attest.MAX_RECEIPTS)!=[]:
            raise ValueError("insufficient registration cannot have signed commitments")
        registration=None
    else:
        registration=attest.report(reg_raw,"FORWARD_REGISTRATION",policy_raw,policy_sha,registration_receipts)
        ready.bind(registration)
    retained={}
    signed=[]
    for row in rows:
        entry=entries.get(row["seq"])
        if entry is None:
            signed.append({"origin_checkpoint":{"seq":row["seq"],"event_hash":row["event_hash"]},
                           "status":"MISSING_PREDICTION_ENTRY","attestation_sha256":None})
            continue
        artifact=forward.prediction(row,reg,reg_sha)
        artifact_raw=forward.encoded(artifact)
        if (entry["origin_checkpoint"]!=artifact["origin_checkpoint"]
                or entry["prediction_sha256"]!=preserve.digest(artifact_raw)):
            raise ValueError("signed prediction digest mismatch")
        # Bind the asserted pre-horizon origin to the actual journal prefix tip.
        event=events[row["seq"]-1]
        if (event["event_hash"]!=row["event_hash"] or
                event["event_time"]>=artifact["horizon"]["start_utc"]):
            raise ValueError("origin archive not recorded before horizon at pinned prefix")
        report=attest.report(artifact_raw,"FORWARD_PREDICTION",policy_raw,policy_sha,
                             scenario.encoded(entry["receipts"]))
        ready.bind(report)
        # A claimed receipt must also be no earlier than the archived origin.
        eligible_witnesses=sum(w["eligible_for_declared_quorum"] and
                               w["claimed_received_at_utc"]>=event["event_time"] for w in report["witnesses"])
        quorum=eligible_witnesses>=report["required_witnesses"]
        signed.append({"origin_checkpoint":artifact["origin_checkpoint"],
                       "status":"PINNED_WITNESS_SIGNATURE_QUORUM" if quorum else "INSUFFICIENT_WITNESS_QUORUM",
                       "attestation_sha256":report["report_sha256"],
                       "verified_signatures":report["verified_signatures"],
                       "eligible_witnesses":eligible_witnesses,
                       "origin_archive_time_utc":event["event_time"],
                       "witnesses":report["witnesses"]})
        if quorum:
            retained[row["seq"]]={"origin_checkpoint":entry["origin_checkpoint"],
                                  "prediction_sha256":entry["prediction_sha256"]}
    result=forward.reconcile(data,reg,reg_sha,retained)
    registration_quorum=registration is not None and registration["declared_signature_quorum_met"]
    complete=(registration_quorum and result["status"]=="LOCAL_COMMITMENTS_RECONCILED_AND_SCORED")
    flags=list(result["review_flags"])
    if not registration_quorum:
        flags.append("REGISTRATION_SIGNATURE_QUORUM_MISSING")
    if len(entries)!=len(retained):
        flags.append("PREDICTION_SIGNATURE_QUORUM_MISSING")
    if not complete:
        result["conditional"]=result["baseline"]=None
    # Keep local digest/timing screens distinct from independent timestamp proof.
    return {**result,"local_reconciliation_status":result["status"],
            "status":"SIGNED_SHADOW_SCREEN_SCORED" if complete else "INCOMPLETE_SIGNED_SHADOW_EVIDENCE",
            "review_flags":sorted(set(flags)),"registration_attestation":registration,
            "signed_prediction_ledger":signed,"submitted_prediction_entries":len(entries),
            "prediction_signature_quorums":len(retained),"registration_signature_quorum_met":registration_quorum}


def report(bundle,expected,request_raw,registration_raw,campaign_raw,expected_campaign,
           policy_raw,registration_receipts,index_raw,evaluation_pin):
    plan=campaign(campaign_raw,expected_campaign)
    pin=forward.pin_check(evaluation_pin)
    attest.trust_policy(policy_raw,plan["trust_policy_sha256"])
    index(index_raw)
    if not isinstance(forward.parse(registration_receipts,attest.MAX_RECEIPTS),list):
        raise ValueError("invalid registration receipts")
    manifest=preserve.verify(bundle,expected)
    anchor=manifest["snapshot"]["checkpoint"]
    bound=(manifest["snapshot"]["db_bytes"],manifest["snapshot"]["db_sha256"])
    with tempfile.TemporaryDirectory(prefix="gtx-shadow-campaign-") as folder:
        private=Path(folder)/preserve.DB
        backup.copy_bounded(Path(bundle)/preserve.DB,private)
        if backup.digest_file(private)!=bound:
            raise ValueError("preserved evidence database changed")
        events=Journal(private).history((anchor["seq"],anchor["event_hash"]))
        if len(events)!=anchor["seq"]:
            raise ValueError("snapshot does not end at anchor")
        req=forward.parse(request_raw,16384)
        prefix=ready.bound_prefix(events,pin,req["source"],manifest["source"])
        reg=forward.check_registration(prefix,request_raw,registration_raw,plan["registration_sha256"])
        if pin["seq"]<=reg["request"]["registration_checkpoint"]["seq"]:
            raise ValueError("evaluation must follow registration")
        if manifest["status"]=="PRESERVED_REVIEW_REQUIRED":
            result={"status":"BLOCKED_BY_ANCHOR_AUDIT","conditional":None,"baseline":None,
                    "review_flags":["ANCHOR_AUDIT_REVIEW_REQUIRED"]}
        else:
            original=dataset.checked_cohort(prob.pinned(prefix,reg["request"]["registration_checkpoint"]),
                                            req["source"])
            later=dataset.checked_cohort(prefix,req["source"])
            dataset.reconcile(original,later)
            result=reconcile(later,reg,registration_raw,plan,policy_raw,registration_receipts,index_raw,events=prefix)
            result["evaluation_cohort_sha256"]=scenario.sha(later)
            result["evaluation_exclusions"]=later["exclusions"]
        if backup.digest_file(private)!=bound:
            raise ValueError("private evidence changed")
    result={"schema":1,"model":MODEL,**result,"campaign_sha256":expected_campaign,
            "evidence_manifest_sha256":expected,"source":req["source"],"evaluation_checkpoint":pin,
            "declared_source_type":reg["request"]["declared_source_type"],
            "registration_sha256":plan["registration_sha256"],"trust_policy_sha256":plan["trust_policy_sha256"],
            "request_sha256":preserve.digest(request_raw),"registration_receipts_sha256":preserve.digest(registration_receipts),
            "prediction_index_sha256":preserve.digest(index_raw),
            "witness_independence_verified":False,"trusted_timestamp_authority_verified":False,
            "trust_policy_externally_authenticated":False,"capture_completeness_verified":False,
            "actual_account_pnl":None,"campaign_start_authorized":False,**dict.fromkeys(ready.DENIED,False),
            "limitations":["Signed claimed times are not certified timestamps or proof of prospective existence.",
                           "Reconstructs the GTX 9.6 frozen statistical model, not the 11.5 ML candidate.",
                           "All eligible observed origins remain in the denominator; unobserved opportunities are unknown.",
                           "The campaign contract does not prove that it or the trust policy existed before the window.",
                           "Offline evaluation only; no receipt collection, scheduler, broker access or orders."]}
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("shadow campaign output exceeds budget")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("bundle","request","registration","campaign","trust_policy","registration_receipts",
                 "prediction_index","evaluation_checkpoint","output"):
        parser.add_argument("--"+name.replace("_","-"),type=Path,required=True)
    for name in ("expected_manifest_sha256","expected_campaign_sha256"):
        parser.add_argument("--"+name.replace("_","-"),required=True)
    args=parser.parse_args()
    try:
        if (args.output.suffix.lower()!=".json" or args.output.exists()
                or args.bundle.resolve() in args.output.resolve().parents):
            raise ValueError("new JSON output outside evidence required")
        result=report(args.bundle,args.expected_manifest_sha256,preserve.read(args.request,16384),
                      preserve.read(args.registration,forward.MAX_REG),preserve.read(args.campaign,16384),
                      args.expected_campaign_sha256,preserve.read(args.trust_policy,attest.MAX_POLICY),
                      preserve.read(args.registration_receipts,attest.MAX_RECEIPTS),
                      preserve.read(args.prediction_index,MAX_INDEX),
                      forward.parse(preserve.read(args.evaluation_checkpoint,16384),16384))
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],
                          "new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError) as exc:
        parser.exit(2,"Shadow campaign rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()

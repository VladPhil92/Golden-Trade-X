"""Verified evidence-to-research pipeline; never grants trading authority."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import tempfile
from pathlib import Path

from scripts import agent_advanced_feature_engineering as eng
from scripts import agent_backup_integrity as backup
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_historical_training_dataset as dataset
from scripts import agent_institutional_readiness as ready
from scripts import agent_ml_benchmark as ml
from scripts import agent_scenario_intelligence as scenario
from scripts import agent_strategy_selection as selection
from scripts.agent_memory import Journal

MODEL = "GTX_UNIFIED_EMPIRICAL_PIPELINE_V1"
MANIFEST = "pipeline-manifest.json"
AUDIT = "empirical-audit.json"
DATASET = "historical-dataset.json"
FEATURES = "advanced-features.json"
BENCHMARK = "ml-benchmark.json"
READINESS = "institutional-readiness.json"
LIMITS = {AUDIT:8*1024**2, DATASET:dataset.MAX_OUTPUT, FEATURES:eng.MAX_OUTPUT,
          BENCHMARK:ml.MAX_OUTPUT, READINESS:ready.MAX_OUTPUT}
MAX_MANIFEST = 65536
MAX_TOTAL = 128*1024**2


def stage(report, raw, key, limit):
    result = dict(report)
    result["request_sha256"] = preserve.digest(raw)
    result[key] = scenario.sha(result)
    ready.bind(result,key)
    data = preserve.encoded(result)
    if len(data)>limit:
        raise ValueError("research stage output exceeds limit")
    return result,data


def input_hashes(dataset_raw,walk_raw,capital_inputs,forward_inputs,registration_sha256,execution_raw):
    result = {}
    for name,raw in (("dataset_request",dataset_raw),("walk_request",walk_raw),
                     ("execution_request",execution_raw)):
        if raw is not None:
            if not isinstance(raw,bytes) or not 0<len(raw)<=16384:
                raise ValueError("invalid research request bytes: "+name)
            result[name] = preserve.digest(raw)
    for names,values,limits in (
            (ready.CAPITAL_NAMES,capital_inputs,(16384,selection.MAX_BYTES,selection.MAX_BYTES,
                                                selection.MAX_BYTES,selection.MAX_BYTES,16384)),
            (ready.FORWARD_NAMES,forward_inputs,(16384,128*1024,8*1024**2,16384))):
        if values is None:
            continue
        if len(values)!=len(names):
            raise ValueError("incomplete research input group")
        for name,raw,limit in zip(names,values,limits,strict=True):
            if not isinstance(raw,bytes) or not 0<len(raw)<=limit:
                raise ValueError("invalid research input bytes: "+name)
            result[name] = preserve.digest(raw)
    if (forward_inputs is None)!=(registration_sha256 is None):
        raise ValueError("forward group requires retained registration digest")
    if registration_sha256 is not None:
        if not isinstance(registration_sha256,str) or not preserve.gateway.HASH.fullmatch(registration_sha256):
            raise ValueError("invalid retained registration digest")
        result["retained_registration_sha256"] = registration_sha256
    return result


def build(bundle, expected, *, dataset_raw=None, walk_raw=None, capital_inputs=None,
          forward_inputs=None, registration_sha256=None, execution_raw=None):
    """Recompute only from a verified bundle and explicit original requests."""
    hashes = input_hashes(dataset_raw,walk_raw,capital_inputs,forward_inputs,
                          registration_sha256,execution_raw)
    manifest = preserve.verify(bundle,expected)
    bundle = Path(bundle)
    audit_raw = preserve.read(bundle/preserve.AUDIT_REQUEST,16384)
    audit_bytes = preserve.read(bundle/preserve.AUDIT,LIMITS[AUDIT])
    for name,raw in ((preserve.AUDIT_REQUEST,audit_raw),(preserve.AUDIT,audit_bytes)):
        if manifest["artifacts"][name] != {"bytes":len(raw),"sha256":preserve.digest(raw)}:
            raise ValueError("verified evidence artifact changed")
    artifacts = {AUDIT:audit_bytes}
    anchor = manifest["snapshot"]["checkpoint"]
    source = manifest["source"]
    states = {name:{"status":"NOT_PROVIDED","artifact":None}
              for name in ("dataset","features","benchmark")}
    with tempfile.TemporaryDirectory(prefix="gtx-pipeline-") as folder:
        private = Path(folder)/preserve.DB
        backup.copy_bounded(bundle/preserve.DB,private)
        if backup.digest_file(private)!=(manifest["snapshot"]["db_bytes"],manifest["snapshot"]["db_sha256"]):
            raise ValueError("verified evidence database changed")
        events = Journal(private).history((anchor["seq"],anchor["event_hash"]))
        if len(events)!=anchor["seq"]:
            raise ValueError("snapshot does not end at anchor")
        req = None
        if dataset_raw is not None:
            req = dataset.request(dataset_raw)
            # Check every declared pin, even if a later audit blocks computation.
            for k in dataset.PARTITIONS:
                pin = req[k+"_checkpoint"]
                if pin is not None:
                    ready.bound_prefix(events,pin,req["source"],source)
        if req is not None:
            if manifest["status"]=="PRESERVED_REVIEW_REQUIRED":
                for item in states.values():
                    item["status"]="BLOCKED_BY_ANCHOR_AUDIT"
            else:
                prefix = ready.bound_prefix(events,req["monitor_checkpoint"] or req["evaluation_checkpoint"],
                                            req["source"],source)
                base = dataset.build(prefix,req)
                features = eng.build_from_dataset(prefix,req,base)
                benchmark = ml.build_from_features(features,req)
                if features["base_dataset_body_sha256"]!=scenario.sha(base) or (
                        benchmark["advanced_feature_body_sha256"]!=scenario.sha(features)):
                    raise ValueError("research stage binding mismatch")
                for name,filename,body,key in (
                        ("dataset",DATASET,base,"dataset_sha256"),
                        ("features",FEATURES,features,"report_sha256"),
                        ("benchmark",BENCHMARK,benchmark,"report_sha256")):
                    report,data = stage(body,dataset_raw,key,LIMITS[filename])
                    artifacts[filename]=data
                    states[name]={"status":report["status"],"artifact":filename,"body_sha256":report[key]}
        assessment = ready.build(private,audit_raw=audit_raw,walk_raw=walk_raw,
                                 capital_inputs=capital_inputs,forward_inputs=forward_inputs,
                                 registration_sha256=registration_sha256,execution_raw=execution_raw)
        ready.bind(assessment)
        if assessment["anchor"]["checkpoint"]!=anchor or assessment["anchor"]["source"]!=source:
            raise ValueError("readiness anchor mismatch")
        original = preserve.forward.parse(audit_bytes,LIMITS[AUDIT])
        if assessment["sections"]["data"]["report_sha256"]!=ready.bind(original):
            raise ValueError("readiness audit binding mismatch")
        artifacts[READINESS] = preserve.encoded(assessment)
        if len(artifacts[READINESS])>LIMITS[READINESS]:
            raise ValueError("readiness artifact exceeds limit")
        if backup.digest_file(private)!=(manifest["snapshot"]["db_bytes"],manifest["snapshot"]["db_sha256"]):
            raise ValueError("private evidence changed during research")
    result = {"schema":1,"model":MODEL,
              "status":"PIPELINE_RESEARCH_ONLY",
              "evidence_manifest_sha256":expected,"source":source,"checkpoint":anchor,
              "preservation_status":manifest["status"],"input_hashes":hashes,
              "stages":states,"assessment_status":assessment["status"],
              "assessment_sections":{k:{"scope":v["scope"],"status":v["status"]}
                                     for k,v in assessment["sections"].items()},
              "artifacts":{k:{"bytes":len(v),"sha256":preserve.digest(v)} for k,v in artifacts.items()},
              "outstanding_independent_requirements":assessment["outstanding_independent_requirements"],
              "same_policy_end_to_end_verified":False,**dict.fromkeys(ready.DENIED,False),
              "limitations":["A completed pipeline is not a successful financial validation.",
                             "Original requests remain external; stage reports bind their exact bytes.",
                             "Different historical models and economic policies are not interchangeable.",
                             "Local checks do not authenticate timestamps, release or source.",
                             "No broker access, automatic resumption, model promotion or execution."]}
    artifacts[MANIFEST] = preserve.encoded(result)
    if len(artifacts[MANIFEST])>MAX_MANIFEST or sum(map(len,artifacts.values()))>MAX_TOTAL:
        raise ValueError("pipeline output budget exceeded")
    return result,artifacts


def create(bundle,expected,destination,**kwargs):
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError("destination already exists")
    if Path(bundle).resolve() in (destination.resolve(),*destination.resolve().parents):
        raise ValueError("destination must be outside preserved evidence")
    result,artifacts = build(bundle,expected,**kwargs)
    destination.mkdir(mode=0o700,exist_ok=False)
    for name,raw in artifacts.items():
        with (destination/name).open("xb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    return result,preserve.digest(artifacts[MANIFEST])


def verify(directory,expected):
    """Verify exact output bytes against retained manifest, not rerun research."""
    directory=Path(directory)
    if not isinstance(expected,str) or not preserve.gateway.HASH.fullmatch(expected):
        raise ValueError("retained pipeline digest required")
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("invalid output directory")
    path=directory/MANIFEST
    if path.is_symlink() or not path.is_file():
        raise ValueError("missing pipeline manifest")
    raw=preserve.read(path,MAX_MANIFEST)
    if preserve.digest(raw)!=expected:
        raise ValueError("pipeline manifest digest mismatch")
    obj=preserve.forward.parse(raw,MAX_MANIFEST)
    if obj["model"]!=MODEL or obj["schema"]!=1 or any(obj.get(k) is not False for k in ready.DENIED):
        raise ValueError("invalid pipeline manifest")
    declared=obj["artifacts"]
    if not {AUDIT,READINESS}<=set(declared)<=set(LIMITS) or (
            {p.name for p in directory.iterdir()}!=set(declared)|{MANIFEST}):
        raise ValueError("unexpected or incomplete output files")
    total=len(raw)
    for name,spec in declared.items():
        path=directory/name
        if path.is_symlink() or not path.is_file():
            raise ValueError("ordinary output file required")
        data=preserve.read(path,LIMITS[name])
        total+=len(data)
        if spec!={"bytes":len(data),"sha256":preserve.digest(data)}:
            raise ValueError("pipeline artifact digest mismatch: "+name)
    if total>MAX_TOTAL:
        raise ValueError("pipeline output budget exceeded")
    return obj


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    p=sub.add_parser("create")
    for key in ("bundle","destination","dataset_request","walk_request","execution_request",
                *ready.CAPITAL_NAMES,*ready.FORWARD_NAMES):
        p.add_argument("--"+key.replace("_","-"),type=Path,required=key in ("bundle","destination"))
    p.add_argument("--expected-manifest-sha256",required=True)
    p.add_argument("--registration-sha256")
    p=sub.add_parser("verify")
    p.add_argument("--directory",type=Path,required=True)
    p.add_argument("--expected-manifest-sha256",required=True)
    args=parser.parse_args()
    try:
        if args.action=="verify":
            result=verify(args.directory,args.expected_manifest_sha256)
            sha=args.expected_manifest_sha256
        else:
            def optional(path):
                return None if path is None else preserve.read(path,16384)
            cap=ready.read_group(args,ready.CAPITAL_NAMES,(16384,selection.MAX_BYTES,selection.MAX_BYTES,
                                                         selection.MAX_BYTES,selection.MAX_BYTES,16384))
            fwd=ready.read_group(args,ready.FORWARD_NAMES,(16384,128*1024,8*1024**2,16384))
            result,sha=create(args.bundle,args.expected_manifest_sha256,args.destination,
                             dataset_raw=optional(args.dataset_request),walk_raw=optional(args.walk_request),
                             capital_inputs=cap,forward_inputs=fwd,registration_sha256=args.registration_sha256,
                             execution_raw=optional(args.execution_request))
        print(json.dumps({"status":result["status"],"pipeline_manifest_sha256":sha,
                          "stages":result["stages"],"new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError,ImportError,Warning) as exc:
        parser.exit(2,"Unified research pipeline rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()

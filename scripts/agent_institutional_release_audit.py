"""GTX 11 research release review: verify local artifacts, never authorize deployment."""
from __future__ import annotations

import argparse
import ast
import json
import sqlite3
import tempfile
from pathlib import Path

from scripts import agent_backup_integrity as backup
from scripts import agent_capability_registry as registry
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_computational_benchmark as perf
from scripts import agent_evidence_gateway as gateway
from scripts import agent_historical_data_expansion as expansion
from scripts import agent_independent_evidence_attestation as attest
from scripts import agent_institutional_readiness as ready
from scripts import agent_model_economic_integration as economics
from scripts import agent_model_training_experiment as experiment
from scripts import agent_prospective_shadow_campaign as shadow
from scripts import agent_research_worker_guard as guard
from scripts import agent_scenario_intelligence as scenario
from scripts import agent_unified_empirical_pipeline as pipeline
from scripts.agent_memory import Journal
from scripts.dependency_lock_check import validate_dependency_lock

MODEL = "GTX_11_RESEARCH_RELEASE_AUDIT_V1"
MAX_OUTPUT = 2*1024**2
MAX_SOURCE = 2*1024**2
MAX_SOURCE_TOTAL = 32*1024**2
PHASE_MODULES = {
    "11.1":"capture_evidence_preservation",
    "11.2":"unified_empirical_pipeline",
    "11.3":"historical_data_expansion",
    "11.4":"computational_benchmark",
    "11.5":"model_training_experiment",
    "11.6":"model_economic_integration",
    "11.7":"independent_evidence_attestation",
    "11.8":"research_worker_guard",
    "11.9":"prospective_shadow_campaign",
    "11.10":"institutional_release_audit",
}
REPORT_TYPES = {
    "performance":(perf.MODEL,perf.MAX_OUTPUT),
    "model_experiment":(experiment.MODEL,experiment.MAX_OUTPUT),
    "model_economics":(economics.MODEL,economics.MAX_OUTPUT),
    "attestation":(attest.MODEL,attest.MAX_OUTPUT),
    "shadow_campaign":(shadow.MODEL,shadow.MAX_OUTPUT),
}
BUNDLES=("evidence","pipeline","expansion","worker")
REQUIRED_WORKFLOWS=("CI","Security","Reproducible Validation","MQL5 Windows Verification")


def ordinary(root,relative,limit):
    path=root/relative
    if any(p.is_symlink() for p in (path,*path.parents) if p!=root and root in p.parents):
        raise ValueError("unsafe source path: "+relative)
    if not path.is_file():
        raise ValueError("missing source file: "+relative)
    return preserve.read(path,limit)


def technical(root):
    root=Path(root).resolve(strict=True)
    raw=ordinary(root,registry.REGISTRY_PATH,128*1024)
    permissions=ordinary(root,registry.PERMISSIONS_PATH,128*1024)
    inv=registry.report(root,raw,permissions)["inventory"]
    catalog=inv["capabilities"]
    files={registry.REGISTRY_PATH,registry.PERMISSIONS_PATH,"requirements.txt",
           "config/campaign_requirements.lock","scripts/dependency_lock_check.py",
           ".github/workflows/ci.yml",".github/workflows/security.yml",
           ".github/workflows/reproducibility.yml",".github/workflows/mql5-windows.yml","README.md"}
    files.update(p for c in catalog.values() for p in c["modules"])
    phases={}
    flags=[]
    for number,stem in PHASE_MODULES.items():
        module="scripts/agent_"+stem+".py"
        test="tests/test_agent_"+stem+".py"
        files.update((module,test))
        listed=[name for name,cap in catalog.items() if module in cap["modules"]]
        phases[number]={"module":module,"test_file":test,"registered":len(listed)==1,
                        "test_file_present":(root/test).is_file(),"test_execution_verified":False}
        if len(listed)!=1:
            flags.append("PHASE_MODULE_NOT_REGISTERED:"+number)
    if inv["uncatalogued_modules"] or inv["missing_registered_modules"]:
        flags.append("CAPABILITY_INVENTORY_MISMATCH")
    fingerprints={}
    total=0
    for relative in sorted(files):
        try:
            data=ordinary(root,relative,MAX_SOURCE)
        except (ValueError,OSError):
            flags.append("SOURCE_UNAVAILABLE:"+relative)
            continue
        total+=len(data)
        if total>MAX_SOURCE_TOTAL:
            raise ValueError("source fingerprint budget exceeded")
        fingerprints[relative]={"bytes":len(data),"sha256":preserve.digest(data)}
        if relative.endswith(".py"):
            try:
                ast.parse(data,filename=relative)
            except (SyntaxError,ValueError,RecursionError):
                flags.append("SOURCE_SYNTAX_REVIEW:"+relative)
    if (fingerprints.get(registry.REGISTRY_PATH,{}).get("sha256")!=preserve.digest(raw)
            or fingerprints.get(registry.PERMISSIONS_PATH,{}).get("sha256")!=preserve.digest(permissions)):
        raise ValueError("registry or permissions changed during audit")
    # Check exact direct lock without changing any frozen campaign configuration.
    if {"requirements.txt","config/campaign_requirements.lock"}<=set(fingerprints):
        with tempfile.TemporaryDirectory(prefix="gtx-release-lock-") as folder:
            temp=Path(folder)
            for name in ("requirements.txt","config/campaign_requirements.lock"):
                data=ordinary(root,name,MAX_SOURCE)
                if preserve.digest(data)!=fingerprints[name]["sha256"]:
                    raise ValueError("dependency manifest changed during audit")
                target=temp/Path(name).name
                target.write_bytes(data)
            lock_errors=validate_dependency_lock(temp/"requirements.txt",temp/"campaign_requirements.lock")
    else:
        lock_errors=["dependency manifests unavailable"]
    if lock_errors:
        flags.append("DEPENDENCY_LOCK_REVIEW_REQUIRED")
    if any(not v["inventory_ready"] for v in catalog.values()):
        flags.append("LOCAL_RUNTIME_METADATA_REVIEW_REQUIRED")
    for name,info in fingerprints.items():
        if preserve.digest(ordinary(root,name,MAX_SOURCE))!=info["sha256"]:
            raise ValueError("source changed during audit")
    return {"status":"LOCAL_TECHNICAL_SCREEN_COMPLETE" if not flags else "LOCAL_TECHNICAL_REVIEW_REQUIRED",
            "review_flags":sorted(set(flags)),"phase_inventory":phases,
            "registered_modules":inv["registered_module_count"],"capability_groups":len(catalog),
            "capabilities_requiring_review":[k for k,v in catalog.items() if not v["inventory_ready"]],
            "dependency_lock_errors":lock_errors,"source_scope":"REGISTERED_AGENT_MODULES_PHASE_TESTS_AND_SELECTED_CONFIG",
            "source_fingerprints":fingerprints,"source_scope_sha256":scenario.sha(fingerprints),
            "required_ci_workflows":list(REQUIRED_WORKFLOWS),"ci_results_authenticated":False,
            "tests_executed_by_audit":False,"full_repository_release_attested":False}


def retained(raw,expected,name):
    model,limit=REPORT_TYPES[name]
    if not isinstance(expected,str) or not gateway.HASH.fullmatch(expected) or preserve.digest(raw)!=expected:
        raise ValueError("retained report byte digest mismatch: "+name)
    obj=preserve.forward.parse(raw,limit)
    if (not isinstance(obj,dict) or type(obj.get("schema")) is not int or obj["schema"]!=1
            or obj.get("model")!=model):
        raise ValueError("unexpected report model: "+name)
    ready.bind(obj)
    return obj


def verify_anchor(bundle,expected,manifest,objects):
    pin=manifest["snapshot"]["checkpoint"]
    with tempfile.TemporaryDirectory(prefix="gtx-release-anchor-") as folder:
        private=Path(folder)/preserve.DB
        backup.copy_bounded(Path(bundle)/preserve.DB,private)
        bound=(manifest["snapshot"]["db_bytes"],manifest["snapshot"]["db_sha256"])
        if backup.digest_file(private)!=bound:
            raise ValueError("preserved database changed")
        events=Journal(private).history((pin["seq"],pin["event_hash"]))
        if len(events)!=pin["seq"]:
            raise ValueError("preserved journal tip mismatch")
        for name,obj in objects.items():
            if name in ("model_experiment","model_economics","shadow_campaign"):
                if obj["evidence_manifest_sha256"]!=expected:
                    raise ValueError("report evidence anchor mismatch: "+name)
                pins=(obj["evaluation_checkpoint"],) if name=="shadow_campaign" else (
                    obj["checkpoints"]["training"],obj["checkpoints"]["evaluation"],obj["checkpoints"]["monitor"])
                for cp in pins:
                    ready.bound_prefix(events,cp,obj["source"],manifest["source"])
            elif name=="performance" and obj["research"] is not None:
                research=obj["research"]
                if research["evidence_manifest_sha256"]!=expected:
                    raise ValueError("benchmark evidence anchor mismatch")
                workload=research["workload"]
                if workload["anchor_checkpoint"]!=pin:
                    raise ValueError("benchmark checkpoint mismatch")
                ready.bound_prefix(events,workload["anchor_checkpoint"],workload["source"],manifest["source"])
        if backup.digest_file(private)!=bound:
            raise ValueError("private evidence changed")


def report(root,*,bundles=None,reports=None):
    bundles={} if bundles is None else bundles
    reports={} if reports is None else reports
    if set(bundles)-set(BUNDLES) or set(reports)-set(REPORT_TYPES):
        raise ValueError("unknown release audit input group")
    tech=technical(root)
    sections={name:{"status":"NOT_PROVIDED","scope":None} for name in (*BUNDLES,*REPORT_TYPES)}
    objects={}
    for name,(raw,expected) in reports.items():
        obj=retained(raw,expected,name)
        objects[name]=obj
        sections[name]={"status":"RETAINED_REPORT_INTEGRITY_ONLY","scope":obj["model"],
                        "reported_status":obj["status"],"artifact_sha256":expected,
                        "report_sha256":obj["report_sha256"],"experiment_recomputed":False,
                        "anchor_checked":False}
    manifest=None
    expected=None
    if "evidence" in bundles:
        path,expected=bundles["evidence"]
        manifest=preserve.verify(path,expected)
        verify_anchor(path,expected,manifest,objects)
        sections["evidence"]={"status":"VERIFIED_PRESERVATION_RECONSTRUCTED",
                              "scope":"LOCAL_JOURNAL","reported_status":manifest["status"],
                              "artifact_sha256":expected,"checkpoint":manifest["snapshot"]["checkpoint"],
                              "source":manifest["source"],"summary":manifest["summary"]}
        for name,obj in objects.items():
            if name in ("model_experiment","model_economics","shadow_campaign") or (
                    name=="performance" and obj["research"] is not None):
                sections[name]["anchor_checked"]=True
    for name,verify in (("pipeline",pipeline.verify),("expansion",expansion.verify),("worker",guard.verify)):
        if name not in bundles:
            continue
        path,digest=bundles[name]
        obj=verify(path,digest)
        if any(obj.get(k) is not False for k in ("new_order_authorized","profitability_verified")):
            raise ValueError("unexpected bundle authority")
        linked=False
        if name in ("pipeline","worker") and manifest is not None:
            if obj["evidence_manifest_sha256"]!=expected:
                raise ValueError("bundle evidence anchor mismatch: "+name)
            linked=True
            if name=="pipeline" and (obj["source"]!=manifest["source"]
                    or obj["checkpoint"]!=manifest["snapshot"]["checkpoint"]):
                raise ValueError("pipeline checkpoint mismatch")
        sections[name]={"status":"VERIFIED_RETAINED_BUNDLE_BYTES","scope":obj["model"],
                        "reported_status":obj["status"],"artifact_sha256":digest,"anchor_checked":linked}
    link="NOT_PROVIDED"
    if "model_economics" in objects:
        e=objects["model_economics"]
        link="MODEL_REPORT_NOT_PROVIDED"
        if "model_experiment" in objects:
            m=objects["model_experiment"]
            if (e["model_experiment_report_sha256"]!=m["report_sha256"]
                    or e["dataset_request_sha256"]!=m["dataset_request_sha256"]
                    or e["evidence_manifest_sha256"]!=m["evidence_manifest_sha256"]
                    or e["source"]!=m["source"] or e["checkpoints"]!=m["checkpoints"]
                    or e["model_experiment_status"]!=m["status"]):
                raise ValueError("model-to-economics report lineage mismatch")
            link="RETAINED_REPORT_LINEAGE_MATCH"
    result={"schema":1,"model":MODEL,"status":"RESEARCH_RELEASE_REVIEW_ONLY",
            "technical":tech,"sections":sections,"model_economics_lineage":link,
            "same_policy_end_to_end_verified":False,"production_release_authorized":False,
            "adaptive_model_promotion_authorized":False,**dict.fromkeys(ready.DENIED,False),
            "outstanding_requirements":["EXACT_RELEASE_CI_AND_INDEPENDENT_RUNTIME_ATTESTATION",
                "AUTHENTICATED_SOURCE_CLOCK_AND_CAPTURE_COMPLETENESS",
                "SUFFICIENT_REPRESENTATIVE_EMPIRICAL_EVIDENCE",
                "INDEPENDENT_STATISTICAL_AND_ECONOMIC_VALIDATION",
                "PROSPECTIVE_VALIDATION_OF_SAME_DEPLOYMENT_POLICY",
                "OFFICIAL_EA_OOS_FORWARD_DEMO_AND_BROKER_RECONCILIATION",
                "SEPARATE_OPERATIONAL_AUTHORIZATION"],
            "limitations":["No automated production readiness score or pass gate.",
                           "Local source fingerprints cover a subset of the repository, not Git commit identity.",
                           "Retained report checks verify bytes, internal digest and optional lineage, not experimental reconstruction.",
                           "Expansion and attestation may have independent scopes; no cross-source equivalence claimed.",
                           "No CI network query, independent timestamp, test execution or deployment by this tool."]}
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("release review output exceeds budget")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=registry.ROOT)
    for name in (*BUNDLES,*REPORT_TYPES):
        parser.add_argument("--"+name.replace("_","-"),type=Path)
        parser.add_argument("--"+name.replace("_","-")+"-sha256")
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    try:
        if args.output.suffix.lower()!=".json" or args.output.exists():
            raise ValueError("new exclusive JSON output required")
        bundles={}
        reports={}
        for name in (*BUNDLES,*REPORT_TYPES):
            path,digest=getattr(args,name),getattr(args,name+"_sha256")
            if (path is None)!=(digest is None):
                raise ValueError("complete input pair required: "+name)
            if path is None:
                continue
            if name in BUNDLES:
                if path.resolve() in args.output.resolve().parents:
                    raise ValueError("output must be outside reviewed bundles")
                bundles[name]=(path,digest)
            else:
                reports[name]=(preserve.read(path,REPORT_TYPES[name][1]),digest)
        result=report(args.root,bundles=bundles,reports=reports)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],
                          "new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError) as exc:
        parser.exit(2,"Research release audit rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()

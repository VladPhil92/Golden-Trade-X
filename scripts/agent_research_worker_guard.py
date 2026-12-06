"""One-shot fail-closed research worker supervisor; no trading or auto-recovery."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from scripts import agent_backup_integrity as backup
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_evidence_gateway as gateway
from scripts import agent_institutional_readiness as ready
from scripts import agent_scenario_intelligence as scenario
from scripts import agent_unified_empirical_pipeline as pipeline

MODEL = "GTX_RESEARCH_WORKER_GUARD_V1"
ROOT = Path(__file__).resolve().parents[1]
REPORT = "attempt-report.json"
RESULTS = "research"
MAX_TIMEOUT = 1800
MIN_FREE = 512*1024**2
MAX_REPORT = 65536
BOOTSTRAP = ("import sys; sys.path.insert(0,sys.argv.pop(1)); "
             "from scripts.agent_unified_empirical_pipeline import main; main()")


def policy(timeout):
    if type(timeout) is not int or not 1<=timeout<=MAX_TIMEOUT:
        raise ValueError("invalid worker timeout")


def snapshot(bundle,expected,private):
    bundle=Path(bundle)
    if not isinstance(expected,str) or not gateway.HASH.fullmatch(expected):
        raise ValueError("retained evidence manifest digest required")
    if bundle.is_symlink() or not bundle.is_dir() or {p.name for p in bundle.iterdir()}!=set(preserve.FILES):
        raise ValueError("invalid preserved evidence directory")
    if any((bundle/name).is_symlink() or not (bundle/name).is_file() for name in preserve.FILES):
        raise ValueError("ordinary preserved evidence files required")
    manifest_raw=preserve.read(bundle/preserve.MANIFEST,preserve.MAX_MANIFEST)
    if preserve.digest(manifest_raw)!=expected:
        raise ValueError("preserved evidence manifest digest mismatch")
    manifest=preserve.forward.parse(manifest_raw,preserve.MAX_MANIFEST)
    if manifest.get("model")!=preserve.MODEL:
        raise ValueError("unexpected evidence manifest model")
    private.mkdir(mode=0o700)
    backup.copy_bounded(bundle/preserve.DB,private/preserve.DB)
    size,digest=backup.digest_file(private/preserve.DB)
    if manifest["artifacts"][preserve.DB]!={"bytes":size,"sha256":digest}:
        raise ValueError("preserved database digest mismatch")
    for name,limit in ((preserve.REQUEST,preserve.MAX_REQUEST),
                       (preserve.AUDIT_REQUEST,preserve.MAX_REQUEST),
                       (preserve.AUDIT,pipeline.LIMITS[pipeline.AUDIT])):
        raw=preserve.read(bundle/name,limit)
        if manifest["artifacts"][name]!={"bytes":len(raw),"sha256":preserve.digest(raw)}:
            raise ValueError("preserved artifact digest mismatch")
        (private/name).write_bytes(raw)
    (private/preserve.MANIFEST).write_bytes(manifest_raw)
    return manifest


def worker_env(private):
    env={k:os.environ[k] for k in ("SYSTEMROOT","WINDIR","SYSTEMDRIVE") if k in os.environ}
    env.update({"TEMP":str(private),"TMP":str(private),"TMPDIR":str(private),
                "OMP_NUM_THREADS":"1","OPENBLAS_NUM_THREADS":"1","MKL_NUM_THREADS":"1",
                "NUMEXPR_NUM_THREADS":"1","BLIS_NUM_THREADS":"1"})
    return env


def command(private,expected,output,requests):
    args=[sys.executable,"-I","-B","-c",BOOTSTRAP,str(ROOT),"create","--bundle",str(private),
          "--expected-manifest-sha256",expected,"--destination",str(output)]
    for name,path in requests.items():
        args.extend(["--"+name.replace("_","-"),str(path)])
    return args


def validate_output(directory,expected,manifest,hashes):
    path=directory/pipeline.MANIFEST
    if directory.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError("missing ordinary worker manifest")
    raw=preserve.read(path,pipeline.MAX_MANIFEST)
    digest=preserve.digest(raw)
    result=pipeline.verify(directory,digest)
    if (result["status"]!="PIPELINE_RESEARCH_ONLY" or result["evidence_manifest_sha256"]!=expected
            or result["source"]!=manifest["source"] or result["checkpoint"]!=manifest["snapshot"]["checkpoint"]
            or result["input_hashes"]!=hashes):
        raise ValueError("worker output identity mismatch")
    if result["artifacts"][pipeline.AUDIT]!=manifest["artifacts"][preserve.AUDIT]:
        raise ValueError("worker audit does not match preserved evidence")
    return result,digest


def publish(directory,destination,result,digest):
    destination.mkdir(mode=0o700,exist_ok=False)
    for name,spec in result["artifacts"].items():
        raw=preserve.read(directory/name,pipeline.LIMITS[name])
        if spec!={"bytes":len(raw),"sha256":preserve.digest(raw)}:
            raise ValueError("worker artifact changed before publication")
        with (destination/name).open("xb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    raw=preserve.read(directory/pipeline.MANIFEST,pipeline.MAX_MANIFEST)
    if preserve.digest(raw)!=digest:
        raise ValueError("worker manifest changed before publication")
    with (destination/pipeline.MANIFEST).open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    pipeline.verify(destination,digest)


def run(bundle,expected,destination,*,timeout=300,dataset_raw=None,walk_raw=None):
    policy(timeout)
    if not isinstance(expected,str) or not gateway.HASH.fullmatch(expected):
        raise ValueError("retained evidence manifest digest required")
    hashes=pipeline.input_hashes(dataset_raw,walk_raw,None,None,None,None)
    destination=Path(destination).resolve()
    bundle=Path(bundle).absolute()
    source=bundle.resolve()
    if source in (destination,*destination.parents):
        raise ValueError("destination must be outside preserved evidence")
    if destination.exists():
        raise FileExistsError("attempt destination already exists")
    if not destination.parent.is_dir():
        raise ValueError("existing output parent required")
    if min(shutil.disk_usage(destination.parent).free,
           shutil.disk_usage(tempfile.gettempdir()).free)<MIN_FREE:
        raise ValueError("insufficient disk headroom")
    # A new directory reserves this attempt. No overwrite, resume or automatic retry.
    destination.mkdir(mode=0o700,exist_ok=False)
    state="BLOCKED_INPUT"
    failure=None
    child_code=None
    digest=None
    elapsed=None
    try:
        with tempfile.TemporaryDirectory(prefix="gtx-guard-") as tmp:
            work=Path(tmp)
            private=work/"evidence"
            manifest=snapshot(bundle,expected,private)
            requests={}
            for name,raw in (("dataset_request",dataset_raw),("walk_request",walk_raw)):
                if raw is not None:
                    path=work/(name+".json")
                    path.write_bytes(raw)
                    requests[name]=path
            output=work/RESULTS
            args=command(private,expected,output,requests)
            state="WORKER_START_FAILED"
            start=time.monotonic_ns()
            try:
                child=subprocess.run(args,cwd=work,env=worker_env(work),stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                     shell=False,timeout=timeout,check=False)
                child_code=child.returncode
            except subprocess.TimeoutExpired:
                state="WORKER_TIMEOUT"
                failure="DIRECT_WORKER_TIMEOUT"
            finally:
                elapsed=time.monotonic_ns()-start
            if failure is None:
                if child_code!=0:
                    state="WORKER_FAILED"
                    failure="NONZERO_WORKER_EXIT"
                else:
                    state="OUTPUT_REJECTED"
                    result,verified_digest=validate_output(output,expected,manifest,hashes)
                    state="PUBLICATION_FAILED"
                    publish(output,destination/RESULTS,result,verified_digest)
                    digest=verified_digest
                    state="VERIFIED_RESEARCH_OUTPUT"
    except (ValueError,TypeError,KeyError,OSError,OverflowError,RecursionError) as exc:
        # Do not disclose raw paths, environment or child diagnostics in the report.
        failure=type(exc).__name__
        digest=None
        if state=="VERIFIED_RESEARCH_OUTPUT":
            state="TEMPORARY_CLEANUP_FAILED"
    result={"schema":1,"model":MODEL,"status":state,"failure_class":failure,
            "evidence_manifest_sha256":expected,"input_hashes":hashes,"timeout_seconds":timeout,
            "worker_elapsed_ns":elapsed,"worker_exit_code":child_code,
            "pipeline_manifest_sha256":digest,"attempts":1,"automatic_retry":False,
            "automatic_restore_authorized":False,"automatic_resume_authorized":False,
            "worker_process_isolation":elapsed is not None,"os_security_sandbox_enforced":False,
            "process_tree_termination_verified":False,"hard_memory_limit_enforced":False,
            "host_capture_supervised":False,**dict.fromkeys(ready.DENIED,False),
            "limitations":["Fixed offline pipeline only; no arbitrary command or live capture supervision.",
                           "Timeout applies to direct child, not staging, process creation, publication or descendants.",
                           "Environment reduced and output discarded; not an OS privilege/network sandbox.",
                           "Disk headroom is a preflight screen, not a storage quota.",
                           "Only success report plus verified research bundle is accepted; incomplete outputs are invalid."]}
    result["report_sha256"]=scenario.sha(result)
    raw=preserve.encoded(result)
    if len(raw)>MAX_REPORT:
        raise ValueError("attempt report exceeds budget")
    with (destination/REPORT).open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    return result,preserve.digest(raw)


def verify(directory,expected):
    directory=Path(directory)
    path=directory/REPORT
    if directory.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError("missing ordinary attempt report")
    raw=preserve.read(path,MAX_REPORT)
    if not isinstance(expected,str) or not gateway.HASH.fullmatch(expected) or preserve.digest(raw)!=expected:
        raise ValueError("attempt report digest mismatch")
    obj=preserve.forward.parse(raw,MAX_REPORT)
    ready.bind(obj)
    if obj["model"]!=MODEL or obj["status"]!="VERIFIED_RESEARCH_OUTPUT":
        raise ValueError("attempt did not publish verified research")
    if {p.name for p in directory.iterdir()}!={REPORT,RESULTS}:
        raise ValueError("unexpected attempt files")
    result=pipeline.verify(directory/RESULTS,obj["pipeline_manifest_sha256"])
    if result["evidence_manifest_sha256"]!=obj["evidence_manifest_sha256"] or result["input_hashes"]!=obj["input_hashes"]:
        raise ValueError("attempt output binding mismatch")
    return obj


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    p=sub.add_parser("run")
    for name in ("bundle","destination","dataset_request","walk_request"):
        p.add_argument("--"+name.replace("_","-"),type=Path,required=name in ("bundle","destination"))
    p.add_argument("--expected-manifest-sha256",required=True)
    p.add_argument("--timeout",type=int,default=300)
    p=sub.add_parser("verify")
    p.add_argument("--directory",type=Path,required=True)
    p.add_argument("--expected-report-sha256",required=True)
    args=parser.parse_args()
    try:
        if args.action=="run":
            def optional(path):
                return None if path is None else preserve.read(path,16384)
            result,digest=run(args.bundle,args.expected_manifest_sha256,args.destination,timeout=args.timeout,
                              dataset_raw=optional(args.dataset_request),walk_raw=optional(args.walk_request))
        else:
            digest=args.expected_report_sha256
            result=verify(args.directory,digest)
        print(json.dumps({"status":result["status"],"attempt_report_sha256":digest,"new_order_authorized":False}))
        if result["status"]!="VERIFIED_RESEARCH_OUTPUT":
            raise SystemExit(2)
    except (ValueError,TypeError,KeyError,OSError,OverflowError,RecursionError) as exc:
        parser.exit(2,"Research worker guard rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()

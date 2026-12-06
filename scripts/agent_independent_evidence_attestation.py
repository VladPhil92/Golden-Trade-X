"""Offline verification of externally signed evidence-receipt statements.

Signatures authenticate statements under pinned public keys, not clocks,
institutional independence, source authenticity or market outcomes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from scripts import agent_evidence_gateway as gateway
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import strict_json

MODEL = "GTX_EXTERNAL_RECEIPT_ATTESTATION_V1"
DOMAIN = "GTX_EXTERNAL_EVIDENCE_RECEIPT_V1"
MAX_ARTIFACT = 32*1024**2
MAX_POLICY = 16384
MAX_RECEIPTS = 65536
MAX_WITNESSES = 8
MAX_OUTPUT = 128*1024
MAX_TIME = 4102444800
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
KINDS = ("GENERIC_ARTIFACT","FORWARD_REGISTRATION","FORWARD_PREDICTION")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def parse(raw,limit):
    if not isinstance(raw,bytes) or not 0<len(raw)<=limit:
        raise ValueError("attestation input byte budget exceeded")
    return strict_json(raw.decode("utf-8"))


def exact(obj,keys):
    if not isinstance(obj,dict) or set(obj)!=set(keys):
        raise ValueError("invalid attestation object schema")


def timestamp(value):
    if type(value) is not int or not 0<value<=MAX_TIME:
        raise ValueError("invalid UTC epoch seconds")
    return value


def ident(value):
    if not isinstance(value,str) or not IDENT.fullmatch(value):
        raise ValueError("invalid witness or trust-domain identifier")
    return value


def hex_value(value,size):
    if not isinstance(value,str) or len(value)!=size*2 or not re.fullmatch(r"[0-9a-f]+",value):
        raise ValueError("invalid lowercase hexadecimal field")
    return bytes.fromhex(value)


def digest_check(raw,expected):
    if not isinstance(expected,str) or not gateway.HASH.fullmatch(expected) or sha(raw)!=expected:
        raise ValueError("retained trust policy digest mismatch")


def trust_policy(raw,expected):
    obj=parse(raw,MAX_POLICY)
    digest_check(raw,expected)
    exact(obj,("schema","trust_domain","threshold","witnesses"))
    if type(obj["schema"]) is not int or obj["schema"]!=1:
        raise ValueError("invalid trust policy version")
    ident(obj["trust_domain"])
    witnesses=obj["witnesses"]
    threshold=obj["threshold"]
    if (not isinstance(witnesses,list) or not 2<=len(witnesses)<=MAX_WITNESSES
            or type(threshold) is not int or not 2<=threshold<=len(witnesses)):
        raise ValueError("invalid distinct-witness quorum")
    ids,keys,orgs=set(),set(),set()
    registry={}
    for w in witnesses:
        exact(w,("witness_id","organization_id","public_key_hex","valid_from_utc","valid_until_utc"))
        wid,org=ident(w["witness_id"]),ident(w["organization_id"]).casefold()
        key=hex_value(w["public_key_hex"],32)
        start,end=timestamp(w["valid_from_utc"]),timestamp(w["valid_until_utc"])
        if start>=end or wid.casefold() in ids or org in orgs or key in keys:
            raise ValueError("duplicate witness, organization, key or invalid validity")
        ids.add(wid.casefold())
        orgs.add(org)
        keys.add(key)
        registry[wid]=w
    return obj,registry


def subject(raw,kind):
    if kind not in KINDS or not isinstance(raw,bytes) or not 0<len(raw)<=MAX_ARTIFACT:
        raise ValueError("invalid attestation subject")
    info={"kind":kind,"artifact_sha256":sha(raw),"artifact_bytes":len(raw),
          "claimed_not_before_utc":None,"claimed_deadline_exclusive_utc":None,
          "origin_checkpoint":None,"registration_sha256":None}
    if kind=="GENERIC_ARTIFACT":
        return info
    obj=parse(raw,forward.MAX_REG)
    if (not isinstance(obj,dict) or type(obj.get("schema")) is not int or obj["schema"]!=1
            or obj.get("model")!=forward.MODEL
            or any(obj.get(k) is not False for k in forward.authority())):
        raise ValueError("invalid local forward artifact")
    if kind=="FORWARD_REGISTRATION":
        if obj["status"]!="LOCAL_PROTOCOL_FROZEN":
            raise ValueError("forward registration not frozen")
        start=timestamp(obj["registration_cutoff_utc"])
        end=timestamp(obj["request"]["window_start_utc"])
        info["origin_checkpoint"]=forward.pin_check(obj["request"]["registration_checkpoint"])
        info["registration_sha256"]=info["artifact_sha256"]
    else:
        if obj["status"]!="LOCAL_PREDICTION_COMMITMENT":
            raise ValueError("invalid local prediction commitment")
        start=timestamp(obj["decision_at_utc"])
        end=timestamp(obj["horizon"]["start_utc"])
        if timestamp(obj["horizon"]["end_utc"])<=end:
            raise ValueError("invalid prediction horizon")
        info["origin_checkpoint"]=forward.pin_check(obj["origin_checkpoint"])
        hex_value(obj["registration_sha256"],32)
        info["registration_sha256"]=obj["registration_sha256"]
    if start>=end:
        raise ValueError("invalid forward receipt interval")
    info.update(claimed_not_before_utc=start,claimed_deadline_exclusive_utc=end)
    return info


def statement(policy_sha,policy,info,witness_id,received_at):
    """Exact signed message contract; this module never signs or stores private keys."""
    return {"domain":DOMAIN,"schema":1,"trust_domain":policy["trust_domain"],
            "trust_policy_sha256":policy_sha,"witness_id":witness_id,
            "subject_kind":info["kind"],"artifact_sha256":info["artifact_sha256"],
            "artifact_bytes":info["artifact_bytes"],"received_at_utc":received_at}


def report(artifact,kind,policy_raw,expected_policy,receipt_raw):
    policy,registry=trust_policy(policy_raw,expected_policy)
    info=subject(artifact,kind)
    receipts=parse(receipt_raw,MAX_RECEIPTS)
    if not isinstance(receipts,list) or len(receipts)>len(registry):
        raise ValueError("invalid witness receipt count")
    seen=set()
    verified=[]
    for receipt in receipts:
        exact(receipt,("statement","signature_hex"))
        msg=receipt["statement"]
        if not isinstance(msg,dict):
            raise ValueError("invalid witness statement")
        wid=ident(msg.get("witness_id"))
        if wid not in registry or wid in seen:
            raise ValueError("unknown or duplicate witness")
        seen.add(wid)
        t=timestamp(msg.get("received_at_utc"))
        expected=statement(expected_policy,policy,info,wid,t)
        # Canonical bytes also distinguish booleans from integers.
        if scenario.encoded(msg)!=scenario.encoded(expected):
            raise ValueError("receipt subject or trust domain binding mismatch")
        w=registry[wid]
        signature=hex_value(receipt["signature_hex"],64)
        key=Ed25519PublicKey.from_public_bytes(hex_value(w["public_key_hex"],32))
        try:
            key.verify(signature,scenario.encoded(expected))
        except InvalidSignature as exc:
            raise ValueError("invalid witness signature") from exc
        flags=[]
        if not w["valid_from_utc"]<=t<w["valid_until_utc"]:
            flags.append("CLAIMED_TIME_OUTSIDE_KEY_VALIDITY")
        if info["claimed_not_before_utc"] is not None and not (
                info["claimed_not_before_utc"]<=t<info["claimed_deadline_exclusive_utc"]):
            flags.append("CLAIMED_TIME_OUTSIDE_FORWARD_INTERVAL")
        verified.append({"witness_id":wid,"organization_id":w["organization_id"],
                         "public_key_sha256":sha(hex_value(w["public_key_hex"],32)),
                         "claimed_received_at_utc":t,"signature_verified":True,
                         "eligible_for_declared_quorum":not flags,"review_flags":flags,
                         "statement_sha256":scenario.sha(expected)})
    verified.sort(key=lambda x:x["witness_id"])
    count=sum(v["eligible_for_declared_quorum"] for v in verified)
    quorum=count>=policy["threshold"]
    result={"schema":1,"model":MODEL,
            "status":"PINNED_WITNESS_SIGNATURE_QUORUM" if quorum else "INSUFFICIENT_WITNESS_QUORUM",
            "subject":info,"trust_policy_sha256":expected_policy,"trust_domain":policy["trust_domain"],
            "receipt_list_sha256":sha(receipt_raw),"required_witnesses":policy["threshold"],
            "verified_signatures":len(verified),"eligible_witnesses":count,
            "declared_signature_quorum_met":quorum,"witnesses":verified,
            "trust_policy_externally_authenticated":False,"witness_independence_verified":False,
            "independent_timestamp_verified":False,"prospective_commitment_verified":False,
            "forward_artifact_semantically_reconstructed":False,"source_authentication_verified":False,
            "release_attested":False,"profitability_verified":False,"official_oos":False,
            "strategy_promotion_authorized":False,"new_order_authorized":False,
            "journal_mutation_authorized":False,"resource_acquisition_authorized":False,
            "limitations":["Signed receipt time is a witness assertion, not a trusted clock measurement.",
                           "Distinct configured keys and organization IDs do not prove independent control.",
                           "Pinned policy requires out-of-band trust establishment; no PKI, revocation or RFC 3161 validation.",
                           "Forward artifact fields are screened, not reconstructed against original journal.",
                           "No actual witnessing, network, private key handling, source attestation or execution authority."]}
    result["report_sha256"]=scenario.sha(result)
    if len(scenario.encoded(result))+1>MAX_OUTPUT:
        raise ValueError("attestation report exceeds limit")
    return result


def read(path,limit):
    with path.open("rb") as stream:
        raw=stream.read(limit+1)
    if not 0<len(raw)<=limit:
        raise ValueError("attestation file outside byte budget")
    return raw


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("artifact","trust_policy","receipts","output"):
        parser.add_argument("--"+name.replace("_","-"),type=Path,required=True)
    parser.add_argument("--kind",choices=KINDS,required=True)
    parser.add_argument("--expected-policy-sha256",required=True)
    args=parser.parse_args()
    try:
        if args.output.suffix.lower()!=".json" or args.output.exists():
            raise ValueError("new exclusive JSON output required")
        result=report(read(args.artifact,MAX_ARTIFACT),args.kind,
                      read(args.trust_policy,MAX_POLICY),args.expected_policy_sha256,
                      read(args.receipts,MAX_RECEIPTS))
        with args.output.open("xb") as stream:
            stream.write(scenario.encoded(result)+b"\n")
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],
                          "new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,OverflowError,RecursionError) as exc:
        parser.exit(2,"Evidence attestation rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()

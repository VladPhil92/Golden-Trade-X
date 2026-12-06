"""Synthetic signer tests; no real witness or trusted clock is implied."""
import copy

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from scripts import agent_independent_evidence_attestation as att
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario

NOW = 1800000000


@pytest.fixture
def witnesses():
    keys = [Ed25519PrivateKey.generate() for _ in range(3)]
    policy = {"schema":1,"trust_domain":"synthetic-test","threshold":2,"witnesses":[
        {"witness_id":f"w{i}","organization_id":f"org{i}",
         "public_key_hex":k.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex(),
         "valid_from_utc":NOW-100,"valid_until_utc":NOW+100}
        for i,k in enumerate(keys)]}
    return keys,policy


def receipts(witnesses,artifact,kind,times):
    keys,policy=witnesses
    raw=scenario.encoded(policy)
    info=att.subject(artifact,kind)
    result=[]
    for i,t in enumerate(times):
        msg=att.statement(att.sha(raw),policy,info,f"w{i}",t)
        result.append({"statement":msg,"signature_hex":keys[i].sign(scenario.encoded(msg)).hex()})
    return raw,result


def run(artifact,kind,raw,items):
    return att.report(artifact,kind,raw,att.sha(raw),scenario.encoded(items))


def test_distinct_signature_quorum(witnesses):
    artifact=b"original evidence"
    raw,items=receipts(witnesses,artifact,"GENERIC_ARTIFACT",[NOW,NOW+1])
    result=run(artifact,"GENERIC_ARTIFACT",raw,items)
    assert result["declared_signature_quorum_met"]
    assert result["verified_signatures"]==2
    assert result["eligible_witnesses"]==2
    assert not result["independent_timestamp_verified"]
    assert not result["witness_independence_verified"]
    assert not result["new_order_authorized"]
    assert result.pop("report_sha256")==scenario.sha(result)
    assert run(artifact,"GENERIC_ARTIFACT",raw,items[:1])["status"]=="INSUFFICIENT_WITNESS_QUORUM"


def test_changed_bytes_policy_and_signature_rejected(witnesses):
    artifact=b"evidence"
    raw,items=receipts(witnesses,artifact,"GENERIC_ARTIFACT",[NOW,NOW])
    with pytest.raises(ValueError,match="binding mismatch"):
        run(artifact+b" ","GENERIC_ARTIFACT",raw,items)
    with pytest.raises(ValueError,match="policy digest"):
        att.report(artifact,"GENERIC_ARTIFACT",raw+b" ",att.sha(raw),scenario.encoded(items))
    bad=copy.deepcopy(items)
    sig=bad[0]["signature_hex"]
    bad[0]["signature_hex"]=("0" if sig[0]!="0" else "1")+sig[1:]
    with pytest.raises(ValueError,match="invalid witness signature"):
        run(artifact,"GENERIC_ARTIFACT",raw,bad)


def test_duplicate_witness_key_and_organization(witnesses):
    _,policy=witnesses
    artifact=b"evidence"
    raw,items=receipts(witnesses,artifact,"GENERIC_ARTIFACT",[NOW,NOW])
    with pytest.raises(ValueError,match="duplicate witness"):
        run(artifact,"GENERIC_ARTIFACT",raw,[items[0],items[0]])
    for key in ("public_key_hex","organization_id","witness_id"):
        changed=copy.deepcopy(policy)
        changed["witnesses"][1][key]=changed["witnesses"][0][key]
        data=scenario.encoded(changed)
        with pytest.raises(ValueError,match="duplicate witness"):
            att.trust_policy(data,att.sha(data))


def prediction():
    return scenario.encoded({"schema":1,"model":forward.MODEL,"status":"LOCAL_PREDICTION_COMMITMENT",
         "decision_at_utc":NOW,"horizon":{"start_utc":NOW+10,"end_utc":NOW+3610},
         "origin_checkpoint":{"seq":2,"event_hash":"a"*64},"registration_sha256":"b"*64,
         **forward.authority()})


def test_signed_time_bounds_not_timestamp_certification(witnesses):
    artifact=prediction()
    raw,items=receipts(witnesses,artifact,"FORWARD_PREDICTION",[NOW,NOW+10,NOW+1])
    result=run(artifact,"FORWARD_PREDICTION",raw,items)
    assert result["declared_signature_quorum_met"]
    assert result["verified_signatures"]==3 and result["eligible_witnesses"]==2
    assert result["witnesses"][1]["review_flags"]==["CLAIMED_TIME_OUTSIDE_FORWARD_INTERVAL"]
    assert not result["prospective_commitment_verified"]
    assert not result["forward_artifact_semantically_reconstructed"]
    raw,items=receipts(witnesses,artifact,"FORWARD_PREDICTION",[NOW-1,NOW+10,NOW+101])
    result=run(artifact,"FORWARD_PREDICTION",raw,items)
    assert result["eligible_witnesses"]==0
    assert "CLAIMED_TIME_OUTSIDE_KEY_VALIDITY" in result["witnesses"][2]["review_flags"]


def test_registration_bounds_and_authority(witnesses):
    reg={"schema":1,"model":forward.MODEL,"status":"LOCAL_PROTOCOL_FROZEN",
         "registration_cutoff_utc":NOW-10,"request":{"window_start_utc":NOW+10,
         "registration_checkpoint":{"seq":1,"event_hash":"a"*64}},**forward.authority()}
    artifact=scenario.encoded(reg)
    raw,items=receipts(witnesses,artifact,"FORWARD_REGISTRATION",[NOW,NOW+1])
    assert run(artifact,"FORWARD_REGISTRATION",raw,items)["declared_signature_quorum_met"]
    reg["new_order_authorized"]=True
    with pytest.raises(ValueError,match="invalid local forward"):
        att.subject(scenario.encoded(reg),"FORWARD_REGISTRATION")


def test_cli_exclusive(witnesses,tmp_path,monkeypatch):
    artifact=b"evidence"
    raw,items=receipts(witnesses,artifact,"GENERIC_ARTIFACT",[NOW,NOW])
    args=[]
    for name,data in (("artifact",artifact),("trust-policy",raw),("receipts",scenario.encoded(items))):
        path=tmp_path/name
        path.write_bytes(data)
        args.extend(["--"+name,str(path)])
    out=tmp_path/"attestation.json"
    monkeypatch.setattr("sys.argv",["att",*args,"--kind","GENERIC_ARTIFACT",
                        "--expected-policy-sha256",att.sha(raw),"--output",str(out)])
    att.main()
    saved=out.read_bytes()
    with pytest.raises(SystemExit) as error:
        att.main()
    assert error.value.code==2 and out.read_bytes()==saved

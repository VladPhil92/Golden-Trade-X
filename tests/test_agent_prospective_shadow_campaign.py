"""Signed shadow campaign regressions with synthetic origins and ephemeral keys."""
import copy

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from scripts import agent_prospective_shadow_campaign as campaign
from scripts import agent_independent_evidence_attestation as attest
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from tests.test_agent_backup_integrity import CONFIG
from tests.test_agent_capture_evidence_preservation import req
from tests.test_agent_probabilistic_intelligence import SOURCE, pin
from tests.test_agent_prospective_demo_validation import ready_fixture, request
from tests.test_agent_semantic_memory import NOW, archive, payload


def policy():
    keys=[Ed25519PrivateKey.generate() for _ in range(2)]
    obj={"schema":1,"trust_domain":"synthetic-campaign","threshold":2,"witnesses":[
        {"witness_id":f"w{i}","organization_id":f"org{i}",
         "public_key_hex":k.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex(),
         "valid_from_utc":NOW-1000,"valid_until_utc":NOW+100*86400}
        for i,k in enumerate(keys)]}
    raw=scenario.encoded(obj)
    return keys,obj,raw


def signed(keys,obj,raw,artifact,kind,when):
    info=attest.subject(artifact,kind)
    result=[]
    for i,key in enumerate(keys):
        message=attest.statement(attest.sha(raw),obj,info,f"w{i}",when)
        result.append({"statement":message,"signature_hex":key.sign(scenario.encoded(message)).hex()})
    return result


@pytest.fixture
def journal(tmp_path):
    j=Journal(tmp_path/"source.sqlite")
    j.initialize(CONFIG,NOW-100)
    archive(j,"training",payload(NOW))
    return j


@pytest.fixture
def inputs(journal):
    data,reg,_,_=ready_fixture(journal)
    reg.update(schema=1,model=forward.MODEL,registration_cutoff_utc=NOW,**forward.authority())
    reg_raw=forward.encoded(reg)
    keys,obj,policy_raw=policy()
    plan={"schema":1,"registration_sha256":forward.digest(reg_raw),"trust_policy_sha256":attest.sha(policy_raw)}
    registration_receipts=signed(keys,obj,policy_raw,reg_raw,"FORWARD_REGISTRATION",NOW+1)
    entries=[]
    events=[{"event_time":NOW,"event_hash":"0"*64} for _ in range(102)]
    for row in data["rows"]:
        artifact=forward.encoded(forward.prediction(row,reg,plan["registration_sha256"]))
        entries.append({"origin_checkpoint":{"seq":row["seq"],"event_hash":row["event_hash"]},
                        "prediction_sha256":forward.digest(artifact),
                        "receipts":signed(keys,obj,policy_raw,artifact,"FORWARD_PREDICTION",row["decision_at"]+1)})
        events[row["seq"]-1]={"event_time":row["decision_at"],"event_hash":row["event_hash"]}
    return data,reg,reg_raw,plan,policy_raw,registration_receipts,entries,events


def evaluate(inputs):
    data,reg,reg_raw,plan,policy_raw,registration_receipts,entries,events=inputs
    return campaign.reconcile(data,reg,reg_raw,plan,policy_raw,scenario.encoded(registration_receipts),
                              scenario.encoded(entries),events=events)


def test_full_signed_screen_and_all_origin_denominator(inputs):
    result=evaluate(inputs)
    assert result["status"]=="SIGNED_SHADOW_SCREEN_SCORED"
    assert result["eligible_origins"]==result["prediction_signature_quorums"]==100
    assert result["conditional"]["count"]==result["baseline"]["count"]==100
    inputs[6].pop()
    result=evaluate(inputs)
    assert result["status"]=="INCOMPLETE_SIGNED_SHADOW_EVIDENCE"
    assert result["eligible_origins"]==100 and result["prediction_signature_quorums"]==99
    assert result["conditional"] is None and result["baseline"] is None


def test_registration_and_prediction_quorum_gate(inputs):
    inputs[5].pop()
    result=evaluate(inputs)
    assert not result["registration_signature_quorum_met"]
    assert result["conditional"] is None
    inputs[6][0]["receipts"].pop()
    result=evaluate(inputs)
    assert result["prediction_signature_quorums"]==99
    assert "PREDICTION_SIGNATURE_QUORUM_MISSING" in result["review_flags"]


def test_receipt_cannot_precede_archive(inputs):
    row=inputs[0]["rows"][0]
    inputs[7][row["seq"]-1]["event_time"]=row["decision_at"]+2
    result=evaluate(inputs)
    assert result["prediction_signature_quorums"]==99
    assert result["signed_prediction_ledger"][0]["eligible_witnesses"]==0
    inputs[7][row["seq"]-1]["event_time"]=row["contract"]["horizon"]["start_utc"]
    with pytest.raises(ValueError,match="not recorded before horizon"):
        evaluate(inputs)


def test_tampering_and_unexpected_origins(inputs):
    original=copy.deepcopy(inputs[6][0])
    inputs[6][0]["prediction_sha256"]="0"*64
    with pytest.raises(ValueError,match="prediction digest mismatch"):
        evaluate(inputs)
    inputs[6][0]=original
    inputs[6][0]["receipts"][0]["signature_hex"]="0"*128
    with pytest.raises(ValueError,match="invalid witness signature"):
        evaluate(inputs)
    inputs[6].append({"origin_checkpoint":{"seq":9999,"event_hash":"a"*64},
                      "prediction_sha256":"b"*64,"receipts":[]})
    with pytest.raises(ValueError,match="unexpected signed prediction"):
        evaluate(inputs)


def test_real_preserved_insufficient_campaign(journal,tmp_path):
    raw=scenario.encoded(request(journal))
    reg=forward.encoded(forward.registration(journal.history(),raw))
    _,_,policy_raw=policy()
    contract=scenario.encoded({"schema":1,"registration_sha256":forward.digest(reg),
                               "trust_policy_sha256":attest.sha(policy_raw)})
    archive(journal,"later",payload(NOW+86400+900))
    folder=tmp_path/"evidence"
    _,sha=preserve.create(journal.path,folder,req(SOURCE),NOW+86400+901)
    before={p.name:p.read_bytes() for p in folder.iterdir()}
    args=(folder,sha,raw,reg,contract,preserve.digest(contract),policy_raw,b"[]",b"[]",pin(journal))
    result=campaign.report(*args)
    assert result["status"]=="INCOMPLETE_SIGNED_SHADOW_EVIDENCE"
    assert result["eligible_origins"]==1
    assert result["conditional"] is None
    assert not result["independent_timestamp_verified"]
    assert not result["new_order_authorized"]
    assert before=={p.name:p.read_bytes() for p in folder.iterdir()}
    with pytest.raises(ValueError,match="campaign digest mismatch"):
        campaign.report(*args[:5],"0"*64,*args[6:])


def test_index_strict_order_and_contract(inputs):
    row=inputs[6][0]
    with pytest.raises(ValueError,match="unordered"):
        campaign.index(scenario.encoded([row,row]))
    raw=scenario.encoded(inputs[3])
    assert campaign.campaign(raw,preserve.digest(raw))==inputs[3]
    with pytest.raises(ValueError,match="digest mismatch"):
        campaign.campaign(raw+b" ",preserve.digest(raw))

"""Causal regime reference and gap-aware confirmation tests."""
import copy

import pytest

from scripts import agent_advanced_market_regime as regime
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from tests.test_agent_backup_integrity import CONFIG
from tests.test_agent_capture_evidence_preservation import req
from tests.test_agent_probabilistic_intelligence import SOURCE, pin
from tests.test_agent_semantic_memory import NOW, archive, payload


def row(t,vol=5.,direction=1,shock=1.):
    return {"m15_close_utc":t,"frames":{tf:{"close_utc":t,
            "momentum20_bps":direction*10.,"efficiency20":.8,
            "volatility10_bps":vol,"trend_atr":direction*1.,
            "true_range_ratio":shock} for tf in regime.TIMEFRAMES}}


def reference():
    return [row(NOW+i*21600,vol=float(i+1)) for i in range(32)]


def test_unique_close_quantiles_and_degenerate_reference():
    rows=reference()
    frozen=regime.fit(rows)
    assert frozen["status"]=="FROZEN_REGIME_LEVELS"
    for level in frozen["levels"].values():
        assert level["unique_closes"]==32
        assert level["low_boundary_bps"]==8
        assert level["high_boundary_bps"]==24
    assert regime.fit(rows+rows)["levels"]==frozen["levels"]
    assert regime.fit(rows[:10])["status"]=="INSUFFICIENT_REGIME_REFERENCE"
    assert regime.fit([row(r["m15_close_utc"]) for r in rows])["status"]=="INSUFFICIENT_REGIME_REFERENCE"
    bad=copy.deepcopy(rows[0])
    bad["frames"]["M15"]["volatility10_bps"]=100
    with pytest.raises(ValueError,match="inconsistent repeated"):
        regime.fit(rows+[bad])


def test_confirmation_gap_and_shock():
    frozen=regime.fit(reference())
    rows=[row(NOW,12.),row(NOW+900,12.),row(NOW+1800,12.,-1),
          row(NOW+2700,12.,-1),row(NOW+3600,12.,-1,3.),
          row(NOW+4500,12.,-1),row(NOW+5400,12.,-1),
          row(NOW+7200,12.,-1)]
    result=regime.screen(rows,frozen)
    ledger=result["ledger"]
    assert ledger[0]["confirmed_context"] is None
    assert ledger[1]["confirmed_context"]=="ALIGNED_UP/NORMAL_OR_MIXED"
    assert ledger[2]["transition_pending"]
    assert ledger[3]["confirmed_context"]=="ALIGNED_DOWN/NORMAL_OR_MIXED"
    assert ledger[4]["confirmed_context"]=="ALIGNED_DOWN/SHOCK"
    assert ledger[5]["confirmed_context"]=="ALIGNED_DOWN/SHOCK"
    assert ledger[6]["confirmed_context"]=="ALIGNED_DOWN/NORMAL_OR_MIXED"
    assert ledger[7]["confirmed_context"] is None
    assert result["confirmed_transitions"]==3
    assert result["gap_resets"]==1
    assert regime.screen(rows[:4],frozen)["ledger"]==ledger[:4]


def test_unknown_resets_and_direction_volatility_separate():
    frozen=regime.fit(reference())
    r=row(NOW,30.)
    r["frames"]["H4"]["momentum20_bps"]=-10.
    r["frames"]["H4"]["trend_atr"]=-1.
    result=regime.screen([r],frozen)
    assert result["ledger"][0]["raw_context"]=="DIVERGENT/HIGH"
    a,b,c=row(NOW),row(NOW+900),row(NOW+1800)
    c["frames"]["M15"]["efficiency20"]=None
    assert regime.screen([a,b,c],frozen)["ledger"][-1]["confirmed_context"] is None
    with pytest.raises(ValueError,match="non-increasing"):
        regime.screen([a,a],frozen)


@pytest.fixture
def evidence(tmp_path):
    j=Journal(tmp_path/"source.sqlite")
    j.initialize(CONFIG,NOW-100)
    archive(j,"a",payload(NOW))
    archive(j,"duplicate",payload(NOW+1))
    train=pin(j)
    archive(j,"b",payload(NOW+2*86400))
    archive(j,"c",payload(NOW+2*86400+900))
    folder=tmp_path/"evidence"
    _,sha=preserve.create(j.path,folder,req(SOURCE),NOW+3*86400)
    raw=scenario.encoded({"schema":1,"source":SOURCE,"training_checkpoint":train,
                          "evaluation_checkpoint":pin(j)})
    return folder,sha,raw


def test_preserved_insufficient_reference(evidence):
    folder,sha,raw=evidence
    before={p.name:p.read_bytes() for p in folder.iterdir()}
    result=regime.report(folder,sha,raw,preserve.digest(raw))
    assert result["status"]=="INSUFFICIENT_REGIME_EVIDENCE"
    assert result["training_exclusions"]["DUPLICATE_M15_CLOSE"]==1
    assert result["evaluation"]["observations"]==2
    assert result["evaluation"]["confirmed_context_counts"]=={"UNKNOWN":2}
    assert not result["new_order_authorized"]
    assert not result["automatic_retraining_authorized"]
    assert before=={p.name:p.read_bytes() for p in folder.iterdir()}
    assert result.pop("report_sha256")==scenario.sha(result)


def test_digest_and_source_rejected(evidence):
    folder,sha,raw=evidence
    with pytest.raises(ValueError,match="request digest"):
        regime.report(folder,sha,raw,"0"*64)
    obj=regime.request(raw)
    obj["source"]=dict(SOURCE,server="OTHER")
    bad=scenario.encoded(obj)
    with pytest.raises(ValueError,match="source mismatch"):
        regime.report(folder,sha,bad,preserve.digest(bad))


def test_cli_exclusive(evidence,tmp_path,monkeypatch):
    folder,sha,raw=evidence
    request=tmp_path/"request.json"
    request.write_bytes(raw)
    out=tmp_path/"regime.json"
    monkeypatch.setattr("sys.argv",["regime","--bundle",str(folder),"--expected-manifest-sha256",sha,
                        "--request",str(request),"--expected-request-sha256",preserve.digest(raw),"--output",str(out)])
    regime.main()
    before=out.read_bytes()
    with pytest.raises(SystemExit) as error:
        regime.main()
    assert error.value.code==2 and out.read_bytes()==before

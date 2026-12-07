"""Historical coverage and segment export regressions using synthetic MT5 bundles."""
import pytest

from scripts import agent_historical_data_expansion as expand
from scripts import agent_historical_market as hist
from scripts import agent_scenario_intelligence as scenario
from scripts.strategy_shadow_replay import parse_ticks
from tests.test_agent_historical_market import bundle
from tests.test_agent_broker_ticks import START, END, OFFSET


def plan(paths,start=START,end=END,threshold=300000):
    return {"schema":1,"source":{"server":"TEST-DEMO","symbol":"BTCUSD","offset_seconds":OFFSET},
            "terminal_build":6230,"start_utc_candidate":start,"end_utc_candidate":end,
            "max_gap_ms":threshold,
            "bundle_manifest_sha256":[hist.sha((p/"tick-manifest.json").read_bytes()) for p in paths]}


def test_adjacent_exact_projection_and_order_independence(tmp_path):
    a=bundle(tmp_path,"a",start_utc=START-600,end_utc=START)
    b=bundle(tmp_path,"b","duplicate")
    raw=scenario.encoded(plan([a,b],START-600))
    result,files=expand.build([b,a],raw)
    assert expand.build([a,b],raw)==(result,files)
    assert len(result["segments"])==1
    assert result["coverage"]["candidate_requested_fraction"]==1
    assert result["coverage"]["raw_rows"]==10
    assert result["coverage"]["unique_exported_ticks"]==8
    assert len(parse_ticks(files["segment-001.csv"],"TEST-DEMO")["BTCUSD"])==8
    assert not result["historical_receipt_times_verified"]
    assert not result["new_order_authorized"]


def test_gaps_and_diagnostic_windows_not_bridged(tmp_path):
    a=bundle(tmp_path,"a",start_utc=START-1800,end_utc=START-1200)
    b=bundle(tmp_path,"b","conflict",start_utc=START-1200,end_utc=START-600)
    c=bundle(tmp_path,"c")
    result,files=expand.build([a,b,c],scenario.encoded(plan([a,b,c],START-2100,END+100)))
    coverage=result["coverage"]
    assert coverage["uncovered_seconds"]==1000
    assert coverage["review_required_seconds"]==600
    assert coverage["candidate_requested_seconds"]==1200
    assert coverage["study_seconds"]==2800
    assert len(result["segments"])==2
    assert set(files)=={expand.PLAN,expand.MANIFEST,"segment-001.csv","segment-002.csv"}
    assert "AMBIGUOUS_SAME_MILLISECOND_QUOTES" in result["review_required_windows"][0]["review_flags"]


def test_quote_gap_threshold_suppresses_export(tmp_path):
    a=bundle(tmp_path,"a")
    result,files=expand.build([a],scenario.encoded(plan([a],threshold=60000)))
    assert result["status"]=="NO_CANDIDATE_SEGMENTS"
    assert result["coverage"]["review_required_seconds"]==600
    assert set(files)=={expand.PLAN,expand.MANIFEST}


def test_overlap_and_identity_rejected(tmp_path):
    a=bundle(tmp_path,"a")
    b=bundle(tmp_path,"b",start_utc=START-300,end_utc=END-300)
    with pytest.raises(ValueError,match="overlapping"):
        expand.build([a,b],scenario.encoded(plan([a,b],START-300)))
    config=plan([a])
    config["source"]["symbol"]="ETHUSD"
    with pytest.raises(ValueError,match="mixed source"):
        expand.build([a],scenario.encoded(config))
    config=plan([a])
    config["bundle_manifest_sha256"]=["0"*64]
    with pytest.raises(ValueError,match="retained bundle digest"):
        expand.build([a],scenario.encoded(config))


def test_segment_row_limit_splits_without_losing_windows(tmp_path,monkeypatch):
    a=bundle(tmp_path,"a",start_utc=START-600,end_utc=START)
    b=bundle(tmp_path,"b")
    monkeypatch.setattr(expand,"MAX_SEGMENT_ROWS",4)
    result,_=expand.build([a,b],scenario.encoded(plan([a,b],START-600)))
    assert len(result["segments"])==2
    assert result["coverage"]["candidate_requested_seconds"]==1200
    assert result["coverage"]["unique_exported_ticks"]==8


def test_tampered_original_and_exclusive_output(tmp_path):
    a=bundle(tmp_path,"a")
    raw=scenario.encoded(plan([a]))
    dest=tmp_path/"expanded"
    result,sha=expand.create([a],raw,dest)
    assert expand.verify(dest,sha)==result
    with pytest.raises(FileExistsError):
        expand.create([a],raw,dest)
    with pytest.raises(ValueError,match="outside original"):
        expand.create([a],raw,a/"expanded")
    segment=dest/"segment-001.csv"
    segment.write_bytes(segment.read_bytes()+b" ")
    with pytest.raises(ValueError,match="artifact digest mismatch"):
        expand.verify(dest,sha)
    original=a/"raw-quote-projection.csv"
    original.write_bytes(original.read_bytes()+b" ")
    with pytest.raises(ValueError,match="manifest mismatch"):
        expand.create([a],raw,tmp_path/"rejected")
    assert not (tmp_path/"rejected").exists()


def test_plan_bounds_and_cli(tmp_path,monkeypatch):
    a=bundle(tmp_path,"a")
    config=plan([a])
    with pytest.raises(ValueError,match="study window"):
        expand.request(scenario.encoded(dict(config,end_utc_candidate=START+91*86400)))
    path=tmp_path/"plan.json"
    path.write_bytes(scenario.encoded(config))
    dest=tmp_path/"expanded"
    monkeypatch.setattr("sys.argv",["expand","create","--plan",str(path),"--bundle",str(a),"--destination",str(dest)])
    expand.main()
    sha=hist.sha((dest/expand.MANIFEST).read_bytes())
    monkeypatch.setattr("sys.argv",["expand","verify","--directory",str(dest),"--expected-manifest-sha256",sha])
    expand.main()

def test_extended_and_legacy_bundles_preserve_uncovered_windows(tmp_path):
    from tests.test_agent_broker_ticks import NOW

    old = NOW-3*86400
    a = bundle(tmp_path, "extended", start_utc=old, end_utc=old+600,
               extended_history=True)
    b = bundle(tmp_path, "legacy")
    raw = scenario.encoded(plan([a, b], old))
    dest = tmp_path/"expanded"
    result, pin = expand.create([a, b], raw, dest)
    assert expand.verify(dest, pin) == result
    assert len(result["segments"]) == 2
    assert result["coverage"]["candidate_requested_seconds"] == 1200
    assert result["coverage"]["uncovered_seconds"] == START-old-600
    assert result["bundles"][0]["acquisition_manifest_schema"] == 2
    assert not result["historical_offsets_verified"]
    assert not result["historical_receipt_times_verified"]
    assert not result["new_order_authorized"]

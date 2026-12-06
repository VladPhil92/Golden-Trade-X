"""Causal origin reconstruction and frozen preprocessing regressions."""
import copy
import math

import pytest

from scripts import agent_advanced_feature_engineering as eng
from scripts import agent_historical_training_dataset as ds
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from scripts.agent_perception import build_world, parse_series
from tests.test_agent_historical_training_dataset import setup
from tests.test_agent_semantic_memory import NOW, archive, payload


@pytest.fixture
def journal(tmp_path):
    j = Journal(tmp_path/"memory.sqlite")
    j.initialize({"agent_id":"test"}, NOW-100)
    return j


def rows(count=40):
    result = []
    for i in range(count):
        values = dict.fromkeys((*eng.NUMERIC,*eng.CATEGORICAL))
        values[eng.NUMERIC[0]] = float(i)
        values[eng.NUMERIC[1]] = 5.
        values[eng.NUMERIC[2]] = float(i) if i < 10 else None
        values["momentum_direction"] = "UP"
        result.append({"row_id":str(i),"features":values})
    return result


def test_training_only_fit_and_explicit_missingness():
    training = rows()
    frozen = eng.fit(training)
    assert frozen["numeric"][eng.NUMERIC[0]]["status"] == "ACTIVE"
    assert frozen["numeric"][eng.NUMERIC[0]]["median"] == 19.5
    assert frozen["numeric"][eng.NUMERIC[1]]["status"] == "EXCLUDED_CONSTANT"
    assert frozen["numeric"][eng.NUMERIC[2]]["status"] == "EXCLUDED_LOW_COVERAGE"
    before = copy.deepcopy(frozen)
    values = copy.deepcopy(training[0]["features"])
    values[eng.NUMERIC[0]] = None
    vector = dict(zip(frozen["columns"],eng.transform(values,frozen),strict=True))
    assert vector[eng.NUMERIC[0]] == 0
    assert vector[eng.NUMERIC[0]+"__missing"] == 1
    assert vector["momentum_direction__UP"] == 1
    assert vector["timeframe_alignment__MISSING"] == 1
    values[eng.NUMERIC[0]] = 1e9
    assert eng.transform(values,frozen)[0] > 1e6
    assert frozen == before
    assert frozen["training_features_sha256"] == scenario.sha(training)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), True])
def test_nonfinite_or_non_numeric_rejected(bad):
    values = rows()[0]["features"]
    values[eng.NUMERIC[0]] = bad
    with pytest.raises(ValueError,match="numerical feature"):
        eng.validate(values)


def test_exact_causal_features_and_gap_missingness():
    bundle = payload(NOW)["perception"]
    raw = bundle["series"][0]
    baseline = build_world(bundle,NOW)["symbols"][0]["frames"]["M15"]
    _,_,_,bars = parse_series(raw,NOW,True)
    _,values = eng.frame_values(bars,baseline,NOW)
    assert values["momentum5_bps"] == pytest.approx(math.log(bars[-1].close/bars[-6].close)*10000)
    assert values["efficiency20"] == pytest.approx(1)
    assert values["atr_bps"] is not None
    for bar in raw["bars"][:-8]:
        bar["start"] -= 900
        bar["end"] -= 900
    _,_,_,bars = parse_series(raw,NOW,True)
    frame,values = eng.frame_values(bars,baseline,NOW)
    assert frame["quality"]["contiguous_tail_bars"] == 8
    assert values["momentum5_bps"] is not None
    assert values["momentum10_bps"] is None
    assert values["atr_bps"] is None
    assert values["regime"] is None


def test_pinned_origin_labels_and_insufficient_fit(journal):
    req = setup(journal)
    raw = scenario.encoded(req)
    before = journal.history()
    base = ds.report(journal.path,raw)
    report = eng.report(journal.path,raw)
    assert report["preprocessor"] is None
    assert report["status"] == "INSUFFICIENT_TRAINING_EVIDENCE"
    assert len(eng.NUMERIC) == 45
    assert len(eng.CATEGORICAL) == 11
    for name in ("training","evaluation"):
        part = report["partitions"][name]
        assert part["labels"] == base["partitions"][name]["labels"]
        assert part["matrix"] is None
        assert part["features"]
        assert all(set(r["features"]) == set(eng.NUMERIC)|set(eng.CATEGORICAL) for r in part["features"])
        assert all("primary_class" not in r["features"] for r in part["features"])
    assert journal.history() == before
    archive(journal,"later",payload(NOW+3*86400+18000))
    assert eng.report(journal.path,raw) == report
    assert not report["model_training_performed"]
    assert not report["new_order_authorized"]


def test_origin_binding_rejects_modified_contract(journal):
    req = setup(journal)
    events = journal.history()
    base = ds.build(events,req)
    feature = copy.deepcopy(base["partitions"]["training"]["features"][0])
    feature["origin_contract_sha256"] = "0"*64
    with pytest.raises(ValueError,match="scenario reproduction mismatch"):
        eng.extract(events[feature["origin_seq"]-1],feature,req["source"])


def test_cli_verification_and_exclusive_output(journal,tmp_path,monkeypatch):
    req = setup(journal)
    request = tmp_path/"request.json"
    request.write_bytes(scenario.encoded(req))
    out = tmp_path/"features.json"
    args = ["features","--db",str(journal.path),"--request",str(request),"--output",str(out)]
    monkeypatch.setattr("sys.argv",args+["create"])
    eng.main()
    raw = out.read_bytes()
    with pytest.raises(SystemExit) as err:
        eng.main()
    assert err.value.code == 2
    assert out.read_bytes() == raw
    monkeypatch.setattr("sys.argv",args+["verify"])
    eng.main()
    out.write_bytes(raw+b" ")
    with pytest.raises(SystemExit) as err:
        eng.main()
    assert err.value.code == 2

"""Paired block diagnostics; synthetic examples are not market evidence."""
import copy

import pytest

from scripts import agent_statistical_robustness as stat
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from tests.test_agent_semantic_memory import NOW, archive, payload
from tests.test_agent_probabilistic_intelligence import SOURCE, pin


def example_rows():
    rows = []
    for fold in (1,2):
        for day in range(48):
            for j in range(2):
                t = (1000+fold*100+day)*86400+j*7200
                actual = stat.ml.CLASSES[(day+j)%4]
                good = .55+.02*(day%5)
                pred = {k:good if k==actual else (1-good)/3 for k in stat.ml.CLASSES}
                rows.append({"row_id":f"{fold}-{day}-{j}","decision_at":t,
                    "label":actual,"volatility_expansion":bool(j),
                    "probabilities":{"NESTED_SELECTED":{"primary":pred,"expansion":.7 if j else .3},
                    "LAPLACE":{"primary":dict.fromkeys(stat.ml.CLASSES,.25),"expansion":.5},
                    "GTX_CONDITIONAL":{"primary":dict.fromkeys(stat.ml.CLASSES,.25),"expansion":.5}}})
    return [{"fold_index":1,"outer_predictions":rows[:96]},
            {"fold_index":2,"outer_predictions":rows[96:]}]


def test_paired_loss_matches_reference_arithmetic():
    folds = example_rows()
    rows = stat.paired(folds)
    row = folds[0]["outer_predictions"][0]
    expected = stat.losses(row,"LAPLACE")[0]-stat.losses(row,"NESTED_SELECTED")[0]
    assert rows[0]["delta"][0] == pytest.approx(expected)
    assert len(rows)==192
    assert all(r["delta"][0]>0 for r in rows)


def test_fixed_primary_bootstrap_and_sensitivity(monkeypatch):
    monkeypatch.setattr(stat,"RESAMPLES",1000)
    rows = stat.paired(example_rows())
    first = stat.diagnose(rows,2,True)
    assert first == stat.diagnose(rows,2,True)
    assert first["occupied_blocks"]==48
    assert first["bootstrap_performed"]
    test = first["tests"][0]
    assert test["familywise_interval_95_approx"][0]>0
    assert test["holm_adjusted_p_approx"] >= test["p_two_sided_centered_bootstrap_approx"]
    assert test["positive_folds"]==2
    assert test["leave_one_block_out_range"][0]>0
    assert first["tests"][2]["status"]=="DEGENERATE_RESAMPLING"
    sensitivity = stat.diagnose(rows,1,True)
    assert sensitivity["tests"][0]["interval_95_descriptive"] is not None
    assert sensitivity["tests"][0]["holm_adjusted_p_approx"] is None
    assert sensitivity["tests"][0]["familywise_interval_95_approx"] is None


def test_insufficient_or_partial_folds_no_inference(monkeypatch):
    def forbidden(*args):
        raise AssertionError("must not resample")
    monkeypatch.setattr(stat,"bootstrap",forbidden)
    rows = stat.paired(example_rows())
    for result in (stat.diagnose(rows,2,False),stat.diagnose(rows,7,True)):
        assert not result["bootstrap_performed"]
        assert all(t["holm_adjusted_p_approx"] is None for t in result["tests"])


def test_holm_keeps_missing_tests_in_family():
    result = stat.holm([.01,.04,None,.02])
    assert result[2] is None
    assert [result[i] for i in (0,1,3)] == pytest.approx([.04,.08,.06])


def test_gaps_not_adjacent_and_fold_boundaries():
    groups = {1:[{"slot":1,"count":1,"sum":[1.]},{"slot":3,"count":1,"sum":[3.]}],
              2:[{"slot":4,"count":1,"sum":[4.]},{"slot":5,"count":1,"sum":[5.]}]}
    result = stat.adjacent_correlation(groups,0)
    assert result == {"adjacent_pairs":1,"pearson":None}


def test_duplicate_and_invalid_probability_rejected():
    folds = example_rows()
    bad = copy.deepcopy(folds)
    bad[1]["outer_predictions"][0]["row_id"] = bad[0]["outer_predictions"][0]["row_id"]
    with pytest.raises(ValueError,match="duplicate"):
        stat.paired(bad)
    bad = copy.deepcopy(folds)
    bad[0]["outer_predictions"][0]["probabilities"]["NESTED_SELECTED"]["expansion"] = float("nan")
    with pytest.raises(ValueError,match="expansion probability"):
        stat.paired(bad)


def test_pinned_insufficient_and_exclusive_export(tmp_path,monkeypatch):
    j = Journal(tmp_path/"memory.sqlite")
    j.initialize({"agent_id":"test"},NOW-100)
    pins = []
    for i in range(4):
        archive(j,f"archive-{i}",payload(NOW+i*2*86400))
        pins.append(pin(j))
    raw = scenario.encoded({"schema":1,"source":SOURCE,"checkpoints":pins})
    before = j.history()
    result = stat.report(j.path,raw)
    assert result["status"]=="INSUFFICIENT_PRIMARY_BLOCK_EVIDENCE"
    assert not result["statistical_significance_verified"]
    assert not result["new_order_authorized"]
    assert all(not w["bootstrap_performed"] for w in result["block_diagnostics"])
    assert j.history()==before
    path = tmp_path/"request.json"
    path.write_bytes(raw)
    out = tmp_path/"statistics.json"
    monkeypatch.setattr("sys.argv",["statistics","--db",str(j.path),"--request",str(path),"--output",str(out)])
    stat.main()
    saved = out.read_bytes()
    with pytest.raises(SystemExit) as exc:
        stat.main()
    assert exc.value.code==2 and out.read_bytes()==saved

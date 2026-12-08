"""Offline catalog tests; no native GUI or operational claims."""
import pytest

from dashboard.module_catalog import present_module
from dashboard.presentation import Evidence, Language, ShellState, Theme, View


@pytest.mark.parametrize("view", list(View))
@pytest.mark.parametrize("language", list(Language))
@pytest.mark.parametrize("evidence", list(Evidence))
def test_module_never_invents_operational_values(view, language, evidence):
    state = ShellState(view=view, language=language, evidence=evidence)
    report = present_module(state)
    module = report["module"]
    assert module["id"] == report["view"] == view.value
    assert module["integration_status"] == "NOT_INTEGRATED"
    assert module["roadmap_dependency"]
    assert module["notice"]
    rows = module["fields"]
    assert rows and len({row["id"] for row in rows}) == len(rows)
    for row in rows:
        assert row["label"]
        assert row["display"] == ("N/D" if language is Language.ES else "N/A")
        assert row["status"] == "NOT_PROVIDED"
        assert row["source_ref"] is None
    assert report["account"] is report["decision"] is None
    assert report["connection"] == "UNKNOWN"
    assert all(value is False for value in report["permissions"].values())


def test_market_frame_registry_order():
    rows = present_module(ShellState(view=View.MARKET))["module"]["fields"]
    assert [row["id"] for row in rows] == [
        "frame_m1", "frame_m5", "frame_m15", "frame_m30", "frame_h1", "frame_h4", "frame_d1"
    ]


def test_theme_and_language_preserve_field_identity():
    state = ShellState(view=View.DECISIONS)
    first = present_module(state)["module"]["fields"]
    second = present_module(state.with_language(Language.EN).with_theme(Theme.LIGHT))["module"]["fields"]
    assert [r["id"] for r in first] == [r["id"] for r in second]
    assert first[0]["label"] != second[0]["label"]


def test_navigation_and_mutation_do_not_retain_prior_fields():
    state = ShellState(view=View.MARKET, evidence=Evidence.FIXTURE)
    result = present_module(state)
    result["module"]["fields"][0]["display"] = "arbitrary"
    result["permissions"]["real_orders"] = True
    fresh = present_module(state)
    assert fresh["module"]["fields"][0]["display"] == "N/D"
    assert fresh["permissions"]["real_orders"] is False
    next_view = present_module(state.navigate(View.RISK).with_evidence(Evidence.ERROR))
    assert "frame_m1" not in {row["id"] for row in next_view["module"]["fields"]}
    assert next_view["illustrative_values"]["sample"] == "N/D"


def test_reject_untyped_input():
    with pytest.raises(TypeError):
        present_module({"connection": "CONNECTED"})

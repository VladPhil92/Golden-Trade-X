"""Tests for the isolated presentation model, not the native application."""
from dataclasses import FrozenInstanceError

import pytest

from dashboard.presentation import Evidence, Language, ShellState, Theme, View, present


@pytest.mark.parametrize("view", list(View))
def test_navigation_has_twelve_unique_views_and_one_selection(view):
    state = ShellState().navigate(view)
    result = present(state)
    nav = result["navigation"]
    assert len(nav) == len({item["id"] for item in nav}) == 12
    selected = [item for item in nav if item["selected"]]
    assert selected == [{"id": view.value, "label": result["title"], "selected": True}]
    assert ShellState().view is View.OVERVIEW


@pytest.mark.parametrize("evidence", list(Evidence))
@pytest.mark.parametrize("language", list(Language))
def test_no_account_or_permissions_in_any_scope(evidence, language):
    report = present(ShellState(language=language, evidence=evidence))
    missing = "N/D" if language is Language.ES else "N/A"
    assert report["account"] is report["decision"] is None
    assert report["connection"] == "UNKNOWN"
    assert report["scope"] == ("SYNTHETIC" if evidence is Evidence.FIXTURE else "UNKNOWN")
    assert report["financial_display"] == dict.fromkeys(("balance", "equity", "net_pnl", "drawdown"), missing)
    assert report["permissions"] == dict.fromkeys(
        ("demo_orders", "real_orders", "risk_changes", "model_promotion"), False
    )
    assert report["illustrative_values"]["unit"] == "UNITLESS"
    assert report["illustrative_values"]["zero"] == ("0" if evidence is Evidence.FIXTURE else missing)


def test_theme_and_language_preserve_selection_and_evidence():
    state = ShellState().navigate(View.RISK).with_evidence(Evidence.FIXTURE)
    other = state.with_theme(Theme.LIGHT).with_language(Language.EN)
    assert present(other)["title"] == "Risk Management"
    assert present(other)["illustrative_values"]["sample"] == "2.5"
    assert present(state)["title"] == "Riesgo"
    assert present(state)["illustrative_values"]["sample"] == "2,5"
    assert other.view is state.view and other.evidence is state.evidence


def test_error_and_empty_discard_fixture_values():
    state = ShellState(evidence=Evidence.FIXTURE)
    for target in (Evidence.ERROR, Evidence.EMPTY):
        report = present(state.with_evidence(target))
        assert report["illustrative_values"]["zero"] == "N/D"
        assert report["illustrative_values"]["sample"] == "N/D"


def test_projection_mutation_does_not_change_state_or_later_report():
    state = ShellState()
    projection = present(state)
    projection["permissions"]["real_orders"] = True
    projection["navigation"][0]["selected"] = False
    assert present(state)["permissions"]["real_orders"] is False
    assert present(state)["navigation"][0]["selected"] is True
    with pytest.raises(FrozenInstanceError):
        state.view = View.RISK


@pytest.mark.parametrize("kwargs", [
    {"view": "overview"}, {"language": "fr"}, {"theme": "dark"},
    {"evidence": "BROKER_DEMO"}, {"evidence": None},
])
def test_reject_untyped_or_unsupported_state(kwargs):
    with pytest.raises(ValueError):
        ShellState(**kwargs)


def test_reject_arbitrary_input():
    with pytest.raises(TypeError):
        present({"connection": "CONNECTED"})

"""Bilingual operator guidance tests; purely offline presentation."""
import pytest

from dashboard.module_catalog import present_module, present_operator_guidance
from dashboard.navigation import Navigation, Direction
from dashboard.presentation import Evidence, Language, ShellState, Theme, View


@pytest.mark.parametrize("view", list(View))
@pytest.mark.parametrize("language", list(Language))
@pytest.mark.parametrize("evidence", list(Evidence))
def test_offline_guidance_preserves_view_and_authority(view, language, evidence):
    state = ShellState(view=view, language=language, evidence=evidence)
    guide = present_operator_guidance(state)
    original = present_module(state)
    assert guide["view"] == original["module"]["id"] == view.value
    assert guide["language"] == language.value
    assert guide["scope"] == "OFFLINE_GUIDANCE_ONLY"
    assert guide["integration_status"] == "NOT_INTEGRATED"
    assert guide["roadmap_dependency"] == original["module"]["roadmap_dependency"]
    assert guide["purpose"] and guide["limitation"] and guide["notice"]
    assert guide["connection"] == "UNKNOWN"
    assert guide["new_order_authorized"] is False
    assert guide["risk_changes_authorized"] is False
    assert guide["model_promotion_authorized"] is False
    assert original["account"] is original["decision"] is None
    assert all(value is False for value in original["permissions"].values())


@pytest.mark.parametrize("view", list(View))
def test_bilingual_and_theme_invariance(view):
    state = ShellState(view=view)
    es = present_operator_guidance(state)
    en = present_operator_guidance(state.with_language(Language.EN))
    assert es["purpose"] != en["purpose"]
    assert es["limitation"] != en["limitation"]
    assert es["notice"] != en["notice"]
    assert es == present_operator_guidance(state.with_theme(Theme.LIGHT))


def test_navigation_isolation_and_reset():
    nav = Navigation().select(View.MARKET).select(View.RISK)
    result = present_operator_guidance(nav.shell)
    result["purpose"] = "fabricated"
    result["new_order_authorized"] = True
    assert present_operator_guidance(nav.shell)["new_order_authorized"] is False
    assert present_operator_guidance(nav.shell)["purpose"] != "fabricated"
    assert present_operator_guidance(nav.move(Direction.BACK).shell)["view"] == "market"
    assert present_operator_guidance(nav.reset().shell)["view"] == "overview"


def test_invalid_input_rejected():
    with pytest.raises(TypeError):
        present_operator_guidance({"connection": "CONNECTED"})


def test_existing_projection_contract_unchanged():
    state = ShellState()
    before = present_module(state)
    present_operator_guidance(state)
    assert present_module(state) == before
    assert "purpose" not in before
    assert "purpose" not in before["module"]

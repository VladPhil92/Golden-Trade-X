"""Cross-module offline regression; not native GUI integration."""
import pytest

from dashboard.module_catalog import present_module
from dashboard.navigation import Direction, Navigation, describe
from dashboard.presentation import Evidence, Language, Theme, View


def assert_consistency(nav):
    navigation = describe(nav)
    module = present_module(nav.shell)
    common = {k: v for k, v in navigation.items() if k != "navigation_controls"}
    assert common == {k: v for k, v in module.items() if k != "module"}
    assert module["module"]["id"] == navigation["view"]
    assert module["module"]["integration_status"] == "NOT_INTEGRATED"
    assert navigation["connection"] == "UNKNOWN"
    assert navigation["account"] is navigation["decision"] is None
    assert all(value is False for value in navigation["permissions"].values())
    assert all(row["source_ref"] is None and row["status"] == "NOT_PROVIDED"
               for row in module["module"]["fields"])
    return module


@pytest.mark.parametrize("view", list(View))
@pytest.mark.parametrize("language", list(Language))
@pytest.mark.parametrize("theme", list(Theme))
@pytest.mark.parametrize("evidence", list(Evidence))
def test_shared_projection_contract(view, language, theme, evidence):
    nav = Navigation().select(view).with_language(language).with_theme(theme).with_evidence(evidence)
    report = assert_consistency(nav)
    missing = "N/D" if language is Language.ES else "N/A"
    assert all(row["display"] == missing for row in report["module"]["fields"])
    assert all(value == missing for value in report["financial_display"].values())


def test_fixture_invalidation_survives_history_and_preferences():
    nav = Navigation().with_evidence(Evidence.FIXTURE).select(View.MARKET).select(View.RISK)
    nav = nav.with_evidence(Evidence.ERROR).with_language(Language.EN).with_theme(Theme.LIGHT)
    for direction in (Direction.BACK, Direction.FORWARD, Direction.HOME):
        nav = nav.move(direction)
        report = assert_consistency(nav)
        assert report["data_status"] == "INVALID"
        assert report["illustrative_values"]["sample"] == "N/A"
        assert report["language"] == "en" and report["theme"] == "light"
    assert assert_consistency(nav.reset())["data_status"] == "NOT_PROVIDED"


def test_projection_isolation_across_modules():
    nav = Navigation().select(View.MARKET)
    first = present_module(nav.shell)
    first["navigation"][0]["selected"] = True
    first["module"]["fields"][0]["display"] = "arbitrary"
    first["permissions"]["real_orders"] = True
    current = assert_consistency(nav)
    assert current["module"]["fields"][0]["display"] == "N/D"
    assert sum(item["selected"] for item in current["navigation"]) == 1

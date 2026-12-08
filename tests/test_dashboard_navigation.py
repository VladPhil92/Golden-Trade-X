"""Regression tests of the offline controller, not keyboard or native GUI testing."""
import pytest

from dashboard.navigation import Direction, MAX_HISTORY, Navigation, describe
from dashboard.presentation import Evidence, Language, ShellState, Theme, View


@pytest.mark.parametrize("view", list(View))
def test_navigation_selection_and_bounds(view):
    nav = Navigation().select(view)
    report = describe(nav)
    views = list(View)
    index = views.index(view)
    assert report["view"] == view.value
    assert sum(row["selected"] for row in report["navigation"]) == 1
    assert report["navigation_controls"]["next"] is (index < len(views) - 1)
    assert report["navigation_controls"]["previous"] is (index > 0)
    assert nav.select(view) is nav
    assert nav.move(Direction.NEXT).shell.view is views[min(index + 1, len(views) - 1)]
    assert nav.move(Direction.PREVIOUS).shell.view is views[max(index - 1, 0)]
    assert nav.move(Direction.HOME).shell.view is View.OVERVIEW


def test_back_forward_order_and_branching():
    a = Navigation().select(View.MARKET).select(View.RISK)
    b = a.move(Direction.BACK)
    c = b.move(Direction.BACK)
    assert b.shell.view is View.MARKET
    assert c.shell.view is View.OVERVIEW
    assert c.move(Direction.FORWARD).move(Direction.FORWARD) == a
    d = b.select(View.SYSTEM)
    assert not d.forward
    assert d.move(Direction.BACK).shell.view is View.MARKET
    assert Navigation().move(Direction.BACK) == Navigation()
    assert Navigation().move(Direction.FORWARD) == Navigation()


def test_history_bounded():
    nav = Navigation()
    for _ in range(30):
        nav = nav.select(View.RISK).select(View.MARKET)
    assert len(nav.back) == MAX_HISTORY
    for _ in range(MAX_HISTORY + 1):
        nav = nav.move(Direction.BACK)
    assert not nav.back and len(nav.forward) == MAX_HISTORY


@pytest.mark.parametrize("evidence", list(Evidence))
def test_history_stores_views_not_evidence_or_permissions(evidence):
    nav = Navigation().with_evidence(Evidence.FIXTURE).select(View.MARKET)
    nav = nav.with_evidence(evidence).with_language(Language.EN).with_theme(Theme.LIGHT)
    report = describe(nav.move(Direction.BACK))
    assert report["view"] == "overview"
    assert report["language"] == "en" and report["theme"] == "light"
    assert report["data_status"] == evidence.value
    assert report["illustrative_values"]["sample"] == ("2.5" if evidence is Evidence.FIXTURE else "N/A")
    assert report["connection"] == "UNKNOWN"
    assert report["account"] is report["decision"] is None
    assert all(value is False for value in report["permissions"].values())


def test_reset_and_projection_mutation():
    nav = Navigation().select(View.SYSTEM).with_evidence(Evidence.FIXTURE)
    report = describe(nav)
    report["permissions"]["real_orders"] = True
    assert describe(nav)["permissions"]["real_orders"] is False
    assert nav.reset() == Navigation()
    assert nav.shell.evidence is Evidence.FIXTURE


@pytest.mark.parametrize("kwargs", [
    {"back": []}, {"forward": ("market",)}, {"back": (View.RISK,) * (MAX_HISTORY + 1)}
])
def test_bad_history(kwargs):
    with pytest.raises(ValueError):
        Navigation(**kwargs)


def test_untyped_inputs():
    with pytest.raises(TypeError):
        Navigation(shell={})
    with pytest.raises(TypeError):
        describe(ShellState())
    with pytest.raises(ValueError):
        Navigation().select("market")
    with pytest.raises(ValueError):
        Navigation().move("next")

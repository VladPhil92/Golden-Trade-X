"""Offline first-launch model regression; no environment or broker access."""
import pytest

from dashboard.first_launch import FirstLaunch, Step, describe_first_launch
from dashboard.navigation import describe
from dashboard.presentation import Evidence, Language, Theme, View


def to_requirements(language=Language.ES, theme=Theme.DARK):
    return FirstLaunch().next().with_preferences(language, theme).next().next()


@pytest.mark.parametrize("language", list(Language))
@pytest.mark.parametrize("theme", list(Theme))
def test_complete_orientation_opens_empty_preview(language, theme):
    state = to_requirements(language, theme)
    assert state.step is Step.REQUIREMENTS
    assert describe_first_launch(state)["can_continue"] is False
    with pytest.raises(ValueError):
        state.next()
    state = state.acknowledge(True).next().next()
    report = describe_first_launch(state)
    assert report["orientation_complete"] is True
    assert report["operational_ready"] is False
    assert report["can_continue"] is False
    nav = state.open_preview()
    assert nav.shell.view is View.OVERVIEW
    assert nav.shell.language is language
    assert nav.shell.theme is theme
    assert nav.shell.evidence is Evidence.EMPTY
    assert nav.back == nav.forward == ()
    shell = describe(nav)
    assert shell["connection"] == "UNKNOWN"
    assert shell["account"] is shell["decision"] is None
    assert all(v is False for v in shell["permissions"].values())


@pytest.mark.parametrize("language", list(Language))
@pytest.mark.parametrize("theme", list(Theme))
@pytest.mark.parametrize("step", list(Step))
def test_all_steps_never_assert_readiness(language, theme, step):
    state = FirstLaunch(step=step, language=language, theme=theme,
                        acknowledged_limits=step in (Step.REVIEW, Step.COMPLETE))
    report = describe_first_launch(state)
    assert report["step"] == step.value
    assert report["step_number"] == list(Step).index(step) + 1
    assert report["step_count"] == 6
    assert report["language"] == language.value
    assert report["theme"] == theme.value
    assert report["scope"] == "OFFLINE_FIRST_LAUNCH_ONLY"
    assert report["operational_ready"] is False
    assert report["connection"] == "UNKNOWN"
    assert report["account"] is None
    assert all(row["status"] == "NOT_CHECKED" for row in report["requirements"])
    assert [mode["id"] for mode in report["modes"] if mode["available"]] == ["offline_preview"]
    assert all(v is False for v in report["permissions"].values())


@pytest.mark.parametrize("step", [Step.REVIEW, Step.COMPLETE])
def test_unacknowledged_terminal_states_rejected(step):
    with pytest.raises(ValueError):
        FirstLaunch(step=step)


@pytest.mark.parametrize("step", list(Step)[:-1])
def test_no_preview_before_completion(step):
    with pytest.raises(ValueError):
        FirstLaunch(step=step, acknowledged_limits=step is Step.REVIEW).open_preview()


def test_back_requires_new_acknowledgement():
    state = to_requirements().acknowledge(True).next().back()
    assert state.step is Step.REQUIREMENTS
    assert state.acknowledged_limits is False
    with pytest.raises(ValueError):
        state.next()


def test_invalid_preferences_and_acknowledgement():
    with pytest.raises(ValueError):
        FirstLaunch().with_preferences(Language.EN, Theme.LIGHT)
    with pytest.raises(ValueError):
        FirstLaunch().next().with_preferences("en", Theme.LIGHT)
    with pytest.raises(ValueError):
        FirstLaunch().acknowledge(True)
    with pytest.raises(ValueError):
        to_requirements().acknowledge(1)
    with pytest.raises(ValueError):
        FirstLaunch(acknowledged_limits=1)


def test_reset_and_terminal_navigation():
    start = FirstLaunch()
    assert start.back() is start
    done = to_requirements(Language.EN, Theme.LIGHT).acknowledge(True).next().next()
    assert done.next() is done
    with pytest.raises(ValueError):
        done.back()
    assert done.reset() == start


def test_report_mutations_do_not_change_model():
    state = FirstLaunch()
    report = describe_first_launch(state)
    report["permissions"]["real_orders"] = True
    report["requirements"][0]["status"] = "PASS"
    report["modes"][1]["available"] = True
    fresh = describe_first_launch(state)
    assert fresh["permissions"]["real_orders"] is False
    assert fresh["requirements"][0]["status"] == "NOT_CHECKED"
    assert fresh["modes"][1]["available"] is False


def test_untyped_input_rejected():
    with pytest.raises(TypeError):
        describe_first_launch({"connection": "CONNECTED"})

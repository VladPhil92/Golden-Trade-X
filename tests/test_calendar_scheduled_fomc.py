import json

import pytest

from scripts.capture_official_calendar_sources import (
    SourceCaptureError,
    capture_sources,
)
from scripts.materialize_official_calendar import (
    BLS_YEAR_URL,
    FED_CALENDAR_URL,
    CalendarMaterializationError,
    parse_fomc_scheduled_meetings,
)
from scripts.official_calendar_snapshot import materialize_verified_snapshot
from tests.test_capture_official_calendar_sources import (
    _complete_bls_html,
    _Response,
    _Session,
)

MEETINGS = [("January", "26-27"), ("March", "16-17*"), ("April", "27-28"), ("June", "8-9*"),
            ("July", "27-28"), ("September", "14-15*"), ("October", "26-27"),
            ("November", "16-17*")]


def _panel(year: int, meetings=MEETINGS) -> str:
    rows = "".join(
        f'<div class="row fomc-meeting" ">'
        f'<div class="fomc-meeting__month col-xs-5"><strong>{m}</strong></div>'
        f'<div class="fomc-meeting__date col-xs-4">{d}</div></div>'
        for m, d in meetings
    )
    return (f'<div class="panel panel-default"><div class="panel-heading"><h4>'
            f'<a id="1">{year} FOMC Meetings</a></h4></div>{rows}</div>')


def _fed(year: int = 2027, meetings=MEETINGS) -> str:
    older = ('<div class="panel panel-default"><div class="panel-heading"><h4><a id="0">2026 FOMC '
             'Meetings</a></h4></div><div class="fomc-meeting__month"><strong>May</strong></div>'
             '<div class="fomc-meeting__date">5-6</div></div>')
    return f"<html><body>{older}{_panel(year, meetings)}</body></html>"


def test_scheduled_parser_uses_last_meeting_day_at_1400_eastern() -> None:
    events = parse_fomc_scheduled_meetings(_fed(), 2027)
    assert [e.release_utc for e in events][:3] == [
        "2027-01-27T19:00:00Z", "2027-03-17T18:00:00Z", "2027-04-28T18:00:00Z"]
    assert len(events) == 8
    assert all(e.source_url == FED_CALENDAR_URL for e in events)


def test_scheduled_parser_ignores_other_years_and_rejects_missing_panel() -> None:
    assert all(e.release_utc.startswith("2027") for e in parse_fomc_scheduled_meetings(_fed(), 2027))
    with pytest.raises(CalendarMaterializationError):
        parse_fomc_scheduled_meetings(_fed(), 2030)


def test_scheduled_parser_rejects_unknown_month_and_bad_day() -> None:
    with pytest.raises(CalendarMaterializationError):
        parse_fomc_scheduled_meetings(_fed(meetings=[("Smarch", "1-2")]), 2027)
    with pytest.raises(CalendarMaterializationError):
        parse_fomc_scheduled_meetings(_fed(meetings=[("February", "29-30")]), 2027)


def _session(fed_html: str) -> _Session:
    return _Session({
        BLS_YEAR_URL.format(year=2027): _Response(_complete_bls_html(2027).encode()),
        FED_CALENDAR_URL: _Response(fed_html.encode()),
    })


def test_capture_without_flag_still_fails_closed_for_unpublished_statements(tmp_path) -> None:
    with pytest.raises(CalendarMaterializationError):
        capture_sources(2027, 2027, tmp_path / "out", session=_session(_fed()))
    assert not (tmp_path / "out").exists()


def test_capture_with_flag_records_tentative_years_and_round_trips(tmp_path) -> None:
    out = tmp_path / "out"
    manifest = capture_sources(2027, 2027, out, session=_session(_fed()), fomc_scheduled_years=(2027,))
    assert manifest["fomc_scheduled_tentative_years"] == [2027]
    assert manifest["approved"] is False
    assert json.loads((out / "source_manifest.json").read_text())["counts_by_year"]["2027"]["FOMC"] == 8
    document, audit = materialize_verified_snapshot(2027, 2027, out)
    assert audit["fomc_scheduled_tentative_years"] == [2027]
    assert audit["approved"] is False and document["approved"] is False
    assert "TENTATIVE" in document["status_note"]


def test_scheduled_year_outside_range_is_rejected(tmp_path) -> None:
    with pytest.raises(SourceCaptureError):
        capture_sources(2027, 2027, tmp_path / "o", session=_session(_fed()), fomc_scheduled_years=(2028,))


def test_wrong_meeting_count_still_fails_validation(tmp_path) -> None:
    with pytest.raises(CalendarMaterializationError):
        capture_sources(2027, 2027, tmp_path / "o", session=_session(_fed(meetings=MEETINGS[:7])),
                        fomc_scheduled_years=(2027,))

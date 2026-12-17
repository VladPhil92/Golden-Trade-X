#!/usr/bin/env python3
"""Materialize Golden Trade X economic-calendar evidence from official sources.

Sources:
- BLS annual release calendars for Employment Situation (NFP proxy event class) and CPI.
- Federal Reserve FOMC statement links for regular policy-decision dates.

The materializer converts published Eastern Time release clocks to UTC using the IANA
America/New_York timezone, preserves per-event source URLs and emits the same schema
consumed by economic_calendar_contract.py. It does not approve data by default; approval
must be an explicit pre-observation action after reviewing the generated audit summary.

For official/reproducible execution, pass ``--source-dir``. The directory must contain
immutable source snapshots named ``bls-YYYY.html`` for every requested year and
``fomccalendars.html`` for the Federal Reserve page. Snapshot mode is strictly offline:
a missing source fails closed and never falls back to the network. Every source snapshot
is bound into the audit by SHA-256 and byte size.

The CLI defaults match the frozen GTX-WF-V1 historical window [2021-01-01, 2026-01-01):
release years 2021 through 2025 inclusive. Future-year statement links are never invented.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, time
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import requests

BLS_YEAR_URL = "https://www.bls.gov/schedule/{year}/"
FED_CALENDAR_URL = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
USER_AGENT = "GoldenTradeX-OfficialCalendar/1.0 (+reproducible-validation)"
EASTERN = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")
DEFAULT_START_YEAR = 2021
DEFAULT_END_YEAR = 2025
FED_SNAPSHOT_NAME = "fomccalendars.html"

_BLS_DATE_FORMATS = ("%A, %B %d, %Y", "%A, %B %e, %Y")
# Current Federal Reserve calendar HTML statement links use
# /newsevents/pressreleases/monetaryYYYYMMDDa.htm. Older snapshots may use
# /monetarypolicy/fomcstatementYYYYMMDD[a].htm. Accept only those exact statement
# forms and deliberately reject PDFs / implementation-note suffixes such as a1.
_FOMC_HREF_RE = re.compile(
    r"(?:fomcstatement(?P<legacy_date>20\d{6})a?|monetary(?P<press_date>20\d{6})a)\.htm(?:$|[?#])",
    re.IGNORECASE,
)


class CalendarMaterializationError(ValueError):
    pass


class _TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._in_row = False
        self._in_cell = False
        self._cell_parts: list[str] = []
        self._row: list[str] = []
        self.rows: list[list[str]] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if tag == "tr":
            self._in_row = True
            self._row = []
        elif self._in_row and tag in {"td", "th"}:
            self._in_cell = True
            self._cell_parts = []

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._cell_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if self._in_cell and tag in {"td", "th"}:
            text = " ".join("".join(self._cell_parts).split())
            self._row.append(text)
            self._in_cell = False
            self._cell_parts = []
        elif self._in_row and tag == "tr":
            if self._row:
                self.rows.append(self._row)
            self._in_row = False
            self._row = []


class _FedCalendarLinkParser(HTMLParser):
    """Capture Fed links together with anchor text and nearby visible context.

    The current FOMC meeting calendar can contain other ``monetaryYYYYMMDDa.htm``
    releases, including notation-vote statements. Regular meeting decisions are
    represented by an ``HTML`` anchor inside a visible ``Statement:`` block. Binding
    the URL match to that semantic context prevents unrelated monetary releases from
    being counted as regular meetings while retaining legacy URL compatibility.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str, str]] = []
        self._recent_text: list[str] = []
        self._active_href: str | None = None
        self._active_parts: list[str] = []
        self._active_context = ""

    def _remember(self, text: str) -> None:
        normalized = " ".join(text.split())
        if not normalized:
            return
        self._recent_text.append(normalized)
        if len(self._recent_text) > 16:
            self._recent_text = self._recent_text[-16:]

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag.lower() != "a":
            return
        href = dict(attrs).get("href")
        if not isinstance(href, str):
            return
        self._active_href = href
        self._active_parts = []
        self._active_context = " ".join(self._recent_text[-8:])

    def handle_data(self, data: str) -> None:
        if self._active_href is not None:
            self._active_parts.append(data)
        else:
            self._remember(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() != "a" or self._active_href is None:
            return
        anchor_text = " ".join("".join(self._active_parts).split())
        self.links.append((self._active_href, anchor_text, self._active_context))
        self._remember(anchor_text)
        self._active_href = None
        self._active_parts = []
        self._active_context = ""


@dataclass(frozen=True)
class Event:
    event: str
    release_utc: str
    source_authority: str
    source_url: str

    def as_dict(self) -> dict[str, str]:
        return {
            "event": self.event,
            "release_utc": self.release_utc,
            "source_authority": self.source_authority,
            "source_url": self.source_url,
        }


def _request(url: str, *, timeout: int = 30, session: requests.Session | None = None) -> str:
    client = session or requests.Session()
    response = client.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT})
    response.raise_for_status()
    return response.text


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_source_snapshot(root: Path, name: str, source_url: str) -> tuple[str, dict[str, Any]]:
    root = root.resolve()
    path = (root / name).resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise CalendarMaterializationError(f"source snapshot escapes source directory: {name}") from exc
    if not path.is_file():
        raise CalendarMaterializationError(f"required source snapshot not found: {path}")
    raw = path.read_bytes()
    if not raw:
        raise CalendarMaterializationError(f"source snapshot is empty: {path}")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CalendarMaterializationError(f"source snapshot must be UTF-8: {path}") from exc
    metadata = {
        "mode": "SNAPSHOT",
        "url": source_url,
        "snapshot_name": name,
        "snapshot_sha256": _sha256_bytes(raw),
        "snapshot_size_bytes": len(raw),
    }
    return text, metadata


def _parse_bls_date(raw: str) -> datetime:
    normalized = " ".join(raw.split())
    normalized = re.sub(r"(, [A-Za-z]+)\s+0?(\d{1,2})(, \d{4})$", r"\1 \2\3", normalized)
    for fmt in _BLS_DATE_FORMATS:
        try:
            return datetime.strptime(normalized, fmt)
        except (ValueError, TypeError):
            continue
    raise CalendarMaterializationError(f"unrecognized BLS release date: {raw!r}")


def _parse_release_clock(raw: str) -> time:
    try:
        return datetime.strptime(" ".join(raw.split()), "%I:%M %p").time()
    except ValueError as exc:
        raise CalendarMaterializationError(f"unrecognized BLS release time: {raw!r}") from exc


def _to_utc(date_value: datetime, clock: time) -> str:
    local = datetime.combine(date_value.date(), clock, tzinfo=EASTERN)
    return local.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_bls_year(html: str, year: int, source_url: str) -> list[Event]:
    parser = _TableParser()
    parser.feed(html)
    events: list[Event] = []
    for row in parser.rows:
        if len(row) < 3:
            continue
        date_text, time_text = row[0], row[1]
        release_text = " ".join(row[2:])
        if release_text.startswith("Employment Situation for"):
            event_type = "NFP"
        elif release_text.startswith("Consumer Price Index for"):
            event_type = "CPI"
        else:
            continue
        release_date = _parse_bls_date(date_text)
        if release_date.year != year:
            raise CalendarMaterializationError(
                f"BLS {year} page contains selected event outside year: {date_text}"
            )
        release_clock = _parse_release_clock(time_text)
        if release_clock != time(8, 30):
            raise CalendarMaterializationError(
                f"unexpected {event_type} release time on {date_text}: {time_text}"
            )
        events.append(
            Event(
                event=event_type,
                release_utc=_to_utc(release_date, release_clock),
                source_authority="BLS",
                source_url=source_url,
            )
        )
    return events


def parse_fomc_statement_links(html: str, *, start_year: int, end_year: int) -> list[Event]:
    parser = _FedCalendarLinkParser()
    parser.feed(html)
    by_date: dict[str, str] = {}
    for href, anchor_text, context in parser.links:
        match = _FOMC_HREF_RE.search(href)
        if not match:
            continue
        legacy_date = match.group("legacy_date")
        press_date = match.group("press_date")
        if press_date is not None:
            if anchor_text.strip().lower() != "html" or "statement:" not in context.lower():
                continue
        raw_date = legacy_date or press_date
        if raw_date is None:  # pragma: no cover - regex contract guarantees one branch
            continue
        stamp = datetime.strptime(raw_date, "%Y%m%d")
        if not (start_year <= stamp.year <= end_year):
            continue
        source_url = urljoin(FED_CALENDAR_URL, href)
        by_date.setdefault(raw_date, source_url)

    events: list[Event] = []
    for raw_date in sorted(by_date):
        stamp = datetime.strptime(raw_date, "%Y%m%d")
        events.append(
            Event(
                event="FOMC",
                release_utc=_to_utc(stamp, time(14, 0)),
                source_authority="FEDERAL_RESERVE",
                source_url=by_date[raw_date],
            )
        )
    return events


_MONTHS = {
    name: index
    for index, name in enumerate(
        (
            "january", "february", "march", "april", "may", "june", "july",
            "august", "september", "october", "november", "december",
        ),
        start=1,
    )
}
_FED_MEETING_RE = re.compile(
    r'fomc-meeting__month[^>]*>\s*<strong>\s*(?P<month>[^<]+?)\s*</strong>.*?'
    r'fomc-meeting__date[^>]*>\s*(?P<days>\d{1,2}(?:\s*-\s*\d{1,2})?)\s*\*?\s*<',
    re.DOTALL,
)


def parse_fomc_scheduled_meetings(html: str, year: int) -> list[Event]:
    """Parse the Fed's *scheduled* (tentative) meeting panel for ``year``.

    Used only when explicitly requested for a year whose statements are not published yet.
    The statement date is the last day of each meeting at 14:00 Eastern. These dates stay
    tentative until the Federal Reserve confirms them, so callers must record that fact.
    """
    heading = re.search(rf"<h4>\s*<a[^>]*>\s*{year} FOMC Meetings\s*</a>\s*</h4>", html)
    if heading is None:
        raise CalendarMaterializationError(f"{year}: scheduled FOMC meeting panel not found")
    rest = html[heading.end():]
    nxt = re.search(r'<div class="panel-heading">', rest)
    panel = rest[: nxt.start()] if nxt else rest
    events: list[Event] = []
    for match in _FED_MEETING_RE.finditer(panel):
        month = _MONTHS.get(match.group("month").strip().lower())
        if month is None:
            raise CalendarMaterializationError(
                f"{year}: unsupported FOMC meeting month {match.group('month').strip()!r}"
            )
        last_day = int(re.split(r"\s*-\s*", match.group("days").strip())[-1])
        try:
            stamp = datetime(year, month, last_day)
        except ValueError as exc:
            raise CalendarMaterializationError(f"{year}: invalid FOMC meeting date") from exc
        events.append(
            Event(
                event="FOMC",
                release_utc=_to_utc(stamp, time(14, 0)),
                source_authority="FEDERAL_RESERVE",
                source_url=FED_CALENDAR_URL,
            )
        )
    return events


def _audit_counts(events: Iterable[Event], start_year: int, end_year: int) -> dict[str, dict[str, int]]:
    counts: dict[str, dict[str, int]] = {}
    for year in range(start_year, end_year + 1):
        counts[str(year)] = {"NFP": 0, "CPI": 0, "FOMC": 0}
    for event in events:
        year = event.release_utc[:4]
        if year in counts:
            counts[year][event.event] += 1
    return counts


def _validate_counts(counts: dict[str, dict[str, int]]) -> None:
    for year, row in counts.items():
        if row["NFP"] < 10:
            raise CalendarMaterializationError(f"{year}: only {row['NFP']} NFP releases parsed")
        if row["CPI"] < 10:
            raise CalendarMaterializationError(f"{year}: only {row['CPI']} CPI releases parsed")
        if row["FOMC"] != 8:
            raise CalendarMaterializationError(
                f"{year}: expected exactly 8 regular FOMC statement dates, parsed {row['FOMC']}"
            )


def materialize_calendar(
    start_year: int,
    end_year: int,
    *,
    approved: bool = False,
    timeout: int = 30,
    session: requests.Session | None = None,
    source_dir: str | Path | None = None,
    fomc_scheduled_years: Iterable[int] = (),
) -> tuple[dict, dict]:
    if start_year < 2000 or end_year < start_year:
        raise CalendarMaterializationError("invalid materialization year range")
    scheduled_years = sorted(set(fomc_scheduled_years))
    if any(not start_year <= y <= end_year for y in scheduled_years):
        raise CalendarMaterializationError("scheduled FOMC year outside requested range")

    snapshot_root = Path(source_dir).resolve() if source_dir is not None else None
    if snapshot_root is not None and not snapshot_root.is_dir():
        raise CalendarMaterializationError(f"source snapshot directory not found: {snapshot_root}")

    events: list[Event] = []
    bls_sources: list[dict[str, Any]] = []
    for year in range(start_year, end_year + 1):
        url = BLS_YEAR_URL.format(year=year)
        if snapshot_root is None:
            html = _request(url, timeout=timeout, session=session)
            source_meta: dict[str, Any] = {"mode": "LIVE", "url": url}
        else:
            html, source_meta = _read_source_snapshot(snapshot_root, f"bls-{year}.html", url)
        events.extend(parse_bls_year(html, year, url))
        bls_sources.append(source_meta)

    if snapshot_root is None:
        fed_html = _request(FED_CALENDAR_URL, timeout=timeout, session=session)
        fed_source: dict[str, Any] = {"mode": "LIVE", "url": FED_CALENDAR_URL}
        source_mode = "LIVE_OFFICIAL_HTTP"
    else:
        fed_html, fed_source = _read_source_snapshot(snapshot_root, FED_SNAPSHOT_NAME, FED_CALENDAR_URL)
        source_mode = "IMMUTABLE_OFFICIAL_SNAPSHOTS"
    events.extend(
        event
        for event in parse_fomc_statement_links(fed_html, start_year=start_year, end_year=end_year)
        if int(event.release_utc[:4]) not in scheduled_years
    )
    for year in scheduled_years:
        events.extend(parse_fomc_scheduled_meetings(fed_html, year))

    identities: set[tuple[str, str]] = set()
    for event in events:
        identity = (event.event, event.release_utc)
        if identity in identities:
            raise CalendarMaterializationError(f"duplicate materialized event: {identity}")
        identities.add(identity)

    events.sort(key=lambda item: (item.release_utc, item.event))
    counts = _audit_counts(events, start_year, end_year)
    _validate_counts(counts)

    document = {
        "schema_version": 1,
        "calendar_id": f"GTX-ECONOMIC-CALENDAR-{start_year}-{end_year}-V1",
        "approved": bool(approved),
        "status_note": (
            "Materialized exclusively from BLS annual release calendars and Federal Reserve "
            "FOMC statement links. Approval is explicit and must occur before official evidence."
        ),
        "coverage": {
            "start_utc": f"{start_year}-01-01T00:00:00Z",
            "end_utc": f"{end_year}-12-31T23:59:59Z",
        },
        "events": [event.as_dict() for event in events],
    }
    if scheduled_years:
        document["status_note"] += (
            " FOMC dates for " + ",".join(str(y) for y in scheduled_years)
            + " are the Federal Reserve's scheduled meeting dates and remain TENTATIVE "
            "until the Fed confirms them."
        )
    audit = {
        "schema_version": 2,
        "methodology": "OFFICIAL_ECONOMIC_CALENDAR_MATERIALIZATION_V2",
        "source_mode": source_mode,
        "approved": bool(approved),
        "start_year": start_year,
        "end_year": end_year,
        "event_count": len(events),
        "counts_by_year": counts,
        "sources": {"bls": bls_sources, "federal_reserve": fed_source},
        **({"fomc_scheduled_tentative_years": scheduled_years} if scheduled_years else {}),
        "live_trading_authorized": False,
        "real_capital_authorized": False,
    }
    return document, audit


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-year", type=int, default=DEFAULT_START_YEAR)
    parser.add_argument("--end-year", type=int, default=DEFAULT_END_YEAR)
    parser.add_argument("--output", required=True)
    parser.add_argument("--audit-output", required=True)
    parser.add_argument(
        "--source-dir",
        help=(
            "Offline source snapshot directory containing bls-YYYY.html and "
            "fomccalendars.html. When provided, network fallback is forbidden."
        ),
    )
    parser.add_argument("--approved", action="store_true")
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument(
        "--fomc-scheduled-year",
        type=int,
        action="append",
        default=[],
        help="Use the Fed's tentative scheduled meeting dates for this year (repeatable).",
    )
    args = parser.parse_args()
    try:
        document, audit = materialize_calendar(
            args.start_year,
            args.end_year,
            approved=args.approved,
            timeout=args.timeout,
            source_dir=args.source_dir,
            fomc_scheduled_years=args.fomc_scheduled_year,
        )
    except (CalendarMaterializationError, requests.RequestException) as exc:
        parser.error(str(exc))
        return

    output = Path(args.output)
    audit_output = Path(args.audit_output)
    output.parent.mkdir(parents=True, exist_ok=True)
    audit_output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    audit_output.write_text(json.dumps(audit, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(audit, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

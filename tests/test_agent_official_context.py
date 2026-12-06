"""Offline official-source adapter regression tests. No live HTTP requests."""
import copy
from datetime import datetime, timezone
from email.utils import format_datetime
from xml.sax.saxutils import escape

import pytest

from scripts.agent_official_context import (
    SOURCES, MAX_SNAPSHOT_AGE, MAX_BYTES, capture_snapshot, load_snapshot,
    parse_feed, enrich_bundle, calendar_status,
)
from scripts.agent_perception import TIMEFRAMES

NOW = 1796516510


def item(sid, when=NOW-100, title="Official release", link=None):
    host = SOURCES[sid][1]
    published = format_datetime(datetime.fromtimestamp(when, timezone.utc))
    url = link or "https://"+host+"/release.htm"
    return ("<item><title>"+escape(title)+"</title><link>"+escape(url)+
            "</link><pubDate>"+published+"</pubDate></item>")


def rss(*rows):
    return ("<?xml version='1.0' encoding='UTF-8'?><rss version='2.0'><channel>"+
            "".join(rows)+"</channel></rss>").encode("utf-8")


def feed(sid):
    return rss(item(sid))


def market(now):
    series = []
    for tf, seconds in TIMEFRAMES.items():
        end = now//seconds*seconds
        bars = []
        for i in range(32):
            start = end-(32-i)*seconds
            close = 100+i*.3
            bars.append({"start": start, "end": start+seconds, "received_at": now,
                         "open": close-.1, "high": close+.3, "low": close-.3,
                         "close": close, "tick_volume": 100})
        series.append({"symbol": "BTCUSD", "timeframe": tf, "source": "synthetic", "bars": bars})
    return {"schema": 2, "clock_id": "UTC_UNIX_SECONDS", "series": series, "context": []}


def test_metadata_and_exact_duplicate():
    sid = "FED_MONETARY"
    row = item(sid)
    articles, bad = parse_feed(rss(row, row), sid, NOW)
    assert len(articles) == 1 and bad == 0
    assert articles[0]["published_at"] == NOW-100
    assert articles[0]["received_at"] == NOW


@pytest.mark.parametrize("link", ["http://www.bls.gov/x", "https://evil.example/x",
                                "https://www.bls.gov@evil.example/x"])
def test_future_and_off_origin_rejected(link):
    sid = "BLS_CPI"
    articles, bad = parse_feed(rss(item(sid), item(sid, NOW+1),
                                  item(sid, link=link)), sid, NOW)
    assert len(articles) == 1 and bad == 2


def test_missing_timezone_rejected():
    sid = "BLS_CPI"
    raw = rss(item(sid)).replace(b"+0000", b"")
    assert parse_feed(raw, sid, NOW) == ([], 1)


def test_xml_entities_and_size_rejected():
    with pytest.raises(ValueError, match="unsafe XML"):
        parse_feed(b'<!DOCTYPE rss [<!ENTITY x "bad">]><rss/>', "FED_MONETARY", NOW)
    with pytest.raises(ValueError, match="invalid RSS"):
        parse_feed(b"x"*(MAX_BYTES+1), "FED_MONETARY", NOW)


def test_snapshot_replay_enrichment_and_no_mutation(tmp_path):
    folder = tmp_path/"snapshot"
    capture_snapshot(folder, fetch=feed, clock=lambda: NOW)
    report = load_snapshot(folder, NOW)
    assert len(report["context"]) == 3
    assert report["all_feeds_parsed_without_error"]
    assert not report["news_coverage_complete"]
    assert all(e["value"] is None and e["kind"] == "NEWS_EVENT" for e in report["context"])
    bundle = market(NOW)
    original = copy.deepcopy(bundle)
    enriched = enrich_bundle(bundle, report)
    assert bundle == original
    assert len(enriched["world_report"]["context"]) == 3
    assert not enriched["world_report"]["calibration_verified"]
    assert not enriched["new_order_authorized"]


def test_failed_feed_is_not_absence_of_news(tmp_path):
    def fetch(sid):
        if sid == "BLS_EMPLOYMENT":
            raise OSError("network down")
        return feed(sid)
    folder = tmp_path/"partial"
    capture_snapshot(folder, fetch=fetch, clock=lambda: NOW)
    report = load_snapshot(folder, NOW)
    assert len(report["context"]) == 2
    assert not report["all_feeds_parsed_without_error"]
    assert not report["absence_of_news_verified"]
    assert any(r["status"] == "UNAVAILABLE" for r in report["source_status"])


def test_future_snapshot_and_expired_snapshot(tmp_path):
    folder = tmp_path/"snapshot"
    capture_snapshot(folder, fetch=feed, clock=lambda: NOW)
    with pytest.raises(ValueError, match="unavailable at analysis time"):
        load_snapshot(folder, NOW-1)
    report = load_snapshot(folder, NOW+MAX_SNAPSHOT_AGE+1)
    assert report["context"] == []
    assert all(r["status"] == "STALE_SNAPSHOT" for r in report["source_status"])
    with pytest.raises(ValueError, match="no fresh publication"):
        enrich_bundle(market(NOW), report)


def test_old_publication_not_projected_as_fresh(tmp_path):
    folder = tmp_path/"snapshot"
    capture_snapshot(folder, fetch=lambda sid: rss(item(sid, NOW-8*86400)), clock=lambda: NOW)
    assert load_snapshot(folder, NOW)["context"] == []


def test_raw_hash_mismatch_and_no_overwrite(tmp_path):
    folder = tmp_path/"snapshot"
    capture_snapshot(folder, fetch=feed, clock=lambda: NOW)
    with pytest.raises(FileExistsError):
        capture_snapshot(folder, fetch=feed, clock=lambda: NOW)
    (folder/"FED_MONETARY.rss").write_bytes(feed("BLS_CPI"))
    with pytest.raises(ValueError, match="hash mismatch"):
        load_snapshot(folder, NOW)


def test_calendar_expired_even_if_approved():
    contract = {"schema_version": 1, "calendar_id": "test", "approved": True,
                "coverage": {"start_utc": "2025-01-01T00:00:00Z",
                             "end_utc": "2025-12-31T23:59:59Z"},
                "events": [{"event": event, "release_utc": "2025-01-10T13:30:00Z",
                            "source_authority": authority, "source_url": url}
                           for event, authority, url in (
                               ("NFP", "BLS", "https://www.bls.gov/"),
                               ("CPI", "BLS", "https://www.bls.gov/"),
                               ("FOMC", "FEDERAL_RESERVE", "https://www.federalreserve.gov/"))]}
    status = calendar_status(contract, NOW)
    assert status["contract_marked_approved"]
    assert not status["within_declared_coverage"]
    assert status["status"] == "OUTSIDE_DECLARED_COVERAGE"
    assert not status["current_schedule_verified"]

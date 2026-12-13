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


def test_isolated_rss_worker_validates_originals_and_bounded_command(tmp_path, monkeypatch):
    from scripts import agent_official_context as official
    from types import SimpleNamespace

    target = tmp_path/"snapshot"
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        capture_snapshot(target, fetch=feed, clock=lambda: NOW)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(official.subprocess, "run", run)
    result = official.capture_snapshot_isolated(target, deadline_utc=NOW+45,
                                                clock=lambda: NOW)
    assert result["completed_at"] == NOW
    assert calls[0][0] == [official.sys.executable, "-m", "scripts.agent_official_context",
                           "capture", "--output-dir", str(target)]
    assert calls[0][1]["timeout"] == 44
    assert calls[0][1]["shell"] is False
    assert result["new_order_authorized"] is False
    with pytest.raises(FileExistsError):
        official.capture_snapshot_isolated(target, deadline_utc=NOW+45, clock=lambda: NOW)
    assert len(calls) == 1


@pytest.mark.parametrize("mode", ["timeout", "exit", "launch", "tamper", "late", "rollback"])
def test_isolated_rss_worker_failure_preserves_attempt_no_retry(tmp_path, monkeypatch, mode):
    from scripts import agent_official_context as official
    from types import SimpleNamespace

    target = tmp_path/"snapshot"
    calls = []
    current = [NOW]

    def run(command, **kwargs):
        calls.append(command)
        if mode == "launch":
            raise OSError("launch failed")
        capture_snapshot(target, fetch=feed, clock=lambda: NOW)
        if mode == "timeout":
            raise official.subprocess.TimeoutExpired(command, kwargs["timeout"])
        if mode == "tamper":
            (target/"FED_MONETARY.rss").write_bytes(b"changed")
        if mode == "late":
            current[0] = NOW+45
        if mode == "rollback":
            current[0] = NOW-1
        return SimpleNamespace(returncode=2 if mode == "exit" else 0)

    monkeypatch.setattr(official.subprocess, "run", run)
    with pytest.raises(ValueError):
        official.capture_snapshot_isolated(target, deadline_utc=NOW+45,
                                           clock=lambda: current[0])
    assert len(calls) == 1
    assert target.exists() is (mode != "launch")


@pytest.mark.parametrize("timeout,deadline", [(0, 45), (121, 45), (True, 45), (90, 1)])
def test_isolated_rss_invalid_budget_does_not_launch(tmp_path, monkeypatch, timeout, deadline):
    from scripts import agent_official_context as official

    monkeypatch.setattr(official.subprocess, "run", lambda *a, **k: pytest.fail("unsafe launch"))
    target = tmp_path/"snapshot"
    with pytest.raises(ValueError):
        official.capture_snapshot_isolated(target, deadline_utc=NOW+deadline,
                                           timeout_seconds=timeout, clock=lambda: NOW)
    assert not target.exists()


def test_isolated_rss_real_child_timeout_confirms_exit(tmp_path, monkeypatch):
    """Exercise actual OS subprocess timeout with no external requests."""
    from scripts import agent_official_context as official

    target = tmp_path/"snapshot"
    actual_run = official.subprocess.run
    actual_popen = official.subprocess.Popen
    children = []

    class ObservedProcess(actual_popen):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            children.append(self)

    def offline_run(_command, **kwargs):
        return actual_run([official.sys.executable, "-c", "import time; time.sleep(60)"],
                          **kwargs)

    monkeypatch.setattr(official.subprocess, "Popen", ObservedProcess)
    monkeypatch.setattr(official.subprocess, "run", offline_run)
    with pytest.raises(ValueError, match="isolated RSS timeout"):
        official.capture_snapshot_isolated(target, deadline_utc=NOW+10,
                                           timeout_seconds=2, clock=lambda: NOW)
    assert len(children) == 1
    assert children[0].poll() is not None
    assert not target.exists()


def test_isolated_rss_real_child_offline_snapshot(tmp_path, monkeypatch):
    """An actual child writes canonical fixture bytes; parent revalidates."""
    from scripts import agent_official_context as official

    target = tmp_path/"snapshot"
    actual_run = official.subprocess.run
    child = (
        "import sys; from pathlib import Path; "
        "from scripts.agent_official_context import capture_snapshot; "
        "from tests.test_agent_official_context import feed, NOW; "
        "capture_snapshot(Path(sys.argv[1]), fetch=feed, clock=lambda: NOW)"
    )

    def offline_run(_command, **kwargs):
        return actual_run([official.sys.executable, "-c", child, str(target)], **kwargs)

    monkeypatch.setattr(official.subprocess, "run", offline_run)
    result = official.capture_snapshot_isolated(target, deadline_utc=NOW+61,
                                                timeout_seconds=60, clock=lambda: NOW)
    assert result["new_order_authorized"] is False
    assert result["completed_at"] == NOW
    assert load_snapshot(target, NOW)["all_feeds_parsed_without_error"]


@pytest.mark.parametrize("stamps, malformed_first", [
    ([NOW, NOW+10, NOW+5, NOW+20, NOW+21], False),
    ([NOW, NOW+10, NOW+5, NOW+20, NOW+21], True),
    ([NOW, NOW-1, NOW+10, NOW+20, NOW+21], False),
])
def test_snapshot_rejects_clock_regression_even_if_clock_recovers(
        tmp_path, stamps, malformed_first):
    target = tmp_path/"regressed"
    ticks = iter(stamps)
    calls = []

    def fetch(sid):
        calls.append(sid)
        if malformed_first and len(calls) == 1:
            return b"not XML"
        return feed(sid)

    with pytest.raises(ValueError, match="host clock regressed"):
        capture_snapshot(target, fetch=fetch, clock=lambda: next(ticks))
    assert target.is_dir()
    assert not (target/"manifest.json").exists()
    assert len(calls) == (1 if stamps[1] < NOW else 2)


def test_final_clock_regression_after_malformed_last_feed(tmp_path):
    target = tmp_path/"regressed"
    ticks = iter([NOW, NOW+1, NOW+2, NOW+10, NOW+5])

    def fetch(sid):
        return b"not XML" if sid == "BLS_EMPLOYMENT" else feed(sid)

    with pytest.raises(ValueError, match="host clock regressed"):
        capture_snapshot(target, fetch=fetch, clock=lambda: next(ticks))
    assert not (target/"manifest.json").exists()
    assert (target/"FED_MONETARY.rss").is_file()


def test_rate_limited_feed_distinct_from_empty_success(tmp_path):
    from urllib.error import HTTPError

    target = tmp_path/"partial"
    ticks = iter([NOW, NOW+1, NOW+2, NOW+3])

    def fetch(sid):
        if sid == "FED_MONETARY":
            raise HTTPError(SOURCES[sid][0], 429, "rate limited", {}, None)
        return rss() if sid == "BLS_CPI" else feed(sid)

    capture_snapshot(target, fetch=fetch, clock=lambda: next(ticks))
    report = load_snapshot(target, NOW+3)
    statuses = {r["source_id"]: r["status"] for r in report["source_status"]}
    assert statuses == {"FED_MONETARY": "UNAVAILABLE", "BLS_CPI": "NO_ITEMS",
                        "BLS_EMPLOYMENT": "CAPTURED"}
    assert len(report["context"]) == 1
    assert not report["absence_of_news_verified"]
    assert not report["new_order_authorized"]


@pytest.mark.parametrize("failure", ["open", "write", "short_write", "close"])
def test_snapshot_local_storage_failure_is_not_provider_outage(tmp_path, monkeypatch, failure):
    from contextlib import contextmanager
    from pathlib import Path
    from types import SimpleNamespace

    target = tmp_path / "storage-failure"
    original_open = Path.open
    calls = []

    def fetch(sid):
        calls.append(sid)
        return feed(sid)

    @contextmanager
    def broken_write(path, *args, **kwargs):
        if failure == "open":
            raise OSError("injected open failure")
        with original_open(path, *args, **kwargs) as stream:
            def write(raw):
                if failure == "write":
                    stream.write(raw[:5])
                    raise OSError("injected write failure")
                if failure == "short_write":
                    return stream.write(raw[:5])
                return stream.write(raw)

            yield SimpleNamespace(write=write, flush=stream.flush, fileno=stream.fileno)
        if failure == "close":
            raise OSError("injected close failure")

    def patched_open(path, *args, **kwargs):
        if path == target / "BLS_CPI.rss" and args and args[0] == "xb":
            return broken_write(path, *args, **kwargs)
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", patched_open)
    with pytest.raises(OSError):
        capture_snapshot(target, fetch=fetch, clock=lambda: NOW)
    assert calls == ["FED_MONETARY", "BLS_CPI"]
    assert (target / "FED_MONETARY.rss").read_bytes() == feed("FED_MONETARY")
    assert not (target / "manifest.json").exists()
    assert not (target / "BLS_EMPLOYMENT.rss").exists()
    with pytest.raises(OSError):
        load_snapshot(target, NOW)


def test_snapshot_flush_failure_aborts_before_manifest(tmp_path, monkeypatch):
    from scripts import agent_official_context as official

    target = tmp_path / "flush-failure"

    def fail(_fd):
        raise OSError("injected fsync failure")

    monkeypatch.setattr(official.os, "fsync", fail)
    with pytest.raises(OSError, match="injected fsync"):
        capture_snapshot(target, fetch=feed, clock=lambda: NOW)
    assert (target / "FED_MONETARY.rss").exists()
    assert not (target / "manifest.json").exists()


def test_snapshot_manifest_publication_failure_preserves_raw(tmp_path, monkeypatch):
    from scripts import agent_official_context as official

    target = tmp_path / "manifest-failure"

    def fail(_destination, _raw, _limit):
        raise OSError("injected manifest publication failure")

    monkeypatch.setattr(official.publication, "publish_bytes", fail)
    with pytest.raises(OSError, match="injected manifest"):
        capture_snapshot(target, fetch=feed, clock=lambda: NOW)
    assert not (target / "manifest.json").exists()
    assert all((target / (sid + ".rss")).read_bytes() == feed(sid) for sid in SOURCES)


def test_snapshot_persistence_success_replays_with_ledger(tmp_path):
    from scripts import agent_official_context as official
    from scripts import agent_official_publication_ledger as ledger

    target = tmp_path / "snapshot"
    capture_snapshot(target, fetch=feed, clock=lambda: NOW)
    pin = official.digest((target / "manifest.json").read_bytes())
    report = ledger.build_ledger([(target, pin)], NOW)
    assert report["unique_publication_count"] == len(SOURCES)
    assert report["new_order_authorized"] is False
    assert load_snapshot(target, NOW)["all_feeds_parsed_without_error"]
    assert {p.name for p in target.iterdir()} == {"manifest.json", *(sid + ".rss" for sid in SOURCES)}


class FixtureRSSResponse:
    def __init__(self, headers=(), raw=b"<rss/>", failure=None):
        from email.message import Message

        self.headers = Message()
        for name, value in headers:
            self.headers[name] = value
        self.raw = raw
        self.failure = failure
        self.status = 200
        self.reads = []
        self.closed = False

    def geturl(self):
        return SOURCES["FED_MONETARY"][0]

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.closed = True

    def read(self, limit):
        self.reads.append(limit)
        if self.failure is not None:
            raise self.failure
        return self.raw[:limit]


def install_rss_response(monkeypatch, response):
    from scripts import agent_official_context as official
    from types import SimpleNamespace

    calls = []

    def open_response(request, timeout):
        calls.append((request.full_url, timeout))
        return response

    monkeypatch.setattr(official, "build_opener",
                        lambda *_args: SimpleNamespace(open=open_response))
    return calls


@pytest.mark.parametrize("headers", [
    (),
    (("Content-Length", "6"),),
    (("Content-Encoding", "identity"),),
    (("Transfer-Encoding", "chunked"),),
])
def test_http_rss_valid_framing(monkeypatch, headers):
    from scripts import agent_official_context as official

    response = FixtureRSSResponse(headers)
    calls = install_rss_response(monkeypatch, response)
    assert official.fetch_feed("FED_MONETARY") == b"<rss/>"
    assert calls == [(SOURCES["FED_MONETARY"][0], 10)]
    assert response.reads == [MAX_BYTES+1]
    assert response.closed


@pytest.mark.parametrize("headers", [
    (("Content-Length", "0"),),
    (("Content-Length", str(MAX_BYTES+1)),),
    (("Content-Length", "-1"),),
    (("Content-Length", "6, 6"),),
    (("Content-Length", "6"), ("Content-Length", "6")),
    (("Content-Length", "00000000006"),),
    (("Content-Encoding", "gzip"),),
    (("Transfer-Encoding", "gzip, chunked"),),
    (("Transfer-Encoding", "chunked"), ("Content-Length", "6")),
])
def test_http_rss_rejects_headers_before_read(monkeypatch, headers):
    from scripts import agent_official_context as official

    response = FixtureRSSResponse(headers)
    calls = install_rss_response(monkeypatch, response)
    with pytest.raises(ValueError):
        official.fetch_feed("FED_MONETARY")
    assert len(calls) == 1
    assert response.reads == []
    assert response.closed


@pytest.mark.parametrize("raw, headers", [
    (b"<rss/>", (("Content-Length", "7"),)),
    (b"<rss/>", (("Content-Length", "5"),)),
    (b"", ()),
    (b"x"*(MAX_BYTES+1), ()),
])
def test_http_rss_rejects_bad_body_size(monkeypatch, raw, headers):
    from scripts import agent_official_context as official

    response = FixtureRSSResponse(headers, raw=raw)
    calls = install_rss_response(monkeypatch, response)
    with pytest.raises(ValueError):
        official.fetch_feed("FED_MONETARY")
    assert len(calls) == 1
    assert response.reads == [MAX_BYTES+1]
    assert response.closed


def test_http_rss_protocol_error_stays_source_level(tmp_path, monkeypatch):
    from http.client import IncompleteRead
    from scripts import agent_official_context as official

    response = FixtureRSSResponse(failure=IncompleteRead(b"partial", 10))
    calls = install_rss_response(monkeypatch, response)

    def fetch(sid):
        return official.fetch_feed(sid) if sid == "FED_MONETARY" else feed(sid)

    target = tmp_path / "snapshot"
    capture_snapshot(target, fetch=fetch, clock=lambda: NOW)
    report = load_snapshot(target, NOW)
    statuses = {r["source_id"]: r["status"] for r in report["source_status"]}
    assert statuses["FED_MONETARY"] == "UNAVAILABLE"
    assert statuses["BLS_CPI"] == statuses["BLS_EMPLOYMENT"] == "CAPTURED"
    assert not (target / "FED_MONETARY.rss").exists()
    assert len(calls) == 1 and response.closed
    assert not report["absence_of_news_verified"]
    assert not report["new_order_authorized"]

"""Command center regression tests; no broker, network or journal mutation."""
import base64
import hashlib
import json
from html.parser import HTMLParser
from pathlib import Path

import pytest

from scripts.agent_command_center import (
    build_dashboard, render, PinnedHistory, export_dashboard, FILTER_SCRIPT, render_interactive,
)
from scripts.agent_memory import Journal
from scripts.agent_perception import build_world, TIMEFRAMES
from scripts import agent_execution_state as es
from scripts import agent_risk_reservation as risk

NOW = 1800000010
CONFIG = json.loads((Path(__file__).resolve().parents[1] /
                     "config/research/agent_runtime.example.json").read_text(encoding="utf-8"))


@pytest.fixture
def journal(tmp_path):
    j = Journal(tmp_path/"agent.sqlite")
    j.initialize(CONFIG, NOW-100)
    return j


def archive(j, now, ident="observation", server="TEST-DEMO", bad=False):
    series = []
    for tf, period in TIMEFRAMES.items():
        end = now//period*period
        bars = []
        for i in range(32):
            start = end-(32-i)*period
            close = 10000-(start%1000000)/100000
            bars.append({"start": start, "end": start+period, "received_at": now,
                         "open": close+.2, "high": close+.3, "low": close-.1,
                         "close": close, "tick_volume": 100})
        series.append({"symbol": "BTCUSD", "timeframe": tf, "source": "MT5:"+server, "bars": bars})
    bundle = {"schema": 2, "clock_id": "UTC_UNIX_SECONDS", "series": series, "context": []}
    world = build_world(bundle, now)
    check = {"reference": "BTCUSD", "raw_tick_time": now-1, "host_utc": now,
             "corrected_tick_utc": now-1, "corrected_tick_age_seconds": 2 if bad else 1}
    manifest = {"source": "MT5", "server": server, "server_offset_seconds": 0, "captured_at": now,
                "status": "COMPLETE_DESCRIPTIVE_CAPTURE", "capture_errors": [],
                "missing_or_rejected_series": [], "new_order_authorized": False,
                "clock_check_before": check, "clock_check_after": check, "bundle_sha256": world["input_sha256"]}
    def evaluate(c, p):
        return {"state": "RESEARCH", "reason": "MARKET_OBSERVATION_ARCHIVED", "action": "NO_TRADE",
                "new_order_authorized": False, "resource_acquisition_authorized": False, "world_model": world}
    j.transact(ident, "CYCLE", now, {"perception": bundle, "capture_manifest": manifest,
                                  "original_report": world}, evaluate)


def test_empty_journal_no_invented_market(journal):
    r = build_dashboard(journal.path, NOW)
    assert r["event_count"] == 1 and not r["market"]
    assert r["semantic"]["unique_observations"] == 0
    assert r["rehearsal"] is None
    assert not r["live_connection_verified"] and not r["new_order_authorized"]
    html = render(r)
    assert "Sin evidencia disponible" in html
    assert "no verificados" in html
    assert "<script" not in html and "https://" not in html


def test_latest_market_and_rejections_and_read_only(journal):
    archive(journal, NOW)
    archive(journal, NOW+1, "bad", bad=True)
    before = journal.history()
    r = build_dashboard(journal.path, NOW+1300)
    assert r["checkpoint"]["seq"] == 3
    assert r["market"][0]["event_id"] == "observation"
    assert r["market"][0]["stale"]
    assert r["rejected_archives"][0]["event_id"] == "bad"
    assert r["semantic"]["unique_observations"] == 1
    assert journal.history() == before


def test_single_snapshot_despite_concurrent_append(journal, monkeypatch):
    archive(journal, NOW)
    original = Journal.history
    calls = []
    def history(self, checkpoint=None):
        events = original(self, checkpoint)
        if self.path == journal.path:
            calls.append(1)
            if len(calls) == 1:
                archive(journal, NOW+900, "later")
        return events
    monkeypatch.setattr(Journal, "history", history)
    r = build_dashboard(journal.path, NOW+900)
    assert r["checkpoint"]["seq"] == 2
    assert r["semantic"]["unique_observations"] == 1
    assert calls == [1]


def test_pinned_checkpoint_mismatch(journal):
    p = PinnedHistory(journal.history())
    with pytest.raises(ValueError, match="checkpoint"):
        p.history((2, "bad"))


def test_invalid_domain_and_future_timestamp(journal, tmp_path):
    with pytest.raises(ValueError, match="future"):
        build_dashboard(journal.path, NOW-200)
    other = Journal(tmp_path/"other.sqlite")
    other.initialize({"agent_id": "not-runtime"}, NOW)
    with pytest.raises(ValueError, match="fields"):
        build_dashboard(other.path, NOW)


def test_escaping_all_untrusted_text(journal):
    r = build_dashboard(journal.path, NOW)
    r["agent_id"] = '<img src=x onerror="alert(1)">'
    r["reason"] = "</section><script>alert(1)</script>"
    r["rejected_archives"] = [{"event_id": "x", "reason": "<svg onload=alert(1)>"}]
    html = render(r)
    assert "<img" not in html and "<script" not in html and "<svg" not in html
    assert "&lt;img" in html and "&lt;svg" in html
    assert "Content-Security-Policy" in html


def test_rehearsal_is_separate(journal, tmp_path):
    db = tmp_path/"rehearsal.sqlite"
    es.initialize(db, {"model": es.VERSION, "risk_config": {
        "model": risk.VERSION, "scope_id": "test", "limits": {
            "risk_per_position_bps": 50, "max_symbol_risk_bps": 50,
            "max_portfolio_risk_bps": 100, "max_concurrent_positions": 2}}}, NOW)
    es.apply(db, "a", {"operation": "PREPARE", "intent_id": "test", "symbol": "BTCUSD",
                       "side": "BUY", "requested_units": 20000, "risk_bps": 50}, NOW)
    r = build_dashboard(journal.path, NOW, db)
    assert r["checkpoint"]["seq"] == 1
    assert r["rehearsal"]["checkpoint"]["seq"] == 2
    assert r["rehearsal"]["usage"]["reserved_bps"] == 50
    assert "Checkpoint independiente" in render(r)
    assert not r["new_order_authorized"]


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.csp = None
        self.scripts = []
        self.in_script = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta" and attrs.get("http-equiv") == "Content-Security-Policy":
            self.csp = attrs["content"]
        if tag == "script":
            self.in_script = True
            self.scripts.append("")

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_script = False

    def handle_data(self, data):
        if self.in_script:
            self.scripts[-1] += data


def test_interactive_csp_hash_and_escaping(journal):
    r = build_dashboard(journal.path, NOW)
    r["reason"] = "</script><script>alert(1)</script>"
    page = Page()
    html = render_interactive(r)
    page.feed(html)
    assert page.scripts == [FILTER_SCRIPT]
    digest = base64.b64encode(hashlib.sha256(page.scripts[0].encode("utf-8")).digest()).decode("ascii")
    assert "script-src 'sha256-"+digest+"'" in page.csp
    assert "default-src 'none'" in page.csp
    assert "innerHTML" not in page.scripts[0] and "fetch(" not in page.scripts[0]
    assert "&lt;/script&gt;" in html


def test_recent_history_uses_same_checkpoint(journal):
    archive(journal, NOW)
    archive(journal, NOW+1, "second")
    r = build_dashboard(journal.path, NOW+1)
    assert [e["seq"] for e in r["recent_events"]] == [3, 2, 1]
    assert r["recent_events"][0]["event_hash"] == r["checkpoint"]["event_hash"]
    assert "Historial reciente" in render(r)


def test_manual_versioned_export_never_replaces(journal, tmp_path):
    r = build_dashboard(journal.path, NOW)
    path = export_dashboard(r, output_dir=tmp_path, interactive=True)
    assert path.name == "command-center-"+str(NOW)+"-seq-1.html"
    original = path.read_bytes()
    with pytest.raises(FileExistsError):
        export_dashboard(r, output_dir=tmp_path)
    assert path.read_bytes() == original
    archive(journal, NOW)
    newer = export_dashboard(build_dashboard(journal.path, NOW), output_dir=tmp_path)
    assert newer != path and newer.is_file()
    assert path.read_bytes() == original
    with pytest.raises(ValueError, match="choose"):
        export_dashboard(r, output=path, output_dir=tmp_path)


def test_verified_events_adapter_never_reopens_database(journal, monkeypatch):
    from scripts.agent_command_center import dashboard_from_verified_events
    events = journal.history()
    def forbidden(*args, **kwargs):
        raise AssertionError("pinned adapter must not reopen journal")
    monkeypatch.setattr(Journal, "history", forbidden)
    r = dashboard_from_verified_events(events, NOW)
    assert r["checkpoint"]["event_hash"] == events[-1]["event_hash"]
    assert r["event_count"] == 1

"""End-to-end synthetic research workflows, never a connection to an actual broker."""
import csv
import io
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import agent_backup_integrity as backup
from scripts import agent_capture_session as session
from scripts import agent_desktop as desktop
from scripts import agent_mt5_capture as capture
from scripts import agent_system_health as health
from scripts.agent_memory import Journal
from scripts.strategy_shadow_replay import OBS_HEADER, STRATEGIES, digest, ReplayPolicy

START = 1440010
CONFIG = json.loads((Path(__file__).resolve().parents[1] /
                     "config/research/agent_runtime.example.json").read_text(encoding="utf-8"))


LIMITS = dict(risk_per_position_bps=50, max_portfolio_risk_bps=100,
              max_symbol_risk_bps=50, max_concurrent_positions=3,
              max_closed_drawdown_bps=100)
P = ReplayPolicy(1000, 5000, 2, 3, 60, 5, 60, 6, 1, 2, 0)


def synthetic_financial_inputs(mode="normal"):
    f = io.StringIO()
    writer = csv.writer(f)
    writer.writerow(OBS_HEADER)
    for i, strategy in enumerate(STRATEGIES):
        writer.writerow([1, "XM-DEMO", 1, 1, "BTCUSD", 15, 1800, 1801, 900, strategy,
                         int(i == 0 and mode != "none"), 1, 1,
                         "RESEARCH_CANDIDATE" if i == 0 and mode != "none" else "NO_SIGNAL",
                         100, 1, 102, 98, 100, 99, 100, 100.01, 1801])
    obs = f.getvalue().encode()
    rows = ["XM-DEMO,BTCUSD,1802000,100,100.01",
            "XM-DEMO,BTCUSD,1807000,99,99.01"]
    if mode == "gap":
        rows.append("XM-DEMO,BTCUSD,1900000,103.5,103.51")
    elif mode == "sparse":
        rows.append("XM-DEMO,BTCUSD,1822000,103.5,103.51")
    elif mode != "censored":
        rows.append("XM-DEMO,BTCUSD,1812000,103.5,103.51")
    ticks = ("Server,Symbol,TimeMsc,Bid,Ask\n"+"\n".join(rows)+"\n").encode()
    policy = json.dumps(P.__dict__).encode()
    provenance = json.dumps(dict(schema=1, source_type="synthetic", server="XM-DEMO",
                                  clock_id="TEST", git_sha="a"*40, preset_sha256="b"*64,
                                  observation_sha256=digest(obs), tick_sha256=digest(ticks),
                                  policy_sha256=digest(policy))).encode()
    return obs, ticks, policy, provenance, json.dumps(LIMITS).encode(), b'{"review_drawdown_bps":20}'


class Terminal:
    """Deterministic OHLC keyed by candle time, identical across overlapping reads."""
    ACCOUNT_TRADE_MODE_DEMO = 0
    TIMEFRAME_M15 = 15
    TIMEFRAME_H1 = 60
    TIMEFRAME_H4 = 240

    def __init__(self, now):
        self.now = now
        self.account = SimpleNamespace(trade_mode=0, server="TEST", login=123)
        self.info = SimpleNamespace(connected=True, tradeapi_disabled=True, build=1)
        self.reads = []

    def account_info(self):
        return self.account

    def terminal_info(self):
        return self.info

    def symbol_info_tick(self, symbol):
        assert symbol == "BTCUSD"
        return SimpleNamespace(time=self.now-1)

    def copy_rates_from_pos(self, symbol, tf, pos, count):
        assert symbol == "BTCUSD" and pos == 1 and count == 32
        self.reads.append(tf)
        period = tf*60
        end = self.now//period*period
        rows = []
        for t in range(end-count*period, end, period):
            price = 1000+t/period*.4
            rows.append({"time": t, "open": price, "high": price+.3,
                         "low": price-.1, "close": price+.2, "tick_volume": 100})
        return rows


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path/"session.sqlite"
    session.initialize(path, CONFIG, now=START-10, start=START, slots=4,
                       server="TEST", login=123, offset=0)
    monkeypatch.setattr(health, "probe", lambda _: {
        "platform": "synthetic", "cpu_used_percent": 10.,
        "memory": health.capacity(100, 70), "journal_volume": health.capacity(10*1024**3, 8*1024**3),
        "pid_status": "NOT_REQUESTED", "process_identity_verified": False})
    return path


def step(db, now, monkeypatch, fault=None):
    terminal = Terminal(now)
    if fault == "permission":
        terminal.info.tradeapi_disabled = False

    def fake_child(cmd, **kwargs):
        assert cmd[cmd.index("--server")+1] == "TEST"
        assert cmd[cmd.index("--login")+1] == "123"
        assert "--symbols=BTCUSD" in cmd and "capture" in cmd
        dest = Path(cmd[cmd.index("--output-dir")+1])
        try:
            bundle, world, manifest = capture.capture(
                terminal, ["BTCUSD"], 32, clock=lambda: now,
                expected_server="TEST", expected_login=123)
        except ValueError:
            return SimpleNamespace(returncode=2, stderr="synthetic connector rejection")
        if fault == "digest":
            manifest["bundle_sha256"] = "0"*64
        dest.mkdir()
        for name, value in (("market-bundle.json", bundle), ("world-report.json", world),
                            ("capture-manifest.json", manifest)):
            capture.save_json(dest/name, value)
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(session.subprocess, "run", fake_child)
    return session.step(db, 123, Path("synthetic-terminal.exe"), clock=lambda: now,
                        sleep=lambda _: None)


def load(db, now, monkeypatch, **kw):
    monkeypatch.setattr(desktop.time, "time", lambda: now)
    return desktop.load_snapshot(db, **kw)


def test_full_capture_backup_restore_desktop_evidence(db, tmp_path, monkeypatch):
    for i in range(4):
        r = step(db, START+i*900, monkeypatch)
    assert r["state"] == "COMPLETE" and r["counts"]["recorded"] == 4
    now = START+2700
    original = Journal(db).history()
    bundle = tmp_path/"backup"
    backup.create(db, bundle, now)
    restored = tmp_path/"restored"
    backup.restore(bundle, restored, (original[-1]["seq"], original[-1]["event_hash"]))
    snap = load(restored/backup.DB_NAME, now, monkeypatch, bundle=bundle)
    report = snap.report
    assert report["research_snapshot_consistent"]
    assert report["operations"]["backup"]["relation"] == "SAME_CHECKPOINT"
    assert report["performance"]["report"]["directional"]["status_counts"] == {"PENDING": 2, "RESOLVED": 2}
    metric = report["performance"]["report"]["directional"]["segments"][0]["overall"]
    assert metric["hits"] == 2 and metric["accuracy"] == 1.
    assert not metric["meets_descriptive_sample_floor"]
    assert report["actual_account_pnl"] is None and not report["profitability_verified"]
    sections = desktop.section_text(report)
    assert "BTCUSD" in sections["Mercado"] and "Resueltas: 2" in sections["Rendimiento"]
    query = desktop.ask(snap, "explica hipotesis", "session-slot-001", "BTCUSD")
    assert query["evidence"]["outcome"]["status"] == "RESOLVED"
    assert query["evidence"]["outcome"]["directional_hit"] is True
    out = tmp_path/"report.json"
    desktop.export(snap, out, query)
    exported = json.loads(out.read_text(encoding="utf-8"))
    assert exported["research_checkpoint"] == report["research_checkpoint"]
    assert exported["query"]["research_checkpoint"] == report["research_checkpoint"]
    assert Journal(db).history() == original == Journal(restored/backup.DB_NAME).history()


def test_missed_slot_and_backup_lag_after_restart(db, tmp_path, monkeypatch):
    step(db, START, monkeypatch)
    bundle = tmp_path/"backup"
    backup.create(db, bundle, START)
    # Fresh journal handle, next slot expired. No retrospective observation.
    step(db, START+1800, monkeypatch)
    step(db, START+1800, monkeypatch)
    snap = load(db, START+1800, monkeypatch, bundle=bundle)
    r = snap.report
    assert r["operations"]["backup"]["missing_events_relative_to_snapshot"] == 2
    assert r["operations"]["incidents"]["metrics"]["counts"]["missed"] == 1
    assert r["operations"]["incidents"]["metrics"]["counts"]["recorded"] == 2
    assert r["operations"]["incidents"]["gap_runs"][0]["recovery"]["slot"] == 3
    assert not r["automatic_recovery_authorized"]


@pytest.mark.parametrize("fault", ["permission", "digest"])
def test_connector_failure_blocks_and_is_visible(db, monkeypatch, fault):
    r = step(db, START, monkeypatch, fault)
    assert r["state"] == "BLOCKED"
    before = Journal(db).history()
    assert step(db, START+900, monkeypatch) == r
    snap = load(db, START+900, monkeypatch)
    assert snap.report["status"] == "STOP_AND_REVIEW"
    assert "SESSION_BLOCKED" in desktop.section_text(snap.report)["Diagnóstico"]
    assert not snap.report["new_order_authorized"]
    assert Journal(db).history() == before


def test_corrupt_journal_never_displays_verified_metrics(db, monkeypatch):
    step(db, START, monkeypatch)
    with closing(sqlite3.connect(db)) as con:
        with con:
            con.execute("DROP TRIGGER events_no_update")
            con.execute("UPDATE events SET event_hash=? WHERE seq=3", ("f"*64,))
    snap = load(db, START, monkeypatch)
    assert snap.report["status"] == "STOP_AND_REVIEW"
    assert snap.report["research_checkpoint"] is None
    assert snap.report["performance"]["report"] is None
    assert "No verificado" in desktop.section_text(snap.report)["Resumen"]


def test_independent_finance_through_desktop(db, tmp_path, monkeypatch):
    step(db, START, monkeypatch)
    paths = []
    for i, raw in enumerate(synthetic_financial_inputs()):
        p = tmp_path/f"input-{i}"
        p.write_bytes(raw)
        paths.append(p)
    snap = load(db, START, monkeypatch, paths=paths)
    f = snap.report["finance"]
    assert f["status"] == "AVAILABLE" and not f["linked_to_journal_checkpoint"]
    assert f["report"]["input_provenance"]["source_type"] == "synthetic"
    assert f["report"]["admitted_closed_results"]["closed"] == 1
    assert "Expectativa neta (R):" in desktop.section_text(snap.report)["Finanzas"]
    assert snap.report["actual_account_pnl"] is None
    assert not snap.report["profitability_verified"]
    assert not desktop.ask(snap, "simulacion financiera")["new_order_authorized"]


@pytest.mark.parametrize("server,login", [("OTHER", 123), ("TEST", 456)])
def test_capture_rejects_wrong_explicit_identity_before_market_read(server, login):
    t = Terminal(START)
    with pytest.raises(ValueError, match="server|login"):
        capture.capture(t, ["BTCUSD"], 32, clock=lambda: START,
                        expected_server=server, expected_login=login)
    assert t.reads == []


def test_account_mutation_during_capture_rejected():
    t = Terminal(START)
    original = t.copy_rates_from_pos

    def switch(*args):
        result = original(*args)
        t.account.login = 456
        return result
    t.copy_rates_from_pos = switch
    with pytest.raises(ValueError, match="login"):
        capture.capture(t, ["BTCUSD"], 32, clock=lambda: START,
                        expected_server="TEST", expected_login=123)

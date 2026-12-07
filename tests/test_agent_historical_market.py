"""Historical quote audit using the existing synthetic export contract."""
import json

import pytest

from scripts import agent_historical_market as historical
from scripts.agent_broker_ticks import save_capture
from scripts.strategy_shadow_replay import parse_ticks
from tests.test_agent_broker_ticks import FakeMT5, run, START, END


def bundle(tmp_path, name, mode="normal", **kw):
    fake = FakeMT5()
    fake.mode = mode
    path = tmp_path/name
    save_capture(path, *run(fake, **kw))
    return path


def test_verified_projection_and_gap_review(tmp_path):
    path = bundle(tmp_path, "a")
    r, merged = historical.analyze([path])
    assert r["status"] == "REVIEW_REQUIRED"
    assert "QUOTE_GAP_ABOVE_REVIEW_THRESHOLD" in r["review_flags"]
    assert merged is None
    r, merged = historical.analyze([path], 300000)
    assert r["status"] == "CANDIDATE_REPLAY_ONLY"
    assert merged == (path/"ticks.csv").read_bytes()
    assert r["spread_bps_unique_ms_clean_bundles"]["count"] == 4
    assert not r["tick_completeness_verified"] and not r["official_oos"]


def test_adjacent_windows_sorted_and_consolidated(tmp_path):
    a = bundle(tmp_path, "a", start_utc=START-600, end_utc=START)
    b = bundle(tmp_path, "b")
    r, merged = historical.analyze([b, a], 300000)
    assert r["requested_seconds"] == 1200 and r["uncovered_windows"] == []
    assert len(parse_ticks(merged, "TEST-DEMO")["BTCUSD"]) == 8
    assert r["candidate_replay_sha256"] == historical.sha(merged)


def test_uncovered_windows_not_interpolated(tmp_path):
    a = bundle(tmp_path, "a", start_utc=START-900, end_utc=START-300)
    b = bundle(tmp_path, "b")
    r, merged = historical.analyze([a, b], 1000000)
    assert r["uncovered_windows"][0]["seconds"] == 300
    assert merged is None


def test_overlap_rejected(tmp_path):
    a = bundle(tmp_path, "a")
    b = bundle(tmp_path, "b", start_utc=START-300, end_utc=END-300)
    with pytest.raises(ValueError, match="overlapping"):
        historical.analyze([a, b])


@pytest.mark.parametrize("mode", ["conflict", "invalid", "empty"])
def test_diagnostic_bundles_never_export_replay(tmp_path, mode):
    p = bundle(tmp_path, "a", mode)
    r, merged = historical.analyze([p])
    assert r["status"] == "REVIEW_REQUIRED" and merged is None
    assert r["spread_bps_unique_ms_clean_bundles"]["count"] == 0


def test_duplicate_rows_not_double_weighted(tmp_path):
    p = bundle(tmp_path, "a", "duplicate")
    r, _ = historical.analyze([p], 300000)
    assert r["raw_rows"] == 6
    assert r["spread_bps_unique_ms_clean_bundles"]["count"] == 4


@pytest.mark.parametrize("name", ["raw-quote-projection.csv", "ticks.csv"])
def test_tampered_projection_rejected(tmp_path, name):
    p = bundle(tmp_path, "a")
    f = p/name
    f.write_bytes(f.read_bytes()+b" ")
    with pytest.raises(ValueError, match="mismatch"):
        historical.analyze([p])


def test_false_chunk_count_rejected(tmp_path):
    p = bundle(tmp_path, "a")
    f = p/"tick-manifest.json"
    m = json.loads(f.read_text())
    m["chunks"][0]["retained_rows"] += 1
    f.write_text(json.dumps(m))
    with pytest.raises(ValueError, match="retained_rows"):
        historical.analyze([p])


def test_exclusive_publication(tmp_path):
    p = bundle(tmp_path, "a")
    out = tmp_path/"report"
    r = historical.publish([p], out, 300000)
    assert (out/"ticks.csv").exists()
    assert json.loads((out/"historical-audit.json").read_text()) == r
    with pytest.raises(FileExistsError):
        historical.publish([p], out, 300000)
    assert not r["new_order_authorized"]


def test_mixed_build_rejected(tmp_path):
    a = bundle(tmp_path, "a", start_utc=START-600, end_utc=START)
    b = bundle(tmp_path, "b")
    f = b/"tick-manifest.json"
    m = json.loads(f.read_text())
    m["terminal_build"] += 1
    f.write_text(json.dumps(m))
    with pytest.raises(ValueError, match="mixed server"):
        historical.analyze([a, b])

def test_extended_manifest_audit_and_legacy_downgrade(tmp_path):
    from tests.test_agent_broker_ticks import NOW

    old = NOW-3*86400
    path = bundle(tmp_path, "extended", start_utc=old, end_utc=old+600,
                  extended_history=True)
    summary, rows, _ = historical.audit_bundle(path)
    assert len(rows) == 4
    assert summary["acquisition_manifest_schema"] == 2
    assert summary["maximum_lookback_seconds"] == 7*86400
    manifest_path = path/"tick-manifest.json"
    original = json.loads(manifest_path.read_text())
    modified = dict(original, schema=1)
    manifest_path.write_text(json.dumps(modified))
    with pytest.raises(ValueError, match="legacy manifest"):
        historical.audit_bundle(path)
    for field in ("historical_acquisition_mode", "maximum_lookback_seconds", "historical_clock_policy"):
        modified.pop(field)
    manifest_path.write_text(json.dumps(modified))
    with pytest.raises(ValueError, match="capture chronology"):
        historical.audit_bundle(path)
    manifest_path.write_text(json.dumps(dict(original, maximum_lookback_seconds=30*86400)))
    with pytest.raises(ValueError, match="maximum_lookback_seconds"):
        historical.audit_bundle(path)
    manifest_path.write_text(json.dumps(dict(original, historical_offsets_verified=True)))
    with pytest.raises(ValueError, match="unsupported manifest assertion"):
        historical.audit_bundle(path)

@pytest.mark.parametrize("reference", ["GOLD", "", None, 123])
def test_clock_reference_consistency_and_shape(tmp_path, reference):
    p = bundle(tmp_path, "a")
    f = p/"tick-manifest.json"
    m = json.loads(f.read_text())
    m["clock_check_after"]["reference"] = reference
    f.write_text(json.dumps(m))
    with pytest.raises(ValueError, match="clock reference"):
        historical.audit_bundle(p)

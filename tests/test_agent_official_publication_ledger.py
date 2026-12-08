"""Offline synthetic evidence for CMI-02.3."""
import json
from datetime import datetime, timezone
from email.utils import format_datetime
from xml.sax.saxutils import escape

import pytest

from scripts.agent_official_context import SOURCES, capture_snapshot, digest
from scripts import agent_official_publication_ledger as ledger

NOW = 1796520000


def make_snapshot(tmp_path, name, at, title="Release", published=NOW-60, unavailable=(),
                  same_url=False):
    folder = tmp_path / name
    def fetch(sid):
        if sid in unavailable:
            raise OSError("provider unavailable")
        host = SOURCES[sid][1]
        suffix = "shared" if same_url else sid
        stamp = format_datetime(datetime.fromtimestamp(published, timezone.utc))
        return (f"<rss version='2.0'><channel><item><title>{escape(title)}</title>"
                f"<link>https://{host}/{suffix}</link>"
                f"<pubDate>{stamp}</pubDate></item></channel></rss>").encode()
    capture_snapshot(folder, fetch=fetch, clock=lambda: at)
    return folder, digest((folder / "manifest.json").read_bytes())


def test_repeat_sightings_retain_both_originals_and_cutoffs(tmp_path):
    a = make_snapshot(tmp_path, "a", NOW)
    b = make_snapshot(tmp_path, "b", NOW+300)
    report = ledger.build_ledger([b, a], NOW+300)
    assert report == ledger.build_ledger([a, b], NOW+300)
    assert report["observation_count"] == 6
    assert report["unique_publication_count"] == 3
    assert report["repeat_observation_count"] == 3
    for row in report["publications"]:
        assert row["published_at"] == NOW-60
        assert row["first_available_at"] == NOW
        assert row["last_received_at"] == NOW+300
        assert {x["snapshot_sha256"] for x in row["observations"]} == {a[1], b[1]}
    assert not report["training_authorized"]
    assert not report["new_order_authorized"]


def test_late_snapshot_cannot_enter_earlier_cutoff(tmp_path):
    a = make_snapshot(tmp_path, "a", NOW)
    b = make_snapshot(tmp_path, "b", NOW+300)
    with pytest.raises(ValueError, match="unavailable at cutoff"):
        ledger.build_ledger([a, b], NOW)
    assert ledger.build_ledger([a], NOW)["snapshot_count"] == 1


def test_old_publication_preserved_without_backdating(tmp_path):
    a = make_snapshot(tmp_path, "a", NOW, published=NOW-30*86400)
    report = ledger.build_ledger([a], NOW+30*86400)
    assert report["unique_publication_count"] == 3
    assert all(r["first_available_at"] == NOW for r in report["publications"])
    assert not report["historical_vintages_verified"]


def test_changed_title_same_url_retains_both_variants(tmp_path):
    a = make_snapshot(tmp_path, "a", NOW)
    b = make_snapshot(tmp_path, "b", NOW+300, title="Updated release")
    report = ledger.build_ledger([a, b], NOW+300)
    assert report["unique_publication_count"] == 6
    assert len(report["possible_url_variants"]) == 3
    assert not report["revision_verified"]


def test_shared_url_different_sources_not_collapsed(tmp_path):
    a = make_snapshot(tmp_path, "a", NOW, same_url=True)
    report = ledger.build_ledger([a], NOW)
    assert report["unique_publication_count"] == 3
    assert len(report["possible_url_variants"]) == 1
    assert not report["cross_url_deduplication_verified"]


def test_outage_not_absence_of_news(tmp_path):
    a = make_snapshot(tmp_path, "a", NOW, unavailable=tuple(SOURCES))
    report = ledger.build_ledger([a], NOW)
    assert report["unique_publication_count"] == 0
    assert all(r["status"] == "UNAVAILABLE" for r in report["snapshots"][0]["source_status"])
    assert not report["absence_of_news_verified"]


def test_manifest_and_raw_tampering(tmp_path):
    a = make_snapshot(tmp_path, "a", NOW)
    manifest = a[0] / "manifest.json"
    raw = manifest.read_bytes()
    manifest.write_bytes(raw + b" ")
    with pytest.raises(ValueError, match="manifest pin"):
        ledger.build_ledger([a], NOW)
    manifest.write_bytes(raw)
    source = a[0] / "FED_MONETARY.rss"
    source.write_bytes(source.read_bytes() + b" ")
    with pytest.raises(ValueError, match="bytes/hash"):
        ledger.build_ledger([a], NOW)


def test_repin_does_not_override_manifest_authority(tmp_path):
    a = make_snapshot(tmp_path, "a", NOW)
    manifest = a[0] / "manifest.json"
    data = json.loads(manifest.read_text())
    data["new_order_authorized"] = True
    raw = json.dumps(data).encode()
    manifest.write_bytes(raw)
    with pytest.raises(ValueError, match="unsupported"):
        ledger.build_ledger([(a[0], digest(raw))], NOW)


def test_duplicates_and_extra_files_rejected(tmp_path):
    a = make_snapshot(tmp_path, "a", NOW)
    with pytest.raises(ValueError, match="duplicate"):
        ledger.build_ledger([a, a], NOW)
    (a[0] / "unexpected.txt").write_text("extra")
    with pytest.raises(ValueError, match="inventory"):
        ledger.build_ledger([a], NOW)


def test_publication_is_exclusive_and_outside_evidence(tmp_path):
    a = make_snapshot(tmp_path, "a", NOW)
    with pytest.raises(ValueError, match="outside"):
        ledger.publish_ledger([a], NOW, a[0] / "ledger.json")
    target = tmp_path / "ledger.json"
    result = ledger.publish_ledger([a], NOW, target)
    original = target.read_bytes()
    assert result["report_sha256"] == digest(original)
    with pytest.raises(FileExistsError):
        ledger.publish_ledger([a], NOW, target)
    assert target.read_bytes() == original


def test_observation_and_output_limits(tmp_path, monkeypatch):
    a = make_snapshot(tmp_path, "a", NOW)
    monkeypatch.setattr(ledger, "MAX_OBSERVATIONS", 2)
    with pytest.raises(ValueError, match="observation budget"):
        ledger.build_ledger([a], NOW)
    monkeypatch.setattr(ledger, "MAX_OBSERVATIONS", 3)
    monkeypatch.setattr(ledger, "MAX_REPORT_BYTES", 1)
    target = tmp_path / "ledger.json"
    with pytest.raises(ValueError, match="byte budget"):
        ledger.publish_ledger([a], NOW, target)
    assert not target.exists()


def test_conservative_snapshot_completion_availability(tmp_path):
    folder = tmp_path / "staggered"
    clock_values = iter([NOW, NOW+1, NOW+2, NOW+3, NOW+4])
    def fetch(sid):
        host = SOURCES[sid][1]
        stamp = format_datetime(datetime.fromtimestamp(NOW-60, timezone.utc))
        return (f"<rss><channel><item><title>Release</title><link>https://{host}/{sid}</link>"
                f"<pubDate>{stamp}</pubDate></item></channel></rss>").encode()
    capture_snapshot(folder, fetch=fetch, clock=lambda: next(clock_values))
    pin = digest((folder / "manifest.json").read_bytes())
    with pytest.raises(ValueError, match="unavailable"):
        ledger.build_ledger([(folder, pin)], NOW+3)
    report = ledger.build_ledger([(folder, pin)], NOW+4)
    assert {x["first_available_at"] for x in report["publications"]} == {NOW+4}
    assert {x["first_received_at"] for x in report["publications"]} == {NOW+1, NOW+2, NOW+3}

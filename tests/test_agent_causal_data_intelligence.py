"""Synthetic retained evidence, no terminal, training or orders."""
import copy

import pytest

from scripts import agent_causal_data_intelligence as data
from scripts import agent_capture_evidence_preservation as preserve
from scripts.agent_memory import Journal
from scripts.agent_perception import build_world
from tests.test_agent_capture_evidence_preservation import CONFIG, req
from tests.test_agent_semantic_memory import NOW, archive, payload

SOURCE = {"server": "TEST-DEMO", "symbol": "BTCUSD", "offset_seconds": 0}


def journal(tmp_path, name):
    j = Journal(tmp_path/(name+".sqlite"))
    j.initialize(CONFIG, NOW-100)
    return j


def bundle(tmp_path, name, j):
    path = tmp_path/name
    _, pin = preserve.create(j.path, path, req(SOURCE), NOW+3600)
    return path, pin


def request(items, cutoff=NOW+10, **overrides):
    obj = {"schema": 1, "source": SOURCE, "cutoff_utc": cutoff,
           "preservation_manifest_sha256": sorted(pin for _, pin in items),
           "historical_expansion_sha256": None}
    obj.update(overrides)
    return preserve.encoded(obj)


def test_two_bundles_deduplicate_without_merging(tmp_path):
    a, b = journal(tmp_path, "a"), journal(tmp_path, "b")
    archive(a, "a", payload(NOW))
    archive(b, "b", payload(NOW+1))
    items = [bundle(tmp_path, "one", a), bundle(tmp_path, "two", b)]
    raw = request(items)
    paths = [p for p, _ in items]
    result = data.build(paths, raw)
    assert data.build(paths[::-1], raw) == result
    assert result["archive_event_count"] == 2
    assert result["bar_witness_count"] == 192
    assert len(result["observed_closed_bars"]) == 96
    assert all(r["witness_count"] == 2 and r["first_archived_at_utc"] == NOW
               for r in result["observed_closed_bars"])
    assert not result["labels_generated"] and not result["new_order_authorized"]


def test_overlapping_snapshot_event_identity(tmp_path):
    j = journal(tmp_path, "a")
    archive(j, "a", payload(NOW))
    one = bundle(tmp_path, "one", j)
    archive(j, "b", payload(NOW+1))
    two = bundle(tmp_path, "two", j)
    result = data.build([one[0], two[0]], request([one, two]))
    assert result["archive_event_count"] == 2
    assert result["bar_witness_count"] == 192
    assert all(len(r["preservation_manifest_sha256"]) == 2 for r in result["observed_closed_bars"])


def test_conflict_only_known_at_later_cutoff(tmp_path):
    a, b = journal(tmp_path, "a"), journal(tmp_path, "b")
    archive(a, "a", payload(NOW))
    changed = copy.deepcopy(payload(NOW+1))
    changed["perception"]["series"][0]["bars"][-1]["tick_volume"] += 1
    changed["original_report"] = build_world(changed["perception"], NOW+1)
    changed["capture_manifest"]["bundle_sha256"] = changed["original_report"]["input_sha256"]
    archive(b, "b", changed)
    items = [bundle(tmp_path, "one", a), bundle(tmp_path, "two", b)]
    paths = [p for p, _ in items]
    earlier = data.build(paths, request(items, NOW))
    assert earlier["status"] == "CAUSAL_BAR_SNAPSHOT_AVAILABLE"
    assert not earlier["quarantined_bars"]
    later = data.build(paths, request(items))
    assert later["status"] == "REVIEW_REQUIRED"
    assert len(later["quarantined_bars"]) == 1
    assert len(later["observed_closed_bars"]) == 95
    conflict = later["quarantined_bars"][0]
    assert conflict["conflict_known_at_utc"] == NOW+1
    assert len(conflict["variants"]) == 2


def test_late_archive_not_visible_at_cutoff(tmp_path):
    j = journal(tmp_path, "a")
    archive(j, "a", payload(NOW), archived_at=NOW+5)
    item = bundle(tmp_path, "one", j)
    result = data.build([item[0]], request([item], NOW))
    assert result["status"] == "INSUFFICIENT"
    assert result["observed_closed_bars"] == []
    later = data.build([item[0]], request([item]))
    assert all(r["first_archived_at_utc"] == NOW+5 for r in later["observed_closed_bars"])


def test_tamper_source_and_historical_pair_rejected(tmp_path):
    j = journal(tmp_path, "a")
    archive(j, "a", payload(NOW))
    item = bundle(tmp_path, "one", j)
    with pytest.raises(ValueError, match="source mismatch"):
        data.build([item[0]], request([item], source=dict(SOURCE, server="OTHER")))
    with pytest.raises(ValueError, match="paired"):
        data.build([item[0]], request([item], historical_expansion_sha256="0"*64))
    artifact = item[0]/preserve.AUDIT
    artifact.write_bytes(artifact.read_bytes()+b" ")
    with pytest.raises(ValueError, match="does not reproduce"):
        data.build([item[0]], request([item]))


def test_cli_exclusive_and_no_input_mutation(tmp_path, monkeypatch):
    j = journal(tmp_path, "a")
    archive(j, "a", payload(NOW))
    item = bundle(tmp_path, "one", j)
    before = (item[0]/preserve.DB).read_bytes()
    path, output = tmp_path/"request.json", tmp_path/"report.json"
    path.write_bytes(request([item]))
    monkeypatch.setattr("sys.argv", ["data", "--bundle", str(item[0]), "--request",
                                   str(path), "--output", str(output)])
    data.main()
    saved = output.read_bytes()
    with pytest.raises(SystemExit) as exc:
        data.main()
    assert exc.value.code == 2 and output.read_bytes() == saved
    assert (item[0]/preserve.DB).read_bytes() == before


def test_verified_retrospective_reference_is_not_observed_evidence(tmp_path):
    """Exercise the real 11.3 create/verify boundary, not a mocked manifest."""
    from types import SimpleNamespace

    from scripts import agent_historical_data_expansion as expansion
    from scripts import agent_scenario_intelligence as scenario
    from scripts.agent_broker_ticks import save_capture
    from tests.test_agent_broker_ticks import FakeMT5, NOW as TICK_NOW, END, run
    from tests.test_agent_historical_data_expansion import plan

    j = journal(tmp_path, "observed")
    archive(j, "a", payload(NOW))
    item = bundle(tmp_path, "preserved", j)
    fake = FakeMT5()
    fake.symbol_info_tick = lambda symbol: SimpleNamespace(time=TICK_NOW-1)
    tick_dir = tmp_path/"retrospective-ticks"
    save_capture(tick_dir, *run(fake, offset=0))
    config = plan([tick_dir])
    config["source"] = dict(SOURCE)
    destination = tmp_path/"expanded"
    historical, pin = expansion.create([tick_dir], scenario.encoded(config), destination)

    baseline = data.build([item[0]], request([item], cutoff=END))
    raw = request([item], cutoff=END, historical_expansion_sha256=pin)
    result = data.build([item[0]], raw, destination)
    reference = result["historical_reference"]
    assert reference["evidence_type"] == "RETROSPECTIVE_REFERENCE_ONLY"
    assert reference["coverage"] == historical["coverage"]
    assert reference["segment_sha256"] == [s["sha256"] for s in historical["segments"]]
    assert reference["segment_sha256"]
    assert not reference["receipt_times_verified"]
    assert not reference["original_bundles_reconstructed"]
    for key in ("observed_closed_bars", "quarantined_bars", "archive_event_count",
                "bar_witness_count", "status"):
        assert result[key] == baseline[key]
    assert not result["training_authorized"] and not result["new_order_authorized"]
    with pytest.raises(ValueError, match="source or window mismatch"):
        data.build([item[0]], request([item], cutoff=END-1,
                                     historical_expansion_sha256=pin), destination)
    segment = destination/"segment-001.csv"
    segment.write_bytes(segment.read_bytes()+b" ")
    with pytest.raises(ValueError, match="artifact digest mismatch"):
        data.build([item[0]], raw, destination)

def test_cross_campaign_scenario_labels_and_causal_cutoff(tmp_path):
    a, b = journal(tmp_path, "a"), journal(tmp_path, "b")
    archive(a, "a", payload(NOW))
    archive(b, "b", payload(NOW+4500))
    one = bundle(tmp_path, "one", a)
    path = tmp_path/"two"
    _, pin = preserve.create(b.path, path, req(SOURCE), NOW+7200)
    items = [one, (path, pin)]
    paths = [p for p, _ in items]
    early = data.scenario_dataset(paths, request(items, NOW))
    later = data.scenario_dataset(paths, request(items, NOW+4500))
    assert early["labels"][0]["status"] == "UNRESOLVED"
    assert later["features"][0] == early["features"][0]
    label = later["labels"][0]
    assert label["status"] == "RESOLVED"
    assert label["label_available_at_utc"] == NOW+4500
    assert len(label["outcome_evidence"]) == 4
    assert all(e["preservation_manifest_sha256"] == [pin] for e in label["outcome_evidence"])
    assert all(e["origin_seq"] == later["features"][0]["origin_seq"] for e in label["outcome_evidence"])
    assert later == data.scenario_dataset(paths[::-1], request(items, NOW+4500))
    assert not later["partitioned"] and not later["training_authorized"]


def test_scenario_later_conflict_preserves_origin(tmp_path):
    a, b = journal(tmp_path, "a"), journal(tmp_path, "b")
    archive(a, "a", payload(NOW))
    changed = copy.deepcopy(payload(NOW+1))
    changed["perception"]["series"][0]["bars"][-1]["tick_volume"] += 1
    changed["original_report"] = build_world(changed["perception"], NOW+1)
    changed["capture_manifest"]["bundle_sha256"] = changed["original_report"]["input_sha256"]
    archive(b, "b", changed)
    items = [bundle(tmp_path, "one", a), bundle(tmp_path, "two", b)]
    paths = [p for p, _ in items]
    early = data.scenario_dataset(paths, request(items, NOW))
    later = data.scenario_dataset(paths, request(items))
    assert later["features"] == early["features"]
    assert later["status"] == "REVIEW_REQUIRED"
    assert later["labels"][0]["status"] == "ORIGIN_CONFLICT_DISCOVERED_LATER"
    assert later["labels"][0]["primary_class"] is None
    assert later["exclusions"]["CONFLICT_KNOWN_AT_ORIGIN"] == 1


def test_same_timestamp_independent_origins_are_not_hash_selected(tmp_path):
    a, b = journal(tmp_path, "a"), journal(tmp_path, "b")
    archive(a, "a", payload(NOW))
    archive(b, "b", payload(NOW))
    items = [bundle(tmp_path, "one", a), bundle(tmp_path, "two", b)]
    result = data.scenario_dataset([p for p, _ in items], request(items))
    assert result["archive_event_count"] == 2
    assert result["exclusions"]["AMBIGUOUS_ORIGIN_TIME"] == 2
    assert result["features"] == result["labels"] == []
    assert result["status"] == "INSUFFICIENT"

def test_later_outcome_conflict_invalidates_label_without_reselection(tmp_path):
    a, b, c = (journal(tmp_path, name) for name in ("a", "b", "c"))
    archive(a, "a", payload(NOW))
    archive(b, "b", payload(NOW+4500))
    changed = copy.deepcopy(payload(NOW+4501))
    changed["perception"]["series"][0]["bars"][-1]["tick_volume"] += 1
    changed["original_report"] = build_world(changed["perception"], NOW+4501)
    changed["capture_manifest"]["bundle_sha256"] = changed["original_report"]["input_sha256"]
    archive(c, "c", changed)
    items = []
    for name, j in (("one", a), ("two", b), ("three", c)):
        dest = tmp_path/name
        _, pin = preserve.create(j.path, dest, req(SOURCE), NOW+7200)
        items.append((dest, pin))
    paths = [p for p, _ in items]
    before = data.scenario_dataset(paths, request(items, NOW+4500))
    after = data.scenario_dataset(paths, request(items, NOW+4501))
    assert before["labels"][0]["status"] == "RESOLVED"
    assert before["features"] == after["features"]
    assert after["labels"][0]["status"] == "CONFLICTING_OUTCOME"
    assert after["labels"][0]["primary_class"] is None
    assert after["labels"][0]["outcome_evidence"] == []
    assert after["status"] == "REVIEW_REQUIRED"

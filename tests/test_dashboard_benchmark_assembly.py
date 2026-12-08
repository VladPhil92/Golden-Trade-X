"""Artificial sample files only; no Windows benchmark performed."""
import json

import pytest

from dashboard.benchmark.assemble import SLOTS, assemble, main
from dashboard.benchmark.evidence import EvidenceError, template


def inputs(tmp_path):
    record = template()
    record["environment"].update({
        "windows_build": "test-only", "python_version": "3.12.0",
        "cpu_model": "fixture", "logical_processors": 8, "ram_mb": 16000,
        "resolution": "1920x1080", "dpi_pct": 100, "power_plan": "fixture",
        "measurement_method": "fixture", "timing_resolution_ms": 1,
        "operator_reference": "test", "run_date_utc": "2026-12-08",
    })
    for run in record["candidates"].values():
        run.update(toolkit_version="fixture", python_version="3.12.0",
                   cold_start_ms=[1000] * 5, navigation_ms=[50] * 30)
    paths = {}
    for index, slot in enumerate(SLOTS):
        path = tmp_path / ("-".join(slot) + ".json")
        path.write_text(json.dumps([
            {"elapsed_s": i * 5, "cpu_pct": 1 + index / 10, "private_ws_mb": 100}
            for i in range(1, 121)
        ]), encoding="utf-8")
        paths[slot] = path
    return record, paths


def test_complete_assembly_does_not_mutate_input_or_grant_authority(tmp_path):
    metadata, paths = inputs(tmp_path)
    record, report = assemble(metadata, paths)
    assert metadata["status"] == "NOT_MEASURED"
    assert all(not run["idle_samples"] for run in metadata["candidates"].values())
    assert record["status"] == "OPERATOR_RECORDED"
    assert report["status"] == "OPERATOR_RECORDED_NOT_INDEPENDENTLY_VERIFIED"
    assert report["framework_selected"] is None
    assert report["ui02_accepted"] is report["operational_authority"] is False
    assert report["candidates"]["tkinter"]["idle"]["cpu_mean_pct"] == 1
    assert report["candidates"]["pyside6"]["refresh"]["cpu_mean_pct"] == 1.3


def test_reused_file_rejected(tmp_path):
    metadata, paths = inputs(tmp_path)
    paths[SLOTS[1]] = paths[SLOTS[0]]
    with pytest.raises(EvidenceError):
        assemble(metadata, paths)


@pytest.mark.parametrize("bad", [[], {}, [{"elapsed_s": 5}], [{"elapsed_s": 5, "cpu_pct": 101, "private_ws_mb": 100}] * 120])
def test_malformed_samples_rejected(tmp_path, bad):
    metadata, paths = inputs(tmp_path)
    paths[SLOTS[0]].write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(EvidenceError):
        assemble(metadata, paths)


def test_prefilled_resource_field_rejected(tmp_path):
    metadata, paths = inputs(tmp_path)
    metadata["candidates"]["tkinter"]["idle_samples"] = [1]
    with pytest.raises(EvidenceError):
        assemble(metadata, paths)


def test_missing_slot_rejected(tmp_path):
    metadata, paths = inputs(tmp_path)
    del paths[SLOTS[0]]
    with pytest.raises(EvidenceError):
        assemble(metadata, paths)


def test_cli_no_overwrite(tmp_path, capsys):
    metadata, paths = inputs(tmp_path)
    source = tmp_path / "metadata.json"
    source.write_text(json.dumps(metadata), encoding="utf-8")
    output = tmp_path / "assembled.json"
    argv = [str(source), "--output", str(output)]
    for slot, path in paths.items():
        argv.extend(["--" + "-".join(slot), str(path)])
    assert main(argv) == 0
    original = output.read_bytes()
    assert json.loads(capsys.readouterr().out)["ui02_accepted"] is False
    with pytest.raises(SystemExit) as error:
        main(argv)
    assert error.value.code == 2 and output.read_bytes() == original


def test_cli_incomplete_input_does_not_create_output(tmp_path):
    metadata, paths = inputs(tmp_path)
    source = tmp_path / "metadata.json"
    source.write_text(json.dumps(metadata), encoding="utf-8")
    output = tmp_path / "assembled.json"
    paths[SLOTS[0]].write_text("[]", encoding="utf-8")
    argv = [str(source), "--output", str(output)]
    for slot, path in paths.items():
        argv.extend(["--" + "-".join(slot), str(path)])
    with pytest.raises(SystemExit) as error:
        main(argv)
    assert error.value.code == 2 and not output.exists()


@pytest.mark.parametrize("reformatted", [False, True])
def test_copied_observations_rejected_even_with_distinct_files(tmp_path, reformatted):
    metadata, paths = inputs(tmp_path)
    original = paths[SLOTS[0]].read_text(encoding="utf-8")
    if reformatted:
        original = json.dumps(json.loads(original), indent=2, sort_keys=True)
    paths[SLOTS[1]].write_text(original, encoding="utf-8")
    with pytest.raises(EvidenceError, match="Identical resource observations"):
        assemble(metadata, paths)

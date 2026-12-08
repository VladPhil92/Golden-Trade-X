"""Software checks; all populated records in these tests are artificial."""
import copy
import json

import pytest

from dashboard.benchmark.evidence import EvidenceError, evaluate, main, read_record, template


def complete():
    record = template()
    record["status"] = "OPERATOR_RECORDED"
    record["environment"].update({
        "windows_build": "test-only", "python_version": "3.12.0", "cpu_model": "fixture",
        "logical_processors": 8, "ram_mb": 16000, "resolution": "1920x1080",
        "dpi_pct": 100, "power_plan": "fixture", "measurement_method": "fixture",
        "timing_resolution_ms": 1, "operator_reference": "test", "run_date_utc": "2026-12-08",
    })
    for run in record["candidates"].values():
        run.update({"toolkit_version": "test", "python_version": "3.12.0",
                    "cold_start_ms": [1000, 2000, 3000, 4000, 5000],
                    "navigation_ms": list(range(1, 31)),
                    "idle_samples": [{"elapsed_s": i * 5, "cpu_pct": 2, "private_ws_mb": 200}
                                     for i in range(1, 121)],
                    "refresh_samples": [{"elapsed_s": i * 5, "cpu_pct": 4, "private_ws_mb": 220}
                                        for i in range(1, 121)]})
    return record


def test_empty_template_never_implies_pass():
    result = evaluate(template())
    assert result["status"] == "NOT_MEASURED"
    assert not result["candidates"]
    assert result["framework_selected"] is None
    assert result["ui02_accepted"] is result["operational_authority"] is False


def test_numeric_targets_and_nearest_rank_without_approval():
    record = complete()
    record["candidates"]["pyside6"]["idle_samples"][0]["private_ws_mb"] = 300
    record["candidates"]["pyside6"]["cold_start_ms"] = [6000] * 5
    result = evaluate(record)
    assert result["status"] == "OPERATOR_RECORDED_NOT_INDEPENDENTLY_VERIFIED"
    tk = result["candidates"]["tkinter"]
    qt = result["candidates"]["pyside6"]
    assert tk["all_four_numeric_targets_met"] is True
    assert tk["thresholds"]["navigation_p95_ms"]["value"] == 29
    assert qt["idle"]["private_ws_peak_mb"] == 300
    assert qt["all_four_numeric_targets_met"] is False
    assert result["framework_selected"] is None
    assert result["ui02_accepted"] is result["operational_authority"] is False


@pytest.mark.parametrize("path,value", [
    (("schema_version",), True),
    (("fixture_sha256",), "wrong"),
    (("status",), "PASS"),
    (("environment", "python_version"), "3.13.1"),
    (("environment", "logical_processors"), 2.5),
    (("environment", "dpi_pct"), float("nan")),
    (("candidates", "tkinter", "fixture_sha256"), "wrong"),
    (("candidates", "pyside6", "python_version"), "3.12.1"),
    (("candidates", "tkinter", "cold_start_ms"), [1000]),
    (("candidates", "tkinter", "navigation_ms"), [1] * 29 + [True]),
    (("candidates", "tkinter", "idle_samples"), []),
    (("candidates", "tkinter", "refresh_samples", 0, "elapsed_s"), 99),
    (("candidates", "pyside6", "idle_samples", 0, "cpu_pct"), 101),
    (("candidates", "pyside6", "idle_samples", 0, "private_ws_mb"), -1),
])
def test_reject_invalid_or_incomplete_evidence(path, value):
    record = complete()
    parent = record
    for key in path[:-1]:
        parent = parent[key]
    parent[path[-1]] = value
    with pytest.raises(EvidenceError):
        evaluate(record)


def test_no_mutation_and_no_partial_template():
    record = complete()
    original = copy.deepcopy(record)
    evaluate(record)
    assert record == original
    incomplete = template()
    incomplete["environment"]["windows_build"] = "partial"
    with pytest.raises(EvidenceError):
        evaluate(incomplete)


@pytest.mark.parametrize("raw", ['{"a":1,"a":2}', '{"a":NaN}', '{"a":Infinity}'])
def test_invalid_json_rejected(tmp_path, raw):
    path = tmp_path / "record.json"
    path.write_text(raw, encoding="utf-8")
    with pytest.raises(EvidenceError):
        read_record(path)


def test_cli_template_exclusive_and_evaluation(tmp_path, capsys):
    path = tmp_path / "record.json"
    assert main(["template", str(path)]) == 0
    original = path.read_bytes()
    with pytest.raises(SystemExit) as error:
        main(["template", str(path)])
    assert error.value.code == 2 and path.read_bytes() == original
    assert main(["evaluate", str(path)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "NOT_MEASURED"


@pytest.mark.parametrize("version", ["3.12.", "3.12.x", "3.12.01", "3.12.1rc1",
                                     "3.12.1 ", "3.12.١", "3.12.1.2"])
def test_matching_incomplete_or_noncanonical_python_versions_rejected(version):
    record = complete()
    record["environment"]["python_version"] = version
    for run in record["candidates"].values():
        run["python_version"] = version
    with pytest.raises(EvidenceError, match="exact Python 3.12 patch version"):
        evaluate(record)


@pytest.mark.parametrize("version", ["3.12.0", "3.12.16"])
def test_exact_matching_python_patch_versions_accepted(version):
    record = complete()
    record["environment"]["python_version"] = version
    for run in record["candidates"].values():
        run["python_version"] = version
    result = evaluate(record)
    assert result["status"] == "OPERATOR_RECORDED_NOT_INDEPENDENTLY_VERIFIED"
    assert result["framework_selected"] is None
    assert result["ui02_accepted"] is result["operational_authority"] is False


def test_bounded_jitter_uses_real_intervals_for_weighted_cpu():
    record = complete()
    samples = record["candidates"]["tkinter"]["idle_samples"]
    samples[0]["elapsed_s"] = 7
    samples[0]["cpu_pct"] = 10
    result = evaluate(record)["candidates"]["tkinter"]["idle"]
    assert result["cpu_mean_pct"] == pytest.approx((10 * 7 + 2 * 593) / 600)
    assert result["timing"]["max_abs_jitter_s"] == 2
    assert result["timing"]["min_interval_s"] == 3
    assert result["timing"]["max_interval_s"] == 7


@pytest.mark.parametrize("first,second", [(8.1, 10), (8, 8), (2, 12), (5, 13.1)])
def test_excess_jitter_or_interval_rejected(first, second):
    record = complete()
    samples = record["candidates"]["tkinter"]["refresh_samples"]
    samples[0]["elapsed_s"] = first
    samples[1]["elapsed_s"] = second
    with pytest.raises(EvidenceError):
        evaluate(record)


def test_short_diagnostic_cannot_be_accepted_as_benchmark():
    record = complete()
    samples = record["candidates"]["tkinter"]["refresh_samples"]
    record["candidates"]["tkinter"]["refresh_samples"] = samples[:6]
    with pytest.raises(EvidenceError):
        evaluate(record)
    record["candidates"]["tkinter"]["refresh_samples"] = {
        "status": "INCOMPLETE", "samples": samples,
    }
    with pytest.raises(EvidenceError):
        evaluate(record)

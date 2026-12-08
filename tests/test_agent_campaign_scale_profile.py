"""Synthetic resource-profiler tests; no trading or full scale run required."""
import os
import sys

import pytest

from scripts import agent_campaign_scale_profile as profiler


pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux resource accounting")


def test_scratch_counts_regular_files_and_does_not_follow_links(tmp_path):
    (tmp_path/"data").write_bytes(b"abc")
    (tmp_path/"sub").mkdir()
    (tmp_path/"sub"/"more").write_bytes(b"12345")
    (tmp_path/"alias").symlink_to(tmp_path/"sub", target_is_directory=True)
    (tmp_path/"link").symlink_to(tmp_path/"data")
    (tmp_path/"missing").symlink_to(tmp_path/"missing-target")
    row = profiler.scratch_sample(tmp_path)
    assert row["logical_bytes"] == 8
    assert row["regular_file_paths"] == 2
    assert row["sampling_errors"] == 0


def test_scratch_allocated_bytes_deduplicate_hardlinks(tmp_path):
    path = tmp_path/"data"
    path.write_bytes(b"x"*4096)
    os.link(path, tmp_path/"alias")
    row = profiler.scratch_sample(tmp_path)
    assert row["logical_bytes"] == 8192
    assert row["allocated_regular_file_bytes"] == path.stat().st_blocks*512


def test_profile_preserves_child_failure_and_measures_scratch(tmp_path):
    result = profiler.profile(
        [sys.executable, "-c",
         "from pathlib import Path; import sys; Path(sys.argv[1]).write_bytes(b'x'*4096); sys.exit(7)",
         str(tmp_path/"child-data")], tmp_path, os.environ.copy(), interval=0.01)
    assert result["child_exit_code"] == 7
    assert result["sampled_peak_scratch_logical_bytes"] >= 4096
    assert result["scratch_samples"] >= 2
    assert result["child_peak_rss_kib"] > 0
    assert result["sampling_errors"] == 0
    assert not result["scratch_peak_exact"] and not result["rss_is_aggregate_process_tree"]


def test_profile_observes_transient_scratch(tmp_path):
    result = profiler.profile(
        [sys.executable, "-c",
         "from pathlib import Path; import sys,time; p=Path(sys.argv[1]); p.write_bytes(b'x'*8192); time.sleep(0.5); p.unlink()",
         str(tmp_path/"transient")], tmp_path, os.environ.copy(), interval=0.01)
    assert result["child_exit_code"] == 0
    assert result["sampled_peak_scratch_logical_bytes"] >= 8192
    assert result["scratch_samples"] >= 2
    assert not (tmp_path/"transient").exists()


def test_invalid_interval_rejected_before_launch(tmp_path):
    with pytest.raises(ValueError, match="sampling interval"):
        profiler.profile([], tmp_path, {}, interval=0)

def test_retain_exact_bounded_evidence(tmp_path):
    import hashlib
    import json

    junit = tmp_path/"input.xml"
    raw = b"<testsuites><testsuite tests='2'/></testsuites>"
    junit.write_bytes(raw)
    destination = tmp_path/"evidence"
    profile = {"child_exit_code": 0, "synthetic_origins": 4}
    assert profiler.retain_evidence(destination, profile, junit) is None
    record = json.loads((destination/"resource-profile.json").read_bytes())
    assert (destination/"pytest.xml").read_bytes() == raw
    assert record["junit_sha256"] == hashlib.sha256(raw).hexdigest()
    assert record["junit_bytes"] == len(raw)
    assert record["resource_profile"] == profile
    assert not record["acceptance_certified"] and not record["new_order_authorized"]
    with pytest.raises(FileExistsError):
        profiler.retain_evidence(destination, profile, junit)
    assert (destination/"pytest.xml").read_bytes() == raw
    assert sorted(p.name for p in destination.iterdir()) == ["pytest.xml", "resource-profile.json"]


@pytest.mark.parametrize("kind,expected", [
    ("missing", "JUNIT_MISSING_OR_NOT_ORDINARY"),
    ("empty", "JUNIT_SIZE_OUTSIDE_BUDGET"),
    ("oversized", "JUNIT_SIZE_OUTSIDE_BUDGET"),
    ("link", "JUNIT_MISSING_OR_NOT_ORDINARY"),
])
def test_incomplete_evidence_never_publishes_unbounded_xml(tmp_path, monkeypatch, kind, expected):
    import json

    monkeypatch.setattr(profiler, "MAX_JUNIT_BYTES", 8)
    source = tmp_path/"input.xml"
    if kind == "empty":
        source.write_bytes(b"")
    elif kind == "oversized":
        source.write_bytes(b"x"*9)
    elif kind == "link":
        target = tmp_path/"target"
        target.write_bytes(b"abc")
        source.symlink_to(target)
    destination = tmp_path/"evidence"
    assert profiler.retain_evidence(destination, {"child_exit_code": 1}, source) == expected
    record = json.loads((destination/"resource-profile.json").read_bytes())
    assert record["evidence_issue"] == expected
    assert record["junit_sha256"] is None and not (destination/"pytest.xml").exists()


@pytest.mark.parametrize("child_code,xml,expected", [(0, True, None), (7, True, 7),
                                                     (0, False, "scale evidence incomplete")])
def test_main_retains_evidence_without_masking_child_result(tmp_path, monkeypatch, child_code, xml, expected):
    import json
    from pathlib import Path

    destination = tmp_path/"evidence"
    monkeypatch.setenv("GTX_SIGNED_CAMPAIGN_SCALE", "4")
    monkeypatch.setenv("GTX_SCALE_EVIDENCE_DIR", str(destination))
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))

    def fake_profile(command, root, env):
        assert command[command.index("-o")+1] == "junit_family=xunit1"
        path = Path(command[command.index("--junitxml")+1])
        assert path.parent == root
        if xml:
            path.write_bytes(b"<testsuites/>")
        return {"child_exit_code": child_code, "sampling_errors": 0}

    monkeypatch.setattr(profiler, "profile", fake_profile)
    if expected is None:
        profiler.main()
    else:
        with pytest.raises(SystemExit) as exc:
            profiler.main()
        if isinstance(expected, int):
            assert exc.value.code == expected
        else:
            assert expected in exc.value.code
    record = json.loads((destination/"resource-profile.json").read_bytes())
    assert record["resource_profile"]["child_exit_code"] == child_code
    assert (destination/"pytest.xml").exists() is xml


def test_pytest_property_survives_bounded_artifact(tmp_path):
    import hashlib
    import json
    import subprocess
    import xml.etree.ElementTree as ET

    # Small actual pytest subprocess checks the serialization/retention
    # contract without running the expensive campaign or claiming its result.
    test_file = tmp_path/"test_property.py"
    test_file.write_text(
        'def test_property(record_property):\n'
        '    record_property("gtx_scale_reconciliation_v1", "{\\"schema\\":1}")\n',
        encoding="utf-8")
    xml = tmp_path/"pytest.xml"
    subprocess.run([sys.executable, "-m", "pytest", str(test_file),
                    "-q", "-o", "junit_family=xunit1", "--junitxml", str(xml)],
                   cwd=tmp_path, check=True, capture_output=True)
    destination = tmp_path/"evidence"
    assert profiler.retain_evidence(destination, {"child_exit_code": 0}, xml) is None
    raw = (destination/"pytest.xml").read_bytes()
    props = ET.fromstring(raw).findall(".//testcase/properties/property")
    assert len(props) == 1 and props[0].get("name") == "gtx_scale_reconciliation_v1"
    assert json.loads(props[0].get("value")) == {"schema": 1}
    record = json.loads((destination/"resource-profile.json").read_bytes())
    assert record["junit_sha256"] == hashlib.sha256(raw).hexdigest()


@pytest.mark.parametrize("economic,env_key,target,model", [
    (False, "GTX_SIGNED_CAMPAIGN_SCALE", "tests/test_agent_integrated_campaign_scale.py",
     "GTX_SYNTHETIC_CAMPAIGN_RESOURCE_PROFILE_V1"),
    (True, "GTX_SIGNED_ECONOMIC_SCALE", "tests/test_agent_signed_campaign_economic_scale.py",
     "GTX_SYNTHETIC_ECONOMIC_CAMPAIGN_RESOURCE_PROFILE_V1"),
])
def test_explicit_profile_mode_separates_target_and_identity(tmp_path, monkeypatch, economic,
                                                            env_key, target, model):
    import json
    from pathlib import Path

    monkeypatch.delenv("GTX_SIGNED_CAMPAIGN_SCALE", raising=False)
    monkeypatch.delenv("GTX_SIGNED_ECONOMIC_SCALE", raising=False)
    monkeypatch.setenv(env_key, "4")
    monkeypatch.setenv("GTX_SCALE_EVIDENCE_DIR", str(tmp_path/"evidence"))
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))

    def fake_profile(command, root, env):
        assert command[3] == target
        assert env[env_key] == "4"
        Path(command[command.index("--junitxml")+1]).write_bytes(b"<testsuites/>")
        return {"child_exit_code": 0, "sampling_errors": 0}

    monkeypatch.setattr(profiler, "profile", fake_profile)
    with pytest.raises(SystemExit, match="explicit synthetic scale"):
        profiler.main(economic=not economic)
    profiler.main(economic=economic)
    record = json.loads((tmp_path/"evidence"/"resource-profile.json").read_bytes())
    assert record["resource_profile"]["model"] == model
    assert record["resource_profile"]["synthetic_origins"] == 4
    assert not record["acceptance_certified"] and not record["new_order_authorized"]

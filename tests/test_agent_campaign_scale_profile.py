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

"""Foreground runtime regressions with a fake terminal and explicit clock."""
import pytest

from scripts import agent_timeframe_registry as tf
from scripts import agent_native_mtf_campaign as campaign
from scripts import agent_native_mtf_runtime as runtime
from tests.test_agent_native_mtf_capture import setup as terminal_setup


def setup(tmp_path):
    mt5, pr, psha, cr = terminal_setup()
    start = mt5.now//60*60+10
    plan = {"schema": 1, "model": campaign.MODEL, "profile_sha256": psha,
            "calendar_sha256": tf.digest(cr), "server_offset_seconds": 0,
            "declared_at_utc": start-2, "start_utc": start,
            "slot_count": 3, "cadence_seconds": 60}
    raw = tf.encoded(plan)
    sha = tf.digest(raw)
    root = tmp_path/"runtime"
    runtime.initialize(root, raw, sha, pr, cr, now=start-1)
    return root, raw, sha, pr, cr, mt5, start


def step(root, raw, sha, pr, cr, mt5):
    return runtime.step(root, raw, sha, pr, cr, mt5,
                        expected_server="synthetic", expected_login=123,
                        clock_reference="BTCUSD", clock=lambda: mt5.now,
                        sleep=lambda _: None)


def test_wait_capture_resume_no_duplicate_and_elapsed_gap(tmp_path):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    args = root, raw, sha, pr, cr, mt5
    mt5.now = start-1
    assert step(*args)["status"] == "WAITING"
    assert not mt5.calls
    mt5.now = start
    first = step(*args)
    assert first["status"] == "SLOT_RETAINED" and len(mt5.calls) == 7
    assert step(*args)["status"] == "SLOT_ALREADY_RETAINED"
    assert len(mt5.calls) == 7
    mt5.now = start+120
    third = step(*args)
    assert third["status"] == "SLOT_RETAINED"
    assert third["reconciliation"]["slots"][1]["status"] == "MISSING_EVIDENCE"
    assert len(mt5.calls) == 14
    mt5.now = start+180
    assert step(*args)["status"] == "CAMPAIGN_ELAPSED"
    assert len(mt5.calls) == 14


def test_lock_and_ambiguous_attempt_block_without_queries(tmp_path):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    mt5.now = start
    lock = root/".runtime.lock"
    lock.write_text("held")
    with pytest.raises(FileExistsError):
        step(root, raw, sha, pr, cr, mt5)
    lock.unlink()
    mt5.switch = True
    with pytest.raises(ValueError, match="unexpected account login"):
        step(root, raw, sha, pr, cr, mt5)
    assert (root/"slot-001.attempt.json").is_file()
    previous = len(mt5.calls)
    mt5.switch = False
    mt5.account.login = 123
    with pytest.raises(ValueError, match="ambiguous interrupted slot"):
        step(root, raw, sha, pr, cr, mt5)
    assert len(mt5.calls) == previous


def test_tampered_retained_artifact_blocks_resume(tmp_path):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    mt5.now = start
    step(root, raw, sha, pr, cr, mt5)
    artifact = root/"slot-001.artifact.json"
    artifact.write_bytes(artifact.read_bytes()+b" ")
    mt5.now = start+60
    with pytest.raises(ValueError, match="byte length mismatch"):
        step(root, raw, sha, pr, cr, mt5)
    assert len(mt5.calls) == 7


def test_slot_expiration_during_sweep_stops_without_receipt(tmp_path):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    mt5.now = start
    original = mt5.copy_rates_from_pos

    def late(*args):
        result = original(*args)
        mt5.now += 60
        return result

    mt5.copy_rates_from_pos = late
    with pytest.raises(ValueError, match="slot window expired"):
        step(root, raw, sha, pr, cr, mt5)
    assert (root/"slot-001.attempt.json").exists()
    assert not (root/"slot-001.receipt.json").exists()
    assert not (root/"slot-001.artifact.json").exists()


def test_catalog_operator_only():
    from pathlib import Path
    from scripts import agent_capability_contracts as contracts

    config = Path(runtime.__file__).resolve().parents[1]/"config"/"intelligence"
    caps = contracts.registry((config/"capabilities.json").read_bytes())
    allowed = contracts.permissions((config/"permissions.json").read_bytes(), caps)
    assert [k for k, v in caps.items() if "scripts/agent_native_mtf_runtime.py" in v["modules"]] == ["capture"]
    assert "capture" not in allowed


def test_elapsed_status_persists_clock_and_prevents_reopening(tmp_path):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    mt5.now = start
    step(root, raw, sha, pr, cr, mt5)
    mt5.now = start+180
    assert step(root, raw, sha, pr, cr, mt5)["status"] == "CAMPAIGN_ELAPSED"
    assert runtime.load(root/"clock.json")["observed_at_utc"] == start+180
    mt5.now = start+60
    with pytest.raises(ValueError, match="persisted high-water"):
        step(root, raw, sha, pr, cr, mt5)
    assert len(mt5.calls) == 7
    assert not (root/"slot-002.attempt.json").exists()


def test_missing_clock_checkpoint_fails_closed(tmp_path):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    (root/"clock.json").unlink()
    mt5.now = start
    with pytest.raises(ValueError, match="retained runtime file"):
        step(root, raw, sha, pr, cr, mt5)
    assert not mt5.calls


def foreground(root, raw, sha, pr, cr, mt5, sleeper):
    return runtime.run_foreground(root, raw, sha, pr, cr, mt5,
                                  expected_server="synthetic", expected_login=123,
                                  clock_reference="BTCUSD", clock=lambda: mt5.now,
                                  sleep=sleeper)


def test_foreground_three_slots_and_bounded_waits(tmp_path):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    mt5.now = start-1
    waits = []

    def sleeper(seconds):
        waits.append(seconds)
        mt5.now += seconds

    result = foreground(root, raw, sha, pr, cr, mt5, sleeper)
    assert result["status"] == "CAMPAIGN_ELAPSED"
    assert result["reconciliation"]["counts"]["COMPLETE_ARTIFACT"] == 3
    assert len(mt5.calls) == 21
    assert waits == [1, 60, 60, 60]


def test_foreground_oversleep_preserves_gap(tmp_path):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    mt5.now = start
    waits = []

    def sleeper(seconds):
        waits.append(seconds)
        mt5.now += seconds+60 if len(waits) == 1 else seconds

    result = foreground(root, raw, sha, pr, cr, mt5, sleeper)
    assert result["status"] == "CAMPAIGN_ELAPSED"
    assert result["reconciliation"]["counts"]["MISSING_EVIDENCE"] == 1
    assert len(mt5.calls) == 14


def test_foreground_early_wake_and_interrupt_do_not_retry(tmp_path):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    mt5.now = start
    with pytest.raises(ValueError, match="wait returned before"):
        foreground(root, raw, sha, pr, cr, mt5, lambda _: None)
    assert len(mt5.calls) == 7

    def interrupted(_):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        foreground(root, raw, sha, pr, cr, mt5, interrupted)
    assert len(mt5.calls) == 7


@pytest.mark.parametrize("operation", ["fsync", "replace"])
def test_clock_checkpoint_publication_failure_blocks_native_reads(tmp_path, monkeypatch, operation):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    mt5.now = start
    step(root, raw, sha, pr, cr, mt5)
    checkpoint = root/"clock.json"
    prior = checkpoint.read_bytes()
    retained = {p.name: p.read_bytes() for p in root.glob("slot-001.*")}
    mt5.now = start+60

    def fail(*_args):
        raise OSError("synthetic checkpoint publication failure")

    with monkeypatch.context() as patch:
        patch.setattr(runtime.os, operation, fail)
        with pytest.raises(OSError, match="checkpoint publication failure"):
            step(root, raw, sha, pr, cr, mt5)

    assert checkpoint.read_bytes() == prior
    assert {p.name: p.read_bytes() for p in root.glob("slot-001.*")} == retained
    assert not list(root.glob("slot-002.*"))
    assert not list(root.glob(".clock-*.tmp"))
    assert not (root/".runtime.lock").exists()
    assert len(mt5.calls) == 7

    # Explicit retry after restoring the filesystem, without recapturing slot 1.
    assert step(root, raw, sha, pr, cr, mt5)["status"] == "SLOT_RETAINED"
    assert runtime.load(checkpoint)["observed_at_utc"] == start+60
    assert len(mt5.calls) == 14


def test_active_campaign_gap_cannot_reopen_after_clock_rollback(tmp_path):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    mt5.now = start
    step(root, raw, sha, pr, cr, mt5)
    mt5.now = start+120
    result = step(root, raw, sha, pr, cr, mt5)
    assert result["reconciliation"]["slots"][1]["status"] == "MISSING_EVIDENCE"
    mt5.now = start+60
    with pytest.raises(ValueError, match="persisted high-water"):
        step(root, raw, sha, pr, cr, mt5)
    assert not list(root.glob("slot-002.*"))
    assert len(mt5.calls) == 14

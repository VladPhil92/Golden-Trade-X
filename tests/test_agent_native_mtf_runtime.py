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


@pytest.mark.parametrize("limit,size", [
    (0, 0), (0, 1), (1, 1), (1, 2), (8192, 8192), (8192, 8193),
    (16383, 16383), (16383, 16384), (16384, 16384), (16384, 16385),
    (1048576, 10906), (1048576, 16383), (1048576, 16384),
    (1048576, 16385), (1048576, 1048575), (1048576, 1048576),
    (1048576, 1048577),
])
def test_runtime_read_exact_byte_budget(tmp_path, limit, size):
    path = tmp_path/"evidence.bin"
    content = (bytes(range(256))*((size+255)//256))[:size]
    path.write_bytes(content)
    if size > limit:
        with pytest.raises(ValueError, match="runtime file byte budget exceeded"):
            runtime.read(path, limit)
    else:
        assert runtime.read(path, limit) == content


@pytest.mark.parametrize("kind", ["missing", "directory", "symlink"])
def test_runtime_read_rejects_invalid_path(tmp_path, kind):
    path = tmp_path/"invalid"
    if kind == "directory":
        path.mkdir()
    elif kind == "symlink":
        target = tmp_path/"target"
        target.write_bytes(b"x")
        try:
            path.symlink_to(target)
        except (OSError, NotImplementedError):
            pytest.skip("symlink creation unavailable")
    with pytest.raises(ValueError, match="retained runtime file missing or invalid"):
        runtime.read(path, 1048576)


@pytest.mark.parametrize("extra", [0, 1, 16384, 16385])
def test_runtime_read_growth_at_full_first_block(tmp_path, extra):
    # Deterministic growth between reads, not a claim of atomic file snapshots.
    path = tmp_path/"growing"
    initial = b"a"*16384
    path.write_bytes(initial)
    requests = []

    class GrowingStream:
        def __enter__(self):
            self.stream = path.open("rb")
            return self

        def __exit__(self, *args):
            self.stream.close()

        def read(self, count):
            requests.append(count)
            raw = self.stream.read(count)
            if len(requests) == 1:
                with path.open("ab") as writer:
                    writer.write(b"b"*extra)
            return raw

    class ControlledPath:
        def is_symlink(self):
            return False

        def is_file(self):
            return True

        def open(self, mode):
            assert mode == "rb"
            return GrowingStream()

    if extra > 16384:
        with pytest.raises(ValueError, match="runtime file byte budget exceeded"):
            runtime.read(ControlledPath(), 32768)
    else:
        assert runtime.read(ControlledPath(), 32768) == initial+b"b"*extra
    assert requests == [16384, 16385]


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


@pytest.mark.parametrize("retain_callback", [False, True])
def test_foreground_outcome_lifetime(tmp_path, monkeypatch, retain_callback):
    import gc
    import weakref

    class TrackableOutcome(dict):
        pass

    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    mt5.now = start-1
    original = runtime.step
    refs, retained, states, waits = [], [], [], []

    def assert_previous_lifetime():
        gc.collect()
        if refs:
            if retain_callback:
                assert refs[-1]() is retained[-1]
            else:
                assert refs[-1]() is None

    def tracked_step(*args, **kwargs):
        assert_previous_lifetime()
        outcome = TrackableOutcome(original(*args, **kwargs))
        refs.append(weakref.ref(outcome))
        return outcome

    def progress(outcome):
        assert refs[-1]() is outcome
        states.append(outcome["status"])
        if retain_callback:
            retained.append(outcome)

    def sleeper(seconds):
        assert_previous_lifetime()
        waits.append(seconds)
        mt5.now += seconds

    monkeypatch.setattr(runtime, "step", tracked_step)
    result = runtime.run_foreground(
        root, raw, sha, pr, cr, mt5, expected_server="synthetic",
        expected_login=123, clock_reference="BTCUSD", clock=lambda: mt5.now,
        sleep=sleeper, on_progress=progress)
    assert refs[-1]() is result
    assert states == ["WAITING"]+["SLOT_RETAINED"]*3+["CAMPAIGN_ELAPSED"]
    assert waits == [1, 60, 60, 60]
    assert len(mt5.calls) == 21
    assert result["reconciliation"]["counts"]["COMPLETE_ARTIFACT"] == 3
    if retain_callback:
        assert len(retained) == 5 and retained[-1] is result
    else:
        assert all(ref() is None for ref in refs[:-1])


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

def _synthetic_worker_factory():
    mt5, _, _, _ = terminal_setup()
    mt5.now = mt5.now//60*60+10
    return mt5


def _blocked_worker_factory():
    import time
    time.sleep(120)
    raise AssertionError("worker should have been stopped")


def _failing_worker_factory():
    raise ValueError("synthetic initialization failure")


def supervise(root, raw, sha, pr, cr, start, factory, timeout=15):
    from functools import partial
    return runtime.supervise_step(
        root, raw, sha, pr, cr, factory, expected_server="synthetic",
        expected_login=123, clock_reference="BTCUSD",
        timeout_seconds=timeout, clock=partial(int, start))


def test_spawn_worker_retains_slot_but_requires_review(tmp_path):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    result = supervise(root, raw, sha, pr, cr, start, _synthetic_worker_factory)
    assert result["status"] == "WORKER_EXITED_REVIEW_REQUIRED"
    assert result["worker_exit_code"] == 0
    assert result["worker_termination_confirmed"] and result["runtime_recovery_required"]
    assert not result["new_order_authorized"] and not result["acquisition_authorized"]
    assert not mt5.calls
    plan = campaign.parse_plan(raw, sha, pr, cr)
    entries, total = runtime.recover(root, plan, sha, start)
    assert len(entries) == 1 and entries[0][0] == 1 and total > 0


def test_spawn_timeout_stops_python_worker_without_retry(tmp_path):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    result = supervise(root, raw, sha, pr, cr, start, _blocked_worker_factory, timeout=1)
    assert result["status"] == "WORKER_TIMEOUT_REVIEW_REQUIRED"
    assert result["worker_termination_confirmed"] and result["runtime_recovery_required"]
    assert not result["new_order_authorized"]
    assert sorted(p.name for p in root.iterdir()) == ["clock.json", "manifest.json"]


def test_spawn_worker_failure_is_not_success(tmp_path):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    result = supervise(root, raw, sha, pr, cr, start, _failing_worker_factory)
    assert result["status"] == "WORKER_FAILED_REVIEW_REQUIRED"
    assert result["worker_exit_code"] != 0
    assert result["runtime_recovery_required"] and not result["new_order_authorized"]


@pytest.mark.parametrize("timeout", [0, 61, True, 1.5])
def test_worker_timeout_bounds_before_spawn(tmp_path, timeout):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    with pytest.raises(ValueError):
        supervise(root, raw, sha, pr, cr, start, _synthetic_worker_factory, timeout)
    assert sorted(p.name for p in root.iterdir()) == ["clock.json", "manifest.json"]


def _blocked_native_read(*_args):
    import time

    time.sleep(120)
    raise AssertionError("blocked native read should never return")


def _blocked_native_worker_factory():
    mt5 = _synthetic_worker_factory()
    mt5.now += campaign.CADENCE
    mt5.copy_rates_from_pos = _blocked_native_read
    return mt5


def test_spawn_timeout_during_native_read_preserves_prior_slot(tmp_path):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    mt5.now = start
    assert step(root, raw, sha, pr, cr, mt5)["status"] == "SLOT_RETAINED"
    prior = {p.name: p.read_bytes() for p in root.glob("slot-001.*")}
    assert len(prior) == 3

    # Allow spawn initialization, then stop the worker inside a fake rate read.
    mt5.now = start+campaign.CADENCE
    result = supervise(root, raw, sha, pr, cr, mt5.now,
                       _blocked_native_worker_factory, timeout=15)
    assert result["status"] == "WORKER_TIMEOUT_REVIEW_REQUIRED"
    assert result["worker_termination_confirmed"] is True
    assert result["runtime_recovery_required"] is True
    assert result["training_authorized"] is result["acquisition_authorized"] is result["new_order_authorized"] is False

    assert {p.name: p.read_bytes() for p in root.glob("slot-001.*")} == prior
    assert (root/".runtime.lock").is_file()
    attempt = root/"slot-002.attempt.json"
    assert runtime.load(attempt) == {"schema": 1, "plan_sha256": sha,
                                    "slot": 2, "attempted_at_utc": mt5.now}
    assert not (root/"slot-002.artifact.json").exists()
    assert not (root/"slot-002.receipt.json").exists()

    # No automatic stale-lock removal or second broker read.
    with pytest.raises(FileExistsError):
        step(root, raw, sha, pr, cr, mt5)
    assert len(mt5.calls) == 7
    assert {p.name: p.read_bytes() for p in root.glob("slot-001.*")} == prior

    # Even after an explicit test-only lock removal, the ambiguous attempt
    # remains a separate recovery barrier. Do not perform this on real data.
    (root/".runtime.lock").unlink()
    with pytest.raises(ValueError, match="ambiguous interrupted slot"):
        step(root, raw, sha, pr, cr, mt5)
    assert len(mt5.calls) == 7
    assert attempt.is_file()


def test_compact_step_exact_report_parity_and_verification_count(tmp_path, monkeypatch):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    original = runtime.evidence.verify
    calls = []

    def counted(*args, **kwargs):
        calls.append(args[1])
        return original(*args, **kwargs)

    monkeypatch.setattr(runtime.evidence, "verify", counted)
    args = root, raw, sha, pr, cr, mt5
    for instant, expected in ((start-1, 0), (start, 1), (start, 1),
                              (start+60, 2), (start+120, 3), (start+180, 3)):
        mt5.now = instant
        calls.clear()
        outcome = step(*args)
        assert len(calls) == expected
        assert len(calls) == len(set(calls))
        entries = []
        for index in range(1, 4):
            _, artifact, receipt = runtime.paths(root, index)
            if receipt.exists():
                entries.append((index, artifact.read_bytes(),
                                runtime.load(receipt)["artifact_sha256"]))
        reference = campaign.reconcile(raw, sha, pr, cr, entries, instant)
        assert outcome["reconciliation"] == reference
        assert tf.encoded(outcome["reconciliation"]) == tf.encoded(reference)
        assert not outcome["training_authorized"] and not outcome["new_order_authorized"]


def test_compact_recovery_does_not_retain_raw_bytes(tmp_path):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    mt5.now = start
    step(root, raw, sha, pr, cr, mt5)
    plan = campaign.parse_plan(raw, sha, pr, cr)
    with runtime.locked(root):
        compact, total = runtime._recover(root, plan, sha, start, compact=True)
        originals, original_total = runtime.recover(root, plan, sha, start)
    assert total == original_total == len(originals[0][1])
    assert type(originals[0][1]) is bytes
    assert len(compact) == 1 and compact[0][0] == 1
    assert set(compact[0][1]) == {"artifact_sha256", "capture_status",
                                  "capture_as_of_utc", "verified_frame_count"}
    assert compact[0][1]["artifact_sha256"] == originals[0][2]


def test_compact_step_rechecks_same_length_tampering(tmp_path):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    mt5.now = start
    step(root, raw, sha, pr, cr, mt5)
    _, artifact, receipt = runtime.paths(root, 1)
    before = artifact.read_bytes()
    original_receipt = receipt.read_bytes()
    artifact.write_bytes(b" " + before[1:])
    mt5.now = start+60
    with pytest.raises(ValueError):
        step(root, raw, sha, pr, cr, mt5)
    assert len(mt5.calls) == 7
    assert not runtime.paths(root, 2)[0].exists()
    assert receipt.read_bytes() == original_receipt


def test_compact_step_retains_aggregate_byte_budget(tmp_path, monkeypatch):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    mt5.now = start
    step(root, raw, sha, pr, cr, mt5)
    _, artifact, _ = runtime.paths(root, 1)
    monkeypatch.setattr(campaign, "MAX_INPUT_BYTES", artifact.stat().st_size-1)
    mt5.now = start+60
    with pytest.raises(ValueError, match="runtime input byte budget"):
        step(root, raw, sha, pr, cr, mt5)
    assert len(mt5.calls) == 7
    assert not runtime.paths(root, 2)[0].exists()


@pytest.mark.parametrize("compact", [False, True])
def test_recovery_rejects_unexpected_inventory_before_verification(tmp_path, monkeypatch, compact):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    mt5.now = start
    step(root, raw, sha, pr, cr, mt5)
    plan = campaign.parse_plan(raw, sha, pr, cr)
    (root/"unexpected.tmp").write_bytes(b"preserve for review")
    before = {p.name: p.read_bytes() for p in root.iterdir()}

    def reject_verification(*args):
        pytest.fail("unexpected inventory must block before artifact verification")

    monkeypatch.setattr(runtime, "_verify_triplet", reject_verification)
    with pytest.raises(ValueError, match="unexpected runtime file"):
        runtime._recover(root, plan, sha, start, compact=compact)
    assert {p.name: p.read_bytes() for p in root.iterdir()} == before
    assert len(mt5.calls) == 7


@pytest.mark.parametrize("compact", [False, True])
def test_recovery_retains_final_inventory_check(tmp_path, monkeypatch, compact):
    root, raw, sha, pr, cr, mt5, start = setup(tmp_path)
    mt5.now = start
    step(root, raw, sha, pr, cr, mt5)
    plan = campaign.parse_plan(raw, sha, pr, cr)
    before = {p.name: p.read_bytes() for p in root.iterdir()}
    verify = runtime._verify_triplet

    def inject_unexpected(*args):
        result = verify(*args)
        (root/"unexpected.tmp").write_bytes(b"preserve for review")
        return result

    monkeypatch.setattr(runtime, "_verify_triplet", inject_unexpected)
    with pytest.raises(ValueError, match="unexpected runtime file"):
        runtime._recover(root, plan, sha, start, compact=compact)
    assert {name: (root/name).read_bytes() for name in before} == before
    assert (root/"unexpected.tmp").read_bytes() == b"preserve for review"
    assert len(mt5.calls) == 7

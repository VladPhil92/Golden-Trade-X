"""Cross-check a synthetic stopped copy without a broker, signals or a live worker."""
import shutil
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from scripts import agent_native_mtf_campaign as campaign
from scripts import agent_native_mtf_operator as operator
from scripts import agent_native_mtf_runtime as runtime
from scripts import agent_timeframe_registry as tf
from scripts import cep04_r2_launch_contract as contract
from scripts import cep04_stop_runner as stop
from scripts.cep04_stop_target import review_target, review_transition
from tests.test_agent_native_mtf_capture import setup as fake_terminal


class SyntheticStop:
    stopped = False

    def __init__(self, plan):
        self.plan = plan

    def deliver(self):
        self.stopped = True
        return True

    def snapshot(self):
        return dict(marker_plan=self.plan, parent_exited=self.stopped,
                    workers_exited=self.stopped, inventory_stable=self.stopped,
                    exit_code=130 if self.stopped else None)


class StopTargetTests(unittest.TestCase):
    def observe(self, *, slots=6, observed=(1, 2), missing_frame=None, preserve_first=False):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "runtime"
        terminal, pr, psha, cr = fake_terminal()
        self.start = terminal.now // 60 * 60 + 10
        raw, _ = campaign.prepare_plan(
            pr, cr, expected_profile_sha256=psha, expected_calendar_sha256=tf.digest(cr),
            server_offset_seconds=0, declared_at_utc=self.start - 120,
            start_utc=self.start, slot_count=slots)
        self.sha = tf.digest(raw)
        self.inputs = (self.root, raw, self.sha, pr, cr)
        runtime.initialize(*self.inputs, now=self.start - 1)
        pins = []
        for i in observed:
            terminal.now = self.start + (i - 1) * 60
            terminal.missing = missing_frame if i == 2 else None
            runtime.step(*self.inputs, terminal, expected_server="synthetic", expected_login=123,
                         clock_reference="BTCUSD", clock=lambda: terminal.now, sleep=lambda _: None)
            pins.append(tf.digest(runtime.paths(self.root, i)[2].read_bytes()))
            if i == 1 and preserve_first:
                self.first = self.root.parent / "first"
                shutil.copytree(self.root, self.first)
        return pins

    def build(self, *, reverse=False, **kwargs):
        pins = self.observe(**kwargs)
        if reverse:
            pins.reverse()
        path = self.root.parent / "stop.jsonl"
        with stop.StopJournal(path, self.sha) as journal:
            stop.run(SyntheticStop(self.sha), journal, self.sha, tf.digest(b"parent"), tf.digest(b"worker"),
                     tuple(pins[:2]), iter(range(100)).__next__, lambda _: None)
        marker = (self.sha + "\r\n").encode()
        data = path.read_bytes()
        self.options = dict(journal_raw=data, expected_journal_sha256=tf.digest(data),
                            marker_raw=marker, expected_marker_sha256=tf.digest(marker),
                            confirm_stopped_copy=True)
        self.refresh()

    def refresh(self):
        inspection = operator.inspect_interruption(*self.inputs, confirm_stopped_copy=True)
        raw = tf.encoded(inspection)
        self.options.update(report_raw=raw, expected_report_sha256=tf.digest(raw))

    def review(self, **changes):
        return review_target(*self.inputs, **dict(self.options, **changes))

    def test_two_verified_slots_read_only(self):
        self.build()

        def inventory():
            return {p.name: p.read_bytes() for p in self.root.iterdir()}

        before = inventory()
        result = self.review()
        self.assertEqual(result["status"], "STOP_TARGET_MATCH_REVIEW_REQUIRED")
        self.assertEqual(result["complete_observations"], 2)
        self.assertEqual(result["not_due"], 4)
        self.assertEqual(result, self.review())
        self.assertFalse(any(v for k, v in result.items() if k.endswith(("_verified", "_authorized"))))
        self.assertEqual(before, inventory())
        self.assertNotIn(str(self.root), str(result))

    def test_wrong_geometry(self):
        self.build(slots=3)
        with self.assertRaisesRegex(ValueError, "six-minute"):
            self.review()

    def test_wrong_order(self):
        self.build(reverse=True)
        with self.assertRaisesRegex(ValueError, "ordered receipt"):
            self.review()

    def test_partial_artifact_with_valid_triplet(self):
        self.build(missing_frame="M5")
        with self.assertRaisesRegex(ValueError, "first two"):
            self.review()

    def test_gap_or_extra_observation(self):
        for observed in ((1, 3), (1, 2, 3)):
            with self.subTest(observed=observed):
                self.build(observed=observed)
                with self.assertRaisesRegex(ValueError, "first two"):
                    self.review()

    def test_partial_third_or_interrupted_clock(self):
        for name in ("slot-003.attempt.json", ".clock-abcdefgh.tmp"):
            with self.subTest(name=name):
                self.build()
                (self.root / name).write_bytes(b"partial")
                self.refresh()
                with self.assertRaisesRegex(ValueError, "first two"):
                    self.review()

    def test_third_window_already_open(self):
        self.build()
        runtime.advance_clock(self.root, self.sha, self.start + 120)
        self.refresh()
        with self.assertRaisesRegex(ValueError, "first two"):
            self.review()

    def test_unconfirmed_or_bad_pins(self):
        self.build()
        with self.assertRaisesRegex(ValueError, "confirmation"):
            self.review(confirm_stopped_copy=1)
        for key in ("expected_report_sha256", "expected_journal_sha256", "expected_marker_sha256"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.review(**{key: tf.digest(b"wrong")})

    def test_torn_journal_even_if_repinned(self):
        self.build()
        torn = self.options["journal_raw"] + b"tail"
        with self.assertRaisesRegex(ValueError, "controlled stop"):
            self.review(journal_raw=torn, expected_journal_sha256=tf.digest(torn))

    def test_inventory_changed_between_reads(self):
        self.build()
        original = operator.inspect_interruption
        calls = []

        def changed(*args, **kwargs):
            if calls:
                (self.root / ".runtime.lock").write_bytes(b"changed")
            calls.append(True)
            return original(*args, **kwargs)

        with patch.object(operator, "inspect_interruption", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "between inspections"):
                self.review()

    def prepare_transition(self, **options):
        self.observe(preserve_first=True, **options)
        self.snapshots = (self.first, *self.inputs)
        self.samples = tuple(contract.Sample(t, t, 20, 3, 10, True, True, True)
                             for t in (self.start, self.start + 60))
        self.pins = self.inspections()

    def inspections(self):
        return tuple(operator.inspect_interruption(
            root, *self.inputs[1:], confirm_stopped_copy=True)["report_sha256"]
            for root in (self.first, self.root))

    def transition(self, **changes):
        options = dict(inspection_pins=self.pins, samples=self.samples, confirm_stopped_copies=True)
        return review_transition(*self.snapshots, **dict(options, **changes))

    def test_transition_through_one_shot_runner_and_final_review(self):
        self.prepare_transition()
        backend = SyntheticStop(self.sha)
        result = self.transition()
        self.assertFalse(result["signal_sent"])
        self.assertEqual(result["advisory_action"], "REQUEST_STOP")
        self.assertEqual(result["reason"], "TARGET")
        path = self.root.parent / "simulation.jsonl"
        with patch.object(backend, "deliver", wraps=backend.deliver) as deliver:
            with stop.StopJournal(path, self.sha) as journal:
                phase = stop.run(backend, journal, self.sha, tf.digest(b"p"), tf.digest(b"w"),
                                 tuple(result["receipt_sha256s"]), iter(range(100)).__next__, lambda _: None)
            deliver.assert_called_once_with()
        self.assertEqual(phase, "STOPPED_REVIEW_REQUIRED")
        data = path.read_bytes()
        marker = (self.sha + "\n").encode()
        self.options = dict(journal_raw=data, expected_journal_sha256=tf.digest(data),
                            marker_raw=marker, expected_marker_sha256=tf.digest(marker),
                            confirm_stopped_copy=True)
        self.refresh()
        self.assertEqual(result["receipt_sha256s"], self.review()["receipt_sha256s"])

    def test_transition_delivery_failure_is_not_retried(self):
        self.prepare_transition()
        backend = SyntheticStop(self.sha)
        result = self.transition()
        path = self.root.parent / "simulation.jsonl"
        with patch.object(backend, "deliver", side_effect=OSError("unknown")) as deliver:
            with stop.StopJournal(path, self.sha) as journal:
                phase = stop.run(backend, journal, self.sha, tf.digest(b"p"), tf.digest(b"w"),
                                 tuple(result["receipt_sha256s"]), iter(range(100)).__next__, lambda _: None)
            deliver.assert_called_once_with()
        self.assertEqual(phase, "DEFERRED")
        with self.assertRaises(FileExistsError):
            stop.StopJournal(path, self.sha)

    def test_transition_requires_previous_bytes_even_with_new_pin(self):
        self.prepare_transition()
        for path in runtime.paths(self.root, 1)[::2]:
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with self.assertRaisesRegex(ValueError, "first observation changed"):
                self.transition(inspection_pins=self.inspections())
            path.write_bytes(original)

    def test_transition_rejects_partial_or_late_target(self):
        for settings in (dict(missing_frame="M5"), dict(observed=(1, 3)), dict(observed=(1, 2, 3))):
            with self.subTest(settings=settings):
                self.prepare_transition(**settings)
                with self.assertRaisesRegex(ValueError, "first two"):
                    self.transition()

    def test_transition_requires_retained_copies(self):
        self.prepare_transition()
        for changes in (dict(confirm_stopped_copies=1), dict(inspection_pins=self.pins[::-1]),
                        dict(samples=self.samples[:1]), dict(inspection_pins=self.pins[:1])):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.transition(**changes)

    def test_transition_rejects_invalid_health_scope_clock_or_counts(self):
        self.prepare_transition()
        for i in range(2):
            for changes in (dict(complete=1), dict(partial=True), dict(missing=1),
                            dict(now=self.start + 20), dict(monitor_time=self.start - 11),
                            dict(cpu=86), dict(ram_gib=1), dict(disk_gib=4), dict(cpu=10**400),
                            dict(controls_ok=False), dict(owner_scope_ok=False),
                            dict(monitor_persisted=False), dict(worker_exited=True)):
                samples = list(self.samples)
                samples[i] = replace(samples[i], **changes)
                with self.subTest(i=i, changes=changes), self.assertRaises(ValueError):
                    self.transition(samples=tuple(samples))

"""Cross-check a synthetic stopped copy without a broker, signals or a live worker."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import agent_native_mtf_campaign as campaign
from scripts import agent_native_mtf_operator as operator
from scripts import agent_native_mtf_runtime as runtime
from scripts import agent_timeframe_registry as tf
from scripts import cep04_stop_runner as stop
from scripts.cep04_stop_target import review_target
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
    def build(self, *, slots=6, observed=(1, 2), missing_frame=None, reverse=False):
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

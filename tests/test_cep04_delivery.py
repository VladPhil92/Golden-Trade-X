"""End-to-end synthetic stop, archive and native filesystem handoff."""
import hashlib
import io
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from scripts import cep04_delivery as delivery
from scripts import cep04_evidence_manifest as manifest
from scripts import cep04_stop_runner as stop


def digest(data):
    return hashlib.sha256(data).hexdigest()


PLAN = digest(b"plan")


class Synthetic:
    stopped = False

    def deliver(self):
        self.stopped = True
        return True

    def snapshot(self):
        return dict(marker_plan=PLAN, parent_exited=self.stopped,
                    workers_exited=self.stopped, inventory_stable=self.stopped,
                    exit_code=130 if self.stopped else None)


def bundle(journal, name="stop.jsonl"):
    entries = ((name, journal), ("private/sample.txt", b"synthetic"))
    paths = tuple(key for key, _ in entries)
    meta = manifest.build_manifest(entries, expected_paths=paths)
    target = io.BytesIO()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for key, data in entries:
            archive.writestr(key, data)
        archive.writestr("manifest.json", meta)
    raw = target.getvalue()
    return dict(raw=raw, expected_paths=paths, expected_zip_sha256=digest(raw),
                expected_manifest_sha256=digest(meta), expected_plan_sha256=PLAN,
                expected_journal_sha256=digest(journal))


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "destination"
        self.root.mkdir()
        path = self.root.parent / "journal"
        with stop.StopJournal(path, PLAN) as journal:
            stop.run(Synthetic(), journal, PLAN, digest(b"parent"), digest(b"worker"),
                     (digest(b"one"), digest(b"two")), iter(range(100)).__next__, lambda _: None)
        self.data = path.read_bytes()
        self.args = bundle(self.data)
        self.backend = delivery._adapter(os.name)
        self.pin = self.args["expected_zip_sha256"]
        self.stage, self.final = (self.root / n for n in delivery.posix.names(self.pin))

    def test_native_handoff_and_repetition(self):
        result = delivery.deliver(self.root, **self.args)
        self.assertEqual(result["status"], "DELIVERY_REVIEW_REQUIRED")
        self.assertEqual(result["file_count"], 2)
        self.assertTrue(self.final.samefile(self.stage))
        self.assertEqual(self.final.read_bytes(), self.args["raw"])
        self.assertNotIn("private", json.dumps(result))
        self.assertNotIn("destination", json.dumps(result))
        for key in ("acquisition_authorized", "training_authorized", "new_order_authorized",
                    "independent_copies", "durability_verified", "source_authenticity_verified"):
            self.assertIs(result[key], False)
        with self.assertRaises(FileExistsError):
            delivery.deliver(self.root, **self.args)
        self.assertEqual(self.final.read_bytes(), self.args["raw"])

    def test_bad_inputs_never_publish(self):
        bad = [dict(self.args, **{k: "0" * 64}) for k in self.args if k.endswith("_sha256")]
        bad.extend([dict(self.args, expected_paths=("stop.jsonl",)),
                    dict(self.args, raw=b"broken", expected_zip_sha256=digest(b"broken")),
                    bundle(self.data, "different.jsonl"), bundle(self.data + b"tail"),
                    bundle(self.data.replace(b"130", b"131")), bundle(b"x" * (stop.MAX_BYTES + 1))])
        with patch.object(self.backend, "publish_verified_zip") as publish:
            for args in bad:
                with self.subTest(pin=args["expected_zip_sha256"]), self.assertRaises(ValueError):
                    delivery.deliver(self.root, **args)
            publish.assert_not_called()

    def test_deferred_journal_with_valid_hashes(self):
        path = self.root.parent / "deferred"
        with stop.StopJournal(path, PLAN) as journal:
            backend = Synthetic()
            backend.stopped = True
            stop.run(backend, journal, PLAN, digest(b"parent"), digest(b"worker"),
                     (digest(b"one"), digest(b"two")), iter(range(100)).__next__, lambda _: None)
        with self.assertRaisesRegex(ValueError, "controlled stop"):
            delivery.deliver(self.root, **bundle(path.read_bytes()))
        self.assertFalse(list(self.root.iterdir()))

    def test_no_adoption_of_existing_copy(self):
        self.final.write_bytes(self.args["raw"])
        with self.assertRaises(FileExistsError):
            delivery.deliver(self.root, **self.args)
        self.assertFalse(self.stage.exists())
        self.assertEqual(self.final.read_bytes(), self.args["raw"])

    def test_failure_before_link(self):
        with patch.object(os, "link", side_effect=OSError("link failed")) as link:
            with self.assertRaises(OSError):
                delivery.deliver(self.root, **self.args)
            link.assert_called_once()
        self.assertTrue(self.stage.exists())
        self.assertFalse(self.final.exists())

    def test_distinct_identity_after_link(self):
        inspect = self.backend.inspect

        def substitute(root, pin):
            self.final.unlink()
            self.final.write_bytes(self.stage.read_bytes())
            return inspect(root, pin)

        with patch.object(self.backend, "inspect", side_effect=substitute):
            with self.assertRaisesRegex(OSError, "inventory changed"):
                delivery.deliver(self.root, **self.args)
        self.assertFalse(self.stage.samefile(self.final))

    def test_ambiguous_publication(self):
        for state in ("NOT_STARTED", "STAGED_REVIEW_REQUIRED", "CONFLICT_PRESERVE",
                      "FINAL_ONLY_REVIEW_REQUIRED"):
            with patch.object(self.backend, "publish_verified_zip", return_value=dict(
                    status=state, stage="MATCH", final="MATCH", zip_sha256=self.pin,
                    manifest_sha256=self.args["expected_manifest_sha256"])):
                with self.assertRaises(OSError):
                    delivery.deliver(self.root, **self.args)

    def test_invalid_destination_or_platform(self):
        for root in ("relative", self.root / ".." / "destination"):
            with self.assertRaises(ValueError):
                delivery.deliver(root, **self.args)
        with self.assertRaises(NotImplementedError):
            delivery._adapter("other")

    def _retained(self):
        raw = delivery.receipt_bytes(delivery.deliver(self.root, **self.args))
        return dict(self.args, receipt=raw, expected_receipt_sha256=digest(raw))

    def test_read_only_reconciliation(self):
        args = self._retained()
        with patch.object(self.backend, "publish_verified_zip") as publish:
            result = delivery.reconcile(self.root, **args)
            self.assertEqual(result, delivery.reconcile(self.root, **args))
            publish.assert_not_called()
        self.assertEqual(result["status"], "RECONCILED_REVIEW_REQUIRED")
        self.assertEqual(result["receipt_sha256"], args["expected_receipt_sha256"])
        self.assertFalse(any(v for k, v in result.items() if k.endswith("_authorized")))
        self.assertTrue(self.final.samefile(self.stage))
        self.assertEqual(self.final.read_bytes(), args["raw"])
        self.assertEqual(set(self.root.iterdir()), {self.stage, self.final})

    def test_reject_even_repinned_receipt(self):
        args = self._retained()
        raw = args["receipt"]
        for altered in (raw.rstrip(), raw.replace(b'"schema":1', b'"schema":true'),
                        raw.replace(b'false', b'true'), b'{"schema":1,' + raw[1:],
                        raw.replace(b'"file_count":2', b'"file_count":3'),
                        b"x" * 4097, bytearray(raw)):
            with self.subTest(length=len(altered)), self.assertRaises(ValueError):
                delivery.reconcile(self.root, **dict(args, receipt=altered,
                                                     expected_receipt_sha256=digest(altered)))

    def test_recheck_all_retained_inputs(self):
        args = self._retained()
        changes = [{key: "0" * 64} for key in args if key.endswith("_sha256")]
        changes.extend([dict(expected_paths=("stop.jsonl",)), dict(raw=b"changed")])
        with patch.object(self.backend, "inspect") as inspect:
            for change in changes:
                with self.subTest(field=next(iter(change))), self.assertRaises(ValueError):
                    delivery.reconcile(self.root, **dict(args, **change))
            inspect.assert_not_called()

    def test_missing_or_replaced_link_is_preserved(self):
        args = self._retained()
        self.final.unlink()
        with self.assertRaises(OSError):
            delivery.reconcile(self.root, **args)
        self.assertFalse(self.final.exists())
        self.final.write_bytes(args["raw"])
        with self.assertRaises(OSError):
            delivery.reconcile(self.root, **args)
        self.assertFalse(self.final.samefile(self.stage))
        self.assertEqual(self.stage.read_bytes(), args["raw"])

    def test_changed_linked_content_is_preserved(self):
        args = self._retained()
        self.final.write_bytes(b"changed")
        with self.assertRaises(OSError):
            delivery.reconcile(self.root, **args)
        self.assertEqual(self.stage.read_bytes(), b"changed")

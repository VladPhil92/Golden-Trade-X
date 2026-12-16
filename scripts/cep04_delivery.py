"""Offline handoff of a pinned stop journal in an immutable evidence ZIP."""
import hashlib
import io
import json
import os
import zipfile
from pathlib import Path

from scripts import cep04_publication as posix
from scripts import cep04_stop_runner as stop
from scripts import cep04_windows_publication as windows
from scripts.cep04_zip_review import review_zip


def _adapter(platform):
    if platform == "posix":
        return posix
    if platform == "nt":
        return windows
    raise NotImplementedError("unsupported publication platform")


def _linked(report):
    return (report.get("status") == "LINKED_REVIEW_REQUIRED"
            and report.get("stage") == report.get("final") == "MATCH")


def _destination(root):
    backend = _adapter(os.name)
    path = os.fspath(root)
    if (type(path) is not str or not Path(path).is_absolute()
            or ".." in Path(path).parts or "\x00" in path):
        raise ValueError("absolute publication directory required")
    return backend, path


def _verify(raw, expected_paths, expected_zip_sha256, expected_manifest_sha256,
            expected_plan_sha256, expected_journal_sha256):
    pins = dict(expected_paths=expected_paths, expected_zip_sha256=expected_zip_sha256,
                expected_manifest_sha256=expected_manifest_sha256)
    review = review_zip(raw, **pins)
    if "stop.jsonl" not in expected_paths:
        raise ValueError("missing stop journal")
    # Reopen only the verified immutable bytes. Never extract any archive member.
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        with archive.open("stop.jsonl") as stream:
            journal = stream.read(stop.MAX_BYTES + 1)
    digest = hashlib.sha256(journal).hexdigest()
    if (len(journal) > stop.MAX_BYTES or type(expected_journal_sha256) is not str
            or digest != expected_journal_sha256):
        raise ValueError("journal size or digest mismatch")
    replay = stop.inspect_bytes(journal, expected_plan_sha256)
    if (replay["status"] != "COMPLETE_REVIEW_REQUIRED"
            or replay["final"] != {"phase": "STOPPED_REVIEW_REQUIRED"}
            or replay["delivery_unknown"] or replay["uncommitted_tail_bytes"]):
        raise ValueError("controlled stop evidence incomplete")

    return pins, {
        "schema": 1, "status": "DELIVERY_REVIEW_REQUIRED",
        "content_status": review["status"], "publication_status": "LINKED_REVIEW_REQUIRED",
        "inspection_status": "LINKED_REVIEW_REQUIRED", "file_count": review["file_count"],
        "zip_sha256": expected_zip_sha256, "manifest_sha256": expected_manifest_sha256,
        "journal_sha256": digest, "plan_sha256": expected_plan_sha256,
        "last_record_sha256": replay["last_record_sha256"],
        "source_authenticity_verified": False, "durability_verified": False,
        "independent_copies": False, "acquisition_authorized": False,
        "training_authorized": False, "new_order_authorized": False,
    }


def deliver(root, raw, *, expected_paths, expected_zip_sha256,
            expected_manifest_sha256, expected_plan_sha256, expected_journal_sha256):
    """One attempt in an existing trusted, exclusive directory. Preserve on error."""
    backend, path = _destination(root)
    pins, receipt = _verify(raw, expected_paths, expected_zip_sha256, expected_manifest_sha256,
                            expected_plan_sha256, expected_journal_sha256)
    # Keep both public adapters' own checks at the write boundary.
    published = backend.publish_verified_zip(path, raw, **pins)
    if (not _linked(published) or published.get("zip_sha256") != expected_zip_sha256
            or published.get("manifest_sha256") != expected_manifest_sha256):
        raise OSError("ambiguous publication, preserve files")
    after = backend.inspect(path, expected_zip_sha256)
    if not _linked(after):
        raise OSError("post-publication inventory changed, preserve files")

    return receipt


def receipt_bytes(receipt):
    """Canonical transport for a successful delivery result. Does not attest its origin."""
    return (json.dumps(receipt, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                       allow_nan=False) + "\n").encode("ascii")


def reconcile(root, raw, *, receipt, expected_receipt_sha256, expected_paths,
              expected_zip_sha256, expected_manifest_sha256, expected_plan_sha256,
              expected_journal_sha256):
    """Read-only check against separately retained bytes and pins in an exclusive directory."""
    if (type(receipt) is not bytes or not 0 < len(receipt) <= 4096
            or type(expected_receipt_sha256) is not str
            or hashlib.sha256(receipt).hexdigest() != expected_receipt_sha256):
        raise ValueError("receipt size or digest mismatch")
    backend, path = _destination(root)
    _, rebuilt = _verify(raw, expected_paths, expected_zip_sha256, expected_manifest_sha256,
                         expected_plan_sha256, expected_journal_sha256)
    # Compare bytes directly. Duplicate keys and JSON true/1 equivalence cannot pass.
    if receipt != receipt_bytes(rebuilt):
        raise ValueError("receipt does not match the verified evidence")
    if not _linked(backend.inspect(path, expected_zip_sha256)):
        raise OSError("retained inventory ambiguous, preserve files")
    return {**rebuilt, "status": "RECONCILED_REVIEW_REQUIRED",
            "receipt_sha256": expected_receipt_sha256}

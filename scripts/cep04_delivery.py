"""Offline handoff of a pinned stop journal in an immutable evidence ZIP."""
import hashlib
import io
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


def deliver(root, raw, *, expected_paths, expected_zip_sha256,
            expected_manifest_sha256, expected_plan_sha256, expected_journal_sha256):
    """One attempt in an existing trusted, exclusive directory. Preserve on error."""
    backend = _adapter(os.name)
    path = os.fspath(root)
    if (type(path) is not str or not Path(path).is_absolute()
            or ".." in Path(path).parts or "\x00" in path):
        raise ValueError("absolute publication directory required")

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

    # Keep both public adapters' own checks at the write boundary.
    published = backend.publish_verified_zip(path, raw, **pins)
    if (not _linked(published) or published.get("zip_sha256") != expected_zip_sha256
            or published.get("manifest_sha256") != expected_manifest_sha256):
        raise OSError("ambiguous publication, preserve files")
    after = backend.inspect(path, expected_zip_sha256)
    if not _linked(after):
        raise OSError("post-publication inventory changed, preserve files")

    return {
        "schema": 1, "status": "DELIVERY_REVIEW_REQUIRED",
        "content_status": review["status"], "publication_status": published["status"],
        "inspection_status": after["status"], "file_count": review["file_count"],
        "zip_sha256": expected_zip_sha256, "manifest_sha256": expected_manifest_sha256,
        "journal_sha256": digest, "plan_sha256": expected_plan_sha256,
        "last_record_sha256": replay["last_record_sha256"],
        "source_authenticity_verified": False, "durability_verified": False,
        "independent_copies": False, "acquisition_authorized": False,
        "training_authorized": False, "new_order_authorized": False,
    }

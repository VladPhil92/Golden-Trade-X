"""Read-only CEP-04F ZIP review of immutable bytes; never extracts files."""
import hashlib
import io
import re
import stat
import zipfile
import zlib

from scripts import cep04_evidence_manifest as manifest

MAX_ZIP = 32 * 1024 * 1024
MAX_EXPANDED = 64 * 1024 * 1024
MAX_ENTRY = 16 * 1024 * 1024
MANIFEST = "manifest.json"
MAX_MANIFEST = manifest.MAX_FILES * 512 + 1024


def _pin(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _entry_limit(info):
    # The effective name must not hide a NUL or other normalization.
    if info.orig_filename != info.filename or info.is_dir():
        raise ValueError("ambiguous or directory ZIP entry")
    if info.create_system not in (0, 3):
        raise ValueError("unsupported ZIP platform metadata")
    kind = stat.S_IFMT(info.external_attr >> 16)
    if kind not in (0, stat.S_IFREG) or info.external_attr & 0x418:
        raise ValueError("nonregular ZIP entry")
    if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise ValueError("unsupported ZIP compression")
    allowed_flags = 0x808 | (6 if info.compress_type == zipfile.ZIP_DEFLATED else 0)
    if info.flag_bits & ~allowed_flags:
        raise ValueError("unsupported or encrypted ZIP flags")
    limit = MAX_MANIFEST if info.filename == MANIFEST else MAX_ENTRY
    if not 0 <= info.file_size <= limit or not 0 <= info.compress_size <= MAX_ZIP:
        raise ValueError("ZIP entry byte budget exceeded")
    return limit


def review_zip(raw, *, expected_paths, expected_zip_sha256, expected_manifest_sha256):
    """Verify transport, exact inventory and detached manifest pin, in memory."""
    if (type(raw) is not bytes or not 0 < len(raw) <= MAX_ZIP
            or not _pin(expected_zip_sha256) or _digest(raw) != expected_zip_sha256
            or not _pin(expected_manifest_sha256)):
        raise ValueError("ZIP transport or retained pin mismatch")
    if type(expected_paths) is not tuple or not 1 <= len(expected_paths) <= manifest.MAX_FILES:
        raise ValueError("invalid expected inventory")
    # Reuse the manifest's portable path and collision contract, not a second grammar.
    manifest.build_manifest(tuple((name, b"") for name in expected_paths),
                            expected_paths=expected_paths)
    expected = set(expected_paths) | {MANIFEST}
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            infos = archive.infolist()
            if len(infos) != len(expected) or {i.filename for i in infos} != expected:
                raise ValueError("unexpected ZIP inventory")
            for info in infos:
                _entry_limit(info)
            if sum(i.file_size for i in infos) > MAX_EXPANDED:
                raise ValueError("expanded ZIP byte budget exceeded")
            if sum(i.compress_size for i in infos) > len(raw):
                raise ValueError("compressed ZIP inventory inconsistent")
            blobs = {}
            for info in infos:
                with archive.open(info) as stream:
                    data = stream.read(info.file_size + 1)
                    if len(data) != info.file_size or stream.read(1):
                        raise ValueError("ZIP entry size mismatch")
                blobs[info.filename] = data
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError,
            OSError, UnicodeError, zlib.error) as exc:
        raise ValueError("invalid ZIP transport or entry") from exc
    result = manifest.review_manifest(
        tuple((name, blobs[name]) for name in expected_paths), expected_paths=expected_paths,
        manifest_raw=blobs[MANIFEST], expected_manifest_sha256=expected_manifest_sha256)
    return {**result, "status": "ZIP_MANIFEST_MATCH_REVIEW_REQUIRED",
            "zip_sha256": expected_zip_sha256, "zip_bytes": len(raw),
            "expanded_bytes": sum(len(value) for value in blobs.values())}

"""Offline manifest contract for supplied bytes; no filesystem or ZIP access."""
import hashlib
import json
import re

MAX_FILES = 4096
MAX_BYTES = 256 * 1024 * 1024
MAX_PATH = 240
RESERVED = {"manifest.json", "manifest.sha256"}
DEVICES = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)),
           *(f"lpt{i}" for i in range(1, 10))}


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _path(name):
    if type(name) is not str or not 1 <= len(name) <= MAX_PATH:
        raise ValueError("invalid evidence path")
    parts = name.split("/")
    for part in parts:
        if (not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}", part)
                or part.endswith(".") or part.split(".")[0].lower() in DEVICES):
            raise ValueError("nonportable evidence path")
    if parts[0].lower() in RESERVED:
        raise ValueError("manifest must be detached from payload inventory")
    return name


def _names(names):
    if type(names) is not tuple or not 1 <= len(names) <= MAX_FILES:
        raise ValueError("invalid inventory size")
    seen = set()
    prefixes = {}
    for name in names:
        name = _path(name)
        key = name.lower()
        if key in seen:
            raise ValueError("duplicate or case-colliding evidence path")
        seen.add(key)
        parts = name.split("/")
        for i in range(1, len(parts) + 1):
            prefix = "/".join(parts[:i])
            if prefixes.setdefault(prefix.lower(), prefix) != prefix:
                raise ValueError("inconsistent directory spelling")
    for key in seen:
        parts = key.split("/")
        if any("/".join(parts[:i]) in seen for i in range(1, len(parts))):
            raise ValueError("file and directory collision")
    return set(names)


def build_manifest(entries, *, expected_paths):
    """Canonical manifest over independently enumerated, immutable payloads."""
    expected = _names(expected_paths)
    if type(entries) is not tuple or not 1 <= len(entries) <= MAX_FILES:
        raise ValueError("invalid evidence entries")
    if any(type(item) is not tuple or len(item) != 2 for item in entries):
        raise ValueError("invalid evidence entry")
    if _names(tuple(name for name, _ in entries)) != expected:
        raise ValueError("evidence inventory differs from expected inventory")
    total = 0
    rows = []
    for name, raw in sorted(entries):
        if type(raw) is not bytes:
            raise ValueError("immutable evidence bytes required")
        total += len(raw)
        if total > MAX_BYTES:
            raise ValueError("evidence byte budget exceeded")
        rows.append({"path": name, "size_bytes": len(raw), "sha256": _digest(raw)})
    manifest = {"schema": 1, "model": "GTX_CEP04E_MANIFEST_V1",
                "files": rows, "total_bytes": total}
    return (json.dumps(manifest, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=True) + "\n").encode("ascii")


def review_manifest(entries, *, expected_paths, manifest_raw, expected_manifest_sha256):
    """Require detached retained pin and byte-for-byte canonical reconstruction."""
    if (type(expected_manifest_sha256) is not str
            or not re.fullmatch(r"[0-9a-f]{64}", expected_manifest_sha256)
            or type(manifest_raw) is not bytes
            or len(manifest_raw) > MAX_FILES * 512 + 1024
            or _digest(manifest_raw) != expected_manifest_sha256):
        raise ValueError("manifest transport pin mismatch")
    if build_manifest(entries, expected_paths=expected_paths) != manifest_raw:
        raise ValueError("manifest differs from reconstructed evidence")
    return {"status": "MANIFEST_MATCH_REVIEW_REQUIRED",
            "manifest_sha256": expected_manifest_sha256,
            "file_count": len(entries), "source_authenticity_verified": False,
            "acquisition_authorized": False, "training_authorized": False,
            "new_order_authorized": False}

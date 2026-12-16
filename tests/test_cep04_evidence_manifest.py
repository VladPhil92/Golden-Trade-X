"""Synthetic bytes only; no original evidence is accessed or modified."""
import hashlib

import pytest

from scripts import cep04_evidence_manifest as m

ENTRIES = (("logs/stop.json", b"{}"), ("plan.json", b"plan"))
PATHS = tuple(name for name, _ in ENTRIES)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def test_deterministic_detached_manifest():
    raw = m.build_manifest(ENTRIES, expected_paths=PATHS)
    assert raw == m.build_manifest(ENTRIES[::-1], expected_paths=PATHS[::-1])
    result = m.review_manifest(ENTRIES, expected_paths=PATHS, manifest_raw=raw,
                               expected_manifest_sha256=digest(raw))
    assert result["status"] == "MANIFEST_MATCH_REVIEW_REQUIRED"
    assert all(result[key] is False for key in result if key.endswith(("authorized", "verified")))
    assert ENTRIES[0][1] == b"{}"


@pytest.mark.parametrize("name", ["../x", "/x", "C:/x", "a\\x", "a//b", "a/./b",
                                  "NUL.txt", "COM1.log", "a.", "a b", "manifest.json",
                                  "Manifest.SHA256", "manifest.json/x", "a/../x", "a/é.txt", "a\x00b"])
def test_nonportable_or_reserved_path(name):
    with pytest.raises(ValueError):
        m.build_manifest(((name, b"x"),), expected_paths=(name,))


@pytest.mark.parametrize("names", [("a", "a"), ("a", "A"), ("a", "a/b"),
                                   ("Dir/a", "dir/b")])
def test_ambiguous_inventory(names):
    with pytest.raises(ValueError):
        m.build_manifest(tuple((name, b"x") for name in names), expected_paths=names)


@pytest.mark.parametrize("entries", [ENTRIES[:1], ENTRIES + (("extra", b""),),
                                     (ENTRIES[0], ENTRIES[0]),
                                     ((PATHS[0], bytearray(b"{}")), ENTRIES[1])])
def test_wrong_inventory_or_mutable_bytes(entries):
    with pytest.raises(ValueError):
        m.build_manifest(entries, expected_paths=PATHS)


def test_payload_tampering_with_unchanged_size():
    raw = m.build_manifest(ENTRIES, expected_paths=PATHS)
    with pytest.raises(ValueError):
        m.review_manifest(((PATHS[0], b"[]"), ENTRIES[1]), expected_paths=PATHS,
                          manifest_raw=raw, expected_manifest_sha256=digest(raw))


def test_manifest_rewritten_even_with_new_pin():
    raw = m.build_manifest(ENTRIES, expected_paths=PATHS) + b" "
    with pytest.raises(ValueError):
        m.review_manifest(ENTRIES, expected_paths=PATHS, manifest_raw=raw,
                          expected_manifest_sha256=digest(raw))


def test_wrong_detached_pin():
    raw = m.build_manifest(ENTRIES, expected_paths=PATHS)
    with pytest.raises(ValueError):
        m.review_manifest(ENTRIES, expected_paths=PATHS, manifest_raw=raw,
                          expected_manifest_sha256="0" * 64)


def test_byte_budget(monkeypatch):
    monkeypatch.setattr(m, "MAX_BYTES", 1)
    with pytest.raises(ValueError):
        m.build_manifest(ENTRIES, expected_paths=PATHS)

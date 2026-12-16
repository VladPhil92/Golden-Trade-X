"""Synthetic archives only; all review operations use immutable bytes."""
import hashlib
import io
import stat
import struct
import zipfile

import pytest

from scripts import cep04_evidence_manifest as manifest
from scripts import cep04_zip_review as review

PAYLOAD = (("abc", b"payload"), ("logs/stop.json", b"{}"))
PATHS = tuple(name for name, _ in PAYLOAD)
MANIFEST = manifest.build_manifest(PAYLOAD, expected_paths=PATHS)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def archive(entries=PAYLOAD, *, manifest_raw=MANIFEST, compression=zipfile.ZIP_STORED):
    target = io.BytesIO()
    with zipfile.ZipFile(target, "w", compression=compression) as z:
        for name, data in entries:
            z.writestr(name, data)
        z.writestr("manifest.json", manifest_raw)
    return target.getvalue()


def check(raw, **overrides):
    args = dict(expected_paths=PATHS, expected_zip_sha256=digest(raw),
                expected_manifest_sha256=digest(MANIFEST))
    args.update(overrides)
    return review.review_zip(raw, **args)


@pytest.mark.parametrize("compression", [zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED])
def test_valid_archive(compression):
    raw = archive(compression=compression)
    result = check(raw)
    assert result["status"] == "ZIP_MANIFEST_MATCH_REVIEW_REQUIRED"
    assert result["file_count"] == 2
    assert result["zip_sha256"] == digest(raw)
    assert all(result[key] is False for key in result if key.endswith(("authorized", "verified")))


@pytest.mark.parametrize("overrides", [{"expected_zip_sha256": "0" * 64},
    {"expected_manifest_sha256": "0" * 64}, {"expected_paths": ("abc",)},
    {"expected_paths": ("abc", "ABC")}, {"expected_paths": ["abc"]},
    {"expected_paths": ("../abc",)}, {"expected_paths": ("manifest.json",)}])
def test_bad_pins_or_inventory(overrides):
    with pytest.raises(ValueError):
        check(archive(), **overrides)


@pytest.mark.parametrize("entries", [PAYLOAD[:1], PAYLOAD + (("extra", b"x"),),
    (("ABC", b"payload"), PAYLOAD[1]), (("../abc", b"payload"), PAYLOAD[1]),
    (("abc", b"PAYLOAD"), PAYLOAD[1])])
def test_missing_extra_unsafe_or_tampered(entries):
    with pytest.raises(ValueError):
        check(archive(entries))


def test_duplicate_names():
    with pytest.warns(UserWarning):
        raw = archive((PAYLOAD[0], PAYLOAD[0]))
    with pytest.raises(ValueError):
        check(raw)


@pytest.mark.parametrize("mode", [stat.S_IFLNK, stat.S_IFDIR, stat.S_IFIFO, stat.S_IFCHR])
def test_nonregular_entry(mode):
    info = zipfile.ZipInfo("abc")
    info.create_system = 3
    info.external_attr = (mode | 0o600) << 16
    with pytest.raises(ValueError):
        check(archive(((info, b"payload"), PAYLOAD[1])))


@pytest.mark.parametrize("attr", [0x10, 0x400, 0x08])
def test_nonregular_dos_attributes(attr):
    info = zipfile.ZipInfo("abc")
    info.create_system = 0
    info.external_attr = attr
    with pytest.raises(ValueError):
        check(archive(((info, b"payload"), PAYLOAD[1])))


def test_nul_alias():
    raw = archive((("abcX", b"payload"), PAYLOAD[1])).replace(b"abcX", b"abc\x00")
    with pytest.raises(ValueError):
        check(raw)


def test_crc_corruption():
    raw = archive().replace(b"payload", b"PAYLOAD", 1)
    with pytest.raises(ValueError):
        check(raw)


@pytest.mark.parametrize("flag", [1, 64, 8192])
def test_unsupported_flags(flag):
    raw = bytearray(archive())
    for sig, off in [(b"PK\x03\x04", 6), (b"PK\x01\x02", 8)]:
        pos = raw.index(sig) + off
        struct.pack_into("<H", raw, pos, flag)
    with pytest.raises(ValueError):
        check(bytes(raw))


def test_unsupported_compression():
    with pytest.raises(ValueError):
        check(archive(compression=zipfile.ZIP_BZIP2))


@pytest.mark.parametrize("limit", ["MAX_ZIP", "MAX_ENTRY", "MAX_EXPANDED", "MAX_MANIFEST"])
def test_byte_budgets(monkeypatch, limit):
    raw = archive()
    monkeypatch.setattr(review, limit, 1)
    with pytest.raises(ValueError):
        check(raw)


def test_rewritten_manifest_with_new_pin():
    wrong = MANIFEST + b" "
    with pytest.raises(ValueError):
        check(archive(manifest_raw=wrong), expected_manifest_sha256=digest(wrong))


def test_truncated_zip():
    with pytest.raises(ValueError):
        check(archive()[:-10])

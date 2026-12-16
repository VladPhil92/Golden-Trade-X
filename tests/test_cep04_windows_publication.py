"""Synthetic backend checks everywhere; native cases only on Windows."""
import hashlib
import io
import os
import zipfile
from pathlib import Path

import pytest

from scripts import cep04_evidence_manifest as manifest
from scripts import cep04_windows_publication as w

RAW = b'fixture'
PIN = hashlib.sha256(RAW).hexdigest()
ROOT = Path('fixture')


class Fake:
    def __init__(self):
        self.files = {}
        self.fail = False

    def read(self, path, pin):
        return self.files.get(path, ('ABSENT', None))

    def write_new(self, path, raw):
        assert path not in self.files and raw == RAW
        self.files[path] = ('MATCH', 1)

    def link(self, stage, final):
        if self.fail:
            raise OSError('synthetic failure')
        assert final not in self.files
        self.files[final] = self.files[stage]


def test_publish_and_no_retry():
    f = Fake()
    assert w._publish(f, ROOT, RAW, PIN)['status'] == 'LINKED_REVIEW_REQUIRED'
    with pytest.raises(FileExistsError):
        w._publish(f, ROOT, RAW, PIN)


def test_failed_link_preserves_stage():
    f = Fake()
    f.fail = True
    with pytest.raises(OSError):
        w._publish(f, ROOT, RAW, PIN)
    assert w._inspect(f, ROOT, PIN)['status'] == 'STAGED_REVIEW_REQUIRED'


@pytest.mark.parametrize('pair', [(('MATCH', 1), ('MATCH', 2)),
                                  (('MATCH', None), ('MATCH', None)),
                                  (('INVALID', None), ('ABSENT', None))])
def test_conflicting_inventory(pair):
    f = Fake()
    f.files = dict(zip((ROOT / n for n in w.posix.names(PIN)), pair))
    assert w._inspect(f, ROOT, PIN)['status'] == 'CONFLICT_PRESERVE'
    with pytest.raises(FileExistsError):
        w._publish(f, ROOT, RAW, PIN)


def test_bad_pin_before_write():
    f = Fake()
    with pytest.raises(ValueError):
        w._publish(f, ROOT, b'other', PIN)
    assert not f.files


@pytest.mark.skipif(os.name == 'nt', reason='non-Windows boundary')
def test_non_windows_refuses():
    with pytest.raises(NotImplementedError):
        w.Native()


def test_zip_rejected_before_native(monkeypatch):
    def fail():
        pytest.fail('native backend must not be initialized')
    monkeypatch.setattr(w, 'Native', fail)
    with pytest.raises(ValueError):
        w.publish_verified_zip(ROOT, RAW, expected_paths=('a',),
                               expected_zip_sha256=PIN, expected_manifest_sha256=PIN)


@pytest.mark.skipif(os.name != 'nt', reason='native Windows NTFS')
def test_native_verified_zip(tmp_path):
    mf = manifest.build_manifest((('a', RAW),), expected_paths=('a',))
    target = io.BytesIO()
    with zipfile.ZipFile(target, 'w') as archive:
        archive.writestr('a', RAW)
        archive.writestr('manifest.json', mf)
    raw = target.getvalue()
    pin = hashlib.sha256(raw).hexdigest()
    args = dict(expected_paths=('a',), expected_zip_sha256=pin,
                expected_manifest_sha256=hashlib.sha256(mf).hexdigest())
    result = w.publish_verified_zip(tmp_path, raw, **args)
    assert result['status'] == 'LINKED_REVIEW_REQUIRED'
    assert result['durability_verified'] is False
    assert (tmp_path / w.posix.names(pin)[1]).read_bytes() == raw
    with pytest.raises(FileExistsError):
        w.publish_verified_zip(tmp_path, raw, **args)


@pytest.mark.skipif(os.name != 'nt', reason='native Windows NTFS')
def test_native_conflict_preservation(tmp_path):
    stage, final = w.posix.names(PIN)
    (tmp_path / final).write_bytes(b'original')
    backend = w.Native()
    with backend.directory(tmp_path) as root:
        with pytest.raises(FileExistsError):
            w._publish(backend, root, RAW, PIN)
    assert (tmp_path / final).read_bytes() == b'original'
    assert not (tmp_path / stage).exists()


@pytest.mark.skipif(os.name != 'nt', reason='native Windows NTFS')
def test_native_directory_entry_refused(tmp_path):
    (tmp_path / w.posix.names(PIN)[0]).mkdir()
    assert w.inspect(tmp_path, PIN)['status'] == 'CONFLICT_PRESERVE'

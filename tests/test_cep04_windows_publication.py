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


@pytest.mark.parametrize('root', [r'C:relative', r'\server\share', 'C:\\',
    r'C:\safe\..\other', r'C:\safe\.\other', r'C:\safe\\other',
    r'C:\safe\alias.', r'C:\safe\alias ', r'C:\safe\CON.txt',
    r'C:\safe\COM¹', r'C:\safe\file:stream', 'C:/safe/other', 'C:\\safe\\a\x00b'])
def test_ambiguous_directory_chain_refused(root):
    with pytest.raises(ValueError):
        w._directory_chain(root)


def test_directory_chain_preserves_prefixes():
    chain = w._directory_chain(r'C:\Users\Evidence Folder')
    assert tuple(map(str, chain)) == ('C:\\', r'C:\Users', r'C:\Users\Evidence Folder')


def test_directory_chain_handles_retained_and_closed_on_rejection():
    backend = object.__new__(w.Native)
    opened, closed = [], []
    backend.drive = lambda anchor: 3
    def open_prefix(path, access, share, disposition):
        assert (access, share, disposition) == (0x80, 3, 3)
        assert not closed
        opened.append(str(path))
        return len(opened)
    def metadata(handle, *, directory):
        assert directory
        if handle == 3:
            raise ValueError('synthetic reparse')
        return (1, 0, handle), 0
    backend.open, backend.metadata, backend.close = open_prefix, metadata, closed.append
    with pytest.raises(ValueError, match='reparse'):
        with backend.directory(r'C:\Users\alias\child'):
            pytest.fail('unsafe prefix must not be traversed')
    assert opened == ['C:\\', r'C:\Users', r'C:\Users\alias']
    assert closed == [3, 2, 1]


def test_only_explicit_open_absence_is_missing():
    from contextlib import contextmanager
    backend = object.__new__(w.Native)
    @contextmanager
    def missing(path):
        raise w._MissingEntry()
        yield  # pragma: no cover
    backend.stream = missing
    assert backend.read(ROOT, PIN) == ('ABSENT', None)
    class Broken:
        def read(self, limit):
            error = OSError('synthetic read failure')
            error.winerror = 2
            raise error
    @contextmanager
    def broken(path):
        yield Broken(), 1
    backend.metadata = lambda handle: ((1, 0, 1), len(RAW))
    backend.stream = broken
    assert backend.read(ROOT, PIN) == ('INVALID', None)


@pytest.mark.skipif(os.name != 'nt', reason='native Windows NTFS')
@pytest.mark.parametrize('where', ['leaf', 'ancestor'])
def test_native_junction_refused(tmp_path, where):
    import _winapi

    target = tmp_path / 'target'
    target.mkdir()
    child = target / 'child'
    child.mkdir()
    stage, _ = w.posix.names(PIN)
    alias = tmp_path / (stage if where == 'leaf' else 'alias')
    _winapi.CreateJunction(str(target), str(alias))
    try:
        assert os.path.isjunction(alias)
        if where == 'leaf':
            assert w.inspect(tmp_path, PIN)['status'] == 'CONFLICT_PRESERVE'
        else:
            with pytest.raises(ValueError, match='reparse'):
                w.inspect(alias / 'child', PIN)
        assert list(child.iterdir()) == []
    finally:
        alias.rmdir()


@pytest.mark.skipif(os.name != 'nt', reason='native Windows NTFS')
@pytest.mark.parametrize('after', [False, True])
def test_native_link_failure_preserves(tmp_path, monkeypatch, after):
    backend = w.Native()
    real_link = backend.link
    def fail(stage, final):
        if after:
            real_link(stage, final)
        raise OSError('synthetic link interruption')
    monkeypatch.setattr(backend, 'link', fail)
    with backend.directory(tmp_path) as root:
        with pytest.raises(OSError, match='interruption'):
            w._publish(backend, root, RAW, PIN)
    result = w.inspect(tmp_path, PIN)
    assert result['status'] == ('LINKED_REVIEW_REQUIRED' if after else 'STAGED_REVIEW_REQUIRED')
    assert result['durability_verified'] is False
    stage, final = w.posix.names(PIN)
    assert (tmp_path / stage).read_bytes() == RAW
    assert (tmp_path / final).exists() is after

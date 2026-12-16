import hashlib
import os
import pytest
from scripts import cep04_publication as p

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX backend only")

RAW = b'synthetic retained ZIP bytes'
PIN = hashlib.sha256(RAW).hexdigest()
STAGE, FINAL = p.names(PIN)


def test_publish(tmp_path):
    assert p.inspect(tmp_path, PIN)['status'] == 'NOT_STARTED'
    out = p._publish(tmp_path, RAW, PIN)
    assert out['status'] == 'LINKED_REVIEW_REQUIRED'
    assert (tmp_path / FINAL).read_bytes() == RAW
    assert (tmp_path / STAGE).stat().st_ino == (tmp_path / FINAL).stat().st_ino
    assert out['new_order_authorized'] is False


@pytest.mark.parametrize('name', [STAGE, FINAL])
def test_collision_preserves(tmp_path, name):
    path = tmp_path / name
    path.write_bytes(b'original')
    with pytest.raises(FileExistsError):
        p._publish(tmp_path, RAW, PIN)
    assert path.read_bytes() == b'original'


def test_no_retry(tmp_path):
    p._publish(tmp_path, RAW, PIN)
    with pytest.raises(FileExistsError):
        p._publish(tmp_path, RAW, PIN)
    assert p.inspect(tmp_path, PIN)['status'] == 'LINKED_REVIEW_REQUIRED'


def test_before_link_failure(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise OSError('synthetic link failure')
    monkeypatch.setattr(os, 'link', fail)
    with pytest.raises(OSError):
        p._publish(tmp_path, RAW, PIN)
    assert p.inspect(tmp_path, PIN)['status'] == 'STAGED_REVIEW_REQUIRED'
    assert not (tmp_path / FINAL).exists()


def test_after_link_fsync_failure(tmp_path, monkeypatch):
    real = os.fsync
    count = 0
    def fail(fd):
        nonlocal count
        count += 1
        if count == 3:
            raise OSError('synthetic directory sync failure')
        real(fd)
    monkeypatch.setattr(os, 'fsync', fail)
    with pytest.raises(OSError):
        p._publish(tmp_path, RAW, PIN)
    assert p.inspect(tmp_path, PIN)['status'] == 'LINKED_REVIEW_REQUIRED'


def test_partial_preserved(tmp_path):
    (tmp_path / STAGE).write_bytes(RAW[:4])
    assert p.inspect(tmp_path, PIN)['status'] == 'CONFLICT_PRESERVE'
    with pytest.raises(FileExistsError):
        p._publish(tmp_path, RAW, PIN)
    assert (tmp_path / STAGE).read_bytes() == RAW[:4]


def test_symlink_rejected(tmp_path):
    target = tmp_path / 'original'
    target.write_bytes(RAW)
    (tmp_path / FINAL).symlink_to(target)
    assert p.inspect(tmp_path, PIN)['status'] == 'CONFLICT_PRESERVE'
    with pytest.raises(FileExistsError):
        p._publish(tmp_path, RAW, PIN)
    assert target.read_bytes() == RAW


def test_distinct_equal_bytes_not_same_link(tmp_path):
    (tmp_path / STAGE).write_bytes(RAW)
    (tmp_path / FINAL).write_bytes(RAW)
    assert p.inspect(tmp_path, PIN)['status'] == 'CONFLICT_PRESERVE'


def test_final_only(tmp_path):
    (tmp_path / FINAL).write_bytes(RAW)
    assert p.inspect(tmp_path, PIN)['status'] == 'FINAL_ONLY_REVIEW_REQUIRED'


@pytest.mark.parametrize('raw,pin', [(b'bad', PIN), (RAW, '../bad'), (b'', hashlib.sha256(b'').hexdigest())])
def test_invalid_input_no_writes(tmp_path, raw, pin):
    with pytest.raises(ValueError):
        p._publish(tmp_path, raw, pin)
    assert list(tmp_path.iterdir()) == []


def test_fifo_no_block(tmp_path):
    os.mkfifo(tmp_path / STAGE)
    assert p.inspect(tmp_path, PIN)['status'] == 'CONFLICT_PRESERVE'


def test_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(p, 'MAX_BYTES', 1)
    with pytest.raises(ValueError):
        p._publish(tmp_path, RAW, PIN)
    assert not list(tmp_path.iterdir())


def test_root_symlink_rejected(tmp_path):
    real = tmp_path / 'real'
    real.mkdir()
    alias = tmp_path / 'alias'
    alias.symlink_to(real, target_is_directory=True)
    with pytest.raises(OSError):
        p._publish(alias, RAW, PIN)
    assert not list(real.iterdir())


def test_review_before_filesystem(tmp_path):
    with pytest.raises(ValueError):
        p.publish_verified_zip(tmp_path, RAW, expected_paths=('a',),
                               expected_zip_sha256=PIN, expected_manifest_sha256=PIN)
    assert not list(tmp_path.iterdir())


def test_verified_zip_handoff(tmp_path):
    import io
    import zipfile
    from scripts import cep04_evidence_manifest as manifest

    entries = (('a', b'example'),)
    mf = manifest.build_manifest(entries, expected_paths=('a',))
    target = io.BytesIO()
    with zipfile.ZipFile(target, 'w') as archive:
        archive.writestr('a', b'example')
        archive.writestr('manifest.json', mf)
    raw = target.getvalue()
    zp = hashlib.sha256(raw).hexdigest()
    mp = hashlib.sha256(mf).hexdigest()
    with pytest.raises(ValueError):
        p.publish_verified_zip(tmp_path, raw, expected_paths=('a',),
                               expected_zip_sha256=zp, expected_manifest_sha256=PIN)
    assert not list(tmp_path.iterdir())
    out = p.publish_verified_zip(tmp_path, raw, expected_paths=('a',),
                                 expected_zip_sha256=zp, expected_manifest_sha256=mp)
    assert out['status'] == 'LINKED_REVIEW_REQUIRED'
    assert out['manifest_sha256'] == mp
    assert (tmp_path / p.names(zp)[1]).read_bytes() == raw

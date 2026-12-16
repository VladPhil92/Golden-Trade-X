"""POSIX-only publication of pinned bytes in a trusted, exclusive directory."""
import hashlib
import os
import re
import stat
from pathlib import Path

MAX_BYTES = 32 * 1024 * 1024


def names(pin):
    if type(pin) is not str or not re.fullmatch(r'[0-9a-f]{64}', pin):
        raise ValueError('invalid pin')
    return pin + '.pending', pin + '.zip'


def _root(root):
    # Prototype uses directory-relative descriptors; not a Windows implementation.
    if (os.name != 'posix' or not hasattr(os, 'O_NOFOLLOW')
            or not hasattr(os, 'O_DIRECTORY') or not hasattr(os, 'O_NONBLOCK')):
        raise NotImplementedError('POSIX directory descriptor required')
    return os.open(Path(root), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)


def _read(fd, name, pin):
    try:
        f = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    except FileNotFoundError:
        return 'ABSENT', None
    except OSError:
        return 'INVALID', None
    with os.fdopen(f, 'rb') as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= MAX_BYTES:
            return 'INVALID', None
        raw = stream.read(MAX_BYTES + 1)
        after = os.fstat(stream.fileno())
        if (before.st_size != len(raw) or before.st_size != after.st_size
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns
                or hashlib.sha256(raw).hexdigest() != pin):
            return 'INVALID', None
        return 'MATCH', (after.st_dev, after.st_ino)


def _inspect_at(fd, pin):
    stage, final = names(pin)
    s, sid = _read(fd, stage, pin)
    f, fid = _read(fd, final, pin)
    if s == f == 'ABSENT':
        status = 'NOT_STARTED'
    elif s == 'MATCH' and f == 'ABSENT':
        status = 'STAGED_REVIEW_REQUIRED'
    elif f == 'MATCH' and s == 'ABSENT':
        status = 'FINAL_ONLY_REVIEW_REQUIRED'
    elif s == f == 'MATCH' and sid == fid:
        status = 'LINKED_REVIEW_REQUIRED'
    else:
        status = 'CONFLICT_PRESERVE'
    return {'status': status, 'stage': s, 'final': f,
            'acquisition_authorized': False, 'training_authorized': False,
            'new_order_authorized': False}


def inspect(root, pin):
    names(pin)
    fd = _root(root)
    try:
        return _inspect_at(fd, pin)
    finally:
        os.close(fd)


def _publish(root, raw, pin):
    """One attempt only. Caller must guarantee exclusive trusted directory."""
    stage, final = names(pin)
    if (type(raw) is not bytes or not 0 < len(raw) <= MAX_BYTES
            or hashlib.sha256(raw).hexdigest() != pin):
        raise ValueError('payload pin or size mismatch')
    fd = _root(root)
    try:
        # Existing or ambiguous files require manual review, not retries.
        if any(_read(fd, n, pin)[0] != 'ABSENT' for n in (stage, final)):
            raise FileExistsError('preserve existing publication files')
        f = os.open(stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                    0o600, dir_fd=fd)
        with os.fdopen(f, 'wb') as stream:
            if stream.write(raw) != len(raw):
                raise OSError('short write')
            stream.flush()
            os.fsync(stream.fileno())
        os.fsync(fd)
        s, sid = _read(fd, stage, pin)
        if s != 'MATCH':
            raise OSError('stage verification failed')
        # Atomic no-clobber namespace operation on a supporting filesystem.
        os.link(stage, final, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
        os.fsync(fd)
        if _read(fd, final, pin) != ('MATCH', sid):
            raise OSError('publication verification failed')
        # Keep both names: no automatic cleanup, adoption or retry.
        result = _inspect_at(fd, pin)
        if result['status'] != 'LINKED_REVIEW_REQUIRED':
            raise OSError('publication inventory changed')
        return result
    finally:
        os.close(fd)


def publish_verified_zip(root, raw, *, expected_paths, expected_zip_sha256,
                         expected_manifest_sha256):
    """Review ZIP before any filesystem action; do not grant runtime authority."""
    from scripts.cep04_zip_review import review_zip

    review = review_zip(raw, expected_paths=expected_paths,
                        expected_zip_sha256=expected_zip_sha256,
                        expected_manifest_sha256=expected_manifest_sha256)
    result = _publish(root, raw, expected_zip_sha256)
    return {**result, 'zip_sha256': review['zip_sha256'],
            'manifest_sha256': review['manifest_sha256']}

"""Windows NTFS candidate; only for a trusted exclusive local directory."""
import hashlib
import os
import re
from contextlib import contextmanager
from pathlib import Path

from scripts import cep04_publication as posix
from scripts.cep04_zip_review import review_zip

MAX_BYTES = posix.MAX_BYTES


class Native:
    def __init__(self):
        if os.name != 'nt':
            raise NotImplementedError('native Windows required')
        import ctypes as c
        from ctypes import wintypes as w

        class Info(c.Structure):
            _fields_ = [('attrs', w.DWORD), ('created', w.FILETIME),
                        ('accessed', w.FILETIME), ('written', w.FILETIME),
                        ('volume', w.DWORD), ('size_hi', w.DWORD),
                        ('size_lo', w.DWORD), ('links', w.DWORD),
                        ('id_hi', w.DWORD), ('id_lo', w.DWORD)]

        self.c, self.w, self.Info = c, w, Info
        k = c.WinDLL('kernel32', use_last_error=True)
        self.create = k.CreateFileW
        self.create.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID,
                                w.DWORD, w.DWORD, w.HANDLE]
        self.create.restype = w.HANDLE
        self.close = k.CloseHandle
        self.close.argtypes, self.close.restype = [w.HANDLE], w.BOOL
        self.info = k.GetFileInformationByHandle
        self.info.argtypes, self.info.restype = [w.HANDLE, c.POINTER(Info)], w.BOOL
        self.volume = k.GetVolumeInformationByHandleW
        self.volume.argtypes = [w.HANDLE, w.LPWSTR, w.DWORD, w.LPDWORD,
                                w.LPDWORD, w.LPDWORD, w.LPWSTR, w.DWORD]
        self.volume.restype = w.BOOL
        self.drive = k.GetDriveTypeW
        self.drive.argtypes, self.drive.restype = [w.LPCWSTR], w.UINT

    def open(self, path, access, share, disposition):
        handle = self.create(str(path), access, share, None, disposition,
                             0x02200000, None)  # BACKUP_SEMANTICS | OPEN_REPARSE_POINT
        if handle == self.c.c_void_p(-1).value:
            raise self.c.WinError(self.c.get_last_error())
        return handle

    def metadata(self, handle, *, directory=False):
        row = self.Info()
        if not self.info(handle, self.c.byref(row)):
            raise self.c.WinError(self.c.get_last_error())
        if (row.attrs & 0x440 or bool(row.attrs & 0x10) != directory
                or not (row.id_hi or row.id_lo)):
            raise ValueError('reparse, device or ambiguous file identity')
        return ((row.volume, row.id_hi, row.id_lo), (row.size_hi << 32) | row.size_lo)

    @contextmanager
    def directory(self, root):
        path = Path(root)
        if (not path.is_absolute() or not re.fullmatch(r'[A-Za-z]:', path.drive)
                or '..' in path.parts or self.drive(path.anchor) != 3):
            raise ValueError('absolute local fixed drive required')
        # Keep the directory open without delete sharing. Ancestors must be trusted.
        handle = self.open(path, 0x80, 3, 3)
        try:
            self.metadata(handle, directory=True)
            fs = self.c.create_unicode_buffer(32)
            if not self.volume(handle, None, 0, None, None, None, fs, len(fs)):
                raise self.c.WinError(self.c.get_last_error())
            if fs.value != 'NTFS':
                raise ValueError('NTFS required')
            yield path
        finally:
            self.close(handle)

    @contextmanager
    def stream(self, path, *, write=False):
        import msvcrt
        # CREATE_NEW for staging, OPEN_EXISTING for review; no write/delete sharing.
        handle = self.open(path, 0x40000000 if write else 0x80000000, 1,
                           1 if write else 3)
        try:
            self.metadata(handle)
            fd = msvcrt.open_osfhandle(handle, os.O_BINARY | (os.O_WRONLY if write else os.O_RDONLY))
        except BaseException:
            self.close(handle)
            raise
        with os.fdopen(fd, 'wb' if write else 'rb') as stream:
            yield stream, handle

    def read(self, path, pin):
        try:
            with self.stream(path) as (stream, handle):
                before = self.metadata(handle)
                if not 0 < before[1] <= MAX_BYTES:
                    return 'INVALID', None
                raw = stream.read(MAX_BYTES + 1)
                if (before != self.metadata(handle) or len(raw) != before[1]
                        or hashlib.sha256(raw).hexdigest() != pin):
                    return 'INVALID', None
                return 'MATCH', before[0]
        except OSError as exc:
            return ('ABSENT' if getattr(exc, 'winerror', None) == 2 else 'INVALID'), None
        except ValueError:
            return 'INVALID', None

    def write_new(self, path, raw):
        with self.stream(path, write=True) as (stream, _):
            if stream.write(raw) != len(raw):
                raise OSError('short write')
            stream.flush()
            os.fsync(stream.fileno())

    def link(self, stage, final):
        os.link(stage, final)


def _inspect(backend, root, pin):
    stage, final = posix.names(pin)
    s, sid = backend.read(root / stage, pin)
    f, fid = backend.read(root / final, pin)
    if s == f == 'ABSENT':
        status = 'NOT_STARTED'
    elif s == 'MATCH' and f == 'ABSENT':
        status = 'STAGED_REVIEW_REQUIRED'
    elif f == 'MATCH' and s == 'ABSENT':
        status = 'FINAL_ONLY_REVIEW_REQUIRED'
    elif s == f == 'MATCH' and sid is not None and sid == fid:
        status = 'LINKED_REVIEW_REQUIRED'
    else:
        status = 'CONFLICT_PRESERVE'
    return {'status': status, 'stage': s, 'final': f, 'durability_verified': False,
            'acquisition_authorized': False, 'training_authorized': False,
            'new_order_authorized': False}


def _publish(backend, root, raw, pin):
    stage, final = posix.names(pin)
    if (type(raw) is not bytes or not 0 < len(raw) <= MAX_BYTES
            or hashlib.sha256(raw).hexdigest() != pin):
        raise ValueError('payload pin or size mismatch')
    if _inspect(backend, root, pin)['status'] != 'NOT_STARTED':
        raise FileExistsError('preserve existing publication files')
    backend.write_new(root / stage, raw)
    s, sid = backend.read(root / stage, pin)
    if s != 'MATCH' or sid is None:
        raise OSError('stage verification failed')
    backend.link(root / stage, root / final)
    if backend.read(root / final, pin) != ('MATCH', sid):
        raise OSError('publication verification failed')
    result = _inspect(backend, root, pin)
    if result['status'] != 'LINKED_REVIEW_REQUIRED':
        raise OSError('publication inventory changed')
    return result


def inspect(root, pin):
    posix.names(pin)
    backend = Native()
    with backend.directory(root) as path:
        return _inspect(backend, path, pin)


def publish_verified_zip(root, raw, *, expected_paths, expected_zip_sha256,
                         expected_manifest_sha256):
    review = review_zip(raw, expected_paths=expected_paths,
                        expected_zip_sha256=expected_zip_sha256,
                        expected_manifest_sha256=expected_manifest_sha256)
    backend = Native()
    with backend.directory(root) as path:
        result = _publish(backend, path, raw, expected_zip_sha256)
    return {**result, 'zip_sha256': review['zip_sha256'],
            'manifest_sha256': review['manifest_sha256']}

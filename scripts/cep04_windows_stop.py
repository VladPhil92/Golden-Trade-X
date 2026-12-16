"""CEP-04J native Windows backend for the stop runner (synthetic processes only).

The backend itself creates the parent in a NEW process group
(CREATE_NEW_PROCESS_GROUP) and holds its Popen and handle, so ownership and
group leadership are established by construction, not by a supplied PID.
The worker is attached only if it is a direct child of that owned parent
(Toolhelp snapshot) created no earlier than the parent; this is a synthetic
test guarantee, not proof that an arbitrary process belongs to a group.

deliver() returns whether the OS ACCEPTED the CTRL_BREAK request. It does not
prove receipt; receipt is only inferred from later consistent exit
observations. Never terminates processes, never retries, never touches MT5.
Not wired into any collector.
"""
import ctypes
import hashlib
import os
import stat
import subprocess
import sys
from ctypes import wintypes

CTRL_BREAK_EVENT = 1
SYNCHRONIZE = 0x00100000
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_TERMINATE = 0x0001
WAIT_OBJECT_0, WAIT_TIMEOUT, WAIT_FAILED = 0, 0x102, 0xFFFFFFFF
STILL_ACTIVE = 259
TH32CS_SNAPPROCESS = 0x2
INVALID_HANDLE = ctypes.c_void_p(-1).value
MAX_FILES, MAX_FILE_BYTES = 64, 1024 * 1024
MAX_MARKER_BYTES = 66
_COMPARE_CTIME = sys.platform != "win32"


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]


def _k32():
    if sys.platform != "win32":
        raise OSError("Windows only")
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = ctypes.c_void_p
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.WaitForSingleObject.restype = wintypes.DWORD
    k.WaitForSingleObject.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    k.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
    k.GetProcessTimes.argtypes = [ctypes.c_void_p] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    k.TerminateProcess.argtypes = [ctypes.c_void_p, wintypes.UINT]
    k.GenerateConsoleCtrlEvent.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PROCESSENTRY32W)]
    k.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PROCESSENTRY32W)]
    return k


def _pid(value):
    if type(value) is not int or not 0 < value < 2**31:
        raise ValueError("invalid pid")
    return value


class ProcessHandle:
    def __init__(self, pid, terminable=False):
        self._k = _k32()
        access = SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
        # PROCESS_TERMINATE is requested only for explicitly synthetic test cleanup.
        self._h = self._k.OpenProcess(access | (PROCESS_TERMINATE if terminable else 0), 0, _pid(pid))
        if not self._h:
            raise OSError("cannot open process handle")
        self.pid, self.terminable = pid, terminable

    def wait(self, milliseconds):
        result = self._k.WaitForSingleObject(self._h, milliseconds)
        if result == WAIT_OBJECT_0:
            return True
        if result == WAIT_TIMEOUT:
            return False
        raise OSError("wait failed")

    def terminate(self):
        if not self.terminable:
            raise RuntimeError("handle was not opened for synthetic cleanup")
        if not self._k.TerminateProcess(self._h, 1):
            raise OSError("terminate failed")

    def exited(self):
        result = self._k.WaitForSingleObject(self._h, 0)
        if result == WAIT_OBJECT_0:
            return True
        if result == WAIT_TIMEOUT:
            return False
        raise OSError("wait failed")  # WAIT_FAILED is never read as "alive"

    def exit_code(self):
        code = wintypes.DWORD()
        if not self._k.GetExitCodeProcess(self._h, ctypes.byref(code)):
            raise OSError("cannot read exit code")
        return None if code.value == STILL_ACTIVE else code.value

    def creation_time(self):
        times = [wintypes.FILETIME() for _ in range(4)]
        if not self._k.GetProcessTimes(self._h, *[ctypes.byref(t) for t in times]):
            raise OSError("cannot read process times")
        return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime

    def close(self):
        if self._h:
            self._k.CloseHandle(self._h)
            self._h = None


def _parent_of(pid):
    k = _k32()
    snap = k.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == INVALID_HANDLE:
        raise OSError("snapshot failed")
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = k.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.th32ProcessID == pid:
                return entry.th32ParentProcessID
            ok = k.Process32NextW(snap, ctypes.byref(entry))
        raise OSError("process not found")
    finally:
        k.CloseHandle(snap)


def _children_of(pid):
    """Direct children of `pid`; valid while the caller holds a handle to `pid`."""
    k = _k32()
    snap = k.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == INVALID_HANDLE:
        raise OSError("snapshot failed")
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        found = []
        ok = k.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.th32ParentProcessID == pid and entry.th32ProcessID != pid:
                found.append(entry.th32ProcessID)
            ok = k.Process32NextW(snap, ctypes.byref(entry))
        return found
    finally:
        k.CloseHandle(snap)


def _regular_snapshot(info, limit):
    if (not stat.S_ISREG(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & 0x400
            or not 0 <= info.st_size <= limit):
        raise ValueError("unexpected evidence file or byte budget")
    snapshot = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
    # On Windows st_ctime is the creation time, and path-based os.lstat and
    # handle-based os.fstat disagree on it intermittently (measured: 50 of 300
    # freshly written files, no other field differed). It is not a usable
    # change signal there; elsewhere it is.
    return snapshot + (info.st_ctime_ns,) if _COMPARE_CTIME else snapshot


def _bounded_read(path, limit):
    """Read a regular file in a trusted exclusive directory, not a hostile path.

    Metadata comparisons detect ordinary replacements and growth; they do not
    prove atomic snapshots or exclude adversarial concurrent writers.
    """
    before = _regular_snapshot(os.lstat(path), limit)
    with open(path, "rb") as stream:
        opened = _regular_snapshot(os.fstat(stream.fileno()), limit)
        if opened != before:
            raise ValueError("evidence changed before read")
        data = stream.read(limit + 1)
        after = _regular_snapshot(os.fstat(stream.fileno()), limit)
    if (len(data) > limit or len(data) != before[2] or after != before
            or _regular_snapshot(os.lstat(path), limit) != before):
        raise ValueError("evidence changed during read")
    return data


class WindowsStopBackend:
    """Owns a synthetic parent started in its own group; use as a context manager."""

    def __init__(self, argv, marker_path, evidence_dir, synthetic_cleanup=False):
        if (type(argv) is not list or not argv or not all(type(a) is str for a in argv)
                or not os.path.isdir(evidence_dir)):
            raise ValueError("invalid backend arguments")
        self._k = _k32()
        self.marker_path, self.evidence_dir = marker_path, evidence_dir
        self.worker = self.parent = None
        self._sent = False
        self._terminable = synthetic_cleanup is True
        self.process = subprocess.Popen(
            argv, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self.parent = ProcessHandle(self.process.pid, self._terminable)
        except BaseException:
            self.close()
            raise

    def attach_worker(self, worker_pid):
        """Accept one direct child of the owned parent, created after it."""
        if self.worker is not None or self.parent is None or self._sent:
            raise RuntimeError("worker attachment unavailable")
        if self.parent.exited():
            raise RuntimeError("parent already exited")
        _pid(worker_pid)
        handle = ProcessHandle(worker_pid, self._terminable)
        try:
            if (worker_pid == self.process.pid or _parent_of(worker_pid) != self.process.pid
                    or handle.creation_time() < self.parent.creation_time()):
                raise ValueError("worker is not a child of the owned parent")
        except BaseException:
            handle.close()
            raise
        self.worker = handle

    def deliver(self):
        if self._sent or self.worker is None:
            raise RuntimeError("stop already requested or worker not attached")
        # Re-check both retained identities before requesting a group signal.
        # This is a conservative preflight, not an atomic proof of liveness.
        if self.parent is None or self.parent.exited() or self.worker.exited():
            raise RuntimeError("parent or worker already exited")
        if _parent_of(self.worker.pid) != self.process.pid:
            raise ValueError("worker lineage changed before delivery")
        self._sent = True
        return bool(self._k.GenerateConsoleCtrlEvent(CTRL_BREAK_EVENT, self.process.pid))

    def _inventory(self):
        entries = []
        with os.scandir(self.evidence_dir) as scan:
            for entry in scan:
                if len(entries) >= MAX_FILES:
                    raise ValueError("inventory budget")
                entries.append(entry)
        return tuple((e.name, hashlib.sha256(_bounded_read(e.path, MAX_FILE_BYTES)).hexdigest())
                     for e in sorted(entries, key=lambda item: item.name))

    def _marker(self):
        try:
            raw = _bounded_read(self.marker_path, MAX_MARKER_BYTES)
        except FileNotFoundError:
            return None
        value = raw.decode("ascii").removesuffix("\n").removesuffix("\r")
        if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise ValueError("invalid evidence marker")
        return value

    def snapshot(self):
        if self.worker is None:
            raise RuntimeError("worker not attached")
        # Exits first; marker and inventory only afterwards, so what is
        # persisted describes the stopped evidence, not its pre-exit state.
        # Stability needs both exits and two consecutive post-exit reads of
        # marker + content-hash listing to match. It does not prove every
        # worker's output is present or final.
        parent_done = self.parent.exited()
        workers_done = self.worker.exited()
        code = self.parent.exit_code() if parent_done else None
        marker = self._marker()
        stable = False
        if parent_done and workers_done:
            first = self._inventory()
            stable = first == self._inventory() and marker == self._marker()
        return {"marker_plan": marker, "parent_exited": parent_done,
                "workers_exited": workers_done, "inventory_stable": stable,
                "exit_code": code}

    def cleanup_synthetic(self, timeout_ms=5000):
        """Test-only: end OWN synthetic processes through the retained handles.

        Worker first, then parent; each wait is bounded. Returns evidence of
        what exited on its own, what had to be forced, and the exit codes.
        Raises if any process is still alive afterwards. Never used on MT5.
        """
        if not self._terminable:
            raise RuntimeError("backend not created for synthetic cleanup")
        evidence = {}
        # Children never attached (e.g. readiness failed) are found through the
        # retained parent handle, so its PID cannot have been reused. Each one
        # must have been created after the parent, and is ended via its own handle.
        extra = []
        if self.parent is not None:
            attached = self.worker.pid if self.worker is not None else None
            parent_created = self.parent.creation_time()
            for child_pid in _children_of(self.parent.pid):
                if child_pid == attached:
                    continue
                handle = ProcessHandle(child_pid, True)
                try:
                    if (handle.creation_time() < parent_created
                            or _parent_of(handle.pid) != self.parent.pid):
                        raise OSError("unattached child identity not verified")
                    forced = not handle.wait(0)
                    if forced:
                        handle.terminate()
                    if not handle.wait(timeout_ms):
                        raise OSError("unattached child still alive after cleanup")
                    extra.append({"pid": child_pid, "forced": forced,
                                  "exit_code": handle.exit_code()})
                finally:
                    handle.close()
        evidence["unattached_children"] = extra
        for name, handle in (("worker", self.worker), ("parent", self.parent)):
            if handle is None:
                evidence[name] = None
                continue
            forced = False
            if not handle.wait(0):
                forced = True
                handle.terminate()
            if not handle.wait(timeout_ms):
                raise OSError(f"{name} still alive after cleanup")
            evidence[name] = {"forced": forced, "exit_code": handle.exit_code()}
        return evidence

    def close(self):
        for h in (self.worker, self.parent):
            if h is not None:
                h.close()
        self.worker = self.parent = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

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
import subprocess
import sys
from ctypes import wintypes

CTRL_BREAK_EVENT = 1
SYNCHRONIZE = 0x00100000
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
WAIT_OBJECT_0, WAIT_TIMEOUT, WAIT_FAILED = 0, 0x102, 0xFFFFFFFF
STILL_ACTIVE = 259
TH32CS_SNAPPROCESS = 0x2
INVALID_HANDLE = ctypes.c_void_p(-1).value
MAX_FILES, MAX_FILE_BYTES = 64, 1024 * 1024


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
    def __init__(self, pid):
        self._k = _k32()
        self._h = self._k.OpenProcess(SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION, 0, _pid(pid))
        if not self._h:
            raise OSError("cannot open process handle")
        self.pid = pid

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


class WindowsStopBackend:
    """Owns a synthetic parent started in its own group; use as a context manager."""

    def __init__(self, argv, marker_path, evidence_dir):
        if (type(argv) is not list or not argv or not all(type(a) is str for a in argv)
                or not os.path.isdir(evidence_dir)):
            raise ValueError("invalid backend arguments")
        self._k = _k32()
        self.marker_path, self.evidence_dir = marker_path, evidence_dir
        self.worker = self.parent = None
        self._sent = False
        self.process = subprocess.Popen(
            argv, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self.parent = ProcessHandle(self.process.pid)
        except BaseException:
            self.close()
            raise

    def attach_worker(self, worker_pid):
        """Accept only a direct child of the owned parent, created after it."""
        _pid(worker_pid)
        handle = ProcessHandle(worker_pid)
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
        self._sent = True
        return bool(self._k.GenerateConsoleCtrlEvent(CTRL_BREAK_EVENT, self.process.pid))

    def _inventory(self):
        entries = sorted(os.scandir(self.evidence_dir), key=lambda e: e.name)
        if len(entries) > MAX_FILES:
            raise ValueError("inventory budget")
        out = []
        for e in entries:
            if not e.is_file(follow_symlinks=False) or e.stat().st_size > MAX_FILE_BYTES:
                raise ValueError("unexpected inventory entry")
            with open(e.path, "rb") as fh:
                out.append((e.name, hashlib.sha256(fh.read()).hexdigest()))
        return tuple(out)

    def _marker(self):
        try:
            with open(self.marker_path, "r", encoding="ascii") as fh:
                return fh.read().strip()
        except FileNotFoundError:
            return None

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

    def close(self):
        for h in (self.worker, self.parent):
            if h is not None:
                h.close()
        self.worker = self.parent = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

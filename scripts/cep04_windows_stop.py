"""CEP-04J native Windows backend for the stop runner (synthetic processes only).

Delivers one CTRL_BREAK_EVENT to a process group the caller created with
CREATE_NEW_PROCESS_GROUP, and observes exit through handles opened BEFORE
delivery (a held handle prevents PID reuse). Never terminates a process,
never retries, never touches MT5. Not wired into any collector.
"""
import ctypes
import os
import sys

CTRL_BREAK_EVENT = 1
SYNCHRONIZE = 0x00100000
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
WAIT_OBJECT_0 = 0
STILL_ACTIVE = 259


def _k32():
    if sys.platform != "win32":
        raise OSError("Windows only")
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = ctypes.c_void_p
    k.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    k.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    return k


class ProcessHandle:
    def __init__(self, pid):
        self._k = _k32()
        self._h = self._k.OpenProcess(SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION, 0, pid)
        if not self._h:
            raise OSError("cannot open process handle")

    def exited(self):
        return self._k.WaitForSingleObject(self._h, 0) == WAIT_OBJECT_0

    def exit_code(self):
        code = ctypes.c_uint32()
        if not self._k.GetExitCodeProcess(self._h, ctypes.byref(code)):
            raise OSError("cannot read exit code")
        return None if code.value == STILL_ACTIVE else code.value

    def close(self):
        if self._h:
            self._k.CloseHandle(self._h)
            self._h = None


class WindowsStopBackend:
    """parent_pid must lead its own process group; worker_pid is in that group."""

    def __init__(self, parent_pid, worker_pid, marker_path, evidence_dir):
        self._k = _k32()
        self.parent_pid = parent_pid
        self.parent = ProcessHandle(parent_pid)
        self.worker = ProcessHandle(worker_pid)
        self.marker_path = marker_path
        self.evidence_dir = evidence_dir
        self._last_listing = None
        self._sent = False

    def deliver(self):
        if self._sent:
            raise RuntimeError("stop already delivered")
        self._sent = True
        return bool(self._k.GenerateConsoleCtrlEvent(CTRL_BREAK_EVENT, self.parent_pid))

    def _listing(self):
        return tuple(sorted((e.name, e.stat().st_size) for e in os.scandir(self.evidence_dir)))

    def snapshot(self):
        try:
            with open(self.marker_path, "r", encoding="ascii") as fh:
                marker = fh.read().strip()
        except FileNotFoundError:
            marker = None
        listing = self._listing()
        stable = listing == self._last_listing
        self._last_listing = listing
        parent_done = self.parent.exited()
        return {"marker_plan": marker, "parent_exited": parent_done,
                "workers_exited": self.worker.exited(), "inventory_stable": stable,
                "exit_code": self.parent.exit_code() if parent_done else None}

    def close(self):
        self.parent.close()
        self.worker.close()

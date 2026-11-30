"""Is the agent process that wrote ``status.json`` still there?

``serve`` rewrites an idle status only when something changes, so the file alone cannot
tell a waiting agent from a dead one (for example after a reboot). The window therefore
checks the process id in the file. A process that started *after* the status was written
is a different program that reused the id.

``os.kill(pid, 0)`` is not used: on Windows signal 0 is ``CTRL_C_EVENT``.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta

_QUERY_LIMITED_INFORMATION = 0x1000
_STILL_ACTIVE = 259
_CLOCK_SLACK = timedelta(seconds=5)


def process_alive(pid: int, seen_at: datetime) -> bool:
    """True when ``pid`` is running and was already running at ``seen_at``."""
    if sys.platform != "win32":  # pragma: no cover - the window is a Windows app
        return True
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    filetime = ctypes.POINTER(wintypes.FILETIME)
    kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE, filetime, filetime, filetime, filetime]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    handle = kernel32.OpenProcess(_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return False
    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return False
        if code.value != _STILL_ACTIVE:
            return False
        created, exited, kernel, user = (wintypes.FILETIME() for _ in range(4))
        if not kernel32.GetProcessTimes(
            handle,
            ctypes.byref(created),
            ctypes.byref(exited),
            ctypes.byref(kernel),
            ctypes.byref(user),
        ):
            return True
        ticks = (created.dwHighDateTime << 32) | created.dwLowDateTime  # 100 ns since 1601
        started = datetime(1601, 1, 1, tzinfo=UTC) + timedelta(microseconds=ticks // 10)
        return started <= seen_at + _CLOCK_SLACK
    finally:
        kernel32.CloseHandle(handle)

""

import contextlib
import ctypes
import os
import subprocess
from ctypes import wintypes

from .base import CREATE_NO_WINDOW, ActionError, decode

GAME = "DMM_Symphogear.exe"


class _Entry(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260)]


def pids(exe_name):
    ""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    for f in (k.Process32FirstW, k.Process32NextW):
        f.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Entry)]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    snap = k.CreateToolhelp32Snapshot(2, 0)
    if snap is None or snap == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        e, out = _Entry(), []
        e.dwSize = ctypes.sizeof(_Entry)
        more = k.Process32FirstW(snap, ctypes.byref(e))
        while more:
            if e.szExeFile.lower() == exe_name.lower():
                out.append(e.th32ProcessID)
            more = k.Process32NextW(snap, ctypes.byref(e))
        return out
    finally:
        k.CloseHandle(snap)


def game_running():
    return bool(pids(GAME))


def changed_env(ctx, changes):
    ""
    env = {k: v for k, v in ctx.env.items() if changes.get(k, "") is not None}
    env.update({k: v for k, v in changes.items() if v is not None})
    return env


def stream(ctx, argv, changes, log):
    ""

    env = changed_env(ctx, changes)
    lines = []
    with ctx.child_lock:
        if ctx.closing:
            return -1, ["the launcher is closing"]
        if ctx.cancel.is_set():
            return -1, ["cancelled"]
        p = subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=CREATE_NO_WINDOW)
        ctx.children.add(p)
    try:
        with p.stdout:
            for raw in p.stdout:
                line = decode(raw, argv[0]).rstrip("\r\n")
                lines.append(line)
                log(line)
        code = p.wait()
        return (-1, lines + ["cancelled"]) if code and ctx.cancel.is_set() else (code, lines)
    finally:
        with ctx.child_lock:
            ctx.children.discard(p)
        if p.poll() is None:
            p.kill()


def cancel_children(ctx):
    ""
    with ctx.child_lock:
        ctx.cancel.set()
        for p in ctx.children:
            if p.poll() is None:
                p.kill()


def end_children(ctx):
    ""
    with ctx.child_lock:
        ctx.closing = True
        for p in ctx.children:
            if p.poll() is None:
                p.kill()



_TERMINATE, _QUERY, _SYNC = 0x1, 0x1000, 0x100000
_TICKS_1601 = 504911232000000000
_SAME_START = 20000000

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.OpenProcess.restype = wintypes.HANDLE
_k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
_k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
_k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
_k32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4


@contextlib.contextmanager
def _opened(pid, access):
    h = _k32.OpenProcess(access, False, int(pid))
    try:
        yield h
    finally:
        if h:
            _k32.CloseHandle(h)


def _path(h):
    b, n = ctypes.create_unicode_buffer(32768), wintypes.DWORD(32768)
    return b.value if h and _k32.QueryFullProcessImageNameW(h, 0, b, ctypes.byref(n)) else None


def _ticks(h):
    t = [wintypes.FILETIME() for _ in range(4)]
    if not _k32.GetProcessTimes(h, *(ctypes.byref(x) for x in t)):
        return None
    return (t[0].dwHighDateTime << 32 | t[0].dwLowDateTime) + _TICKS_1601


def _ended(h, milliseconds=0):
    return _k32.WaitForSingleObject(h, milliseconds) == 0


def path_of(pid):
    ""
    with _opened(pid, _QUERY) as h:
        return _path(h)


def record(child):
    ""
    return {"pid": child.pid, "startTicks": _ticks(int(child._handle))}


def _is_recorded(h, rec, name):
    file = os.path.basename(_path(h) or "").lower()
    return bool(file.startswith(name.lower()) and not _ended(h) and abs((_ticks(h) or 0) - int(rec["startTicks"])) < _SAME_START)


def is_ours(rec, name):
    ""
    if not rec:
        return False
    with _opened(rec["pid"], _QUERY | _SYNC) as h:
        return bool(h) and _is_recorded(h, rec, name)


def stop(rec, name, close_first=False):
    ""

    if not is_ours(rec, name):
        return False
    with _opened(rec["pid"], _QUERY | _SYNC | _TERMINATE) as h:
        if h and not _is_recorded(h, rec, name):
            return False
        window = main_window(rec["pid"]) if close_first else None
        if window:
            ctypes.windll.user32.PostMessageW(wintypes.HWND(window), 0x10, 0, 0)
            if h and _ended(h, 10000):
                return True
        if not h or not (_k32.TerminateProcess(h, 1) or _ended(h)) or not _ended(h, 5000):
            raise ActionError("%s (PID %s) could not be stopped" % (name, rec["pid"]))
    return True



def main_window(pid):
    ""
    u, found = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        owner = wintypes.DWORD()
        u.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(owner))
        if owner.value == pid and u.IsWindowVisible(wintypes.HWND(hwnd)) and not u.GetWindow(wintypes.HWND(hwnd), 4):
            found.append(hwnd)
            return False
        return True
    u.EnumWindows(each, 0)
    return found[0] if found else None


def bring_to_front(window):
    u = ctypes.windll.user32
    if u.IsIconic(wintypes.HWND(window)):
        u.ShowWindow(wintypes.HWND(window), 9)
    return bool(u.SetForegroundWindow(wintypes.HWND(window)))

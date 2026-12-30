""

import ctypes
import hashlib
import os
from ctypes import wintypes

from .base import ActionError

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateMutexW.restype = wintypes.HANDLE
_k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
_k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_k32.ReleaseMutex.argtypes = _k32.CloseHandle.argtypes = [wintypes.HANDLE]


class Busy(ActionError):
    ""


class Alone:
    ""

    def __init__(self, name, wait, message):
        self.name, self.wait, self.message, self.h = name, wait, message, None

    def __enter__(self):
        h = _k32.CreateMutexW(None, False, "Local\\" + self.name)
        if not h or _k32.WaitForSingleObject(h, self.wait) not in (0, 0x80):
            if h:
                _k32.CloseHandle(h)
            raise Busy(self.message)
        self.h = h
        return self

    def release(self):
        h, self.h = self.h, None
        if h:
            _k32.ReleaseMutex(h)
            _k32.CloseHandle(h)

    def __exit__(self, *_):
        self.release()


def _of(path):
    return hashlib.sha1(os.path.abspath(path).lower().encode()).hexdigest()


def config(path):
    ""
    return Alone("burst-config-" + _of(path), 10000, "config.json is in use by another launcher. Nothing was changed.")


def kit(ctx):
    ""
    return Alone("burst-work-" + _of(ctx.player.path), 1000, "another launcher window or a quick start is working on this kit; wait until it is done. Nothing was changed.")


def start():
    ""
    return Alone("burst-game-start", 1000, "another launcher is starting a game just now; only one game can run at a time")

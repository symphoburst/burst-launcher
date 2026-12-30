""

import ctypes
import os
import uuid
from ctypes import wintypes

from .base import same_text
from .config import GAME_EXE
from .lines import line_status

SHORTCUTS = {"PROJECT BURST Quick Start.lnk": "Quick Start.bat", "PROJECT BURST Launcher.lnk": "Start Launcher.cmd"}
MINIMIZED = 7


_GET_PATH, _SET_DESCRIPTION, _SET_FOLDER, _SET_SHOW, _GET_ICON, _SET_ICON, _SET_PATH = 3, 7, 9, 15, 16, 17, 20
_RELEASE, _QUERY, _LOAD, _SAVE = 2, 0, 5, 6


def _guid(text):
    return (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


class _Link:
    ""

    def __enter__(self):
        self.ole = ctypes.OleDLL("ole32")
        self.ole.CoInitialize(None)
        self.link, self.file = ctypes.c_void_p(), ctypes.c_void_p()
        try:
            self.ole.CoCreateInstance(_guid("00021401-0000-0000-C000-000000000046"), None, 1, _guid("000214F9-0000-0000-C000-000000000046"), ctypes.byref(self.link))
            self._call(self.link, _QUERY, _guid("0000010b-0000-0000-C000-000000000046"), ctypes.byref(self.file))
        except OSError:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        for obj in (self.file, self.link):
            if obj:
                table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
                ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[_RELEASE])(obj)
        self.ole.CoUninitialize()

    @staticmethod
    def _call(obj, index, *args):
        types = [ctypes.c_wchar_p if isinstance(a, str) else ctypes.c_int if isinstance(a, int) else ctypes.c_void_p for a in args]
        table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *types)(table[index])(obj, *args)

    def load(self, path):
        self._call(self.file, _LOAD, path, 0)

    def target(self):
        b = ctypes.create_unicode_buffer(1024)
        self._call(self.link, _GET_PATH, b, 1024, None, 0)
        return b.value

    def icon(self):
        b, n = ctypes.create_unicode_buffer(1024), wintypes.INT()
        self._call(self.link, _GET_ICON, b, 1024, ctypes.byref(n))
        return b.value

    def save(self, path, target, folder, icon):
        self._call(self.link, _SET_PATH, target)
        self._call(self.link, _SET_FOLDER, folder)
        self._call(self.link, _SET_ICON, icon, 0)
        self._call(self.link, _SET_SHOW, MINIMIZED)
        self._call(self.link, _SET_DESCRIPTION, "PROJECT BURST")
        self._call(self.file, _SAVE, path, 1)


def read(path):
    ""
    with _Link() as l:
        l.load(path)
        return l.target(), l.icon()


def update(ctx, log):
    client = ctx.player.folder("client")
    icon = os.path.join(client, GAME_EXE) if client else None
    if ctx.mode != "kit" or not icon or not os.path.exists(icon) or not any(line_status(ctx, e)["state"] == "ready" for e in ctx.editions()):
        return
    for name, command in SHORTCUTS.items():
        path, target = os.path.join(ctx.home, name), os.path.join(ctx.home, command)
        if not os.path.exists(target):
            continue
        try:
            now = read(path) if os.path.exists(path) else ("", "")
        except OSError:
            now = ("", "")
        if same_text(now[0], target) and same_text(now[1], icon):
            continue
        with _Link() as l:
            l.save(path, target, ctx.home, icon)
        log("shortcut with the game's icon: %s" % path)


def remove(ctx, log):
    if ctx.mode != "kit":
        return
    for name in SHORTCUTS:
        path = os.path.join(ctx.home, name)
        if os.path.exists(path):
            os.remove(path)
            log("removed %s" % path)

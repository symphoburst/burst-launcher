""
import ctypes
import hashlib
import os
import struct
from ctypes import wintypes

from .config import GAME_EXE

_ICON, _GROUP = 3, 14


def read_icon(exe):
    ""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.LoadLibraryExW.restype = wintypes.HMODULE
    k.LoadLibraryExW.argtypes = [wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD]
    k.FreeLibrary.argtypes = [wintypes.HMODULE]
    k.FindResourceW.restype = wintypes.HRSRC
    k.FindResourceW.argtypes = [wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p]
    k.LoadResource.restype = k.LockResource.restype = ctypes.c_void_p
    k.LoadResource.argtypes = k.SizeofResource.argtypes = [wintypes.HMODULE, wintypes.HRSRC]
    k.LockResource.argtypes = [ctypes.c_void_p]
    names = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
    k.EnumResourceNamesW.argtypes = [wintypes.HMODULE, ctypes.c_void_p, names, ctypes.c_void_p]
    lib = k.LoadLibraryExW(exe, None, 2)
    if not lib:
        return None

    def data(kind, name):
        r = k.FindResourceW(lib, name, kind)
        p = k.LockResource(k.LoadResource(lib, r)) if r else None
        return ctypes.string_at(p, k.SizeofResource(lib, r)) if p else None
    try:
        found = []

        @names
        def first(_lib, _kind, name, _):
            found.append(data(_GROUP, name))
            return False
        k.EnumResourceNamesW(lib, _GROUP, first, None)
        group = found[0] if found else None
        if not group:
            return None
        parts = []
        for i in range(struct.unpack_from("<H", group, 4)[0]):
            entry = group[6 + 14 * i:18 + 14 * i]
            picture = data(_ICON, struct.unpack_from("<H", group, 18 + 14 * i)[0])
            if picture:
                parts.append((entry[:8] + struct.pack("<I", len(picture)), picture))
        out, at = struct.pack("<HHH", 0, 1, len(parts)), 6 + 16 * len(parts)
        for entry, picture in parts:
            out += entry + struct.pack("<I", at)
            at += len(picture)
        return out + b"".join(p for _, p in parts) if parts else None
    finally:
        k.FreeLibrary(lib)


def game_icon(ctx):
    ""
    client = ctx.player.folder("client")
    exe = os.path.join(client, GAME_EXE) if client else None
    if not exe or not os.path.exists(exe):
        return None
    f = os.path.join(ctx.log_dir, "game-icon-%s.ico" % hashlib.sha1(exe.lower().encode()).hexdigest()[:8])
    if not os.path.exists(f):
        icon = read_icon(exe)
        if not icon:
            return None
        os.makedirs(ctx.log_dir, exist_ok=True)
        with open(f + ".tmp", "wb") as out:
            out.write(icon)
        os.replace(f + ".tmp", f)
    return f

""










import ctypes
import json
import os

from . import procs, saves
from .base import ActionError, read_json

REMOTE = "PlayerPrefs_RemoteOptions"
CULTURES = {"EN": "en-US", "JP": "ja"}
SCREEN_MODES = ("", "window", "fullscreen")
SIZES = ((1024, 576), (1280, 720), (1366, 768), (1600, 900), (1920, 1080), (2560, 1440), (3200, 1800), (3840, 2160))


class Option:
    def __init__(self, id, group, label, key, remote, default, kind="switch", inverted=False, hint=""):
        self.id, self.group, self.label, self.key, self.remote = id, group, label, key, remote
        self.default, self.kind, self.inverted, self.hint = default, kind, inverted, hint

    def read(self, prefs):
        ""
        if self.kind == "volume":
            v = prefs["float"].get(self.key, self.default)
            return round(min(1.0, max(0.0, v)) * 100) if isinstance(v, (int, float)) else round(self.default * 100)
        return (prefs["int"].get(self.key, self.default) == 1) != self.inverted

    def write(self, prefs, value):
        if self.kind == "volume":
            raw = as_remote = value / 100.0
        else:
            raw = as_remote = int(value != self.inverted)
            if self.key.endswith("IsMuted"):
                as_remote = bool(raw)
        prefs["float" if self.kind == "volume" else "int"][self.key] = raw
        if self.remote:
            prefs["string"][REMOTE] = _in_remote(prefs["string"].get(REMOTE), self.remote, as_remote)


def _in_remote(text, name, value):
    ""
    try:
        j = json.loads(text)
        j[name] = value
        return json.dumps(j, separators=(",", ":"))
    except (TypeError, ValueError):
        return text or ""


SOUND = [
    Option("bgmVolume", "Sound", "Music", "OptionSoundBgmVolume", "BgmVolume", 1.0, "volume"),
    Option("bgmMuted", "Sound", "Mute", "OptionSoundBgmIsMuted", "BgmIsMuted", 0),
    Option("seVolume", "Sound", "Sound effects", "OptionSoundSeVolume", "SeVolume", 1.0, "volume"),
    Option("seMuted", "Sound", "Mute", "OptionSoundSeIsMuted", "SeIsMuted", 0),
    Option("voiceVolume", "Sound", "Voices", "OptionSoundVoiceVolume", "VoiceVolume", 1.0, "volume"),
    Option("voiceMuted", "Sound", "Mute", "OptionSoundVoiceIsMuted", "VoiceIsMuted", 0),
    Option("storyVoiceMuted", "Sound", "Mute the voices in story scenes", "AdvVoiceOn", "AdvVoiceMuteValue", 1, inverted=True),
]


def of(copy):
    ""
    r = list(SOUND)
    return r



def _path(save):
    return os.path.join(save, "prefs.json")


def _complete(j):
    if not isinstance(j, dict) or not j:
        j = {"format": "Project BURST settings 1"}
    for part in ("int", "float", "string"):
        if not isinstance(j.get(part), dict):
            j[part] = {}
    return j


def _read(save):
    try:
        return _complete(read_json(_path(save)))
    except (OSError, ValueError):
        return _complete(None)


def _change(save, fn):
    ""
    p, j = _path(save), None
    if os.path.exists(p):
        try:
            j = read_json(p)
        except ValueError:
            os.replace(p, p + ".broken")
    j = _complete(j)
    fn(j)
    _write(p, j, indent=2)
    return j


def _write(path, data, **how):
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, **how)
    os.replace(path + ".tmp", path)


def save_language(save, language):
    ""
    def fn(j):
        j["string"]["current_culture"] = CULTURES[language]
    _change(save, fn)




def overview(ctx):
    ""
    out = []
    for c in ctx.editions():
        save = saves.chosen_folder(ctx, c)
        prefs = _read(save) if save else None
        out.append({"id": c.id, "edition": c.edition, "save": saves.chosen(ctx, c) if save else None,
                    "options": [{"id": o.id, "group": o.group, "label": o.label, "kind": o.kind, "hint": o.hint, "value": o.read(prefs)}
                                for o in of(c)] if save else []})
    return {"running": procs.game_running(), "editions": out}


def change(ctx, copy, id, value):
    ""
    o = next((o for o in of(copy) if o.id == id), None)
    if not o:
        raise ActionError("unknown option '%s'" % (id or ""))
    if o.kind == "volume":
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100:
            raise ActionError("a volume is a whole number from 0 to 100")
    elif not isinstance(value, bool):
        raise ActionError("the option '%s' is on or off" % id)
    if procs.game_running():
        raise ActionError("the game is running: change it in the game's own options, or close the game first")
    save = saves.chosen_folder(ctx, copy)
    if not save:
        raise ActionError("%s: no save chosen. Add or choose one in the Saves page." % copy.edition)
    j = _change(save, lambda j: o.write(j, value))
    return {"id": id, "value": o.read(j), "save": save}



def screen_size():
    ""
    u, g = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    u.GetDC.restype = ctypes.c_void_p
    u.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    g.GetDeviceCaps.argtypes = [ctypes.c_void_p, ctypes.c_int]
    dc = u.GetDC(None)
    try:
        return g.GetDeviceCaps(dc, 118), g.GetDeviceCaps(dc, 117)
    finally:
        u.ReleaseDC(None, dc)


def sizes():
    ""
    w, h = screen_size()
    return ["%dx%d" % s for s in SIZES if s[0] <= w and s[1] <= h]


def window_setting_ok(name, value):
    return value in SCREEN_MODES if name == "screenMode" else value == "" or value in ["%dx%d" % s for s in SIZES]


def window_arguments(ctx):
    ""
    mode, size = (v if window_setting_ok(n, v) else "" for n, v in ((n, ctx.player.setting(n)) for n in ("screenMode", "windowSize")))
    args = []
    if mode == "fullscreen" and not size:
        size = "%dx%d" % screen_size()
    if size:
        w, h = size.split("x")
        args += ["-screen-width", w, "-screen-height", h]
    if mode in SCREEN_MODES[1:]:
        args += ["-screen-fullscreen", str(int(mode == "fullscreen"))]
    return args

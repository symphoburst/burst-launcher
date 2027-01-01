""



import os
import re

from . import fonts, procs, setup
from .base import ActionError, same_text

KEYS = {"shareStoryFont": "Shared", "storyFont": "StoryFont", "battleFont": "BattleFont", "storySize": "StorySize", "battleSize": "BattleSize"}
DEFAULTS = {"shareStoryFont": True, "storyFont": "", "battleFont": "", "storySize": 0, "battleSize": 0}


def supported(copy):
    return True


def _files(ctx):
    return [os.path.join(c.root, setup.SETTINGS) for c in ctx.editions() if supported(c)]


def state(ctx):
    ""
    there = _files(ctx)
    return "none" if not there else "setup" if not any(map(os.path.exists, there)) else "running" if procs.game_running() else ""


def read(ctx):
    ""
    raw, section = {}, ""
    for p in [p for p in _files(ctx) if os.path.exists(p)][:1]:
        for line in setup.read_settings(p):
            m = re.match(r"\s*\[(.+)\]\s*$", line)
            if m:
                section = m.group(1)
            elif same_text(section, "Dialogue") and "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                raw[key.strip().lower()] = value.strip()
    r = dict(DEFAULTS)
    for name, key in KEYS.items():
        v = raw.get(key.lower(), "")
        if name == "shareStoryFont":
            r[name] = v.lower() != "false"
        elif name.endswith("Size"):
            r[name] = int(v) if re.fullmatch(r"[0-9]{2}", v) and 12 <= int(v) <= 48 else 0
        else:
            r[name] = "" if same_text(v, "Original") else v
    return r


def change(ctx, name, value):
    if name == "shareStoryFont":
        if not isinstance(value, bool):
            raise ActionError("the setting '%s' is on or off" % name)
        text = str(value).lower()
    elif name.endswith("Size"):
        if type(value) is not int or (value != 0 and not 12 <= value <= 48):
            raise ActionError("Choose Original or a size from 12 to 48.")
        text = str(value)
    else:
        if not isinstance(value, str) or len(value) > 256 or not value.isprintable():
            raise ActionError("Choose a font family.")
        text = value or "Original"
    now = state(ctx)
    if now:
        raise ActionError({"running": "the game is running: close it first", "none": "this edition has no dialogue fonts"}.get(now, "set up PROJECT BURST first (Setup page)"))
    for p in _files(ctx):
        if os.path.exists(p):
            setup.change_settings(p, [("Dialogue", KEYS[name], text)])


def warn(ctx, note):
    ""
    now = read(ctx)
    names = {k: now[k] for k in (("storyFont",) if now["shareStoryFont"] else ("storyFont", "battleFont")) if now[k]}
    usable = fonts.game_fonts() if names else {}
    for k, name in names.items():
        if not fonts.find(name, usable):
            note("WARNING: the %s font \"%s\" is not available to the game: the original font is used (Settings page, Story dialogue)"
                 % ("story" if k == "storyFont" else "battle", name))

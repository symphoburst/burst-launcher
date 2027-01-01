""
import json
import os
import shutil
import time

from . import alone, files
from .base import ActionError, read_json


SWITCHES = ("radio", "tapSparkles", "chapterCredits")
SETTING_DEFAULTS = {"radio": False, "chapterCredits": True, "tapSparkles": True, "screenMode": "", "windowSize": ""}


class Player:
    def __init__(self, home, env):
        self.home = home
        self.path = env.get("BURST_PLAYER_CONFIG") or os.path.join(home, "config.json")

    def all(self):
        ""

        for n in range(20):
            try:
                data = read_json(self.path)
                return data if isinstance(data, dict) else {}
            except (FileNotFoundError, ValueError):
                return {}
            except OSError as e:
                if n == 19:
                    raise ActionError("config.json cannot be read (%s). Nothing was changed." % (e.strerror or e)) from e
                time.sleep(0.1)

    def get(self, name):
        return self.all().get(name)

    def set(self, name, value):
        self.change(name, lambda _: value)

    def change(self, name, fn):
        ""
        with alone.config(self.path):
            data = self.all()
            self._write(dict(data, **{name: fn(data.get(name))}), data)

    def _write(self, data, before):
        if not before and os.path.exists(self.path) and os.path.getsize(self.path) > 3:
            try:
                read_json(self.path)
            except ValueError:
                shutil.copy2(self.path, self.path + ".broken")

        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
        files.rename(tmp, self.path, os.replace)

    def setting(self, name):
        s = self.get("settings")
        if isinstance(s, dict) and name in s:
            return s[name]
        return SETTING_DEFAULTS.get(name)

    def set_setting(self, name, value):
        self.change("settings", lambda s: dict(s if isinstance(s, dict) else {}, **{name: value}))

    def folder(self, name):
        ""
        v = self.get(name)
        return (v.get("path") or None) if isinstance(v, dict) else None

    @property
    def asset_folders(self):
        extra = self.get("assetsExtra") or []
        return [f for f in [self.folder("assets")] + (extra if isinstance(extra, list) else [extra]) if f]

    def _dir(self, name, default):
        return self.get(name) or os.path.join(self.home, default)

    @property
    def lines_dir(self):
        return self._dir("linesDir", "lines")

    @property
    def saves_dir(self):
        return self._dir("savesDir", "saves")

    @property
    def custom_dir(self):
        return self._dir("customDir", "custom")

    @property
    def packs_dir(self):
        return self._dir("packsDir", "packs")

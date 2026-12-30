""




import os
import threading
from types import SimpleNamespace

from .base import ActionError, read_json, resolve, subfolders
from .player import Player

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CLIENT_REL = os.path.join("extracted", "dmm", "DMM", "DMM_Symphogear")
GAME_EXE = "DMM_Symphogear.exe"
PLUGIN_DLL = "SgxdOffline.dll"
QUICK_SAVES = ["v9", "dmm", "made"]


def default_path():
    kit = os.path.join(os.path.dirname(REPO), "kit.json")
    return kit if os.path.exists(kit) else os.path.join(REPO, "config.dev.json")


class Context:
    ""

    def __init__(self, config=None, env=None):
        self.config_path = os.path.abspath(config or default_path())
        self.env = dict(os.environ)
        self.env.update(env or {})
        self.repo = REPO
        self.children = set()
        self.child_lock = threading.Lock()
        self.closing = False
        self.cancel = threading.Event()
        self.progress = None
        self.reload()

    def reload(self):
        ""
        self.folders = {}
        self.module_dirs = None
        self.packs = []
        self.custom = []
        self.copies = []
        self.kit = None
        self.loader_file = None
        self.lang_builder = None
        self.editor = None
        raw = read_json(self.config_path)
        self.mode = raw.get("mode")
        base = os.path.dirname(self.config_path)
        self.home = base if self.mode == "kit" else REPO
        self.player = Player(self.home, self.env)
        self.log_dir = os.path.join(self.home, "logs")
        (self._load_kit if self.mode == "kit" else self._load_dev)(raw, base)

    def _load_kit(self, raw, base):
        self.kit = raw
        self.archive = base
        self.python = os.path.join(base, "python", "venv", "Scripts", "python.exe")
        self.modules_dir = os.path.join(base, "modules")
        mods = self.module_dirs = {m["id"]: os.path.join(self.modules_dir, m["id"], m["version"]) for m in raw.get("modules") or []}
        self.folders["SGXD_SAVE_DATA"] = mods.get(raw.get("saveData"))
        for p in raw.get("packs") or []:
            if p not in mods:
                raise ActionError("kit.json lists the pack %s, but it has no module of that id" % p)
            self.packs.append(mods[p])
        self.custom = [(i, mods[i], None) for i in raw.get("custom") or [] if i in mods]
        for l in raw.get("lines") or []:
            pm = mods.get(l["plugin"])
            c = self._line(l, l.get("edition"))
            c.plugin_module = pm
            c.plugin_dll = os.path.join(pm or os.path.join(self.modules_dir, l["plugin"], "(missing)"), "plugin", PLUGIN_DLL)
            self.copies.append(c)
            if pm and not self.loader_file:
                self.loader_file = os.path.join(pm, "loader", "winhttp.dll")
                self.lang_builder = os.path.join(pm, "builder", "scripts", "build_lang.py")

    def _load_dev(self, raw, base):
        archive = self.archive = resolve(base, raw["archiveRoot"])
        self.python = resolve(archive, raw["python"])
        self.modules_dir = resolve(base, raw["modulesDir"])
        self.folders = {k: resolve(archive, v) for k, v in raw["folders"].items()}
        if self.folders.get("SGXD_NATIVE_PORT"):
            self.lang_builder = os.path.join(self.folders["SGXD_NATIVE_PORT"], "scripts", "build_lang.py")
        self.packs = [resolve(archive, p) for p in raw.get("packs") or []]
        self.editor = resolve(archive, raw.get("editor"))
        self.custom = [(i, os.path.join(self.modules_dir, i), resolve(archive, table)) for i, table in (raw.get("custom") or {}).items()]
        copies = {}
        np = os.path.join(archive, "native-port")
        for d in [np] + subfolders(os.path.join(np, "worktrees")):
            if os.path.exists(os.path.join(d, CLIENT_REL, GAME_EXE)):
                n = os.path.basename(d)
                copies[d.lower()] = self._copy(id=n, name=n, line="?", root=d, discovered=True)
        for c in raw.get("copies") or []:
            root = resolve(archive, c["root"])
            n = self._copy(id=c["id"], name=c["name"], line=c["line"], root=root, plugin=c.get("plugin"))
            copies[root.lower()] = n
        self.copies = list(copies.values())
        for l in raw.get("lines") or []:
            c = self._line(l, l.get("edition") or l["name"])
            c.plugin_dll = os.path.join(resolve(archive, l["pluginFrom"]), CLIENT_REL, "BepInEx", "plugins", PLUGIN_DLL)
            c.english = resolve(archive, l.get("english"))
            c.dump = resolve(archive, l.get("dump"))
            self.copies.append(c)

    @staticmethod
    def _copy(**kw):
        c = SimpleNamespace(id=None, name=None, edition=None, line=None, root=None, plugin=None, discovered=False, in_place=False)
        c.__dict__.update(kw)
        return c

    def _line(self, l, edition):
        ""
        c = self._copy(id=l["id"], name=l["name"], edition=edition, line=l["line"], plugin=l["plugin"], in_place=True,
                       root=os.path.join(self.player.lines_dir, l["line"]), quick_saves=list(l.get("quickSaves") or QUICK_SAVES),
                       plugin_module=None, plugin_dll=None, english=None, dump=None,
                       module_dir=os.path.join(REPO, "data", "line-" + l["line"]))
        return c

    def missing_modules(self):
        ""
        if not self.kit:
            return []
        lines = self.kit.get("lines") or []
        need = [self.kit.get("saveData")] + [l.get("plugin") for l in lines]
        gone = [i for i, d in self.module_dirs.items() if not os.path.exists(os.path.join(d, "module.json"))]
        return gone + [i for i in dict.fromkeys(need) if i and i not in self.module_dirs]


    def editions(self):
        return [c for c in self.copies if c.in_place]

    def play_list(self):
        ""
        return self.editions() + [c for c in self.copies if not c.discovered and not c.in_place]

    def client_dir(self, copy):
        if copy.in_place:
            return self.player.folder("client") or os.path.join(copy.root, "(no client chosen)")
        return os.path.join(copy.root, CLIENT_REL)

    def exe(self, copy):
        return os.path.join(self.client_dir(copy), GAME_EXE)

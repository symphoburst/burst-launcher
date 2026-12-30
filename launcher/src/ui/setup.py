""




import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import theme
import widgets

OK = "\u2713"


INTAKE = [
    ("client", "1. Your DMM client folder (the folder that contains DMM_Symphogear.exe)",
     "Must be the original DMM 8.4.0 client: checked against known hashes (about 2 seconds), never changed. Recommended place: game\\client", False),
    ("assets", "2. Your asset folder (resource.sgxd-kingpawn.jp, or the folder above it)",
     "Only checked to be an asset folder; incomplete sets are fine. Recommended place: game\\assets (several side by side are fine)", False),
    ("dmmdata", "3. Your DMM database folder (AppData\\LocalLow\\PokelaboInc\\DMM_Symphogear, or a copy of it)",
     "The game's master tables and the save in it; needed for every save. Only read. Recommended place for a copy: game\\dmm-data", False),
    ("v9data", "4. Your 9.0 Android data (jp.co.pokelabo.sgxd\\files, or the package folder above it) - optional",
     "Adds the 9.0 rows and the Android save. Only read. Recommended place: game\\android-data", True),
]


class SetupPage(tk.Frame):
    title = "Setup"

    def __init__(self, parent, app):
        super().__init__(parent, bg=theme.BG)
        self.app = app
        F = app.fonts
        self.ov = None
        self.hints = []
        self.vars, self.status, self.buttons = {}, {}, []
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        widgets.heading(self, F, "Setup", "Your own game files are only ever read. Quick Install does everything; or do each step yourself.")
        sf = widgets.ScrollFrame(self)
        sf.grid(row=2, column=0, sticky="nsew", padx=(32, 18), pady=(14, 0))
        body = sf.inner
        body.columnconfigure(0, weight=1)
        self.body = body
        self.log = widgets.LogBox(self, F.mono, height=5)
        self.log.grid(row=4, column=0, sticky="ew", padx=32, pady=(8, 20))
        tk.Label(self, text="Log of this page", font=F.small, bg=theme.BG, fg=theme.MUTED).grid(row=3, column=0, sticky="w", padx=32, pady=(10, 0))

        r = 0

        o, i = widgets.card(body)
        o.grid(row=r, column=0, sticky="ew", pady=(0, 12)); r += 1
        i.columnconfigure(1, weight=1)
        self.quick = ttk.Button(i, text="Quick Install", style="Primary.TButton", command=self.do_quick)
        self.quick.grid(row=0, column=0, sticky="nw", padx=(0, 18))
        self._hint(i, "Does every step below by itself, then makes a save and installs English. Finds your files in the game folder or "
                      "where they usually are; stops and says what is missing (press it again when fixed); keeps the choices you made yourself.",
                   bg=theme.PANEL, extra=190).grid(row=0, column=1, sticky="ew")
        self.buttons.append(self.quick)


        self.mod_card, i = widgets.card(body)
        self.mod_card.grid(row=r, column=0, sticky="ew", pady=(0, 12)); r += 1
        i.columnconfigure(1, weight=1)
        tk.Label(i, text="Get the modules (once)", font=F.bold, bg=theme.PANEL, fg=theme.FG).grid(row=0, column=0, columnspan=2, sticky="w")
        self._hint(i, "The parts PROJECT BURST runs with (plugin, save tools, English) are not here yet. The launcher gets them from its release "
                      "page (internet) and shows their size; without internet, put their zips and the update list into the updates folder.",
                   bg=theme.PANEL).grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 8))
        b = ttk.Button(i, text="Get the modules", command=lambda: app.updates.press(buttons=self.buttons, log=self.log.add))
        b.grid(row=2, column=0, sticky="w")
        self.buttons.append(b)
        self.status["modules"] = tk.Label(i, text="", font=F.body, bg=theme.PANEL, fg=theme.MUTED, anchor="w")
        self.status["modules"].grid(row=2, column=1, sticky="w", padx=14)
        self.mod_card.grid_remove()


        self.py_card, i = widgets.card(body)
        self.py_card.grid(row=r, column=0, sticky="ew", pady=(0, 12)); r += 1
        tk.Label(i, text="0. Python for the kit (once)", font=F.bold, bg=theme.PANEL, fg=theme.FG).grid(row=0, column=0, columnspan=2, sticky="w")
        self._hint(i, "Needs Python 3.12 or later (64-bit) from python.org. The kit makes its own copy in python\\ and installs the small "
                      "packages it needs (internet once).", bg=theme.PANEL).grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 8))
        b = ttk.Button(i, text="Set up Python", command=self.do_python)
        b.grid(row=2, column=0, sticky="w")
        self.buttons.append(b)
        self.status["python"] = tk.Label(i, text="", font=F.body, bg=theme.PANEL, fg=theme.MUTED, anchor="w")
        self.status["python"].grid(row=2, column=1, sticky="w", padx=14)
        self.py_card.grid_remove()


        for kind, title, hint, optional in INTAKE:
            o, i = widgets.card(body)
            o.grid(row=r, column=0, sticky="ew", pady=(0, 12)); r += 1
            i.columnconfigure(0, weight=1)
            tk.Label(i, text=title, font=F.bold, bg=theme.PANEL, fg=theme.FG, anchor="w", justify="left").grid(row=0, column=0, columnspan=4, sticky="w")
            self._hint(i, hint, bg=theme.PANEL).grid(row=1, column=0, columnspan=4, sticky="ew", pady=(2, 8))
            v = tk.StringVar()
            self.vars[kind] = v
            e = widgets.entry(i, F, v)
            e.grid(row=2, column=0, sticky="ew", ipady=4)
            e.bind("<Key>", lambda ev, k=kind: self._typed(k))
            bb = ttk.Button(i, text="Browse...", command=lambda k=kind: self.browse(k))
            bb.grid(row=2, column=1, padx=(8, 0))
            cb = ttk.Button(i, text="Check and save", command=lambda k=kind: self.check(k))
            cb.grid(row=2, column=2, padx=(8, 0))
            self.buttons += [bb, cb]
            if optional:
                nb = ttk.Button(i, text="Not used", command=lambda k=kind: self.not_used(k))
                nb.grid(row=2, column=3, padx=(8, 0))
                self.buttons.append(nb)
            self.status[kind] = tk.Label(i, text="", font=F.body, bg=theme.PANEL, fg=theme.MUTED, anchor="w", justify="left")
            self.status[kind].grid(row=3, column=0, columnspan=4, sticky="w", pady=(8, 0))
        self._typing = set()
        self.rejected = {}


        o, i = widgets.card(body)
        o.grid(row=r, column=0, sticky="ew", pady=(0, 12)); r += 1
        tk.Label(i, text="5. Set up PROJECT BURST on your client", font=F.bold, bg=theme.PANEL, fg=theme.FG).grid(row=0, column=0, columnspan=3, sticky="w")
        self._hint(i, "Your client and assets are not changed: only one small loader file (winhttp.dll) is added to the client folder.",
                   bg=theme.PANEL).grid(row=1, column=0, columnspan=3, sticky="ew", pady=(2, 8))
        self.setup_btn = ttk.Button(i, text="Set up", command=self.do_install)
        self.setup_btn.grid(row=2, column=0, sticky="w")
        self.uninstall_btn = ttk.Button(i, text="Uninstall", command=self.do_uninstall)
        self.uninstall_btn.grid(row=2, column=1, padx=(8, 0))
        self.buttons += [self.setup_btn, self.uninstall_btn]
        self.status["setup"] = tk.Label(i, text="", font=F.body, bg=theme.PANEL, fg=theme.MUTED, anchor="w", justify="left")
        self.status["setup"].grid(row=2, column=2, sticky="w", padx=14)
        body.bind("<Configure>", self._resized, add="+")
        self.log.add("Press Quick Install, or do each step yourself. What the steps do is written here.")

    def _hint(self, parent, text, bg, extra=0):
        ""
        l = tk.Label(parent, text=text, font=self.app.fonts.small, bg=bg, fg=theme.MUTED, anchor="w", justify="left", wraplength=700)
        self.hints.append((l, extra))
        return l

    def _resized(self, e):
        for h, extra in self.hints:
            h.configure(wraplength=max(260, e.width - 80 - extra))
        for k in self.vars:
            self.status[k].configure(wraplength=max(260, e.width - 80))


    def on_show(self):
        self.app.worker.call("setup.overview", done=self.set_overview, fail=lambda e: self.log.add("could not read the state: %s" % e))

    def set_overview(self, ov):
        self.ov = ov
        if ov.get("missing"):
            self.mod_card.grid()
            self._say("modules", "missing: %s" % ", ".join(ov["missing"]), theme.WARN)
        else:
            self.mod_card.grid_remove()
        py = ov.get("python")
        if py is not None:
            self.py_card.grid()
            if py.get("Ready") and py.get("Outdated"):
                self._say("python", "new package versions are needed (%s): press Set up Python" % ", ".join(py["Outdated"]), theme.WARN)
            elif py.get("Ready"):
                self._say("python", "%s ready: Python %s" % (OK, py.get("Version", "")), theme.OK)
            elif py.get("Venv"):
                self._say("python", "the packages are missing: press Set up Python", theme.BAD)
            else:
                self._say("python", "not set up yet", theme.MUTED)
        else:
            self.py_card.grid_remove()
        for k in ov.get("kinds", []):
            kind, saved, found = k["kind"], k.get("saved"), k.get("found")
            v, gone = self.vars[kind], (ov.get("gone") or {}).get(kind)
            if kind in self.rejected:
                self._say(kind, "\u2717 %s%s" % (self.rejected[kind], "\nStill in use: %s" % saved.get("path", "") if saved else ""), theme.BAD)
            elif gone:
                if not v.get() and kind not in self._typing:
                    v.set(saved.get("path", "") if saved else "")
                self._say(kind, "\u2717 not found: %s\nReconnect the drive, or choose the folder again." % "; ".join(gone), theme.BAD)
            elif saved:
                if not v.get() and kind not in self._typing:
                    v.set(saved.get("path", ""))
                extra = ""
                if kind == "assets" and ov.get("assetsExtra"):
                    extra = " (+ %d more folders)" % ov["assetsExtra"]
                self._say(kind, "%s %s, checked %s%s" % (OK, saved.get("verdict", ""), saved.get("checked", ""), extra), theme.OK)
            elif found:
                if not v.get() and kind not in self._typing:
                    v.set(found)
                self._say(kind, "found here, not checked yet: press Check and save (or Quick Install)", theme.WARN)
            else:
                self._say(kind, "not used (optional)" if kind == "v9data" else "not chosen yet", theme.MUTED)
        st = ["%s: %s" % (e["edition"] or e["name"], e["state"]) for e in ov.get("editions", [])]
        self._say("setup", "   ".join(st), theme.OK if any("ready" in s for s in st) else theme.MUTED)

    def _say(self, key, text, color):
        self.status[key].configure(text=text, fg=color)

    def _typed(self, kind):
        self._typing.add(kind)
        if self.rejected.pop(kind, None):
            self._say(kind, "not checked yet: press Check and save", theme.MUTED)


    def _act(self, name, args=None, title="Not done", done=None, tag=""):
        pre = "[%s] " % tag if tag else ""
        self.app.act(name, args, log=lambda m: self.log.add(pre + m), buttons=self.buttons, title=title,
                     done=lambda r: (done(r) if done else None, self.on_show()))

    def browse(self, kind):
        v = self.vars[kind]
        d = filedialog.askdirectory(parent=self.app.root, initialdir=v.get() or None, mustexist=True, title="Choose the folder")
        if d:
            v.set(d.replace("/", "\\") if self.app.root.tk.call("tk", "windowingsystem") == "win32" else d)
            self._typed(kind)

    def check(self, kind):
        path = self.vars[kind].get().strip()
        self.log.add("[%s] checking %s ..." % (kind, path))

        def done(r):
            if not isinstance(r, dict):
                return
            acc = r.get("Accepted")
            self.log.add("[%s] %s (%s)%s: %s" % (kind, "ACCEPTED" if acc else "REFUSED", r.get("Verdict"), ", saved" if acc else ", not saved", r.get("Message")))
            for d in r.get("Details") or []:
                self.log.add("[%s]   %s" % (kind, d))
            if acc:
                self.rejected.pop(kind, None)
            else:
                self.rejected[kind] = r.get("Message") or "not accepted"
            if acc and r.get("Folder"):
                self.vars[kind].set(r["Folder"])
                self._typing.discard(kind)
            if acc and kind == "client":
                self.app.refresh_icon()
        self._act("intake.check", {"kind": kind, "path": path}, done=done)

    def not_used(self, kind):
        def done(_r):
            self.vars[kind].set("")
            self._typing.discard(kind)
            self.rejected.pop(kind, None)
            self.log.add("[%s] not used: saved" % kind)
        self._act("intake.clear", {"kind": kind}, done=done)

    def do_python(self):
        self._act("python.install", title="Python not set up", tag="0 Python")

    def do_install(self):
        self._act("setup.install", title="Not set up", tag="5 setup")

    def do_uninstall(self):
        if not messagebox.askyesno("Uninstall", "Uninstall PROJECT BURST?\nThis removes the launcher's files for every edition and the loader file "
                                   "from your client folder (only if unchanged).\nYour client, assets, DMM database folder and your saves "
                                   "(Saves page) are not touched."):
            return

        def done(r):
            if r.get("Ok") and r.get("Left"):
                messagebox.showwarning("Uninstall", "PROJECT BURST is uninstalled, but the loader file could not be taken out of a client folder used before:\n\n%s\n\n"
                                       "Press Uninstall again when that folder can be reached, or delete that file yourself." % "\n".join(r["Left"]))
        self._act("setup.uninstall", title="Not uninstalled", tag="5 setup", done=done)

    def do_quick(self):
        self.log.add("---- Quick Install")

        def done(r):
            if r.get("Ok"):
                for v in self.vars.values():
                    v.set("")
                self._typing.clear()
                self.rejected.clear()
            self.app.refresh_icon()
            self.app.updates.refresh()
        self._act("setup.quick", title="Quick Install", done=done)
        self.app.updates.watch()

""




import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import theme
import widgets


EDITOR = "burst-editor"


class LanguagePage(tk.Frame):
    title = "Language"

    def __init__(self, parent, app):
        super().__init__(parent, bg=theme.BG)
        self.app = app
        F = app.fonts
        self.packs = {}
        self.dir = None
        self.editor = True
        self.columnconfigure(0, weight=1)
        self.rowconfigure(4, weight=1)
        widgets.heading(self, F, "Language", "Language packs are built from your own game files. English needs one that is installed and in use.")
        btns = tk.Frame(self, bg=theme.BG)
        btns.grid(row=2, column=0, sticky="w", padx=32, pady=(14, 8))
        self.all, self.sel = [], []
        rows = [tk.Frame(btns, bg=theme.BG) for _ in range(2)]
        rows[0].pack(anchor="w")
        rows[1].pack(anchor="w", pady=(8, 0))
        tk.Label(rows[1], text="Your own:", font=F.body, bg=theme.BG, fg=theme.MUTED).pack(side="left", padx=(0, 10))
        for row, text, cmd, primary in ((0, "Install", self.install, True), (0, "Use", self.use, False), (0, "Remove", self.remove, False), (0, "Add ...", self.add, False), (0, "More packs ...", self.more, False),
                                        (0, "Open folder", self.open, False), (1, "New ...", self.make, False), (1, "Edit ...", self.edit, False), (1, "Share ...", self.share, False)):
            b = ttk.Button(rows[row], text=text, command=cmd, width=0, style="SmallPrimary.TButton" if primary else "Small.TButton")
            b.pack(side="left", padx=(0, 8))
            (self.all if text in ("Open folder", "Add ...", "More packs ...") else self.sel).append(b)
            if text == "Share ...":
                self.share_b = b
            if text == "Edit ...":
                self.edit_b = b
        box = tk.Frame(self, bg=theme.PANEL, highlightbackground=theme.LINE, highlightthickness=1)
        box.grid(row=3, column=0, sticky="ew", padx=32, pady=(0, 10))
        cols = (("use", "In use", 70), ("pack", "Pack", 190), ("version", "Version", 80), ("lang", "Language", 100), ("scripts", "Story scripts", 125),
                ("rows", "Translated", 125), ("inst", "Installed", 280))
        self.tree = ttk.Treeview(box, columns=[c[0] for c in cols], show="headings", selectmode="browse", height=5)
        for key, text, w in cols:
            self.tree.heading(key, text=text, anchor="w")
            self.tree.column(key, width=w, anchor="w", stretch=(key == "inst"))
        bar = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(fill="x")
        self.tree.tag_configure("use", foreground=theme.OK)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._sel())
        self.info = widgets.LogBox(self, F.mono, height=9, stamp=False)
        self.info.grid(row=4, column=0, sticky="nsew", padx=32, pady=(0, 10))
        self.log = widgets.LogBox(self, F.mono, height=5)
        self.log.grid(row=5, column=0, sticky="ew", padx=32, pady=(0, 20))

    def on_show(self, select=None):
        self.app.worker.call("packs.overview", done=lambda ov: self.set_overview(ov, select), fail=lambda e: self.log.add("could not read the packs: %s" % e))

    def set_overview(self, ov, select=None):
        keep = [select] if select else self.tree.selection()
        self.dir = ov.get("dir")
        self.editor = bool(ov.get("editor"))
        self.tree.delete(*self.tree.get_children())
        self.packs = {p["Key"]: p for p in ov.get("packs", [])}
        for p in ov.get("packs", []):
            self.tree.insert("", "end", iid=p["Key"], tags=("use",) if p.get("InUse") else (),
                             values=("yes" if p.get("InUse") else "", p.get("Id", "") + (" (own)" if p.get("Own") else ""), p.get("Version", ""), p.get("LanguageName") or p.get("Language", ""), p.get("Scripts", ""),
                                     "{:,}".format(p["Rows"]) if isinstance(p.get("Rows"), int) else p.get("Rows", ""), p.get("Installed") or "not installed"))
        sel = [k for k in keep if self.tree.exists(k)] or (self.tree.get_children()[:1])
        if sel:
            self.tree.selection_set(sel[0])
        self._sel()

    def selected(self):
        s = self.tree.selection()
        return self.packs.get(s[0]) if s else None

    def _sel(self):
        p = self.selected()
        for b in self.sel:
            b.configure(state="normal" if p and (b is not self.share_b or p.get("Own")) else "disabled")
        self.edit_b.configure(text="Edit ..." if self.editor else "Get the editor", state="normal" if not self.editor or p and p.get("CanEdit") else "disabled")
        self.info.clear()
        if not p:
            self.info.add("Choose a pack.")
            return
        if p.get("Gone"):
            lines = ["%s: installed earlier. The pack it was made from is no longer there; it can still be used." % p["Key"], "Installed: %s" % p["Installed"]]
        else:
            lines = self._about(p)
        for l in lines:
            self.info.add(l)
        self.info.text.see("1.0")

    @staticmethod
    def _about(p):
        lines = ["%s: %s" % (p["Key"], p.get("Game") or "")] + ["Note: %s" % n for n in p.get("Notes") or []]
        lines += ["From: %s%s" % (p.get("Source", ""), " (added by you)" if p.get("Own") else ""),
                 "Installed: %s" % (p["Installed"] if p.get("Installed") else "no (Install builds it from your own client and asset files, about 20 seconds)"),
                 "Prebuilt menu texts for: %s" % (p.get("Client") if p.get("Prebuilt") else "missing (the pack cannot be installed)"), "", "Credits:"]
        return lines + ["  %s" % c for c in (p.get("Credits") or [])]

    def _act(self, name, key, title, args=None):
        self.app.act(name, args or {"key": key}, log=self.log.add, buttons=self.all + self.sel, title=title,
                     done=lambda r: self.on_show(r.get("Key") if isinstance(r, dict) else None))

    def add(self):
        f = filedialog.askopenfilename(title="Add a language pack: its .zip, or the pack.json in its folder", filetypes=[("Language pack", "*.zip pack.json")])
        if f:
            self._act("packs.add", None, "Pack not added", {"path": os.path.normpath(f)})

    def make(self):
        ""
        p = self.selected()
        if not p:
            return
        a = NewDialog(self.app, p).run()
        if a:
            self.log.add("---- new pack %s" % a["id"])
            self._act("packs.make", None, "Pack not made", a)

    def edit(self):
        ""
        p = self.selected()
        if not self.editor:
            self.get_editor()
        elif p:
            self._act("packs.edit", p["Key"], "Editor not started")

    def get_editor(self):
        def done(r):
            self._sel()
            if r.get("Ok") is False:
                return
            x = next((x for x in r.get("Extras") or [] if x["Id"] == EDITOR), None)
            if not x:
                messagebox.showinfo("Get the editor", "The update page has no editor for this launcher yet. Without it: the tables in the pack's folder translate open in any table program.")
            elif messagebox.askyesno("Get the editor", "%s %s (%s)\n\nA window for your own language packs: every text with its Japanese, checks and spell check. Get it now?" % (x["Title"], x["Version"], x["SizeText"])):
                self.app.updates.press(add=EDITOR, buttons=self.all + self.sel, log=self.log.add)
        self.app.act("update.check", log=self.log.add, buttons=self.all + self.sel, title="Get the editor", done=done)

    def share(self):
        p = self.selected()
        f = p and p.get("Own") and filedialog.asksaveasfilename(title="Save the pack as a zip for others", defaultextension=".zip", initialfile=p["Key"] + ".zip", filetypes=[("Zip", "*.zip")])
        if f:
            self._act("packs.share", None, "Zip not written", {"key": p["Key"], "path": os.path.normpath(f)})

    def more(self):
        ""
        def done(r):
            self._sel()
            if r.get("Ok") is False:
                return
            extras = [x for x in r.get("Extras") or [] if x["Id"] != EDITOR]
            if not extras:
                messagebox.showinfo("More packs", "There are no more packs.")
                return
            m = tk.Menu(self, tearoff=0)
            for x in extras:
                m.add_command(label="Get %s %s (%s)" % (x["Title"], x["Version"], x["SizeText"]), command=lambda x=x: self.app.updates.press(add=x["Id"], buttons=self.all + self.sel, log=self.log.add))
            self.menu = m
            m.tk_popup(self.winfo_pointerx(), self.winfo_pointery())
        self.app.act("update.check", log=self.log.add, buttons=self.all + self.sel, title="More packs", done=done)

    def install(self):
        p = self.selected()
        if p:
            self.log.add("---- install %s" % p["Key"])
            self._act("packs.install", p["Key"], "Pack not installed")

    def use(self):
        p = self.selected()
        if p:
            self._act("packs.use", p["Key"], "Not used")

    def remove(self):
        p = self.selected()
        if not p:
            return
        if p.get("Installed"):
            after = "Its pack is no longer there, so it cannot be installed again." if p.get("Gone") else "The pack itself stays; Install builds it again."
            if messagebox.askyesno("Remove", "Remove the installed %s?\n%s\n%s" % (p["Key"], p["Installed"], after)):
                self._act("packs.remove", p["Key"], "Not removed")
        elif p.get("Own") and messagebox.askyesno("Remove", "Delete the pack %s that you added?\nThis deletes its folder:\n%s" % (p["Key"], p["Source"]), icon="warning", default="no"):
            self._act("packs.delete", p["Key"], "Not deleted")

    def open(self):
        p = self.selected()
        widgets.open_folder((p.get("Installed") or p.get("Source")) if p else self.dir)


class NewDialog:
    ""

    def __init__(self, app, base):
        F = app.fonts
        self.base = base
        self.d = d = widgets.Dialog(app, "New language pack", width=700)
        tk.Label(d.body, text="Makes an empty pack with tables to fill in: every menu text, name, title and story line in Japanese, from your own game files. "
                 "The pack you selected (%s) is the pattern for the menus; its texts stand beside the Japanese as a help." % base["Key"],
                 font=F.body, bg=theme.BG, fg=theme.FG, justify="left", wraplength=640, anchor="w").pack(anchor="w", pady=(0, 10))
        grid = tk.Frame(d.body, bg=theme.BG)
        grid.pack(fill="x")
        self.vars = {}
        for r, (key, label, hint) in enumerate((("language", "Language", "its name, as the game shows it, e.g. English"), ("id", "Short name", "the pack's folder, e.g. my-english"), ("author", "Made by", "shown in the game's credits"))):
            tk.Label(grid, text=label, font=F.body, bg=theme.BG, fg=theme.MUTED).grid(row=r, column=0, sticky="w", pady=5, padx=(0, 12))
            self.vars[key] = v = tk.StringVar()
            e = widgets.entry(grid, F, v, width=28)
            e.grid(row=r, column=1, sticky="w", ipady=3)
            tk.Label(grid, text=hint, font=F.small, bg=theme.BG, fg=theme.MUTED).grid(row=r, column=2, sticky="w", padx=10)
            if not r:
                e.focus_set()
        d.buttons("Make it (about half a minute)", self._ok)

    def _ok(self):
        self.d.result = dict({k: v.get().strip() for k, v in self.vars.items()}, key=self.base["Key"])
        self.d.destroy()

    def run(self):
        return self.d.run()

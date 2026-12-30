""



import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import theme
import widgets


class ModulesPage(tk.Frame):
    title = "Modules"

    def __init__(self, parent, app):
        super().__init__(parent, bg=theme.BG)
        self.app = app
        F = app.fonts
        self.modules, self.dir = {}, None
        self.columnconfigure(0, weight=1)
        self.rowconfigure(4, weight=1)
        widgets.heading(self, F, "Modules", "Your own mods and experimental extras. What is switched on is used from the next start of the game.")
        btns = tk.Frame(self, bg=theme.BG)
        btns.grid(row=2, column=0, sticky="w", padx=32, pady=(14, 8))
        self.buttons = {}
        for name, text, cmd, style in (("switch", "Switch on", self.switch, "SmallPrimary.TButton"), ("add", "Add ...", self.add, "Small.TButton"),
                                       ("remove", "Remove", self.remove, "Small.TButton"), ("open", "Open folder", self.open, "Small.TButton")):
            self.buttons[name] = b = ttk.Button(btns, text=text, command=cmd, width=10 if name == "switch" else 0, style=style)
            b.pack(side="left", padx=(0, 8))
        box = tk.Frame(self, bg=theme.PANEL, highlightbackground=theme.LINE, highlightthickness=1)
        box.grid(row=3, column=0, sticky="ew", padx=32, pady=(0, 10))
        cols = (("on", "On", 60), ("title", "Module", 400), ("version", "Version", 85), ("kind", "What it is", 150), ("from", "From", 135))
        self.tree = ttk.Treeview(box, columns=[c[0] for c in cols], show="headings", selectmode="browse", height=5)
        for key, text, w in cols:
            self.tree.heading(key, text=text, anchor="w")
            self.tree.column(key, width=w, anchor="w", stretch=(key == "title"))
        bar = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(fill="x")
        self.tree.tag_configure("on", foreground=theme.OK)
        self.tree.tag_configure("bad", foreground=theme.WARN)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._sel())
        self.tree.bind("<Double-1>", lambda e: self.switch() if self.tree.identify_row(e.y) and self.app.jobs == 0 else None)
        self.info = widgets.LogBox(self, F.mono, height=9, stamp=False)
        self.info.grid(row=4, column=0, sticky="nsew", padx=32, pady=(0, 10))
        self.log = widgets.LogBox(self, F.mono, height=5)
        self.log.grid(row=5, column=0, sticky="ew", padx=32, pady=(0, 20))
        self._sel()


    def on_show(self, select=None):
        self.app.worker.call("custom.overview", done=lambda r: self.set_overview(r, select), fail=lambda e: self.log.add("could not read the modules: %s" % e))

    @staticmethod
    def _kind(m):
        return " + ".join([t for t, have in (("game mod", m["Mods"]), ("voice subtitles", m["Table"])) if have]) or "?"

    def set_overview(self, r, select=None):
        keep = [select] if select else list(self.tree.selection())
        self.dir = r["dir"]
        self.modules = {m["Id"]: m for m in r["modules"]}
        self.tree.delete(*self.tree.get_children())
        for id, m in self.modules.items():
            self.tree.insert("", "end", iid=id, tags=("bad",) if m["Problem"] else ("on",) if m["On"] else (),
                             values=("yes" if m["On"] else "no", m["Title"], m["Version"], "cannot be used" if m["Problem"] else self._kind(m),
                                     "added by you" if m["Added"] else "the launcher"))
        sel = [k for k in keep if self.tree.exists(k)] or self.tree.get_children()[:1]
        if sel:
            self.tree.selection_set(sel[0])
        self._sel()

    def selected(self):
        s = self.tree.selection()
        return self.modules.get(s[0]) if s else None

    def _sel(self):
        m = self.selected()
        self.buttons["switch"].configure(text="Switch off" if m and m["On"] else "Switch on", state="normal" if m and (m["On"] or not m["Problem"]) else "disabled")
        self.buttons["remove"].configure(state="normal" if m and m["Added"] else "disabled")
        self.info.clear()
        if not m:
            lines = ["No modules yet. \u201cAdd ...\u201d takes a module's .zip or a BepInEx mod's .dll."]
        else:
            lines = ["%s %s" % (m["Title"], m["Version"])]
            lines += ["PROBLEM: %s" % m["Problem"]] if m["Problem"] else []
            lines += ["Note: %s" % n for n in m["Notes"]]
            lines += ["", m["Description"], ""] if m["Description"] else []
            lines += ["By: %s" % m["Author"]] if m["Author"] else []
            lines += ["Only for: %s" % ", ".join(m["Editions"])] if m["Editions"] else []
            lines += ["Game mods: %s" % ", ".join(m["Mods"])] if m["Mods"] else []
            lines += ["Folder: %s" % m["Folder"]]
        for l in lines:
            self.info.add(l)
        self.info.text.see("1.0")


    def _act(self, name, args, title, select=None, done=None):
        self.app.act(name, args, log=self.log.add, buttons=list(self.buttons.values()), title=title,
                     done=lambda r: (done(r) if done else None, self.on_show((r.get("Id") if isinstance(r, dict) else None) or select)))

    def switch(self):
        m = self.selected()
        if not m or (m["Problem"] and not m["On"]):
            return
        if m["Mods"] and not m["On"] and not messagebox.askyesno(
                "Switch on", "%s is a game mod: program code that runs with the game and can do anything a program on your computer can.\n\n"
                "Switch it on only if you trust where it comes from." % m["Title"], icon="warning", default="no"):
            return
        self._act("custom.switch", {"id": m["Id"], "on": not m["On"]}, "Not switched", m["Id"])

    def add(self):
        f = filedialog.askopenfilename(title="Add a module", filetypes=[("Module or BepInEx mod", "*.zip *.dll")])
        if f:
            self._act("custom.add", {"path": os.path.normpath(f)}, "Module not added", done=self._added)

    @staticmethod
    def _added(r):
        if r.get("SwitchedOff"):
            messagebox.showinfo("Add a module", "%s is replaced and switched off: its program code is another one now. Switch it on again to use it." % r["Id"])

    def remove(self):
        m = self.selected()
        if m and m["Added"] and messagebox.askyesno("Remove", "Remove the module %s?\nThis deletes its folder:\n%s" % (m["Title"], m["Folder"])):
            self._act("custom.remove", {"id": m["Id"]}, "Not removed")

    def open(self):
        m = self.selected()
        widgets.open_folder(m["Folder"] if m else self.dir)

""




import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import theme
import widgets


def _when(iso):
    return (iso or "")[:16].replace("T", " ")


class SavesPage(tk.Frame):
    title = "Saves"

    def __init__(self, parent, app):
        super().__init__(parent, bg=theme.BG)
        self.app = app
        F = app.fonts
        self.editions = []
        self.ov = None
        self.profiles, self.deleted = {}, {}
        self._built = set()
        self.columnconfigure(0, weight=1)
        self.rowconfigure(4, weight=1)
        widgets.heading(self, F, "Saves", "Each save is a folder of its own; one is chosen per edition and used at every start.")

        bar = tk.Frame(self, bg=theme.BG)
        bar.grid(row=2, column=0, sticky="ew", padx=32, pady=(14, 8))
        tk.Label(bar, text="Edition", font=F.body, bg=theme.BG, fg=theme.MUTED).pack(side="left", padx=(0, 10))
        self.ed_var = tk.StringVar()
        self.ed_box = ttk.Combobox(bar, textvariable=self.ed_var, state="readonly", values=[], width=34)
        self.ed_box.pack(side="left")
        self.ed_box.bind("<<ComboboxSelected>>", lambda e: self.refresh())

        btns = widgets.ButtonRow(self)
        btns.grid(row=3, column=0, sticky="ew", padx=32, pady=(0, 8))
        self.always, self.needs_sel = [], []

        def button(text, cmd, sel=True, primary=False):
            b = ttk.Button(btns, text=text, command=cmd, width=0, style="SmallPrimary.TButton" if primary else "Small.TButton")
            btns.add(b)
            (self.needs_sel if sel else self.always).append(b)
            return b
        button("Add...", self.add, sel=False, primary=True)
        button("Choose", self.choose)
        button("Back up", self.backup)
        self.restore_b = button("Restore...", self.restore)
        button("Complete a copy...", self.copy)
        button("Delete", self.delete)
        button("Open folder", self.open, sel=False)

        box = tk.Frame(self, bg=theme.PANEL, highlightbackground=theme.LINE, highlightthickness=1)
        box.grid(row=4, column=0, sticky="nsew", padx=32, pady=(0, 8))
        cols = (("chosen", "Chosen", 90), ("name", "Save", 170), ("build", "Made from", 210), ("changed", "Last changed", 175), ("backups", "Backups", 90), ("folder", "Folder", 340))
        self.tree = ttk.Treeview(box, columns=[c[0] for c in cols], show="headings", selectmode="browse", height=7)
        for key, text, w in cols:
            self.tree.heading(key, text=text, anchor="w")
            self.tree.column(key, width=w, anchor="w", stretch=(key == "folder"))
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.tag_configure("chosen", foreground=theme.OK)
        self.tree.tag_configure("deleted", foreground=theme.MUTED)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._sel())
        self.tree.bind("<Double-1>", lambda e: self.choose())
        self.dir_lbl = tk.Label(self, text="", font=F.small, bg=theme.BG, fg=theme.MUTED, anchor="w")
        self.dir_lbl.grid(row=5, column=0, sticky="w", padx=32, pady=(0, 8))
        self.log = widgets.LogBox(self, F.mono, height=5)
        self.log.grid(row=6, column=0, sticky="ew", padx=32, pady=(0, 20))


    def on_show(self):
        if not self.editions:
            self.app.worker.call("config.info", done=self._got_editions, fail=lambda e: self.log.add("could not read the editions: %s" % e))
        else:
            self.refresh()

    def _got_editions(self, ci):
        self.editions = [e for e in ci.get("editions", [])]
        self.ed_box.configure(values=[e["name"] for e in self.editions])
        if self.editions and not self.ed_var.get():
            self.ed_var.set(self.editions[0]["name"])
        self.refresh()

    def edition(self):
        n = self.ed_var.get()
        return next((e for e in self.editions if e["name"] == n), None)

    def refresh(self):
        e = self.edition()
        if not e:
            return

        if e["id"] not in self._built:
            self._built.add(e["id"])
            self.app.worker.call("saves.builds", {"edition": e["id"]}, log=self.log.add, done=lambda r: self.refresh() if r.get("updated") else None,
                                 fail=lambda err: self.log.add("WARNING: %s" % err))
        self.app.worker.call("saves.overview", {"edition": e["id"]}, done=self.set_overview, fail=lambda err: self.log.add("could not read the saves: %s" % err))

    def set_overview(self, ov):
        self.ov = ov
        keep = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        self.profiles = {p["Name"]: p for p in ov.get("profiles", [])}
        for p in ov.get("profiles", []):
            self.tree.insert("", "end", iid=p["Name"], tags=("chosen",) if p.get("Chosen") else (),
                             values=("yes" if p.get("Chosen") else "", p["Name"], p.get("Build", ""), _when(p.get("Changed")), p.get("Backups", 0), p.get("Folder", "")))
        self.deleted = {d["Name"]: d for d in ov.get("deleted", [])}
        for d in self.deleted.values():
            self.tree.insert("", "end", iid=d["Name"], tags=("deleted",), values=("", d["Name"], "deleted", "", d["Backups"], "Restore brings it back"))
        for k in keep:
            if self.tree.exists(k):
                self.tree.selection_set(k)
        self.dir_lbl.configure(text="saves in %s" % ov.get("dir", ""))
        self._sel()

    def selected(self):
        s = self.tree.selection()
        return self.profiles.get(s[0]) if s else None

    def _sel(self):
        on = "normal" if self.selected() else "disabled"
        for b in self.needs_sel:
            b.configure(state=on)
        if self._deleted():
            self.restore_b.configure(state="normal")

    def _deleted(self):
        s = self.tree.selection()
        return self.deleted.get(s[0]) if s else None


    def _act(self, name, args, title="Not done", done=None):
        e = self.edition()
        args = dict(args or {}, edition=e["id"])
        self.app.act(name, args, log=self.log.add, buttons=self.always + self.needs_sel, title=title,
                     done=lambda r: (done(r) if done else None, self._sel(), self.refresh()), failed=lambda e: self._sel())

    def choose(self):
        p = self.selected()
        if p:
            self._act("saves.choose", {"name": p["Name"]}, done=lambda r: self.log.add("%s chosen for %s" % (p["Name"], self.ed_var.get())))

    def backup(self):
        p = self.selected()
        if p and (not p.get("Drops") or messagebox.askokcancel("Back up", "Five backups of a save are kept. This new one of %s removes the oldest:\n%s\n\n"
                  "To keep that one for good, press Cancel and rename its folder (Open folder, _backups)." % (p["Name"], p["Drops"]))):
            self._act("saves.backup", {"name": p["Name"]})

    def delete(self):
        p = self.selected()
        if p and messagebox.askyesno("Delete", "Delete the save %s?\n%s\nThis cannot be undone. Its backups are kept." % (p["Name"], p["Folder"]), icon="warning"):
            self._act("saves.delete", {"name": p["Name"]})

    def open(self):
        p = self.selected()
        widgets.open_folder(p["Folder"] if p else (self.ov or {}).get("dir"))

    def restore(self):
        p = self.selected() or self._deleted()
        if not p:
            return
        there = p["Name"] in self.profiles

        def got(bks):
            if not bks:
                messagebox.showinfo("Restore", "%s has no backups yet." % p["Name"])
                return
            d = widgets.Dialog(self.app, "Restore %s" % p["Name"], width=420)
            lb = tk.Listbox(d.body, height=7, font=self.app.fonts.body, bg=theme.PANEL2, fg=theme.FG, selectbackground=theme.ACCENT,
                            selectforeground="#ffffff", relief="flat", highlightthickness=1, highlightbackground=theme.LINE, activestyle="none")
            lb.pack(fill="x")
            for b in bks:
                lb.insert("end", b["Name"] + ("   (damaged)" if b.get("Damaged") else "   (made before a restore)" if b.get("Automatic") else ""))
            lb.selection_set(0)

            def ok():
                if lb.curselection():
                    d.result = bks[lb.curselection()[0]]["Name"]
                    d.destroy()
            d.buttons("Restore", ok)
            bn = d.run()
            if bn and messagebox.askyesno("Restore", ("Restore %s from the backup %s?\nA backup of the save as it is now is made first." if there else "Bring the deleted save %s back from the backup %s?") % (p["Name"], bn)):
                self._act("saves.restore", {"name": p["Name"], "backup": bn})
        self.app.worker.call("saves.backups", {"edition": self.edition()["id"], "name": p["Name"]}, done=got,
                             fail=lambda e: messagebox.showerror("Restore", str(e)))

    def add(self):
        if not self.ov:
            return
        r = AddDialog(self.app, self.ed_var.get(), self.ov).run()
        if r:
            self.log.add("---- add a save: %s" % r["name"])
            self._act("saves.add", r, title="Save not added")

    def _not_copied(self):
        text = ""
        return text

    def copy(self):
        p = self.selected()
        if not p or not self.ov:
            return
        d = widgets.Dialog(self.app, "Complete a copy of %s" % p["Name"], width=560)
        F = self.app.fonts
        tk.Label(d.body, text="A new save: %s as it is now, with everything unlocked. %s itself is only read and stays as it is." % (p["Name"], p["Name"]) + self._not_copied(),
                 font=F.body, bg=theme.BG, fg=theme.FG, justify="left", wraplength=500, anchor="w").pack(anchor="w")
        row = tk.Frame(d.body, bg=theme.BG)
        row.pack(fill="x", pady=12)
        tk.Label(row, text="Name", font=F.body, bg=theme.BG, fg=theme.MUTED).pack(side="left", padx=(0, 12))
        nv = tk.StringVar(value="%s-all" % p["Name"] if len(p["Name"]) <= 36 else "")
        e = widgets.entry(row, F, nv, width=30)
        e.pack(side="left", ipady=3)
        e.focus_set()
        tk.Label(d.body, text=self.ov.get("warning", ""), font=F.small, bg=theme.BG, fg=theme.BAD, justify="left", wraplength=500, anchor="w").pack(anchor="w")

        def ok():
            d.result = nv.get().strip()
            d.destroy()
        d.buttons("Make the copy (about a minute)", ok)
        name = d.run()
        if name:
            self.log.add("---- complete a copy of %s as %s" % (p["Name"], name))
            self._act("saves.copy", {"from": p["Name"], "name": name}, title="Copy not made")


class AddDialog:
    ""


    def __init__(self, app, edition_name, ov):
        self.app, self.ov = app, ov
        F = app.fonts
        self.d = d = widgets.Dialog(app, "Add a save to %s" % edition_name, width=700)
        self.kind = tk.StringVar()
        self.radios = []
        for k in ov.get("kinds", []):
            why = k.get("Why") or ""
            rb = tk.Radiobutton(d.body, text=k["Title"] + (("   (%s)" % why) if why else ""), variable=self.kind, value=k["Id"], font=F.body,
                                bg=theme.BG, fg=theme.FG, selectcolor=theme.PANEL2, activebackground=theme.BG, activeforeground=theme.FG,
                                disabledforeground=theme.MUTED, anchor="w", justify="left", wraplength=640, highlightthickness=0, borderwidth=0,
                                state="disabled" if why else "normal", command=self._pick)
            rb.pack(anchor="w", pady=3)
            self.radios.append((k, rb))
        grid = tk.Frame(d.body, bg=theme.BG)
        grid.pack(fill="x", pady=(12, 4))
        grid.columnconfigure(1, weight=1)

        def lab(r, t, hint=""):
            tk.Label(grid, text=t, font=F.body, bg=theme.BG, fg=theme.MUTED).grid(row=r, column=0, sticky="w", pady=5, padx=(0, 12))
            if hint:
                tk.Label(grid, text=hint, font=F.small, bg=theme.BG, fg=theme.MUTED).grid(row=r, column=2, sticky="w", padx=10)
        lab(0, "Name", "the save's name (its folder)")
        self.name = tk.StringVar()
        self.name_e = widgets.entry(grid, F, self.name, width=28)
        self.name_e.grid(row=0, column=1, sticky="w", ipady=3)
        lab(1, "Player name", "shown in the game (new player only)")
        self.pn = tk.StringVar(value="Player")
        self.pn_e = widgets.entry(grid, F, self.pn, width=28)
        self.pn_e.grid(row=1, column=1, sticky="w", ipady=3)
        lab(2, "Import from")
        self.src = tk.StringVar()
        srow = tk.Frame(grid, bg=theme.BG)
        srow.grid(row=2, column=1, columnspan=2, sticky="ew", pady=5)
        srow.columnconfigure(0, weight=1)
        self.src_e = widgets.entry(srow, F, self.src, width=40)
        self.src_e.grid(row=0, column=0, sticky="ew", ipady=3)
        self.src_b = ttk.Button(srow, text="Browse...", command=self._browse)
        self.src_b.grid(row=0, column=1, padx=(8, 0))
        self.all_var = tk.BooleanVar()
        self.all_t = theme.Toggle(d.body, "Everything unlocked (all quests, cards, voices, songs, dresses, titles)", self.all_var, lambda: None, F.body, bg=theme.BG)
        self.all_t.pack(anchor="w", pady=(8, 0))
        tk.Label(d.body, text="%s Your folders and the save you start from are only read: a new save is made." % ov.get("warning", ""), font=F.small,
                 bg=theme.BG, fg=theme.BAD, justify="left", wraplength=640, anchor="w").pack(anchor="w", pady=(4, 0))
        first = next((rb for k, rb in self.radios if not k.get("Why")), None)
        if first:
            first.invoke()
        d.buttons("Add (about a minute)", self._ok)

    def _pick(self):
        k = next((k for k, rb in self.radios if k["Id"] == self.kind.get()), None)
        if not k:
            return
        self.name.set(k["Name"])
        imp = k["Id"] == "import"
        self.src_e.configure(state="normal" if imp else "disabled")
        self.src_b.configure(state="normal" if imp else "disabled")
        self.pn_e.configure(state="normal" if k.get("Unlock") == "always" else "disabled")
        self.all_var.set(k.get("Unlock") == "always")
        self.all_t.enable(k.get("Unlock") == "choice")

    def _browse(self):
        p = filedialog.askdirectory(parent=self.d, title="Your save: a DMM database folder (with UserData.db) or 9.0 Android data")
        if p:
            self.src.set(p)

    def _ok(self):
        if not self.kind.get():
            return
        self.d.result = {"kind": self.kind.get(), "name": self.name.get().strip(), "from": self.src.get().strip(),
                         "complete": bool(self.all_var.get()), "playerName": self.pn.get().strip()}
        self.d.destroy()

    def run(self):
        return self.d.run()

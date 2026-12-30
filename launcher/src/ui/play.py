""




import tkinter as tk
from tkinter import ttk

import theme

SYMBOL = {"ok": ("\u2713", theme.OK), "bad": ("\u2717", theme.BAD), "warn": ("!", theme.WARN), "info": ("\u2022", theme.MUTED)}


DATABASES, PYTHON = "DMM database folder", "Python for the kit"


def _get(d, key, default=None):
    return d.get(key, default) if isinstance(d, dict) else default


def _shorten(path, n=44):
    ""
    return path if len(path) <= n else "\u2026" + path[-(n - 1):]


class PlayPage(tk.Frame):
    title = "Play"

    def __init__(self, parent, app):
        super().__init__(parent, bg=theme.BG)
        self.app = app
        F = app.fonts
        self.ov = None
        self.copies = []
        self.blocking = []
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        tk.Label(self, text="Play", font=F.h1, bg=theme.BG, fg=theme.FG).grid(row=0, column=0, sticky="w", padx=32, pady=(26, 0))
        self.sub = tk.Label(self, text="", font=F.body, bg=theme.BG, fg=theme.MUTED)
        self.sub.grid(row=1, column=0, sticky="w", padx=32, pady=(2, 0))

        body = tk.Frame(self, bg=theme.BG)
        body.grid(row=2, column=0, sticky="nsew", padx=32, pady=(22, 24))
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, minsize=350)
        body.rowconfigure(0, weight=1)

        left = tk.Frame(body, bg=theme.BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 28))
        tk.Label(left, text="Ready check", font=F.h2, bg=theme.BG, fg=theme.FG).pack(anchor="w")
        self.checks = tk.Frame(left, bg=theme.BG)
        self.checks.pack(fill="x", anchor="n", pady=(10, 0))
        self.checks.bind("<Configure>", self._resized)

        card = tk.Frame(body, bg=theme.PANEL, highlightbackground=theme.LINE, highlightthickness=1)
        card.grid(row=0, column=1, sticky="new")
        inner = tk.Frame(card, bg=theme.PANEL)
        inner.pack(fill="both", expand=True, padx=18, pady=16)
        inner.columnconfigure(1, weight=1)
        tk.Label(inner, text="Quick settings", font=F.h2, bg=theme.PANEL, fg=theme.FG).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

        def label(r, text):
            tk.Label(inner, text=text, font=F.body, bg=theme.PANEL, fg=theme.MUTED).grid(row=r, column=0, sticky="w", pady=6, padx=(0, 14))

        label(1, "Edition")
        self.copy_var = tk.StringVar()
        self.copy_box = ttk.Combobox(inner, textvariable=self.copy_var, state="readonly", values=[], width=26)
        self.copy_box.grid(row=1, column=1, sticky="ew", pady=6)
        self.copy_box.bind("<<ComboboxSelected>>", lambda e: self.render())
        label(2, "Language")
        self.lang_var = tk.StringVar(value="EN")
        self.lang_box = ttk.Combobox(inner, textvariable=self.lang_var, state="readonly", values=["EN", "JP"], width=8)
        self.lang_box.grid(row=2, column=1, sticky="w", pady=6)
        self.lang_picked = False
        self.lang_box.bind("<<ComboboxSelected>>", lambda e: (setattr(self, "lang_picked", True), self.render()))
        label(3, "Save")
        self.save_lbl = tk.Label(inner, text="", font=F.body, bg=theme.PANEL, fg=theme.FG, anchor="w", justify="left")
        self.save_lbl.grid(row=3, column=1, sticky="ew", pady=6)
        label(4, "English")
        self.pack_lbl = tk.Label(inner, text="", font=F.body, bg=theme.PANEL, fg=theme.FG, anchor="w", justify="left")
        self.pack_lbl.grid(row=4, column=1, sticky="ew", pady=6)

    def _wrap(self):
        ""
        return max(200, self.checks.winfo_width() - 50)

    def _resized(self, _event):
        w = self._wrap()
        for d in getattr(self, "detail_labels", []):
            d.configure(wraplength=w)


    def on_show(self):
        self.app.worker.call("play.overview", done=self.set_overview, fail=self._failed)

    def _failed(self, err):
        self.app.log_line("Play page: %s" % err)
        self.sub.configure(text="could not read the state: %s" % err, fg=theme.BAD)

    def set_overview(self, ov):
        first = self.ov is None
        self.ov = ov
        self.copies = ov.get("copies", [])
        names = [c["name"] for c in self.copies]
        self.copy_box.configure(values=names)
        last = _get(ov, "last") or {}
        if self.copy_var.get() not in names:
            pick = next((c["name"] for c in self.copies if c["id"] == _get(last, "copy")), names[0] if names else "")
            self.copy_var.set(pick)
        if first and _get(last, "language") in ("EN", "JP"):
            self.lang_var.set(last["language"])
            self.lang_picked = True
        c, pk = self.selected(), _get(ov, "pack") or {}
        if not self.lang_picked and c and c["inPlace"]:
            self.lang_var.set("EN" if pk.get("name") and pk.get("folderOk") else "JP")
        self.render()

    def selected(self):
        n = self.copy_var.get()
        return next((c for c in self.copies if c["name"] == n), None)


    def render(self):
        ov, F = self.ov, self.app.fonts
        for w in self.checks.winfo_children():
            w.destroy()
        if not ov:
            return
        c = self.selected()
        lang = self.lang_var.get()
        rows = []

        def chosen(title, key, where):
            p, gone = _get(ov["player"], key), (ov.get("gone") or {}).get(key)
            if gone and key == "assets" and 1 + len(ov["player"].get("assetsExtra") or []) > len(gone):
                rows.append(("warn", title, "one is not found: %s \u2014 reconnect the drive or choose it again" % "; ".join(gone)))
            elif gone:
                rows.append(("bad", title, "not found: %s \u2014 reconnect the drive or choose it again" % "; ".join(gone)))
            elif p:
                rows.append(("ok", title, _shorten(_get(p, "path", ""), 32)))
            else:
                rows.append(("bad", title, "not chosen yet \u2014 %s" % where))

        if ov.get("missing"):
            rows.append(("bad", "Modules", "missing: %s \u2014 Setup page" % ", ".join(ov["missing"])))
        chosen("Your DMM client", "client", "Setup page, step 1")
        chosen("Asset folder", "assets", "Setup page, step 2")
        chosen(DATABASES, "dmmdata", "Setup page, step 3")
        if c and c["inPlace"]:
            st = c.get("lineState") or "unknown"
            rows.append(("ok" if st == "ready" else "bad", "PROJECT BURST on your client", st if st != "ready" else "set up and ready"))
            if c.get("save") and c.get("saveFolderOk"):
                rows.append(("ok", "Save", "%s" % c["save"]))
            else:
                rows.append(("bad", "Save", "none chosen \u2014 Saves page"))
            pk = ov.get("pack") or {}
            if lang == "JP":
                rows.append(("info", "English", "not needed for Japanese"))
            elif _get(pk, "name") and pk.get("folderOk"):
                rows.append(("ok", "English", "language pack %s" % pk["name"]))
            else:
                rows.append(("bad", "English", "no language pack installed \u2014 Language page"))
        elif c:
            rows.append(("info", "Development copy", "uses the copy's own save and files"))
        py = ov.get("python")
        if py:
            if py.get("Ready") and py.get("Outdated"):
                rows.append(("warn", PYTHON, "new package versions are needed \u2014 Setup page, step 0"))
            elif py.get("Ready"):
                rows.append(("ok", PYTHON, "Python %s ready" % py.get("Version", "")))
            else:
                rows.append(("bad", PYTHON, "not set up \u2014 Setup page, step 0"))

        self.detail_labels = []
        for r, (state, title, detail) in enumerate(rows):
            sym, col = SYMBOL[state]
            tk.Label(self.checks, text=sym, font=F.bold, bg=theme.BG, fg=col, width=2).grid(row=r, column=0, sticky="nw", pady=4)
            cell = tk.Frame(self.checks, bg=theme.BG)
            cell.grid(row=r, column=1, sticky="nw", pady=4, padx=(4, 0))
            tk.Label(cell, text=title, font=F.bold, bg=theme.BG, fg=theme.FG, anchor="w").pack(anchor="w")
            d = tk.Label(cell, text=detail, font=F.small, bg=theme.BG, fg=theme.MUTED, anchor="w", justify="left", wraplength=self._wrap())
            d.pack(anchor="w")
            self.detail_labels.append(d)
        self.checks.columnconfigure(1, weight=1)

        todo = sum(1 for r in rows if r[0] == "bad")

        self.blocking = ["%s: %s" % r[1:] for r in rows if r[0] == "bad" and r[1] not in (DATABASES, PYTHON, "Modules")]
        if c:
            self.sub.configure(text="%s \u00b7 %s \u00b7 %s" % (c["name"], lang, "ready to start" if not todo else "%d thing%s to do" % (todo, "" if todo == 1 else "s")),
                               fg=theme.OK if not todo else theme.WARN)
        self.save_lbl.configure(text=(c.get("save") or "none chosen") if c and c["inPlace"] else "the copy's own")
        pk = ov.get("pack") or {}
        self.pack_lbl.configure(text="Japanese" if lang == "JP" else (pk.get("name") or "no pack installed") if c and c["inPlace"] else "\u2014")
        self.app.set_ready(not todo if c else False, todo)

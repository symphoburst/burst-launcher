""
import tkinter as tk
from tkinter import messagebox, ttk

import theme
import widgets


class SettingsPage(tk.Frame):
    ""


    title = "Settings"
    MODES = (("", "As the game was left"), ("window", "Window"), ("fullscreen", "Full screen"))

    def __init__(self, parent, app):
        super().__init__(parent, bg=theme.BG)
        self.app = app
        F = app.fonts
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        widgets.heading(self, F, "Settings", "Used at the next start of the game.")
        self.scroll = widgets.ScrollFrame(self)
        self.scroll.grid(row=2, column=0, sticky="nsew", padx=(32, 12), pady=(18, 12))
        self.vars, self.toggles, self.boxes = {}, {}, {}
        self.dialogue = ""
        self.game, self.running = {}, False
        self.controls = {}
        self.option_vars = {}

        i = self._card("Window")
        self._combo(i, 1, "screenMode", "Show the game", [t for _, t in self.MODES])
        self._combo(i, 2, "windowSize", "Size", [self.MODES[0][1]])
        self._hint(i, 3, "A choice made here is used at every start. You can still change both in the game while it runs.")

        i = self._card("Extras")
        self._switch(i, 1, "radio", "Radio screen", "Shows the radio screen in the game.")

        self._switch(i, 3, "tapSparkles", "Tap sparkles", "Shows sparkles when you click or drag in the game.")

        self._switch(i, 5, "chapterCredits", "Translator credits at chapter start",
                     "Shows the credits watermark in English stories. Takes effect on the next launch.")

        i = self.fonts_card = self._card("Story dialogue")
        self._switch(i, 1, "shareStoryFont", "Use story settings for battle cutscenes",
                     "Original keeps each dialogue window's own font or size. Long lines may shrink to fit.")
        sizes = ["Original"] + [str(n) for n in range(12, 49)]
        self.samples, self.usable = {}, {}
        for prefix, label, row in (("story", "Story", 3), ("battle", "Battle", 6)):
            self._combo(i, row, prefix + "Font", label + " font", ["Original"])
            self._combo(i, row + 1, prefix + "Size", label + " size", sizes)
            self.samples[prefix] = self._samples(i, row + 2)
        self.reset_btn = tk.Button(i, text="Reset dialogue defaults", command=self._reset_fonts)
        self.reset_btn.grid(row=9, column=0, sticky="w")
        self._hint(i, 10, "The preview is an approximation: the game wraps, spaces and shrinks lines itself, and Original looks different there. The lists show the fonts the game can use. To add one, right-click the font file in Windows "
                          "and choose \u201cInstall for all users\u201d, then open this page again.")
        self.fonts_note = self._hint(i, 11, "")

        i = self._card("Game options")
        self.edition_var = tk.StringVar()
        self.edition_lbl = tk.Label(i, text="Edition", font=F.body, bg=theme.PANEL, fg=theme.MUTED)
        self.edition_box = self._no_wheel(ttk.Combobox(i, textvariable=self.edition_var, state="readonly", width=22))
        self.edition_box.bind("<<ComboboxSelected>>", lambda e: self._draw_options())
        self.edition_lbl.grid(row=1, column=0, sticky="w", pady=6, padx=(0, 18))
        self.edition_box.grid(row=1, column=1, sticky="w", pady=6)
        self.save_lbl = self._hint(i, 2, "")
        self.options = tk.Frame(i, bg=theme.PANEL)
        self.options.grid(row=3, column=0, columnspan=2, sticky="ew")


    def _card(self, title):
        o, i = widgets.card(self.scroll.inner)
        o.pack(fill="x", pady=(0, 16), padx=(0, 20))
        i.columnconfigure(1, weight=1)
        tk.Label(i, text=title, font=self.app.fonts.h2, bg=theme.PANEL, fg=theme.FG).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
        return i

    def _hint(self, parent, row, text, indent=0):
        h = tk.Label(parent, text=text, font=self.app.fonts.small, bg=theme.PANEL, fg=theme.MUTED, anchor="w", justify="left", wraplength=640)
        h.grid(row=row, column=0, columnspan=2, sticky="w", padx=(indent, 0), pady=(0, 8))
        return h

    def _samples(self, parent, row):
        ""
        box = tk.Frame(parent, bg=theme.PANEL)
        box.grid(row=row, column=0, columnspan=2, sticky="w", pady=(0, 8))
        r = {}
        for part in ("short", "long", "note", "japanese"):
            r[part] = tk.Label(box, font=self.app.fonts.small, bg=theme.PANEL, fg=theme.MUTED, anchor="w", justify="left", wraplength=640)
        return r

    def _switch(self, parent, row, key, text, hint):
        self.vars[key] = v = tk.BooleanVar()
        self.toggles[key] = theme.Toggle(parent, text, v, lambda: self._set(key), self.app.fonts.bold)
        self.toggles[key].grid(row=row, column=0, columnspan=2, sticky="w")
        return self._hint(parent, row + 1, hint, 34)

    def _combo(self, parent, row, key, text, values):
        tk.Label(parent, text=text, font=self.app.fonts.body, bg=theme.PANEL, fg=theme.MUTED).grid(row=row, column=0, sticky="w", pady=6, padx=(0, 18))
        self.vars[key] = v = tk.StringVar(value=values[0])
        self.boxes[key] = b = self._no_wheel(ttk.Combobox(parent, textvariable=v, state="readonly", values=values, width=22))
        b.grid(row=row, column=1, sticky="w", pady=6)
        b.bind("<<ComboboxSelected>>", lambda e: self._set(key))

    def _no_wheel(self, w):
        ""
        def wheel(e):
            self.scroll._on_wheel(e)
            return "break"
        w.bind("<MouseWheel>", wheel)
        return w

    def _preview(self):
        shared, locked = self.vars["shareStoryFont"].get(), bool(self.dialogue)
        for key in ("storyFont", "storySize", "battleFont", "battleSize"):
            self.boxes[key].configure(state="disabled" if locked or shared and key.startswith("battle") else "readonly")
        self.toggles["shareStoryFont"].enable(not locked)
        self.reset_btn.configure(state="disabled" if locked else "normal")
        self.fonts_note.configure(text={"running": "The game is running: close it first to change these.",
                                        "setup": "Set up PROJECT BURST first (Setup page)."}.get(self.dialogue, ""))
        small = self.app.fonts.small
        for prefix, sample in self.samples.items():
            for part in sample.values():
                part.pack_forget()
                part.configure(text="", font=small, fg=theme.MUTED)
            sample["note"].pack(anchor="w")
            family, size = self.vars[prefix + "Font"].get(), self.vars[prefix + "Size"].get()
            if prefix == "battle" and shared:
                sample["note"].configure(text="Uses the story settings.")
                continue
            if family != "Original" and family not in self.usable:
                sample["note"].configure(fg=theme.WARN,
                                 text="\u201c%s\u201d is not available to the game (removed, or not installed for all users). "
                                      "The original font is used until you choose another." % family)
                continue
            for part in sample.values():
                part.pack_forget()
                part.pack(anchor="w")

            half = .55 * self.winfo_fpixels("1i") / 96
            normal, width = (32, 1150) if prefix == "story" else (30, 1000)
            pixels = -round((normal if size == "Original" else int(size)) * half)
            about = self.usable.get(family)
            shown = (about["windows"] if about else "Segoe UI", pixels)
            whole = bool(about and about["japanese"])
            sample["short"].configure(font=shown, text="Ready? Let’s go!")
            sample["long"].configure(font=shown, wraplength=round(width * half),
                                     text="We’ll meet at the café on the corner, even if the last train has already left — and this time, "
                                          "nobody goes home before everyone has heard the whole story, all right?")
            sample["note"].configure(text="Japanese and mixed lines" + (
                ":" if whole or not about else " (a character is missing, so this whole sample uses the original font):"))
            sample["japanese"].configure(font=shown if whole else ("Yu Gothic UI", pixels), text=self.mixed_sample)

    def _reset_fonts(self):
        for key in ("storyFont", "storySize", "battleFont", "battleSize", "shareStoryFont"):
            self.vars[key].set(True if key == "shareStoryFont" else "Original")
            self._set(key)


    def on_show(self):
        self.app.worker.call("settings.all", done=self._loaded, fail=lambda e: self.app.log_line("settings: %s" % e))

    def _loaded(self, r):
        left = self.MODES[0][1]
        self.boxes["windowSize"].configure(values=[left] + r["sizes"])
        self.vars["windowSize"].set(r["windowSize"] or left)
        self.vars["screenMode"].set(dict(self.MODES).get(r["screenMode"], left))
        for k in self.toggles:
            self.vars[k].set(bool(r[k]))
        self.usable, self.dialogue = r["fonts"], r["dialogue"]
        self.mixed_sample = r["mixedSample"]
        if self.dialogue == "none":
            self.fonts_card.master.pack_forget()
        for key in ("storyFont", "battleFont"):
            self.boxes[key].configure(values=["Original"] + list(self.usable))
        for key in ("storyFont", "storySize", "battleFont", "battleSize"):
            self.vars[key].set(r[key] or "Original")
        self._preview()
        self.game = {e["edition"]: e for e in r["game"]["editions"]}
        self.running = r["game"]["running"]
        names = list(self.game)
        self.edition_box.configure(values=names)
        if self.edition_var.get() not in names:
            self.edition_var.set(names[0] if names else "")
        for w in (self.edition_lbl, self.edition_box):
            w.grid() if len(names) > 1 else w.grid_remove()
        self._draw_options()

    def _draw_options(self):
        F = self.app.fonts
        for w in self.options.winfo_children():
            w.destroy()
        self.controls, self.option_vars = {}, {}
        e = self.game.get(self.edition_var.get())
        if not e or not e["save"]:
            self.save_lbl.configure(text="No save chosen yet: the game keeps these options in the save (Saves page).", fg=theme.WARN)
            return
        if self.running:
            self.save_lbl.configure(text="The game is running: change these in the game's own options, or close the game first.", fg=theme.WARN)
        else:
            self.save_lbl.configure(text="Kept in the save \u201c%s\u201d: the same options as in the game's own menu. Each save has its own." % e["save"], fg=theme.MUTED)
        group, row = None, 0
        for o in e["options"]:
            if o["group"] != group:
                group, row = o["group"], row + 1
                tk.Label(self.options, text=group, font=F.bold, bg=theme.PANEL, fg=theme.FG).grid(row=row, column=0, columnspan=3, sticky="w", pady=(8, 2))
            if o["kind"] == "volume":
                row += 1
                tk.Label(self.options, text=o["label"], font=F.body, bg=theme.PANEL, fg=theme.MUTED).grid(row=row, column=0, sticky="w", padx=(0, 18))
                c = theme.Slider(self.options, lambda v, k=o["id"]: self._set_option(k, v), F.body)
                self._no_wheel(c.scale)
                c.set(o["value"])
                c.grid(row=row, column=1, sticky="w")
            else:
                v = self.option_vars[o["id"]] = tk.BooleanVar(value=o["value"])
                c = theme.Toggle(self.options, o["label"], v, lambda k=o["id"]: self._set_option(k, self.option_vars[k].get()), F.body)
                if o["label"] == "Mute":
                    c.grid(row=row, column=2, sticky="w", padx=(18, 0))
                else:
                    row += 1
                    c.grid(row=row, column=0, columnspan=3, sticky="w")
                    if o["hint"]:
                        row += 1
                        tk.Label(self.options, text=o["hint"], font=F.small, bg=theme.PANEL, fg=theme.MUTED).grid(
                            row=row, column=0, columnspan=3, sticky="w", padx=(34, 0), pady=(0, 6))
            c.enable(not self.running)
            self.controls[o["id"]] = c


    def _set(self, key):
        v = self.vars[key].get()
        if key in ("storyFont", "battleFont", "storySize", "battleSize", "shareStoryFont"):
            self._preview()
            if key.endswith("Size"):
                v = 0 if v == "Original" else int(v)
            elif v == "Original":
                v = ""
        elif key == "screenMode":
            v = next(k for k, t in self.MODES if t == v)
        elif key == "windowSize":
            v = "" if v == self.MODES[0][1] else v
        self._send("settings.set", {"name": key, "value": v}, key, lambda r: None)

    def _set_option(self, key, value):
        e = self.game[self.edition_var.get()]

        def keep(r):
            for o in e["options"]:
                if o["id"] == key:
                    o["value"] = r["value"]
        self._send("options.set", {"edition": e["id"], "id": key, "value": value}, "%s (%s)" % (key, e["save"]), keep)

    def _send(self, fn, args, name, done):
        def ok(r):
            done(r)
            self.app.log_line("setting %s = %s (used at the next start)" % (name, r["value"] if r["value"] != "" else "as the game was left"))

        def failed(err):
            self.app.log_line("setting %s not saved: %s" % (name, err))
            messagebox.showwarning("Setting not saved", str(err))
            self.on_show()
        self.app.worker.call(fn, args, done=ok, fail=failed)


class StatusPage(tk.Frame):
    ""
    title = "Status"
    COLORS = (("missing", theme.BAD), ("problem", theme.BAD), ("warn", theme.WARN), ("not configured", theme.MUTED), ("not checked", theme.MUTED))

    def __init__(self, parent, app):
        super().__init__(parent, bg=theme.BG)
        self.app = app
        F = app.fonts
        self.rows = {}
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)
        widgets.heading(self, F, "Status", "What the launcher finds: the modules, the tools and their checks. Nothing here changes anything.")
        bar = tk.Frame(self, bg=theme.BG)
        bar.grid(row=2, column=0, sticky="ew", padx=32, pady=(14, 8))
        self.btn = ttk.Button(bar, text="Refresh", width=0, style="Small.TButton", command=self.on_show)
        self.btn.pack(side="left")
        self.info = tk.Label(bar, text="", font=F.small, bg=theme.BG, fg=theme.MUTED)
        self.info.pack(side="left", padx=14)
        box = tk.Frame(self, bg=theme.PANEL, highlightbackground=theme.LINE, highlightthickness=1)
        box.grid(row=3, column=0, sticky="nsew", padx=32, pady=(0, 8))
        cols = (("kind", "Kind", 80), ("name", "Name", 250), ("state", "State", 190), ("version", "Version", 120), ("detail", "Details", 360))
        self.tree = ttk.Treeview(box, columns=[c[0] for c in cols], show="headings", selectmode="browse", height=8)
        for key, text, w in cols:
            self.tree.heading(key, text=text, anchor="w")
            self.tree.column(key, width=w, anchor="w", stretch=(key == "detail"))
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        for word, col in self.COLORS:
            self.tree.tag_configure(word, foreground=col)
        self.tree.tag_configure("ok", foreground=theme.OK)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._show())
        self.detail = widgets.LogBox(self, F.mono, height=9, stamp=False)
        self.detail.grid(row=4, column=0, sticky="ew", padx=32, pady=(0, 20))

    def on_show(self):
        self.btn.configure(state="disabled")
        self.info.configure(text="checking ...")
        self.app.worker.call("status.report", done=self.set_rows, fail=self._failed)

    def _failed(self, e):
        self.btn.configure(state="normal")
        self.info.configure(text="could not check: %s" % e, fg=theme.BAD)

    def set_rows(self, rows):
        import time
        self.btn.configure(state="normal")
        self.info.configure(text="checked %s" % time.strftime("%H:%M:%S"), fg=theme.MUTED)
        keep = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        self.rows = {}
        for n, r in enumerate(rows):
            iid = str(n)
            self.rows[iid] = r
            st = r.get("State", "")
            tag = next((w for w, _ in self.COLORS if w in st), "ok")
            self.tree.insert("", "end", iid=iid, tags=(tag,), values=(r.get("Kind"), r.get("Name"), st, r.get("Version"), r.get("Detail")))
        for k in keep:
            if self.tree.exists(k):
                self.tree.selection_set(k)
        self._show()

    def _show(self):
        self.detail.clear()
        s = self.tree.selection()
        r = self.rows.get(s[0]) if s else None
        if not r:
            return
        for l in [r.get("Name", ""), r.get("Detail", ""), ""] + list(r.get("Checks") or []):
            self.detail.add(str(l))
        self.detail.text.see("1.0")


class AboutPage(tk.Frame):
    ""
    title = "About"

    def __init__(self, parent, app):
        super().__init__(parent, bg=theme.BG)
        self.app = app
        F = app.fonts
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)
        widgets.heading(self, F, "About", "PROJECT BURST is a fan project. It contains no game files: yours are only read.")
        self.where = tk.Label(self, text="", font=F.small, bg=theme.BG, fg=theme.MUTED, justify="left", anchor="w")
        self.where.grid(row=2, column=0, sticky="w", padx=32, pady=(12, 8))
        self.text = widgets.LogBox(self, F.mono, stamp=False)
        self.text.grid(row=3, column=0, sticky="nsew", padx=32, pady=(0, 24))

    def on_show(self):
        self.app.worker.call("about.info", done=self.set_info, fail=lambda e: self.where.configure(text="could not read: %s" % e))

    def set_info(self, i):
        ver = " \u00b7 version %s" % i["version"] if i.get("version") else ""
        self.where.configure(text="%s mode%s\nfolder: %s\nsaves: %s\npacks: %s\nyour choices: %s" % (
            i.get("mode"), ver, i.get("home"), i.get("saves"), i.get("packs"), i.get("playerConfig")))
        self.text.clear()
        for title, body in (("LICENCE", i.get("licence")), ("NOTICES", i.get("notices"))):
            if body:
                for l in ["---- %s ----" % title] + body.replace("\r\n", "\n").split("\n") + [""]:
                    self.text.add(l)
        self.text.text.see("1.0")

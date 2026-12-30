""
import sys
import time
import tkinter as tk
from tkinter import ttk

import theme


class ScrollFrame(tk.Frame):
    ""

    def __init__(self, parent, bg=theme.BG):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, borderwidth=0)
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._set)
        self.bar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.canvas.bind("<Enter>", lambda e: self._wheel(True))
        self.canvas.bind("<Leave>", lambda e: self._wheel(False))
        self.inner.bind("<Enter>", lambda e: self._wheel(True))

    def _set(self, lo, hi):
        self.bar.set(lo, hi)

        if float(lo) <= 0.0 and float(hi) >= 1.0:
            self.bar.pack_forget()
        elif not self.bar.winfo_ismapped():
            self.bar.pack(side="right", fill="y", before=self.canvas)

    def _wheel(self, on):
        if on:
            self.canvas.bind_all("<MouseWheel>", self._on_wheel)
        else:
            self.canvas.unbind_all("<MouseWheel>")

    def _on_wheel(self, e):
        if self.bar.winfo_ismapped():
            self.canvas.yview_scroll(int(-e.delta / 120) if sys.platform == "win32" else -e.delta, "units")


class LogBox(tk.Frame):
    ""

    def __init__(self, parent, font, height=None, stamp=True):
        super().__init__(parent, bg=theme.PANEL, highlightbackground=theme.LINE, highlightthickness=1)
        self.stamp = stamp
        kw = {"height": height} if height else {}
        self.text = tk.Text(self, bg=theme.PANEL, fg=theme.FG, font=font, relief="flat", wrap="word", padx=12, pady=8,
                            insertbackground=theme.FG, state="disabled", highlightthickness=0, borderwidth=0, **kw)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)

    def add(self, line):
        if self.stamp:
            line = "[%s] %s" % (time.strftime("%H:%M:%S"), line)
        self.text.configure(state="normal")
        self.text.insert("end", line + "\n")
        self.text.configure(state="disabled")
        self.text.see("end")

    def clear(self):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")


class ButtonRow(tk.Frame):
    ""

    def __init__(self, parent, bg=theme.BG, gap=8):
        super().__init__(parent, bg=bg)
        self.gap, self.items, self.rows = gap, [], None
        self.bind("<Configure>", lambda e: self._place(e.width))

    def add(self, w):
        self.items.append(w)
        self._place(self.winfo_width())

    def _place(self, width):
        rows, x = [[]], 0
        for w in self.items:
            n = w.winfo_reqwidth() + self.gap
            if rows[-1] and width > 1 and x + n > width:
                rows.append([])
                x = 0
            rows[-1].append(w)
            x += n
        if rows != self.rows:
            self.rows = rows
            for r in range(len(rows)):
                for w in rows[r]:
                    w.pack_forget()
            for f in getattr(self, "lines", []):
                f.destroy()
            self.lines = []
            for row in rows:
                f = tk.Frame(self, bg=self.cget("bg"))
                f.pack(anchor="w", fill="x", pady=(0, 4 if len(rows) > 1 else 0))
                f.lower()
                self.lines.append(f)
                for w in row:
                    w.pack(in_=f, side="left", padx=(0, self.gap))


def card(parent, padx=18, pady=14):
    ""
    outer = tk.Frame(parent, bg=theme.PANEL, highlightbackground=theme.LINE, highlightthickness=1)
    inner = tk.Frame(outer, bg=theme.PANEL)
    inner.pack(fill="both", expand=True, padx=padx, pady=pady)
    return outer, inner


def entry(parent, fonts, textvariable=None, width=30, state="normal"):
    return tk.Entry(parent, textvariable=textvariable, width=width, font=fonts.body, bg=theme.PANEL2, fg=theme.FG,
                    insertbackground=theme.FG, relief="flat", highlightthickness=1, highlightbackground=theme.LINE,
                    highlightcolor=theme.ACCENT, disabledbackground=theme.PANEL, disabledforeground=theme.MUTED, state=state)


def heading(parent, fonts, title, subtitle=""):
    tk.Label(parent, text=title, font=fonts.h1, bg=theme.BG, fg=theme.FG).grid(row=0, column=0, sticky="w", padx=32, pady=(26, 0))
    if subtitle:
        l = tk.Label(parent, text=subtitle, font=fonts.body, bg=theme.BG, fg=theme.MUTED, justify="left", anchor="w")
        l.grid(row=1, column=0, sticky="ew", padx=32, pady=(2, 0))
        l.bind("<Configure>", lambda e: l.configure(wraplength=max(200, e.width - 4)))


def open_folder(path):
    ""
    import os
    import subprocess
    if not path or not os.path.isdir(path):
        return False
    if sys.platform == "win32":
        os.startfile(path)
    else:
        subprocess.Popen(["xdg-open", path])
    return True


class Dialog(tk.Toplevel):
    ""

    def __init__(self, app, title, width=620):
        super().__init__(app.root, bg=theme.BG)
        self.app = app
        self.title(title)
        self.transient(app.root)
        self.resizable(False, False)
        self.result = None
        self.body = tk.Frame(self, bg=theme.BG)
        self.body.pack(fill="both", expand=True, padx=22, pady=(18, 8))
        self.bar = tk.Frame(self, bg=theme.BG)
        self.bar.pack(fill="x", padx=22, pady=(4, 18))
        self.bind("<Escape>", lambda e: self.destroy())
        self._width = width

    def buttons(self, ok_text, on_ok, cancel_text="Cancel"):
        self.ok_btn = ttk.Button(self.bar, text=ok_text, style="Primary.TButton", command=on_ok)
        self.ok_btn.pack(side="left")
        ttk.Button(self.bar, text=cancel_text, command=self.destroy).pack(side="left", padx=(10, 0))
        self.bind("<Return>", lambda e: on_ok())

    def run(self):
        self.update_idletasks()
        r = self.app.root
        w, h = max(self._width, self.winfo_reqwidth()), self.winfo_reqheight()
        x = r.winfo_rootx() + (r.winfo_width() - w) // 2
        y = r.winfo_rooty() + (r.winfo_height() - h) // 3
        self.geometry("%dx%d+%d+%d" % (w, h, max(0, x), max(0, y)))
        self.grab_set()
        self.focus_set()
        self.wait_window()
        return self.result

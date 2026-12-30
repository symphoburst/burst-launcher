""




import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

BG = "#14161a"
SIDEBAR = "#0f1114"
PANEL = "#1b1e24"
PANEL2 = "#252a32"
LINE = "#2f353f"
FG = "#e6e7ea"
MUTED = "#8b919c"
ACCENT = "#d9644a"
ACCENT_HI = "#ea7a60"
OK = "#5fbf7a"
WARN = "#e0b04a"
BAD = "#e06060"


class Fonts:
    pass


class Toggle(tk.Frame):
    ""


    def __init__(self, parent, text, variable, command, font, bg=PANEL):
        super().__init__(parent, bg=bg, cursor="hand2", takefocus=1, highlightthickness=1, highlightbackground=bg, highlightcolor=FG)
        self.var, self.command = variable, command
        self.enabled = True
        self.box = tk.Label(self, text="", font=font, width=2, bg=PANEL2, fg="#ffffff", highlightthickness=1, highlightbackground=LINE)
        self.box.pack(side="left", padx=(0, 10), pady=4)
        self.label = tk.Label(self, text=text, font=font, bg=bg, fg=FG)
        self.label.pack(side="left")
        for w in (self, self.box, self.label):
            w.bind("<Button-1>", self._click)
        self.bind("<space>", self._click)
        self.bind("<Return>", lambda e: (self._click(e), "break")[1])
        variable.trace_add("write", lambda *a: self._paint())
        self._paint()

    def _click(self, _e):
        if not self.enabled:
            return
        self.var.set(not self.var.get())
        self.command()

    def enable(self, on):
        self.enabled = bool(on)
        self.configure(cursor="hand2" if on else "arrow", takefocus=int(self.enabled))
        self.label.configure(fg=FG if on else MUTED)
        self._paint()

    def _paint(self):
        on = bool(self.var.get())
        self.box.configure(text="\u2713" if on else "", bg=(ACCENT if self.enabled else "#6b4a42") if on else PANEL2,
                           highlightbackground=ACCENT if on and self.enabled else LINE)


class Slider(tk.Frame):
    ""


    def __init__(self, parent, command, font, bg=PANEL, length=260):
        super().__init__(parent, bg=bg)
        self.command, self.value = command, 0
        self.scale = tk.Scale(self, from_=0, to=100, resolution=10, orient="horizontal", showvalue=False, length=length, width=12, sliderlength=20, bg=ACCENT,
                              activebackground=ACCENT_HI, troughcolor=PANEL2, highlightthickness=1, highlightbackground=bg, highlightcolor=LINE,
                              borderwidth=0, sliderrelief="flat", command=self._moved)
        self.scale.pack(side="left")
        self.label = tk.Label(self, text="", font=font, width=5, anchor="e", bg=bg, fg=FG)
        self.label.pack(side="left", padx=(6, 0))
        for e in ("<ButtonRelease-1>", "<KeyRelease>"):
            self.scale.bind(e, self._done)

    def _moved(self, v):
        self.label.configure(text="%d%%" % float(v))

    def _done(self, _e):
        v = int(float(self.scale.get()))
        if v != self.value and str(self.scale.cget("state")) == "normal":
            self.value = v
            self.command(v)

    def set(self, value):
        self.value = int(value)
        state = self.scale.cget("state")
        self.scale.configure(state="normal")
        self.scale.set(value)
        self.scale.configure(state=state)
        self._moved(value)

    def enable(self, on):
        self.scale.configure(state="normal" if on else "disabled", bg=ACCENT if on else "#6b4a42")
        self.label.configure(fg=FG if on else MUTED)


def enable_dpi_awareness():
    ""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def setup(root):
    ""
    fams = set(tkfont.families(root))
    base = "Segoe UI" if "Segoe UI" in fams else tkfont.nametofont("TkDefaultFont").actual("family")
    mono = "Consolas" if "Consolas" in fams else "Courier New"
    f = Fonts()
    f.body = tkfont.Font(root, family=base, size=10)
    f.bold = tkfont.Font(root, family=base, size=10, weight="bold")
    f.small = tkfont.Font(root, family=base, size=9)
    f.h1 = tkfont.Font(root, family=base, size=22, weight="bold")
    f.h2 = tkfont.Font(root, family=base, size=12, weight="bold")
    f.brand = tkfont.Font(root, family=base, size=18, weight="bold")
    f.nav = tkfont.Font(root, family=base, size=11)
    f.big = tkfont.Font(root, family=base, size=14, weight="bold")
    f.mono = tkfont.Font(root, family=mono, size=9)
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
        try:
            tkfont.nametofont(name).configure(family=base, size=10)
        except tk.TclError:
            pass

    root.configure(bg=BG)

    root.option_add("*TCombobox*Listbox.background", PANEL2)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
    root.option_add("*TCombobox*Listbox.font", f.body)

    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=BG, foreground=FG, font=f.body, bordercolor=LINE, lightcolor=LINE, darkcolor=LINE,
                focuscolor=BG, troughcolor=BG)

    s.configure("TButton", background=PANEL2, foreground=FG, bordercolor=LINE, lightcolor=PANEL2, darkcolor=PANEL2,
                borderwidth=1, relief="flat", padding=(14, 6), focuscolor=FG)
    s.map("TButton", background=[("disabled", PANEL), ("pressed", LINE), ("active", "#2e343e")],
          foreground=[("disabled", "#5b616c")], bordercolor=[("active", MUTED)])
    s.configure("Primary.TButton", background=ACCENT, foreground="#ffffff", bordercolor=ACCENT, lightcolor=ACCENT,
                darkcolor=ACCENT, padding=(16, 7), focuscolor="#ffffff", font=f.bold)
    s.map("Primary.TButton", background=[("disabled", "#4a3029"), ("pressed", "#b84f38"), ("active", ACCENT_HI)],
          foreground=[("disabled", "#b99a92")], bordercolor=[("disabled", "#4a3029"), ("active", ACCENT_HI)])
    root.bind_class("TButton", "<Return>", lambda e: (e.widget.invoke(), "break")[1])
    s.configure("Small.TButton", padding=(9, 5))
    s.configure("SmallPrimary.TButton", background=ACCENT, foreground="#ffffff", bordercolor=ACCENT, lightcolor=ACCENT,
                darkcolor=ACCENT, padding=(12, 5), focuscolor="#ffffff", font=f.bold)
    s.map("SmallPrimary.TButton", background=[("disabled", "#4a3029"), ("pressed", "#b84f38"), ("active", ACCENT_HI)],
          foreground=[("disabled", "#b99a92")])
    s.configure("Accent.TButton", background=ACCENT, foreground="#ffffff", bordercolor=ACCENT, lightcolor=ACCENT,
                darkcolor=ACCENT, font=f.big, padding=(34, 10), focuscolor="#ffffff")
    s.map("Accent.TButton", background=[("disabled", "#4a3029"), ("pressed", "#b84f38"), ("active", ACCENT_HI)],
          foreground=[("disabled", "#b99a92")], bordercolor=[("disabled", "#4a3029"), ("active", ACCENT_HI)])

    s.configure("TProgressbar", troughcolor=PANEL2, background=ACCENT, bordercolor=LINE, lightcolor=ACCENT, darkcolor=ACCENT, thickness=10)
    s.configure("TCombobox", fieldbackground=PANEL2, background=PANEL2, foreground=FG, arrowcolor=MUTED,
                bordercolor=LINE, lightcolor=PANEL2, darkcolor=PANEL2, selectbackground=PANEL2, selectforeground=FG,
                padding=(8, 5), arrowsize=14)
    s.map("TCombobox", fieldbackground=[("readonly", PANEL2), ("disabled", PANEL)], foreground=[("disabled", "#5b616c")],
          selectbackground=[("readonly", PANEL2)], selectforeground=[("readonly", FG)],
          bordercolor=[("focus", ACCENT)], arrowcolor=[("active", FG)])

    s.configure("Panel.TCheckbutton", background=PANEL, foreground=FG, indicatorbackground=PANEL2,
                indicatorforeground="#ffffff", indicatorsize=16, upperbordercolor=LINE, lowerbordercolor=LINE,
                focuscolor=PANEL, padding=(2, 3))
    s.map("Panel.TCheckbutton", background=[("active", PANEL)], indicatorbackground=[("selected", ACCENT), ("active", "#2e343e")],
          upperbordercolor=[("selected", ACCENT)], lowerbordercolor=[("selected", ACCENT)])

    s.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=FG, bordercolor=LINE, lightcolor=PANEL,
                darkcolor=PANEL, rowheight=30, borderwidth=0, font=f.body)
    s.map("Treeview", background=[("selected", "#3a2a27")], foreground=[("selected", "#ffffff")])
    s.configure("Treeview.Heading", background=PANEL2, foreground=MUTED, bordercolor=LINE, lightcolor=PANEL2,
                darkcolor=PANEL2, relief="flat", padding=(8, 6), font=f.small)
    s.map("Treeview.Heading", background=[("active", "#2e343e")])
    s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    s.configure("Vertical.TScrollbar", background=LINE, troughcolor=BG, bordercolor=BG, lightcolor=LINE, darkcolor=LINE,
                arrowcolor=MUTED, gripcount=0, arrowsize=12)
    s.map("Vertical.TScrollbar", background=[("active", MUTED)])
    return f

""






import argparse
import os
import sys
import time
import traceback
import tkinter as tk
from tkinter import messagebox, ttk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import theme
from backend import Backend
from play import PlayPage
from language import LanguagePage
from misc_pages import AboutPage, SettingsPage, StatusPage
from modules import ModulesPage
from saves import SavesPage
from setup import SetupPage
from updates import UpdateBox
import widgets
from worker import Worker


class NavItem(tk.Frame):
    ""

    def __init__(self, parent, text, font, command):
        super().__init__(parent, bg=theme.SIDEBAR, cursor="hand2", takefocus=1, highlightthickness=1, highlightbackground=theme.SIDEBAR, highlightcolor=theme.FG)
        self.command = command
        self.selected = False
        self.bar = tk.Frame(self, bg=theme.SIDEBAR, width=3)
        self.bar.pack(side="left", fill="y")
        self.label = tk.Label(self, text=text, font=font, bg=theme.SIDEBAR, fg=theme.MUTED, anchor="w", padx=18, pady=9)
        self.label.pack(side="left", fill="x", expand=True)
        for w in (self, self.label, self.bar):
            w.bind("<Button-1>", lambda e: self.command())
            w.bind("<Enter>", lambda e: self._paint(True))
            w.bind("<Leave>", lambda e: self._paint(False))
        for key in ("<Return>", "<space>"):
            self.bind(key, lambda e: self.command())

    def select(self, on):
        self.selected = on
        self._paint(False)

    def _paint(self, hover):
        bg = theme.PANEL if (self.selected or hover) else theme.SIDEBAR
        for w in (self, self.label):
            w.configure(bg=bg)
        self.bar.configure(bg=theme.ACCENT if self.selected else bg)
        self.label.configure(fg=theme.FG if (self.selected or hover) else theme.MUTED)


class LogPage(tk.Frame):
    title = "Log"

    def __init__(self, parent, app):
        super().__init__(parent, bg=theme.BG)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        widgets.heading(self, app.fonts, "Log", "What the launcher does, in order. Kept while the window is open.")
        self.box = widgets.LogBox(self, app.fonts.mono, stamp=False)
        self.box.grid(row=2, column=0, sticky="nsew", padx=32, pady=(10, 24))

    def add(self, line):
        self.box.add(line)

    def on_show(self):
        self.box.text.see("end")


class App:
    CANCELLABLE = ("saves.add", "saves.copy", "packs.install", "setup.quick", "python.install")
    PAGES = ["Play", "Setup", "Saves", "Language", "Modules", "Settings", "Status", "Log", "About"]

    def __init__(self, config=None, page="Play"):
        theme.enable_dpi_awareness()
        self.root = tk.Tk()
        self.root.title("BURST launcher")
        self.scale = max(1.0, self.root.winfo_fpixels("1i") / 96)
        room = self.root.winfo_screenwidth(), self.root.winfo_screenheight() - round(80 * self.scale)
        fit = lambda w, h: (min(round(w * self.scale), room[0]), min(round(h * self.scale), room[1]))
        self.root.geometry("%dx%d" % fit(1160, 780))
        self.root.minsize(*fit(920, 640))
        self.fonts = theme.setup(self.root)
        self.history = []
        self.backend = Backend(config=config)
        self.worker = Worker(self.root, self.backend, on_log=self.log_line, on_busy=self._busy)
        self.run_state = None
        self.starting = False
        self.stopping = False
        self.busy_n = 0
        self.close_at = None
        self.jobs = 0
        self.ready = None
        self.current = None
        self.mode = ""
        self._build()
        self.root.report_callback_exception = self._callback_error
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.show(page if page in self.PAGES else "Play")
        self.set_status("starting the launcher's engine ...", theme.MUTED)
        self.worker.run(lambda lg: self.backend.start(), done=self._backend_ready, fail=self._backend_failed)


    def _build(self):
        r, F = self.root, self.fonts
        r.columnconfigure(1, weight=1)
        r.rowconfigure(0, weight=1)
        side = tk.Frame(r, bg=theme.SIDEBAR, width=round(210 * self.scale))
        side.grid(row=0, column=0, rowspan=2, sticky="ns")
        side.grid_propagate(False)
        side.pack_propagate(False)
        tk.Label(side, text="BURST", font=F.brand, bg=theme.SIDEBAR, fg=theme.ACCENT, anchor="w").pack(fill="x", padx=20, pady=(24, 0))
        self.mode_lbl = tk.Label(side, text="launcher", font=F.small, bg=theme.SIDEBAR, fg=theme.MUTED, anchor="w")
        self.mode_lbl.pack(fill="x", padx=20, pady=(0, 18))
        slot = tk.Frame(side, bg=theme.SIDEBAR)
        slot.pack(side="bottom", fill="x", padx=20, pady=16)
        self.nav = {}
        for name in self.PAGES:
            n = NavItem(side, name, F.nav, lambda name=name: self.show(name))
            n.pack(fill="x")
            self.nav[name] = n
        self.updates = UpdateBox(slot, self)

        self.content = tk.Frame(r, bg=theme.BG)
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.columnconfigure(0, weight=1)
        self.content.rowconfigure(0, weight=1)
        self.pages = {}
        for name in self.PAGES:
            if name == "Play":
                p = PlayPage(self.content, self)
            elif name == "Setup":
                p = SetupPage(self.content, self)
            elif name == "Settings":
                p = SettingsPage(self.content, self)
            elif name == "Status":
                p = StatusPage(self.content, self)
            elif name == "About":
                p = AboutPage(self.content, self)
            elif name == "Language":
                p = LanguagePage(self.content, self)
            elif name == "Modules":
                p = ModulesPage(self.content, self)
            elif name == "Saves":
                p = SavesPage(self.content, self)
            elif name == "Log":
                p = LogPage(self.content, self)
            p.grid(row=0, column=0, sticky="nsew")
            p.grid_remove()
            self.pages[name] = p

        bar = tk.Frame(r, bg=theme.PANEL, highlightbackground=theme.LINE, highlightthickness=1)
        bar.grid(row=1, column=1, sticky="ew")
        bar.columnconfigure(0, weight=1)
        bar.rowconfigure(0, weight=1)
        txt = tk.Frame(bar, bg=theme.PANEL)
        txt.grid(row=0, column=0, sticky="w", padx=(32, 10))
        self.run_lbl = tk.Label(txt, text="", font=F.bold, bg=theme.PANEL, fg=theme.FG, anchor="w")
        self.run_lbl.pack(anchor="w")
        self.info_lbl = tk.Label(txt, text="", font=F.small, bg=theme.PANEL, fg=theme.MUTED, anchor="w")
        self.info_lbl.pack(anchor="w")
        self.cancel_btn = ttk.Button(bar, text="Cancel", command=self.cancel_work)
        self.stop_btn = ttk.Button(bar, text="Stop", state="disabled", command=self.stop_game)
        self.stop_btn.grid(row=0, column=1, padx=(10, 12), pady=14)
        self.cancel_btn.grid(row=0, column=1, padx=(10, 12), pady=14)
        self.cancel_btn.grid_remove()
        self.play_btn = ttk.Button(bar, text="PLAY", style="Accent.TButton", state="disabled", command=self.start_game)
        self.play_btn.grid(row=0, column=2, padx=(0, 32), pady=10)


    def show(self, name):
        self.current = name
        for n, item in self.nav.items():
            item.select(n == name)
        for n, p in self.pages.items():
            if n != name:
                p.grid_remove()
        self.pages[name].grid()
        if self.backend.alive():
            self.pages[name].on_show()


    def log_line(self, line):
        stamp = "[%s] %s" % (time.strftime("%H:%M:%S"), line)
        self.history.append(stamp)
        del self.history[:-5000]
        self.pages["Log"].add(stamp)

    def set_status(self, text, color=None):
        self.run_lbl.configure(text=text, fg=color or theme.FG)

    def set_ready(self, ok, todo):
        self.ready = (ok, todo)
        self._info()
        self._update_buttons()

    def _info(self):
        ""
        if self.starting or self.stopping:
            return
        notes = [str(n) for n in ((self.run_state or {}).get("Notes") or [])]
        if notes:
            self.info_lbl.configure(text="  \u00b7  ".join(notes))
        elif self.ready is not None:
            ok, todo = self.ready
            self.info_lbl.configure(text="Ready to start" if ok else "%d thing%s to do before starting" % (todo, "" if todo == 1 else "s"))

    def _update_buttons(self):
        ""

        rs = self.run_state or {}
        working = self.starting or self.stopping or self.jobs > 0
        can_play = (self.backend.alive() and not working and self.run_state is not None and not rs.get("Busy")
                    and self.pages["Play"].selected() is not None)
        can_stop = not (self.starting or self.stopping) and bool(rs.get("Stoppable"))
        self.play_btn.configure(state="normal" if can_play else "disabled")
        self.stop_btn.configure(state="normal" if can_stop else "disabled")


    def start_game(self):
        play = self.pages["Play"]
        c = play.selected()
        if not c or self.starting or self.stopping or self.jobs:
            return
        self.starting = True
        self._update_buttons()
        self.worker.call("play.overview", done=self._checked, fail=self._start_failed)

    def _checked(self, ov):
        play = self.pages["Play"]
        play.set_overview(ov)
        c, lang = play.selected(), play.lang_var.get()
        if play.blocking or not c:
            self.starting = False
            self._update_buttons()
            self.log_line("not started: %s" % "; ".join(play.blocking))
            self.show("Play")
            messagebox.showwarning("Not ready yet", "Before the game can start:\n\n%s" % "\n".join("\u2022 " + b for b in play.blocking))
            return
        self.set_status("Starting %s ..." % c["name"], theme.WARN)
        self.info_lbl.configure(text="")
        self.log_line("---- start: %s, %s" % (c["name"], lang))
        self.worker.call("run.start", {"copy": c["id"], "language": lang}, done=self._started, fail=self._start_failed,
                         log=lambda line: self.info_lbl.configure(text=line[:110]))

    def _started(self, r):
        self.starting = False
        if r.get("Ok"):
            self.log_line("%s (game PID %s)" % (r.get("Message"), r.get("GamePid")))
        else:
            self.log_line("not started: %s" % r.get("Message"))
            if not r.get("Logs"):
                messagebox.showwarning("Not started", str(r.get("Message")))
            elif messagebox.askyesno("Not started", "%s\n\nOpen the folder with the logs?" % r.get("Message"), icon="warning"):
                widgets.open_folder(r["Logs"])
        self.pages["Play"].on_show()
        self.refresh_run()

    def _start_failed(self, err):
        self.starting = False
        self.log_line("start failed: %s" % err)
        messagebox.showerror("Not started", str(err))
        self.refresh_run()


    def act(self, name, args=None, log=None, buttons=(), title="Not done", done=None, failed=None):
        self.jobs += 1
        self._update_buttons()
        for b in buttons:
            b.configure(state="disabled")

        if name in self.CANCELLABLE:
            self.cancel_btn.configure(state="normal")
            self.stop_btn.grid_remove()
            self.cancel_btn.grid()

        def finish():
            self.jobs -= 1
            self.cancel_btn.grid_remove()
            self.stop_btn.grid()
            for b in buttons:
                b.configure(state="normal")
            self._update_buttons()

        def ok(r):
            finish()
            if isinstance(r, dict) and r.get("Ok") is False:
                self.log_line("%s: %s" % (title, r.get("Message")))
                messagebox.showwarning(title, str(r.get("Message")))
            if done:
                done(r)

        def bad(e):
            finish()
            self.log_line("%s failed: %s" % (title, e))
            if log:
                log("ERROR: %s" % e)
            messagebox.showerror(title, str(e))
            if failed:
                failed(e)
        self.worker.call(name, args, done=ok, fail=bad, log=log)

    def cancel_work(self):
        self.cancel_btn.configure(state="disabled")
        self.log_line("---- cancel")
        self.backend.cancel_work()

    def stop_game(self):
        if self.starting or self.stopping:
            return
        self.stopping = True
        self._update_buttons()
        self.set_status("Stopping ...", theme.WARN)
        self.log_line("---- stop")
        self.worker.call("run.stop", done=self._stopped, fail=self._stop_failed)

    def _stopped(self, r):
        self.stopping = False
        if not r.get("Steps"):
            self.log_line("nothing of ours was running")
        self.refresh_run()

    def _stop_failed(self, err):
        self.stopping = False
        self.log_line("stop failed: %s" % err)
        messagebox.showerror("Not stopped", str(err))
        self.refresh_run()

    def refresh_run(self):
        self.worker.call("run.state", done=self._run_state, fail=lambda e: self.set_status("engine problem: %s" % e, theme.BAD))

    def _busy(self, n):
        self.busy_n = n
        self.root.configure(cursor="watch" if n else "")


    def _backend_ready(self, _):
        self.log_line("engine ready (%s mode, %d actions)" % (self.backend.mode, len(self.backend.actions)))
        self.mode = self.backend.mode or ""
        self.mode_lbl.configure(text="%s mode" % self.mode)
        self.pages[self.current].on_show()
        self.refresh_icon()
        if self.mode != "kit":
            self.updates.refresh()
        self._poll_run()
        if self.mode == "kit":
            self.act("update.arrived", title="Update", done=self.updates.arrived, failed=lambda e: self.updates.refresh())
            self.updates.watch()
            self.worker.call("update.tidy", fail=lambda e: self.log_line("older versions: %s" % e))
            self.worker.call("kit.shortcuts", fail=lambda e: self.log_line("shortcuts: %s" % e))

    def refresh_icon(self):
        ""
        if sys.platform == "win32":
            self.worker.call("icon.path", done=self._icon, fail=lambda e: None)

    def _icon(self, r):
        if r.get("path"):
            try:
                self.root.iconbitmap(r["path"])
            except tk.TclError:
                pass

    def _callback_error(self, exc, val, tb):
        text = "".join(traceback.format_exception(exc, val, tb))
        self.log_line("INTERNAL ERROR in the window:\n%s" % text)
        write_error_log(text)

    def _backend_failed(self, err):
        self.log_line("The engine could not start: %s" % err)
        self.set_status("The launcher's engine could not start", theme.BAD)
        self.info_lbl.configure(text=str(err))

    def _poll_run(self):
        if self.worker.pending == 0:
            self.worker.call("run.state", done=self._run_state, fail=lambda e: self.set_status("engine problem: %s" % e, theme.BAD))
        self.root.after(3000, self._poll_run)

    def _run_state(self, rs):
        self.run_state = rs
        if self.starting or self.stopping:
            return
        foreign = rs.get("Foreign") or []
        if rs.get("GameOurs"):
            name = next((c["name"] for c in self.pages["Play"].copies if c["id"] == rs.get("Copy")), rs.get("Copy") or "the game")
            self.set_status("Running: %s (started by the launcher)" % name, theme.OK)
        elif foreign:
            self.set_status("Another game is running (not started by the launcher, never touched)", theme.WARN)
        else:
            self.set_status("Nothing running", theme.FG)
        self._info()
        self._update_buttons()

    def close(self):
        ""
        if self.busy_n and not self.jobs and not self.starting:
            waiting = self.close_at is not None
            if not waiting:
                self.close_at = time.time() + 3
            if time.time() < self.close_at:
                if not waiting:
                    self.root.after(50, self._close_soon)
                return
        self.close_at = None
        if self.busy_n and not messagebox.askokcancel("Closing", "Something is still running (an install, a save build ...). Closing now stops it and may leave it half done.\n\nClose anyway?"):
            return
        if self.starting and not messagebox.askokcancel("Closing", "A game is being started. Close the launcher anyway?\n(The game itself keeps running if it was already started.)"):
            return
        self._end()

    def _close_soon(self):
        if self.busy_n and not self.jobs and not self.starting and time.time() < self.close_at:
            self.root.after(50, self._close_soon)
        else:
            self.close()

    def _end(self):
        self.worker.close()
        try:
            self.backend.close()
        finally:
            self.root.destroy()

    def restart(self):
        ""
        if self.jobs or self.starting or self.stopping or not self.backend.alive():
            return
        try:
            self.backend.start_again()
        except OSError as e:
            messagebox.showinfo("Update", "Please close the launcher and start it again. (%s)" % e)
            return
        self._end()

    def run(self):
        self.root.mainloop()


def home_dir():
    ""
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    parent = os.path.dirname(repo)
    return parent if os.path.exists(os.path.join(parent, "kit.json")) else repo


def write_error_log(text):
    ""
    try:
        d = os.path.join(home_dir(), "logs")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "ui_error.log"), "a", encoding="utf-8") as f:
            f.write("[%s]\n%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))
    except OSError:
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=None, help="launcher config file (default: config.dev.json / kit.json)")
    ap.add_argument("--page", default="Play")
    a = ap.parse_args()
    try:
        App(config=a.config, page=a.page).run()
    except Exception:
        text = traceback.format_exc()
        write_error_log(text)
        new = os.path.exists(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "first-start.json"))
        try:
            r = tk.Tk()
            r.withdraw()
            messagebox.showerror("PROJECT BURST launcher", "The launcher window failed to start:\n\n%s\n(also in logs\\ui_error.log)%s" % (text.strip().splitlines()[-1],
                                 "\n\nStart it again in half a minute to go back to the launcher from before." if new else ""))
        except Exception:
            pass
        raise


if __name__ == "__main__":
    main()

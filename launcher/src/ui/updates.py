""

import time
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

import theme


def ago(stamp, now=None):
    ""
    try:
        t = time.mktime(time.strptime(stamp, "%Y-%m-%dT%H:%M:%S"))
    except (TypeError, ValueError, OverflowError):
        return ""
    days = (time.time() if now is None else now) - t
    days = int(days // 86400)
    if days < 1:
        return "today" if days == 0 else ""
    return "yesterday" if days == 1 else "%d days ago" % days if days < 14 else "%d weeks ago" % (days // 7)


def describe(r):
    ""
    lines = []
    for i in r["Items"]:
        lines.append("\u2022 %s: %s (%s)" % (i["Title"], "%s \u2192 %s" % (i["Have"], i["Version"]) if i["Have"] else "%s, not here yet" % i["Version"], i["SizeText"]))
        lines += ["   " + i["Notes"]] if i["Notes"] else []
    return "\n".join(([r["Notes"], ""] if r["Notes"] else []) + lines + ["", "Together: %s" % r["SizeText"]])


class ProgressWindow:
    ""

    def __init__(self, app, p):
        self.app = app
        self.stopping = False
        self.top = t = tk.Toplevel(app.root, bg=theme.BG, padx=28, pady=22)
        t.title("Update")
        t.transient(app.root)
        t.resizable(False, False)
        t.protocol("WM_DELETE_WINDOW", self.cancel)
        tk.Label(t, text=describe(p) if p["Items"] else "A moment: what is new needs a little work.", font=app.fonts.body, bg=theme.BG, fg=theme.FG, justify="left", anchor="w", wraplength=560).pack(fill="x")
        self.bar = ttk.Progressbar(t, length=560, maximum=1000)
        self.bar.pack(fill="x", pady=(18, 6))
        self.text = tk.Label(t, text="", font=app.fonts.small, bg=theme.BG, fg=theme.MUTED, anchor="w")
        self.text.pack(fill="x")
        self.button = ttk.Button(t, text="Cancel", command=self.cancel)
        self.button.pack(anchor="e", pady=(14, 0))
        t.update_idletasks()
        r = app.root
        t.geometry("+%d+%d" % (r.winfo_rootx() + max(0, (r.winfo_width() - t.winfo_reqwidth()) // 2), r.winfo_rooty() + max(0, (r.winfo_height() - t.winfo_reqheight()) // 3)))
        t.grab_set()

    def show(self, p):
        self.bar.configure(value=1000 * p["Done"] // max(1, p["Total"]))
        if p.get("Final"):
            self.button.configure(state="disabled")
            self.text.configure(text=p["Text"])
        elif not self.stopping:
            self.text.configure(text="%s   %.1f of %.1f MB" % (p["Text"], p["Done"] / 1e6, p["Total"] / 1e6))

    def cancel(self):
        if str(self.button.cget("state")) == "disabled":
            return
        self.stopping = True
        self.app.backend.cancel()
        self.button.configure(state="disabled")
        self.text.configure(text="stopping ...")

    def close(self):
        self.top.grab_release()
        self.top.destroy()


class UpdateBox:
    def __init__(self, parent, app):
        self.app = app
        self.window = None
        self.changes = []
        self.button = ttk.Button(parent, text="Update", style="Small.TButton", command=self.press)
        self.button.pack(fill="x")
        self.label = tk.Label(parent, text="", font=app.fonts.small, bg=theme.SIDEBAR, fg=theme.MUTED, anchor="w", justify="left", wraplength=180)
        self.label.pack(fill="x", pady=(6, 0))
        self.again_btn = ttk.Button(parent, text="Restart launcher", style="Small.TButton", command=app.restart)
        self.back_btn = ttk.Button(parent, text="Go back ...", style="Small.TButton", command=self.go_back)

    def say(self, text, color=None):
        self.label.configure(text=text, fg=color or theme.MUTED)

    def refresh(self, keep_text=False):
        ""
        self.app.worker.call("update.state", done=lambda r: self._state(r, keep_text), fail=lambda e: None)

    def _state(self, r, keep_text):
        if not keep_text:
            when = ago(r["Checked"])
            self.say("a new launcher is ready" if r["Waiting"] else "modules missing" if r["Missing"] else "last checked: %s" % when if when else "", theme.WARN if r["Missing"] or r["Waiting"] else None)
        if r["Waiting"]:
            self.again_btn.pack(fill="x", pady=(8, 0), after=self.label)
        else:
            self.again_btn.pack_forget()
        self.changes = r["Back"]
        if self.changes:
            self.back_btn.pack(fill="x", pady=(8, 0))
        else:
            self.back_btn.pack_forget()


    def watch(self):
        ""
        p = self.app.backend.progress()
        if p and not self.window:
            self.window = ProgressWindow(self.app, p)
        if p:
            self.window.show(p)
        elif self.window:
            self._close()
        if self.app.jobs:
            self.app.root.after(150, self.watch)
        else:
            self._close()

    def _close(self):
        if self.window:
            self.window.close()
            self.window = None

    def press(self, add=None, buttons=(), log=None):
        if self.app.jobs or not self.app.backend.alive():
            return
        self.say("looking for updates ...")
        self.app.act("update.install", {"add": add} if add else None, buttons=[self.button, self.back_btn, *buttons], title="Update", log=log,
                     done=self._done, failed=lambda e: (self._close(), self.say("not updated"), self.refresh(True)))
        self.watch()

    def _done(self, r):
        self._close()
        if r.get("Ok") is False:
            self.say("")
        elif r["State"] == "newest":
            self.say("newest version", theme.OK)
            messagebox.showinfo("Update", "You have the newest version. " + ("\n\n%s" % "\n\n".join(r["After"]) if r.get("After") else "Nothing to do.")
                                + ("\n\nThe launcher %s is newer, but it did not open on this computer." % r["Refused"] if r.get("Refused") else ""))
        elif r["State"] == "cancelled":
            self.say("cancelled")
        elif r["State"] == "restart":
            self._restart("The launcher %s is already here." % r["Restart"])
            return
        elif r["State"] in ("newkit", "launcher"):
            self.say("a new launcher is out", theme.WARN)
            self._offer_page("There is a new version of the launcher that it cannot fetch by itself. Please download it anew.", r["Page"])
        else:
            self.say("updated" + (", a new launcher is out" if r.get("Launcher") else ""), theme.OK)
            text = "Done:\n\n%s" % describe(r) + ("" if r.get("Restart") else "\n\nIt is used from now on.") + "".join("\n\n" + a for a in r.get("After") or [])
            if r.get("Restart"):
                self._restart(text)
                return
            if r.get("Launcher"):
                self._offer_page(text + "\n\nThere is also a new launcher (%s). It cannot replace this one by itself: please download it anew." % r["Launcher"], r["Page"])
            else:
                messagebox.showinfo("Update", text)
        self._changed()
        self._offer_packages(r)

    def _restart(self, text):
        messagebox.showinfo("Update", text + "\n\nThe launcher closes now and opens again.")
        self.app.restart()

    def arrived(self, r):
        ""
        self._close()
        self.refresh(bool(r["Arrived"]))
        if r["Failed"] is not None:
            messagebox.showinfo("Update", "The new launcher %s did not open, so the one from before is used again. Update does not fetch it again; a later one it does." % r["Failed"])
        if r["Arrived"]:
            self.say("launcher %s" % r["Arrived"], theme.OK)
            if r["After"]:
                messagebox.showinfo("Update", "\n\n".join(r["After"]))
            self._changed()
        self._offer_packages(r)

    def _offer_packages(self, r):
        if r.get("Packages") and messagebox.askyesno("Update", "The modules need new versions of small Python packages: %s.\nGet them now? (internet, a few seconds)\n\n"
                                                               "Later: Setup page, step 0." % ", ".join(r["Packages"])):
            self.app.act("python.install", buttons=[self.button, self.back_btn], title="Python not set up", done=lambda _: self._changed())

    @staticmethod
    def _offer_page(text, page):
        if not page:
            messagebox.showinfo("Update", text)
        elif messagebox.askyesno("Update", "%s\n\nOpen its page now?\n%s" % (text, page)):
            webbrowser.open(page)

    def _changed(self):
        self.refresh(True)
        self.app.pages[self.app.current].on_show()

    def go_back(self):
        if self.app.jobs or not messagebox.askyesno("Go back", "Use the versions from before the last update again?\n\n%s\n\nYour saves, settings and packs stay as they are. "
                                                               "Go back or Update changes it again." % "\n".join(self.changes)):
            return

        def done(r):
            if r.get("Restart"):
                self._close()
                self._restart("Went back." + "".join("\n\n" + a for a in r.get("After") or []))
                return
            if r.get("Ok"):
                self.say("went back")
                if r.get("After"):
                    messagebox.showinfo("Go back", "\n\n".join(r["After"]))
            self._changed()
            self._offer_packages(r)
        self.app.act("update.back", buttons=[self.button, self.back_btn], title="Go back", done=done)
        self.watch()

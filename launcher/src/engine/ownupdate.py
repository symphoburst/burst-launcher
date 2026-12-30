""








import hashlib
import json
import os
import shutil
import subprocess
import time
import zipfile

from . import files
from .base import ActionError, read_json, same_text
from .intake import inside

INFO, MARK, TOP = "launcher.json", "first-start.json", "top"
START = "Start Launcher.cmd"
START_FILES = (START, "Quick Start.bat")
NEEDED = (INFO, os.path.join("src", "StartLauncher.ps1"), os.path.join("src", "ui", "launcher.py"), os.path.join("src", "engine", "__init__.py"))
MAX_SIZE = 200 * 1000 * 1000


def _at(ctx, name):
    return os.path.join(ctx.home, name)


def _json(path):
    try:
        j = read_json(path)
        return j if isinstance(j, dict) else {}
    except (OSError, ValueError):
        return {}


def version(ctx):
    ""
    return str(_json(os.path.join(ctx.repo, INFO)).get("version") or (ctx.kit or {}).get("version") or "")


def can_swap(ctx):
    ""
    try:
        with open(_at(ctx, START), "rb") as f:
            return same_text(os.path.normpath(ctx.repo), os.path.normpath(_at(ctx, "launcher"))) and b"launcher.new" in f.read()
    except OSError:
        return False


def waiting(ctx):
    ""
    return _json(os.path.join(_at(ctx, "launcher.new"), MARK)) if ctx.mode == "kit" else {}


def _mark(folder, data):
    with open(os.path.join(folder, MARK), "w", encoding="utf-8") as f:
        json.dump(data, f)
        f.flush()
        os.fsync(f.fileno())


def discard(ctx, folder):
    ""
    if not os.path.lexists(folder):
        return
    if files.has_links(folder):
        raise ActionError("%s holds links: not deleted" % folder)
    os.makedirs(_at(ctx, "updates"), exist_ok=True)
    to = os.path.join(_at(ctx, "updates"), ".trash-%d" % time.time_ns())
    files.rename(folder, to)
    shutil.rmtree(to, ignore_errors=True)


def unpack(ctx, item, path, number):
    ""

    part = os.path.join(_at(ctx, "updates"), "launcher.part")
    discard(ctx, part)
    try:
        with zipfile.ZipFile(path) as z:
            if sum(e.file_size for e in z.infolist()) > MAX_SIZE:
                raise ActionError("it is too large to be one")
            for e in z.infolist():
                n = e.orig_filename
                if "\\" in n or ":" in n or n.startswith("/") or ".." in n.split("/"):
                    raise ActionError("unsafe name in the zip: %s" % n)
                if n.startswith("launcher/"):
                    rel = n[len("launcher/"):]
                elif "/" not in n and n != "kit.json" and not n.startswith("."):
                    rel = TOP + "/" + n
                else:
                    continue
                if n.endswith("/"):
                    continue
                to = os.path.join(part, *rel.split("/"))
                if not inside(to, part):
                    raise ActionError("unsafe name in the zip: %s" % n)
                os.makedirs(os.path.dirname(to), exist_ok=True)
                with z.open(e) as src, open(to, "wb") as f:
                    shutil.copyfileobj(src, f)
        info = _json(os.path.join(part, INFO))
        if info.get("version") != item["Version"] or info.get("edition") != ctx.kit.get("edition") or not all(os.path.isfile(os.path.join(part, n)) for n in NEEDED):
            raise ActionError("it is not the launcher %s for this kit" % item["Version"])
        _mark(part, {"version": item["Version"], "sha256": item["Sha256"], "number": number})
    except (ActionError, OSError, ValueError, RuntimeError, NotImplementedError, zipfile.BadZipFile) as e:
        shutil.rmtree(part, ignore_errors=True)
        raise ActionError("The new launcher cannot be used: %s. Nothing was changed." % str(e).rstrip(".")) from e
    return part


def make_room(ctx):
    ""
    discard(ctx, _at(ctx, "launcher.new"))
    discard(ctx, _at(ctx, "launcher.old"))


def place(ctx, part):
    ""
    files.rename(part, _at(ctx, "launcher.new"))


def before(ctx):
    ""
    old = _at(ctx, "launcher.old")
    v = _json(os.path.join(old, INFO)).get("version")
    return str(v) if v and can_swap(ctx) and all(os.path.isfile(os.path.join(old, n)) for n in NEEDED) else None


def place_before(ctx):
    ""
    old = _at(ctx, "launcher.old")
    discard(ctx, _at(ctx, "launcher.new"))
    _mark(old, {"version": before(ctx), "sha256": None, "number": None})
    files.rename(old, _at(ctx, "launcher.new"))



def leftovers(ctx):
    ""
    try:
        there = os.listdir(ctx.home) + ["updates/" + n for n in (os.listdir(_at(ctx, "updates")) if os.path.isdir(_at(ctx, "updates")) else [])]
    except OSError:
        return False
    return os.path.exists(os.path.join(ctx.repo, MARK)) or any(n.startswith(("launcher.bad", "updates/.trash-")) for n in there)


def failed(ctx, log):
    ""
    out = []
    for n in sorted(os.listdir(ctx.home)):
        if n.startswith("launcher.bad") and os.path.isdir(_at(ctx, n)):
            out.append(_json(os.path.join(_at(ctx, n), MARK)))
            discard(ctx, _at(ctx, n))
            log("the launcher %s did not open and is removed" % (out[-1].get("version") or ""))
    d = _at(ctx, "updates")
    for n in os.listdir(d) if os.path.isdir(d) else []:
        if n.startswith(".trash-") and not files.has_links(os.path.join(d, n)):
            shutil.rmtree(os.path.join(d, n), ignore_errors=True)
    return out


def text_hash(data):
    ""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def top_files(ctx, log):
    ""
    d = os.path.join(ctx.repo, TOP)
    shipped = _json(os.path.join(_at(ctx, "launcher.old"), INFO)).get("top")
    for n in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        to = _at(ctx, n)
        try:
            with open(os.path.join(d, n), "rb") as f:
                new = f.read()
            now = None
            if os.path.exists(to):
                with open(to, "rb") as f:
                    now = f.read()
            if now is not None and text_hash(now) == text_hash(new):
                continue
            if now is not None and n in START_FILES and text_hash(now) != (shipped if isinstance(shipped, dict) else {}).get(n):
                log("%s stays as it is: it was changed by hand" % n)
                continue
            with open(to + ".tmp", "wb") as f:
                f.write(new)
            files.rename(to + ".tmp", to, os.replace)
            log("%s: the new one" % n)
        except OSError as e:
            log("%s could not be replaced: %s" % (n, e))


def opened(ctx):
    ""
    os.remove(os.path.join(ctx.repo, MARK))


def mark_here(ctx):
    f = os.path.join(ctx.repo, MARK)
    return (_json(f) or {"version": version(ctx)}) if os.path.exists(f) else None


def start_again(ctx):
    ""
    env = dict(os.environ, BURST_WAIT=str(os.getpid()), BURST_START=_at(ctx, START))
    subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command",
                      "Wait-Process -Id $env:BURST_WAIT -Timeout 60 -ErrorAction SilentlyContinue; $s = $env:BURST_START; "
                      "Remove-Item Env:BURST_WAIT, Env:BURST_START; Start-Process -FilePath $s -WindowStyle Minimized"],
                     cwd=ctx.home, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)

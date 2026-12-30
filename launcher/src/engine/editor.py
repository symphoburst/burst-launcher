""



import os
import subprocess

from . import packs
from .base import ActionError, same_text

ID = "burst-editor"
START = "launch.pyw"
_open = {}


def folder(ctx):
    ""
    d = ctx.module_dirs.get(ID) if ctx.module_dirs is not None else ctx.editor
    return d if d and os.path.isfile(os.path.join(d, START)) else None


def can_edit(pack):
    ""
    return bool(pack["Own"] and not pack["Zip"] and os.path.isdir(os.path.join(pack["Source"], "translate")))


def overview(ctx):
    ""
    return {"dir": ctx.player.packs_dir, "packs": [dict(p, CanEdit=can_edit(p)) for p in packs.all_packs(ctx)], "editor": bool(folder(ctx))}


def command(ctx, module, pack):
    ""
    argv = [os.path.join(os.path.dirname(ctx.python), "pythonw.exe"), "-I", "-B", os.path.join(module, START), "--pack", pack["Source"]]
    for f in ctx.player.asset_folders:
        argv += ["--game", f]
    return argv


def edit(ctx, key, log):
    module = folder(ctx)
    if not module:
        raise ActionError("the Language Pack Editor is not here: press Get the editor")
    p = next((x for x in packs.all_packs(ctx) if same_text(x["Key"], key)), None)
    if not p:
        raise ActionError("unknown pack '%s'" % (key or ""))
    if not can_edit(p):
        raise ActionError("only a pack of your own with worksheets (its folder translate) can be edited: make one with New ...")
    argv = command(ctx, module, p)
    if not os.path.isfile(argv[0]):
        raise ActionError("Python is missing (%s): Setup page, step 0" % argv[0])
    at = os.path.normcase(os.path.abspath(p["Source"]))
    if at in _open and _open[at].poll() is None:
        return {"Ok": False, "Message": "The editor is already open with %s." % p["Key"]}
    try:

        _open[at] = subprocess.Popen(argv, env=ctx.env, cwd=os.path.expanduser("~"), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        raise ActionError("the editor could not be started: %s" % e) from e
    log("the editor opens with %s. Save there (Ctrl+S), then press Install here." % p["Key"])
    return {"Ok": True, "Key": p["Key"]}

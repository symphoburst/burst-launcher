""

import hashlib
import json
import os
import time
import zipfile

from . import custom, files, packmake, packs, procs, saves
from .base import ActionError, module_part, read_json, same_text
from .intake import inside


def _find(ctx, key):
    return next((p for p in packs.all_packs(ctx) if same_text(p["Key"], key)), None)


def unpack(path, sha256, dest):
    ""

    with open(path, "rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != sha256:
            raise ActionError("%s is not the file the kit was made with (its SHA-256 differs)" % os.path.basename(path))
    with zipfile.ZipFile(path) as z:
        listed = json.loads(z.read("module.json").decode("utf-8-sig"))["files"]
        seen = set()
        for e in z.infolist():
            n = e.orig_filename
            if n.endswith("/"):
                continue
            to = os.path.join(dest, *n.split("/"))
            if "\\" in n or ":" in n or n.startswith("/") or ".." in n.split("/") or not inside(to, dest):
                raise ActionError("unsafe name in the zip: %s" % n)
            if n == "module.json":
                continue
            if n not in listed:
                raise ActionError("%s is in the zip but not in its module.json" % n)
            data = z.read(e)
            if hashlib.sha256(data).hexdigest() != listed[n]:
                raise ActionError("%s in the zip is not as it was built" % n)
            os.makedirs(os.path.dirname(to), exist_ok=True)
            with open(to, "wb") as f:
                f.write(data)
            seen.add(n)
        for n in listed:
            if n not in seen:
                raise ActionError("%s is missing in the zip" % n)


def _drop(*folders):
    ""
    for d in folders:
        if os.path.lexists(d) and not files.has_links(d):
            files.delete_folder(d)


def install(ctx, key, log):
    ""

    def refuse(message):
        log("REFUSED: %s" % message)
        return {"Ok": False, "Message": message}
    p = _find(ctx, key)
    if not p:
        return refuse("no pack %s" % (key or ""))
    if p["Gone"]:
        return refuse("%s is installed, but the pack it was made from is no longer there: nothing to install from" % p["Key"])
    if not p["Prebuilt"]:
        return refuse("%s has no prebuilt parts (dev: native-port scripts\\build_lang.py --prebuild %s)" % (p["Key"], p["Source"]))
    if procs.game_running():
        return refuse(saves.GAME_RUNS)
    if not ctx.player.asset_folders:
        return refuse("choose your asset folders first (Setup page, 2): the story is built from your own files")
    if not ctx.lang_builder or not os.path.exists(ctx.lang_builder):
        return refuse("the builder is missing: %s" % ctx.lang_builder)
    out = packs.installed_dir(ctx, p["Key"])
    if os.path.lexists(out) and not os.path.exists(os.path.join(out, "burst_lang.json")):
        return refuse("%s exists and was not made by the launcher: not touched" % out)
    new, old, src = out + ".new", out + ".old", out + ".src"
    for d in (new, old, src, out):
        if os.path.lexists(d) and files.has_links(d):
            return refuse("%s holds links; not deleted" % d)
    if os.path.lexists(old) and not os.path.lexists(out):
        os.rename(old, out)
    _drop(new, old, src)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    try:
        if p["Zip"]:
            try:
                unpack(p["Zip"], p["ZipSha256"], src)
            except (ActionError, OSError, ValueError, KeyError, zipfile.BadZipFile) as e:
                return refuse("the pack zip is not usable: %s" % e)
        if p["Own"]:
            packmake.collect(p["Source"], log)
        log("installing %s from your own files (about 20 seconds)..." % p["Key"])
        code, lines = procs.stream(ctx, [ctx.python, "-u", "-I", "-B", ctx.lang_builder, "--pack", src if p["Zip"] else p["Source"], "--out", new],
                                   {"SGXD_ASSET_FOLDERS": ";".join(ctx.player.asset_folders), "PYTHONIOENCODING": "utf-8", "XDU_LANG_PACK": None, "SGXD_LANG_OUT": None}, log)
        if code == 0 and not os.path.exists(os.path.join(new, "burst_lang.json")):
            code, lines = 1, ["the builder made no pack"]
        if code:
            return refuse("the build failed: %s%s" % (lines[-1] if lines else "?", " (the pack that was installed before is unchanged)" if packs.is_installed(out) else ""))
        try:
            source = os.path.join(new, "source")
            if p["Zip"]:
                os.rename(src, source)
            else:
                files.copy_folder(p["Source"], source, leave=(packmake.WORK,))
            with open(os.path.join(new, ".complete"), "w", encoding="utf-8") as f:
                json.dump({"pack": p["Id"], "version": p["Version"], "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                           "builder": module_part(os.path.dirname(os.path.dirname(os.path.dirname(ctx.lang_builder))), "builder/")}, f)
            had = os.path.lexists(out)
            if had:
                os.rename(out, old)
            try:
                os.rename(new, out)
            except OSError:
                if had:
                    os.rename(old, out)
                raise
        except (ActionError, OSError) as e:
            return refuse("could not put the new pack in place: %s" % e)
    finally:
        _drop(new, src, *([old] if os.path.lexists(out) else []))
    p["Installed"] = out
    for e in ctx.editions():
        for s in saves.profiles(ctx, e):
            problem = packs.update_save_texts(ctx, p, s["Folder"], log)
            if problem:
                log("WARNING: %s: %s; quest and help titles stay Japanese" % (s["Name"], problem))
    if not packs.in_use(ctx):
        ctx.player.set("langPack", p["Key"])
        log("%s is used (no pack was)" % p["Key"])
    log("%s installed: %s" % (p["Key"], out))
    return {"Ok": True, "Message": "installed", "Folder": out}


def changed(folder):
    ""
    try:
        listed = read_json(os.path.join(folder, "module.json"))["files"]
        n = 0
        for name, sha in listed.items():
            f = os.path.join(folder, *name.split("/"))
            if not inside(f, folder) or not os.path.isfile(f):
                n += 1
                continue
            with open(f, "rb") as h:
                n += hashlib.file_digest(h, "sha256").hexdigest() != sha
        return n
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def add(ctx, source, log):
    ""

    if not source or not os.path.isfile(source):
        raise ActionError("no such file: %s" % (source or ""))
    home, folder = ctx.player.packs_dir, os.path.dirname(os.path.abspath(source))
    is_zip = source.lower().endswith(".zip")
    if not is_zip and os.path.basename(source).lower() != "pack.json":
        return {"Ok": False, "Message": "a language pack is a .zip, or a folder with a pack.json"}
    if not is_zip and (inside(folder, home) or inside(home, folder)):
        return {"Ok": False, "Message": "this pack is in the launcher's packs folder already"}
    stage, old = os.path.join(home, ".new"), os.path.join(home, ".old")
    try:
        was = packs.read_source(old) if os.path.lexists(old) else None
        if was and custom.safe_id(was["Id"]) and not os.path.lexists(os.path.join(home, was["Id"])):
            os.rename(old, os.path.join(home, was["Id"]))
        _drop(stage, old)
        os.makedirs(home, exist_ok=True)
        if is_zip:
            os.makedirs(stage)
            custom.unzip(source, stage)
            folder = custom.content(stage)
        p = packs.read_source(folder)
        if not p:
            return {"Ok": False, "Message": "%s holds no language pack this launcher can use (a pack.json with \"form\": \"release 1\", an id and a version)" % os.path.basename(source)}
        if not custom.safe_id(p["Id"]) or same_text(p["Id"], "installed"):
            return {"Ok": False, "Message": "a pack cannot be named %s" % p["Id"]}
        if not is_zip:
            files.copy_folder(folder, stage)
            folder = stage
        target = os.path.join(home, p["Id"])
        there = os.path.lexists(target)
        if there:
            if files.has_links(target):
                raise ActionError("%s holds links: not replaced" % target)
            os.rename(target, old)
        try:
            os.rename(folder, target)
        except OSError:
            if there:
                os.rename(old, target)
            raise
    except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError) as e:
        raise ActionError("%s could not be added: %s" % (os.path.basename(source), e)) from e
    finally:
        _drop(stage)
    _drop(old)
    key = next((x["Key"] for x in packs.all_packs(ctx) if x["Own"] and same_text(x["Source"], target)), None)
    n = changed(target)
    if n:
        log("this pack was changed: %d file(s) are not as its maker listed them. That is fine if you or someone you trust did it." % n)
    log("pack %s: %s. %s" % ("replaced" if there else "added", key or p["Key"], "Press Install to build it." if p["Prebuilt"] else "Its prebuilt menu texts are missing: it cannot be installed."))
    return {"Ok": True, "Key": key, "Replaced": there}


def delete(ctx, key, log):
    ""
    p = _find(ctx, key)
    if not p or not p["Own"]:
        return {"Ok": False, "Message": "%s is not a pack you added" % (key or "")}
    if same_text(p["Source"], ctx.player.packs_dir) or not inside(p["Source"], ctx.player.packs_dir):
        raise ActionError("%s is not in the packs folder" % p["Source"])
    files.delete_folder(p["Source"])
    log("pack deleted: %s" % p["Source"])
    return {"Ok": True}


def use(ctx, key, log):
    p = _find(ctx, key)
    if not p or not p["Installed"]:
        log("REFUSED: %s is not installed" % (key or ""))
        return {"Ok": False, "Message": "%s is not installed" % (key or "")}
    ctx.player.set("langPack", p["Key"])
    log("the game starts with %s" % p["Key"])
    return {"Ok": True, "Message": "used"}


def remove(ctx, key, log):
    ""
    def refuse(message):
        log("REFUSED: %s" % message)
        return {"Ok": False, "Message": message}
    if same_text(key, packs.in_use(ctx)):
        return refuse("%s is the pack in use: use another first" % key)
    if procs.game_running():
        return refuse(saves.GAME_RUNS)
    d = packs.installed_dir(ctx, key or "")
    if not os.path.exists(os.path.join(d, "burst_lang.json")):
        return refuse("%s is not installed by the launcher" % key)
    if files.has_links(d):
        return refuse("%s holds links; not deleted" % d)
    files.delete_folder(d)
    log("%s removed (%s)" % (key, d))
    return {"Ok": True, "Message": "removed"}

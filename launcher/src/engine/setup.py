""









import hashlib
import json
import os
import re
import shutil
import time
import zipfile

from . import files, intake, procs, shortcuts
from .base import ActionError, file_sha1, module_part, read_json, same_text
from .lines import LOADER, PLUGIN, loader_records, record

RECORD = "burst_line.json"
PARTS = (os.path.join("BepInEx", "core"), "dotnet")
SETTINGS = os.path.join("BepInEx", "config", "sgxd.offline.cfg")


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _same_folder(a, b):
    return bool(a and b) and intake.inside(a, b) and intake.inside(b, a)


def _write_json(path, data):
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
    files.rename(path + ".tmp", path, os.replace)



def _lock(ctx):
    return read_json(os.path.join(ctx.repo, "data", "bepinex.lock.json"))


def _pinned_zip(ctx):
    ""
    lock = _lock(ctx)
    path = os.path.normpath(os.path.join(ctx.archive, lock["file"]))
    if not os.path.exists(path):
        raise ActionError("BepInEx zip missing: %s" % path)
    with open(path, "rb") as f:
        h = hashlib.file_digest(f, "sha256").hexdigest()
    if h != lock["sha256"]:
        raise ActionError("BepInEx zip SHA-256 does not match the pin (%s)" % h)
    return zipfile.ZipFile(path)


def _loader_bytes(ctx):
    if ctx.loader_file:
        if not os.path.exists(ctx.loader_file):
            raise ActionError("loader missing: %s" % ctx.loader_file)
        with open(ctx.loader_file, "rb") as f:
            return f.read()
    with _pinned_zip(ctx) as z:
        return z.read(LOADER)


def _copy_parts(ctx, line):
    ""
    made = []
    if line.plugin_module:
        for part in PARTS:
            src = os.path.join(line.plugin_module, part)
            if not os.path.exists(src):
                raise ActionError("the plugin module has no %s (%s)" % (part, src))
            for d, _, names in os.walk(src):
                to = os.path.join(line.root, part, os.path.relpath(d, src))
                os.makedirs(to, exist_ok=True)
                for name in names:
                    shutil.copyfile(os.path.join(d, name), os.path.join(to, name))
                    made.append(os.path.relpath(os.path.join(to, name), line.root).replace("\\", "/"))
        return sorted(made)
    with _pinned_zip(ctx) as z:
        for e in z.infolist():
            if e.is_dir() or not e.filename.startswith(("BepInEx/core/", "dotnet/")) or ".." in e.filename.split("/"):
                continue
            to = os.path.join(line.root, *e.filename.split("/"))
            os.makedirs(os.path.dirname(to), exist_ok=True)
            with z.open(e) as src, open(to, "wb") as dst:
                shutil.copyfileobj(src, dst)
            made.append(e.filename)
    return sorted(made)



def _remember(ctx, own, others):
    ""
    if others or ctx.player.get("otherLoaders"):
        ctx.player.set("otherLoaders", others or None)
    ctx.player.set("loader", own)


def _split(ctx, client):
    ""
    recs = loader_records(ctx)
    own = next((r for r in recs if _same_folder(r["client"], client)), None)
    return own, [r for r in recs if r is not own]


def add_loader(ctx, log):
    client = ctx.player.folder("client")
    if not client or not os.path.exists(os.path.join(client, "DMM_Symphogear.exe")):
        raise ActionError("no client folder chosen (Setup page, 1)")
    data = _loader_bytes(ctx)
    sha, f, old = hashlib.sha1(data).hexdigest(), os.path.join(client, LOADER), None
    old, others = _split(ctx, client)
    there = os.path.exists(f)
    pre, was = False, None
    if there and file_sha1(f) != sha:
        was = file_sha1(f)
        if not old or old.get("preexisting") or was not in (old.get("sha1"), old.get("before")):
            raise ActionError("%s exists and is not BepInEx's Doorstop loader; it is not touched" % f)
    elif there:
        pre = bool(old.get("preexisting")) if old else True

    _remember(ctx, {"client": client, "file": LOADER, "sha1": sha, "preexisting": pre, "added": _now(), **({"before": was} if was else {})}, others)
    if was:
        tmp = f + ".new"
        with open(tmp, "wb") as out:
            out.write(data)
        os.replace(tmp, f)
        log("loader renewed in the client: %s" % f)
        return
    if there:
        log("loader already in the client: %s%s" % (f, " (it was there before the launcher: it will never be removed by it)" if pre else ""))
        return
    try:
        with open(f, "xb") as out:
            out.write(data)
    except OSError as e:
        if not isinstance(e, FileExistsError) and os.path.exists(f):
            os.remove(f)
        _remember(ctx, old, others)
        raise ActionError("the loader could not be written into the client: %s" % e) from e
    log("loader added to the client (the only file the launcher adds there): %s" % f)


def _take_out(rec, log):
    ""

    if not same_text(rec.get("file"), LOADER):
        return "the recorded loader (%s in %s) is not the launcher's loader file: left in place" % (rec.get("file"), rec["client"])
    f = os.path.join(rec["client"], LOADER)
    if rec.get("preexisting"):
        log("%s was there before the launcher: left in place" % f)
        return None
    if not os.path.isdir(rec["client"]):
        return "%s cannot be reached now: its %s stays there" % (rec["client"], LOADER)
    if not os.path.exists(f):
        log("loader already gone: %s" % f)
        return None
    try:
        if not same_text(file_sha1(f), rec.get("sha1")):
            return "%s has changed since the launcher added it: left in place" % f
        os.remove(f)
    except OSError as e:
        return "%s could not be removed (%s)" % (f, e.strerror or e)
    log("loader removed: %s" % f)
    return None


def leave_others(ctx, log):
    ""

    own, others = _split(ctx, ctx.player.folder("client"))
    why = [(r, _take_out(r, log)) for r in others]
    if others:
        _remember(ctx, own, [r for r, w in why if w])
    return [w for _, w in why if w]


def remove_loader(ctx, log):
    ""
    if not loader_records(ctx):
        log("no loader recorded")
        return {"Ok": True, "Message": "nothing to remove", "Left": []}
    odd = next((r for r in loader_records(ctx) if not same_text(r.get("file"), LOADER)), None)
    if odd:
        return {"Ok": False, "Message": _take_out(odd, log), "Left": []}
    left = leave_others(ctx, log)
    for w in left:
        log("NOTE: %s" % w)
    own, others = _split(ctx, ctx.player.folder("client"))
    why = _take_out(own, log) if own else None
    if why:
        return {"Ok": False, "Message": why, "Left": left}
    _remember(ctx, None, others)
    return {"Ok": True, "Message": "removed", "Left": left}



def _bepinex(ctx, line):
    ""
    if not line.plugin_module:
        return _lock(ctx)["version"], None
    return read_json(os.path.join(line.plugin_module, "module.json"))["settings"]["bepinex"], module_part(line.plugin_module, "BepInEx/", "dotnet/", "loader/")


def is_stale(ctx, line):
    ""
    try:
        rec = read_json(os.path.join(line.root, RECORD))
        version, parts = _bepinex(ctx, line)
    except (OSError, ValueError, KeyError, TypeError):
        return False
    if rec.get("renewing"):
        return True
    return rec.get("bepinex") != version or bool(parts and rec.get("parts") and rec["parts"] != parts)


def renew(ctx, line, log):
    ""
    if procs.game_running():
        raise ActionError("a game is running; close it first")
    if files.has_links(line.root):
        raise ActionError("%s holds links (junctions); the launcher does not use any there" % line.root)
    f = os.path.join(line.root, RECORD)
    rec, (version, parts) = read_json(f), _bepinex(ctx, line)
    rec.pop("renewing", None)
    log("%s: BepInEx %s is put in place of %s ..." % (line.edition, version, rec.get("bepinex")))
    _write_json(f, dict(rec, renewing=True))
    for d in PARTS + (os.path.join("BepInEx", "interop"), os.path.join("BepInEx", "cache")):
        if os.path.isdir(os.path.join(line.root, d)):
            files.delete_folder(os.path.join(line.root, d))
    try:
        made = _copy_parts(ctx, line)
        log("BepInEx core and .NET runtime: %d files" % len(made))
    except zipfile.BadZipFile as e:
        raise ActionError("the BepInEx zip is not usable: %s" % e) from e
    try:
        add_loader(ctx, log)
    except ActionError as e:
        log("note: the loader file in the client stays as it is: %s" % e)
    _write_json(f, dict(rec, bepinex=version, parts=parts, files=made, renewed=_now()))


def install_line(ctx, line, log):
    ""
    client = ctx.player.folder("client")
    if not client:
        return "choose and check your DMM client folder first (Setup page, 1)"
    log("checking the client (hash check)...")
    c = intake.check(ctx, "client", client)
    if c["Verdict"] != "original":
        return "the client must be the original DMM 8.4.0 client (verdict: %s). %s" % (c["Verdict"], c["Message"])
    if not os.path.exists(line.plugin_dll):
        if line.plugin in ctx.missing_modules():
            return "modules are missing (%s): get them first (Setup page)" % ", ".join(ctx.missing_modules())
        return "plugin missing: %s" % line.plugin_dll
    d = line.root
    if intake.inside(d, client) or intake.inside(client, d):
        return "the launcher's folder %s must not be inside the client (or the other way round)" % d
    if os.path.lexists(d) and files.has_links(d):
        return "%s holds links (junctions); the launcher does not use any there" % d
    try:
        for sub in (os.path.dirname(PLUGIN), os.path.dirname(SETTINGS), "data"):
            os.makedirs(os.path.join(d, sub), exist_ok=True)
        made = _copy_parts(ctx, line)
        log("BepInEx core and .NET runtime: %d files into %s" % (len(made), d))
        shutil.copyfile(line.plugin_dll, os.path.join(d, PLUGIN))
        log("plugin: %s" % line.plugin_dll)
        for name in ("BepInEx.cfg", os.path.basename(SETTINGS)):
            src, to = os.path.join(line.module_dir, name), os.path.join(d, os.path.dirname(SETTINGS), name)
            if os.path.exists(src) and (name == "BepInEx.cfg" or not os.path.exists(to)):
                shutil.copyfile(src, to)
                log("config: %s" % name)
        bep, parts = _bepinex(ctx, line)
        _write_json(os.path.join(d, RECORD), {
            "createdBy": "burst-launcher", "line": line.line, "root": d, "setup": _now(), "client": client,
            "plugin": {"from": line.plugin_dll, "sha1": file_sha1(os.path.join(d, PLUGIN))}, "bepinex": bep, "parts": parts, "files": made})
        add_loader(ctx, log)
        for w in leave_others(ctx, log):
            log("NOTE: %s" % w)
    except (ActionError, OSError, KeyError, ValueError, zipfile.BadZipFile) as e:
        return str(e)
    log("%s ready. Its first start takes about a minute longer and needs internet once (BepInEx prepares its files)." % line.edition)
    return None


def _stays(line):
    ""
    rec, there = record(line.root)
    if there and not rec:
        return "the setup record in %s is damaged: press Set up once, then Uninstall" % line.root
    if not rec or rec.get("createdBy") != "burst-launcher" or rec.get("line") != line.line:
        return "the setup record does not name this folder"
    if files.has_links(line.root):
        return "%s holds links (junctions): not removing it" % line.root
    return None



PLACES = ("client", "assets", "dmmdata", "v9data")


def follow_move(ctx, log):
    ""

    if ctx.mode != "kit":
        return
    for line in ctx.editions():
        rec, _ = record(line.root)
        was = rec.get("root") if rec else None
        if not isinstance(was, str) or _same_folder(was, line.root) or os.path.exists(was):
            continue
        rel = os.path.relpath(line.root, ctx.home)
        if rel.startswith("..") or os.path.isabs(rel) or not was.lower().endswith("\\" + rel.lower()):
            continue
        home = was[:-len(rel) - 1]

        def moved(path):
            if not isinstance(path, str) or not intake.inside(path, home) or os.path.exists(path):
                return path
            new = os.path.join(ctx.home, os.path.relpath(path, home))
            return new if os.path.exists(new) else path

        def entry(v, key):
            return dict(v, **{key: moved(v.get(key))}) if isinstance(v, dict) else v
        for k in PLACES:
            if ctx.player.get(k):
                ctx.player.change(k, lambda v: entry(v, "path"))
        for k, fn in (("assetsExtra", moved), ("otherLoaders", lambda v: entry(v, "client"))):
            if isinstance(ctx.player.get(k), list):
                ctx.player.change(k, lambda v, fn=fn: [fn(x) for x in v])
        if ctx.player.get("loader"):
            ctx.player.change("loader", lambda v: entry(v, "client"))
        _write_json(os.path.join(line.root, RECORD), dict(rec, root=line.root))
        log("the kit was moved from %s: your folders in it are found again" % home)


def update_plugin(line):
    ""
    p, rf = os.path.join(line.root, PLUGIN), os.path.join(line.root, RECORD)
    if not os.path.exists(line.plugin_dll) or not os.path.exists(p):
        return None
    new = file_sha1(line.plugin_dll)
    if new == file_sha1(p):
        return None
    shutil.copyfile(line.plugin_dll, p)
    if os.path.exists(rf):
        rec = read_json(rf)
        rec["plugin"] = {"from": line.plugin_dll, "sha1": new, "updated": _now()}
        _write_json(rf, rec)
    return "plugin updated from %s" % line.plugin_dll



def set_ini(lines, section, key, value):
    ""
    out, here, found, done, new = [], False, False, False, "%s = %s" % (key, value)
    for l in lines:
        m = re.match(r"\s*\[(.+)\]\s*$", l)
        if m:
            if here and not done:
                out += [new, ""]
                done = True
            here = same_text(m.group(1), section)
            found = found or here
        elif here and not done and re.match(r"\s*%s\s*=" % re.escape(key), l, re.I):
            l, done = new, True
        out.append(l)
    if not done:
        out += ([] if found else ["", "[%s]" % section]) + [new]
    return out


def read_settings(path):
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        return f.read().splitlines()


def change_settings(path, entries):
    ""
    lines = read_settings(path) if os.path.exists(path) else []
    for entry in entries:
        lines = set_ini(lines, *entry)
    with open(path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write("\n".join(lines) + "\n")


def update_settings(ctx, line, english):
    ""
    entries = [("Assets", "Folders", ";".join(ctx.player.asset_folders)), ("Language", "EnglishFolder", english or "")]
    change_settings(os.path.join(line.root, SETTINGS), entries)



def install(ctx, log):
    def stop(message, shown=None):
        log("REFUSED: %s" % message)
        return {"Ok": False, "Message": shown or message}
    editions = ctx.editions()
    if not editions:
        return stop("no edition in the configuration", "no edition configured")
    for e in editions:
        log("-- %s" % e.edition)
        problem = "a game is running; close it first" if procs.game_running() else install_line(ctx, e, log)
        if problem:
            return stop(problem, "%s: %s" % (e.edition, problem))
    try:
        shortcuts.update(ctx, log)
    except OSError as e:
        log("shortcuts not made: %s" % e)
    log("PROJECT BURST is set up: %s. Start it from the Play page." % ", ".join(e.edition for e in editions))
    return {"Ok": True, "Message": "ready"}


def uninstall(ctx, log):
    if procs.game_running():
        log("REFUSED: a game is running; close it first")
        return {"Ok": False, "Message": "a game is running"}
    here = [e for e in ctx.editions() if os.path.exists(os.path.join(e.root, RECORD))]
    for e in here:
        problem = _stays(e)
        if problem:
            log("REFUSED: %s" % problem)
            return {"Ok": False, "Message": "%s: %s" % (e.edition, problem)}
    r = remove_loader(ctx, log)
    for e in here:
        files.delete_folder(e.root)
        log("removed %s: %s (your client and assets are not touched)" % (e.edition, e.root))
    if not r["Ok"]:
        return r
    shortcuts.remove(ctx, log)
    log("PROJECT BURST is uninstalled. Your client, assets and save are as before." if not r["Left"] else "PROJECT BURST is uninstalled, but one file stays in a client used before.")
    return {"Ok": True, "Message": "uninstalled", "Left": r["Left"]}

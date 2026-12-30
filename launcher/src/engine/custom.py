""





import json
import os
import re
import shutil
import stat
import zipfile

from . import compat, files
from .base import ActionError, read_json, same_text, subfolders

TABLE = "voice_subs.tsv"
SUBTITLES = "voice-subtitles"
OWN_PLUGIN = "sgxdoffline.dll"
LOADED = os.path.join("BepInEx", "plugins", "burst-custom")
PLUGIN_DIRS = (os.path.join("BepInEx", "plugins"), "plugins")
SAFE_ID = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]{0,62}[A-Za-z0-9])?")
RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.I)
MAX_BYTES, MAX_FILES = 500 * 1024 * 1024, 20000
ABOUT = {SUBTITLES: "Shows a text for each voice line while it is heard. Machine-made and not reviewed: the Japanese is speech recognition and "
                    "often wrong, and only a few hundred lines have an English text (the rest show the Japanese). Voices that are not in the "
                    "table show nothing."}


def safe_id(name):
    return isinstance(name, str) and bool(SAFE_ID.fullmatch(name)) and ".." not in name and not RESERVED.fullmatch(name)



def _plugin_dir(folder):
    return next((os.path.join(folder, d) for d in PLUGIN_DIRS if os.path.isdir(os.path.join(folder, d))), None)


def _dlls(folder):
    return [os.path.join(d, n) for d, _, names in os.walk(folder) for n in sorted(names) if n.lower().endswith(".dll")]


def _mods(folder):
    ""
    root, out = _plugin_dir(folder), []
    for f in _dlls(root) if root else []:
        with open(f, "rb") as h:
            if b"BepInPlugin" in h.read():
                out.append(os.path.basename(f))
    return out


def _text(value, limit=2000):
    return value.strip()[:limit] if isinstance(value, str) else ""


def read_module(folder, table=None, name=None):
    ""
    name = name or os.path.basename(folder)
    m = {"Id": name, "Version": "", "Title": name, "Description": "", "Author": "", "Editions": None, "Folder": folder,
         "Mods": [], "Table": None, "Problem": None, "TestedWith": None, "Notes": []}
    try:
        j = read_json(os.path.join(folder, "module.json"))
        if not isinstance(j, dict) or not safe_id(j.get("id")):
            raise ValueError("no usable id")
        eds = j.get("editions")
        m.update(Id=j["id"], Version=_text(str(j.get("version") or ""), 40), Title=_text(j.get("title"), 200) or j["id"],
                 Description=_text(j.get("description")) or ABOUT.get(j["id"], ""), Author=_text(j.get("author"), 200),
                 Editions=[e for e in eds if isinstance(e, str)] if isinstance(eds, list) and eds else None, TestedWith=j.get("testedWith"))
        t = table or os.path.join(folder, TABLE)
        m["Table"] = t if os.path.isfile(t) else None
        m["Mods"] = _mods(folder)
        if not m["Table"] and not m["Mods"]:
            m["Problem"] = "nothing in it that the launcher can use (a BepInEx mod under plugins\\, or %s)" % TABLE
        elif any(same_text(os.path.basename(f), OWN_PLUGIN) for f in _dlls(folder)):
            m["Problem"] = "it holds a copy of PROJECT BURST's own plugin"
    except (OSError, ValueError) as e:
        m["Problem"] = "its module.json cannot be read (%s)" % e
    return m


def _states(ctx):
    s = ctx.player.get("customModules")
    return s if isinstance(s, dict) else {}


def _is_on(ctx, id):
    s = _states(ctx)
    if id in s:
        return s[id] is True
    return id == SUBTITLES and ctx.player.setting("subtitles") is True


def _set_state(ctx, id, on):
    def fn(s):
        s = {k: v for k, v in s.items() if k != id} if isinstance(s, dict) else {}
        return s if on is None else dict(s, **{id: on})
    ctx.player.change("customModules", fn)


def all_modules(ctx):
    ""
    out, seen = [], set()
    for d in subfolders(ctx.player.custom_dir):
        if os.path.basename(d).startswith("."):
            continue
        m = read_module(d)
        if not same_text(m["Id"], os.path.basename(d)):
            m["Problem"] = "its folder must have the module's name (%s)" % m["Id"]
            m["Id"] = os.path.basename(d)
        out.append(dict(m, Added=True, Notes=compat.notes(ctx, m["TestedWith"])))
        seen.add(m["Id"].lower())
    for id, d, table in ctx.custom:
        m = dict(read_module(d, table, id), Id=id)
        if m["Id"].lower() not in seen:
            out.append(dict(m, Added=False))
    return [dict(m, On=_is_on(ctx, m["Id"])) for m in out]


def _find(ctx, id):
    m = next((m for m in all_modules(ctx) if same_text(m["Id"], id)), None)
    if not m:
        raise ActionError("unknown module '%s'" % (id or ""))
    return m



def overview(ctx):
    return {"dir": ctx.player.custom_dir, "modules": all_modules(ctx)}


def switch(ctx, id, on, log):
    if not isinstance(on, bool):
        raise ActionError("a module is on or off")
    m = _find(ctx, id)
    if on and m["Problem"]:
        return {"Ok": False, "Message": "%s cannot be used: %s" % (m["Id"], m["Problem"])}
    _set_state(ctx, m["Id"], on)
    log("module %s: %s from the next start of the game" % (m["Id"], "on" if on else "off"))
    return {"Ok": True, "Id": m["Id"], "On": on}


def remove(ctx, id, log):
    m = _find(ctx, id)
    if not m["Added"]:
        return {"Ok": False, "Message": "%s comes with the launcher: it can be switched off, not removed" % m["Id"]}
    files.delete_folder(m["Folder"])
    if not any(same_text(x["Id"], m["Id"]) for x in all_modules(ctx)):
        _set_state(ctx, m["Id"], None)
    log("module removed: %s" % m["Folder"])
    return {"Ok": True}


def unzip(source, to):
    ""
    with zipfile.ZipFile(source) as z:
        entries = [e for e in z.infolist() if not e.is_dir()]
        if len(entries) > MAX_FILES or sum(e.file_size for e in entries) > MAX_BYTES:
            raise ActionError("the zip is too large for a module (more than %d files or %d MB)" % (MAX_FILES, MAX_BYTES // 1024 // 1024))
        for e in entries:
            parts = e.filename.replace("\\", "/").split("/")
            if any(p in ("", ".", "..") or re.search(r'[:*?"<>|\x00-\x1f]', p) or p != p.rstrip(". ") or RESERVED.fullmatch(p) for p in parts) or stat.S_ISLNK(e.external_attr >> 16):
                raise ActionError("the zip holds an unsafe file name: %s" % e.filename)
        for e in entries:
            f = os.path.join(to, *e.filename.replace("\\", "/").split("/"))
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with z.open(e) as src, open(f, "wb") as dst:
                shutil.copyfileobj(src, dst)


def content(stage):
    ""
    names = os.listdir(stage)
    inner = os.path.join(stage, names[0]) if len(names) == 1 else None
    if inner and os.path.isdir(inner) and names[0].lower() not in ("bepinex", "plugins"):
        return inner
    return stage


def _describe(folder, source):
    ""
    id = re.sub(r"[^A-Za-z0-9._-]+", "-", os.path.splitext(os.path.basename(source))[0]).strip("-._")[:64].rstrip("-._")
    if not safe_id(id):
        raise ActionError("no module name can be made from the file name %s: rename the file" % os.path.basename(source))
    if not _plugin_dir(folder):
        names = os.listdir(folder)
        os.mkdir(os.path.join(folder, "plugins"))
        for n in names:
            os.rename(os.path.join(folder, n), os.path.join(folder, "plugins", n))
    with open(os.path.join(folder, "module.json"), "w", encoding="utf-8") as f:
        json.dump({"id": id, "version": "", "title": id}, f, indent=1)


def add(ctx, source, log):
    ""

    if not source or not os.path.isfile(source):
        raise ActionError("no such file: %s" % (source or ""))
    kind = os.path.splitext(source)[1].lower()
    if kind not in (".zip", ".dll"):
        return {"Ok": False, "Message": "a module is a .zip or a mod's .dll file"}
    home = ctx.player.custom_dir
    stage, old = os.path.join(home, ".new"), os.path.join(home, ".old")
    for d in (stage, old):
        if os.path.lexists(d):
            files.delete_folder(d)
    os.makedirs(stage)
    try:
        if kind == ".dll":
            shutil.copyfile(source, os.path.join(stage, os.path.basename(source)))
        else:
            unzip(source, stage)
        folder = content(stage)
        if os.path.exists(os.path.join(folder, "pack.json")):
            return {"Ok": False, "Message": "this is a language pack: add it on the Language page"}
        if not os.path.exists(os.path.join(folder, "module.json")):
            _describe(folder, source)
        m = read_module(folder)
        if m["Problem"]:
            return {"Ok": False, "Message": "%s is not a module for this launcher: %s" % (os.path.basename(source), m["Problem"])}
        target = os.path.join(home, m["Id"])
        there = os.path.lexists(target)
        if there and files.has_links(target):
            raise ActionError("%s holds links: not replaced" % target)
        was_on = bool(m["Mods"]) and _is_on(ctx, m["Id"])
        if was_on:
            _set_state(ctx, m["Id"], False)
        try:
            if there:
                os.rename(target, old)
            os.rename(folder, target)
        except OSError:
            if os.path.lexists(old) and not os.path.lexists(target):
                os.rename(old, target)
            if was_on:
                _set_state(ctx, m["Id"], True)
            raise
        if there:
            files.delete_folder(old)
    except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError) as e:
        raise ActionError("%s could not be added: %s" % (os.path.basename(source), e)) from e
    finally:
        if os.path.lexists(stage):
            files.delete_folder(stage)
    on = _is_on(ctx, m["Id"])
    log("module %s: %s (%s)" % ("replaced" if there else "added", ("%s %s" % (m["Id"], m["Version"])).strip(), "on" if on else "off: switch it on again to use it" if was_on else "off: switch it on to use it"))
    return {"Ok": True, "Id": m["Id"], "On": on, "Replaced": there, "SwitchedOff": was_on}



def prepare(ctx, copy, log):
    ""
    table, names = None, []
    subtitles = False
    target = os.path.join(copy.root, LOADED) if copy.in_place else None
    if target and os.path.lexists(target):
        files.delete_folder(target)
    for m in all_modules(ctx):
        if not m["On"]:
            continue
        if not copy.in_place:
            subtitles = subtitles or m["Id"] == SUBTITLES
            continue
        if m["Problem"]:
            log("WARNING: module %s is left out: %s" % (m["Id"], m["Problem"]))
            continue
        if m["Editions"] and not any(same_text(e, copy.edition) for e in m["Editions"]):
            log("module %s is left out: not made for %s" % (m["Id"], copy.edition))
            continue
        if m["Mods"]:
            files.copy_folder(_plugin_dir(m["Folder"]), os.path.join(target, m["Id"]))
        if m["Table"] and not table:
            table, subtitles = m["Table"], True
        names.append(("%s %s" % (m["Id"], m["Version"])).strip())
        for t in m["Notes"]:
            log("note: module %s: %s" % (m["Id"], t))
    if names:
        log("custom modules: %s" % ", ".join(names))
    env = {"SGXD_SUBTITLES": str(int(subtitles))}
    if copy.in_place:
        env["SGXD_SUBTITLES_FILE"] = table
    return env

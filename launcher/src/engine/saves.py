""








import json
import os
import re
import shutil
import time
from datetime import datetime

from . import files, packs, procs, savedata
from .base import ActionError, read_json, read_text, same_text, subfolders

SAVE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}")
RESERVED = re.compile(r"(?i)con|prn|aux|nul|com\d|lpt\d")
KEEP, KEEP_AUTO = 5, 2
STAMP = re.compile(r"\d{8}_\d{6}(_\d+)?")
PART = ".part"
INFO = "backup_info.json"
KEPT_BESIDE = ("prefs.json", "homebrew_favourites.txt")
GAME_RUNS = "a game is running; close it first"
UNLOCK_WARNING = "Everything is unlocked, also content whose files or data are missing from your folders; it may cause errors in the game."


def no(message):
    return {"Ok": False, "Message": message}


def valid_name(name):
    return bool(SAVE_NAME.fullmatch(name or "")) and not RESERVED.fullmatch(name)


def line_dir(ctx, line):
    return os.path.join(ctx.player.saves_dir, line.line)


def folder(ctx, line, name):
    ""
    if not valid_name(name):
        raise ActionError("not a valid save name: '%s' (letters, digits, - and _, at most 40; not a name Windows keeps for itself, such as CON)" % (name or ""))
    return os.path.join(line_dir(ctx, line), name)


def is_save(path):
    return os.path.exists(os.path.join(path, savedata.MARKER))



def chosen(ctx, line):
    s = ctx.player.get("saves")
    return s.get(line.line) if isinstance(s, dict) else None


def chosen_folder(ctx, line):
    ""
    n = chosen(ctx, line)
    if not valid_name(n):
        return None
    f = folder(ctx, line, n)
    return f if is_save(f) else None


def choose(ctx, line, name):
    ""
    if name:
        folder(ctx, line, name)
    ctx.player.change("saves", lambda s: dict(s if isinstance(s, dict) else {}, **{line.line: name or None}))



def profiles(ctx, line):
    ""
    out, use = [], chosen(ctx, line)
    for f in subfolders(line_dir(ctx, line)):
        name, m = os.path.basename(f), savedata.marker(f)
        if m is None or not valid_name(name):
            continue
        with os.scandir(f) as it:
            changed = max((e.stat().st_mtime for e in it if e.is_file()), default=None)
        out.append({"Name": name, "Folder": f, "Build": m[0].strip() if m else "?", "Installed": m[1] if len(m) > 1 else "",
                    "Chosen": same_text(name, use), "Changed": datetime.fromtimestamp(changed).astimezone().isoformat() if changed else None,
                    "Backups": len(usable(ctx, line, name)), "Drops": next((b["Name"] for b in _old(ctx, line, name, False, KEEP - 1)), None)})
    return out


def deleted(ctx, line):
    ""
    out = []
    for f in subfolders(os.path.join(line_dir(ctx, line), "_backups")):
        name = os.path.basename(f)
        n = len(usable(ctx, line, name)) if valid_name(name) and not is_save(folder(ctx, line, name)) else 0
        if n:
            out.append({"Name": name, "Backups": n})
    return out


def kinds(ctx, line):
    ""

    dmm, v9 = ctx.player.get("dmmdata") or {}, ctx.player.get("v9data") or {}
    base = "" if dmm else "choose your DMM database folder first (Setup page, 3)"

    def kind(id, profile, name, title, unlock, why=""):
        return {"Id": id, "Profile": profile, "Name": name, "Title": title, "Unlock": unlock, "Why": base or why}
    out = [
        kind("dmm", "dmm-hipnosis", "dmm-save", "The save in your DMM database folder", "choice",
             "" if dmm.get("save") else "your DMM database folder has no save"),
        kind("v9", "v9-proxy", "android-save", "The save in your Android package", "choice",
             "needs the 9.0 Android data (Setup page, 4)" if not v9 else "" if v9.get("save") else "your Android data has no save"),
        kind("made", "made-player", "player", "A new player with everything unlocked (no tutorial)", "always"),
    ]
    out.append(kind("import", None, "my-save", "Import your own save (a DMM database folder or 9.0 Android data)", "choice"))
    return out



def _put_aside(path, dest, log):
    ""
    aside = "%s.leftover-%s" % (dest, time.strftime("%Y%m%d_%H%M%S"))
    while os.path.lexists(aside):
        aside += "x"
    files.rename(path, aside)
    log("%s was no complete save: it is now %s" % (path, aside))


def build_name(line, name):
    ""
    return "save-%s-%s" % (line.line.replace(".", ""), name)


def add(ctx, line, kind, name, log, source=None, complete=False, player_name="Player"):
    ""

    def refuse(message):
        log("REFUSED: %s" % message)
        return no(message)
    k = next((k for k in kinds(ctx, line) if k["Id"] == kind), None)
    if not k:
        return refuse("unknown kind of save: %s" % kind)
    if k["Why"]:
        return refuse(k["Why"])
    if not valid_name(name):
        return refuse("a save's name is letters, digits, - and _ (up to 40), starting with a letter or digit, and not one Windows keeps for itself, such as CON")
    dest = folder(ctx, line, name)
    if os.path.lexists(dest + ".replaced") and not os.path.lexists(dest):
        os.rename(dest + ".replaced", dest)
    if is_save(dest):
        return refuse("there is already a save named %s" % name)
    if procs.game_running():
        return refuse(GAME_RUNS)
    always = k["Unlock"] == "always"
    if complete and k["Unlock"] == "never":
        return refuse("%s: everything unlocked is not possible for it" % k["Title"])
    unlock, player_name = always or complete, player_name.strip()
    if always and (not 1 <= len(player_name) <= 12 or re.search(r"[\x00-\x1f]", player_name)):
        return refuse("the player's name is 1 to 12 characters")
    build = build_name(line, name)
    more = ["--complete"] if unlock else []
    if unlock:
        log("WARNING: %s" % UNLOCK_WARNING)
    if kind == "import":
        if not source or not os.path.exists(source):
            return refuse("choose the folder to import from")
        log("importing %s (its save only, never its master tables; the folder is only read)..." % source)
        cmd = ["import", build, "--from", source] + more
    else:
        if always:
            more += ["--player-name", player_name]
        log("building %s from your folders%s (about a minute)..." % (build, ", everything unlocked" if unlock else ""))
        cmd = ["build", k["Profile"], "--as", build] + more
    ok, lines = savedata.run(ctx, cmd, log)
    if not ok:
        return refuse("the build failed: %s" % (lines[-1] if lines else "?"))
    log("installing into %s..." % dest)
    new = dest + ".new"
    if os.path.lexists(new):
        files.delete_folder(new)
    os.makedirs(new)
    ok, lines = savedata.run(ctx, ["install", build, "--save-dir", new], log)
    if not ok:
        files.delete_folder(new)
        return refuse("the install failed: %s" % (lines[-1] if lines else "?"))
    if os.path.lexists(dest):
        _put_aside(dest, dest, log)
    files.rename(new, dest)
    if not chosen_folder(ctx, line):
        choose(ctx, line, name)
        log("chosen for %s (it had none)" % line.edition)
    pack = packs.pack_in_use(ctx)
    problem = packs.update_save_texts(ctx, pack, dest, log) if pack else None
    if problem:
        log("WARNING: %s" % problem)
    log("save %s ready (%s%s)" % (name, k["Title"], ", everything unlocked" if unlock and not always else ""))
    return {"Ok": True, "Message": "ready", "Folder": dest}


def complete_copy(ctx, line, source, name, log):
    ""
    f = folder(ctx, line, source)
    if not is_save(f):
        return no("no save named %s" % source)
    log("a copy of %s with everything unlocked (%s itself stays as it is)" % (source, source))
    r = add(ctx, line, "import", name, log, source=f, complete=True)
    if r["Ok"]:
        for n in KEPT_BESIDE:
            if os.path.isfile(os.path.join(f, n)):
                shutil.copy2(os.path.join(f, n), os.path.join(r["Folder"], n))
    return r


def update_builds(ctx, line, log):
    ""

    if procs.game_running():
        return 0
    n = 0
    for s in profiles(ctx, line):
        if not s["Build"] or not os.path.exists(savedata.tool(ctx, "profiles", s["Build"] + ".json")):
            continue
        own = to = build_name(line, s["Name"])
        i = 2
        while os.path.exists(os.path.join(savedata.builds_dir(ctx), "profiles", to)):
            to, i = "%s-%d" % (own, i), i + 1
        ok, lines = savedata.run(ctx, ["copy-build", s["Build"], to, "--save-dir", s["Folder"]], lambda line: None)
        if ok:
            log("save %s: its own build now (%s)" % (s["Name"], to))
            n += 1
        else:
            log("WARNING: save %s keeps the shared build %s: %s" % (s["Name"], s["Build"], lines[-1] if lines else "?"))
    return n



def _databases(path):
    with os.scandir(path) as it:
        return {e.name.lower(): e.stat().st_size for e in it if e.name.lower().endswith(".db") and e.is_file()}


def _info(path):
    try:
        i = read_json(os.path.join(path, INFO))
        return i if isinstance(i, dict) and isinstance(i.get("databases"), dict) else {}
    except (OSError, ValueError):
        return {}


def _damaged(ctx, path, info):
    ""


    m = savedata.marker(path)
    if not m:
        return "it is no complete save"
    try:
        have, want = _databases(path), info.get("databases")
        if want is None:
            try:
                want = dict.fromkeys(_databases(os.path.join(savedata.builds_dir(ctx), "profiles", m[0].strip(), "enc")))
            except OSError:
                want = {}
    except OSError as e:
        return "it cannot be read (%s)" % (e.strerror or e)
    lost = sorted(n for n, size in want.items() if n not in have or size not in (None, have[n]))
    if lost and "databases" not in info and lost[-1] != max(want):
        return None
    return "%d of its databases are missing or cut off, for example %s" % (len(lost), lost[0]) if lost else None


def backups(ctx, line, name):
    ""
    folder(ctx, line, name)
    out = []
    for f in reversed(subfolders(os.path.join(line_dir(ctx, line), "_backups", name))):
        if not f.endswith(PART):
            i = _info(f)
            out.append({"Name": os.path.basename(f), "Folder": f, "Automatic": bool(i.get("automatic")), "Damaged": _damaged(ctx, f, i)})
    return out


def usable(ctx, line, name):
    return [b for b in backups(ctx, line, name) if not b["Damaged"]]


def _old(ctx, line, name, automatic, keep):
    ""
    return [b for b in usable(ctx, line, name) if b["Automatic"] is automatic and STAMP.fullmatch(b["Name"])][keep:]


def _drop_build(ctx, was, log):
    ""

    build = was[0].strip() if was else ""
    d = os.path.join(savedata.builds_dir(ctx), "profiles", build)
    if not re.fullmatch(r"save-[A-Za-z0-9_-]+", build) or not os.path.isdir(d):
        return
    try:
        for line in subfolders(ctx.player.saves_dir):
            if os.path.basename(line).startswith("_"):
                continue
            for f in subfolders(line) + [b for s in subfolders(os.path.join(line, "_backups")) for b in subfolders(s)]:
                try:
                    lines = read_text(os.path.join(f, savedata.MARKER)).splitlines()
                except FileNotFoundError:
                    continue
                if lines and same_text(lines[0].strip(), build):
                    return
        files.delete_folder(d)
        log("its build is removed too: %s" % build)
    except (ActionError, OSError, ValueError) as e:
        log("note: the build %s stays: %s" % (build, e))


def backup(ctx, line, name, log, spare=None, automatic=False):
    ""
    f = folder(ctx, line, name)
    if not is_save(f):
        return no("no save named %s" % name)
    if procs.game_running():
        return no(GAME_RUNS)
    top = os.path.join(line_dir(ctx, line), "_backups", name)
    for p in subfolders(top):
        if p.endswith(PART) and not files.has_links(p):
            files.delete_folder(p)
    stamp = time.strftime("%Y%m%d_%H%M%S")

    taken = [int(n[len(stamp) + 1:] or 0) for n in map(os.path.basename, subfolders(top)) if re.fullmatch(stamp + r"(_\d+)?", n)]
    dest = os.path.join(top, stamp + ("_%03d" % (max(taken) + 1) if taken else ""))
    part = dest + PART
    files.copy_folder(f, part, leave=(INFO,))
    try:
        with open(os.path.join(part, INFO), "w", encoding="utf-8", newline="\n") as out:
            json.dump({"automatic": automatic, "databases": _databases(part)}, out, indent=1)
        files.rename(part, dest)
    except OSError as e:
        shutil.rmtree(part, ignore_errors=True)
        raise ActionError("the backup could not be finished: %s" % (e.strerror or e)) from e
    log("backup of %s: %s" % (name, dest))
    for b in _old(ctx, line, name, automatic, KEEP_AUTO if automatic else KEEP):
        if b["Folder"] not in (dest, spare) and not files.has_links(b["Folder"]):
            was = savedata.marker(b["Folder"])
            files.delete_folder(b["Folder"])
            log("old backup removed: %s" % b["Name"])
            _drop_build(ctx, was, log)
    return {"Ok": True, "Message": "backed up", "Backup": dest}


def restore(ctx, line, name, which, log):
    ""

    f = folder(ctx, line, name)
    b = next((b for b in backups(ctx, line, name) if same_text(b["Name"], which)), None)
    if not b:
        return no("no backup %s of %s" % (which, name))
    if b["Damaged"]:
        return no("the backup %s cannot be used: %s. Nothing was changed." % (b["Name"], b["Damaged"]))
    if procs.game_running():
        return no(GAME_RUNS)
    if os.path.lexists(f) and files.has_links(f):
        return no("%s holds links: not touched" % f)
    new, old = f + ".new", f + ".replaced"
    if os.path.lexists(old):
        if not os.path.lexists(f):
            files.rename(old, f)
        elif is_save(old) and is_save(f):
            files.delete_folder(old)
        else:
            _put_aside(old, f, log)
    if os.path.lexists(new):
        files.delete_folder(new)
    files.copy_folder(b["Folder"], new, leave=(INFO,))
    before = None
    if is_save(f):
        try:
            before = backup(ctx, line, name, log, spare=b["Folder"], automatic=True)
            if not before["Ok"]:
                files.delete_folder(new)
                return before
        except (ActionError, OSError):
            files.delete_folder(new)
            raise
    elif os.path.lexists(f):
        _put_aside(f, f, log)
    had = os.path.lexists(f)
    if had:
        files.rename(f, old)
    try:
        files.rename(new, f)
    except OSError:
        if had:
            files.rename(old, f)
        raise
    if had:
        files.delete_folder(old)
    log("%s restored from %s" % (name, b["Name"]))
    return {"Ok": True, "Message": "restored", "Before": before["Backup"] if before else None}


def delete(ctx, line, name, log):
    ""
    f = folder(ctx, line, name)
    if not is_save(f):
        return no("no save named %s" % name)
    if procs.game_running():
        return no(GAME_RUNS)
    if files.has_links(f):
        return no("%s holds links: not deleting it" % f)
    was = savedata.marker(f)
    files.delete_folder(f)
    if same_text(chosen(ctx, line), name):
        choose(ctx, line, None)
    log("save %s deleted (its backups are kept)" % name)
    _drop_build(ctx, was, log)
    return {"Ok": True, "Message": "deleted"}

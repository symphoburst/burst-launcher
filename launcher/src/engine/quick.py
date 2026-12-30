""
import re

from . import game, intake, packinstall, packs, procs, pyenv, saves, setup, updateinstall
from .base import ActionError, same_text
from .lines import line_status


class _Stop(Exception):
    ""


def install(ctx, log):
    ""


    try:
        _install(ctx, lambda step, m: log("[%s] %s" % (step, m)))
    except _Stop as e:
        step, message = e.args
        log("[%s] STOPPED: %s" % (step, message))
        log("Quick Install stopped. Fix this (or make the choice yourself on this page), then press Quick Install again.")
        return {"Ok": False, "Step": step, "Message": message}
    log("Quick Install done: everything is set up. Play page: choose the language and press PLAY.")
    return {"Ok": True, "Step": "done", "Message": "done"}


def _install(ctx, say):
    def do(step, action, *args, only=None):
        ""
        r = action(ctx, *args, lambda m: say(step, m) if not only or re.match(only, m, re.I) else None)
        if not r["Ok"]:
            raise _Stop(step, r["Message"])
    if procs.game_running():
        raise _Stop("start", saves.GAME_RUNS)
    if ctx.missing_modules():
        say("0 modules", "not here yet: %s" % ", ".join(ctx.missing_modules()))
        try:
            r = updateinstall.install(ctx, lambda m: say("0 modules", m))
        except ActionError as e:
            raise _Stop("0 modules", str(e)) from e
        if ctx.missing_modules():
            raise _Stop("0 modules", r.get("Message") or "the update page does not have: %s" % ", ".join(ctx.missing_modules()))
    if ctx.mode == "kit":
        ps = pyenv.python_state(ctx)
        if ps["Ready"] and not ps["Outdated"]:
            say("0 Python", "ready (%s)" % ps["Version"])
        else:
            do("0 Python", pyenv.install)
    _folders(ctx, say)

    editions = ctx.editions()
    if any(line_status(ctx, e)["state"] != "ready" for e in editions):
        do("5 setup", setup.install)
    else:
        say("5 setup", "already set up")
    unchosen = []
    for e in editions:
        there = saves.profiles(ctx, e)
        if there:
            if not saves.chosen_folder(ctx, e) and len(there) == 1:
                saves.choose(ctx, e, there[0]["Name"])
                say("save", "%s: '%s' chosen, the only save there is" % (e.edition, there[0]["Name"]))
            elif not saves.chosen_folder(ctx, e):
                unchosen.append(e.edition)
            else:
                say("save", "%s already has saves (chosen: %s)" % (e.edition, saves.chosen(ctx, e)))
            continue
        kinds = saves.kinds(ctx, e)
        k = next((k for id in e.quick_saves for k in kinds if k["Id"] == id and not k["Why"]), None)
        if not k:
            raise _Stop("save", "no save can be made for %s: %s" % (e.edition, next((k["Why"] for k in kinds if k["Why"]), "")))
        say("save", "%s: making '%s' (%s; about a minute)..." % (e.edition, k["Name"], k["Title"]))
        if k["Unlock"] == "always":
            say("save", "WARNING: %s" % saves.UNLOCK_WARNING)
        do("save", saves.add, e, k["Id"], k["Name"], only="REFUSED|installed|importing")
        if not saves.chosen(ctx, e):
            saves.choose(ctx, e, k["Name"])
        say("save", "%s: '%s' made and chosen (more on the Saves page)" % (e.edition, k["Name"]))

    found, used = packs.all_packs(ctx), packs.pack_in_use(ctx)
    ready = next((p for p in found if p["Installed"]), None)
    if used:
        say("language", "%s installed and used" % used["Key"])
    elif not found:
        say("language", "no language pack in the kit: the game runs in Japanese")
    elif ready:
        do("language", packinstall.use, ready["Key"])
    else:
        say("language", "installing %s from your own files (about 20 seconds)..." % found[0]["Key"])
        do("language", packinstall.install, found[0]["Key"], only="REFUSED|xdu|.* installed")
    if unchosen:
        raise _Stop("save", "%s has several saves and none is chosen. Saves page: select the one to play and press Choose." % ", ".join(unchosen))


def _folders(ctx, say):
    ""
    def place(kind):
        return intake.default_place(ctx, kind)

    def with_save(r):
        return " (with a save)" if r["HasSave"] else ""

    gone = intake.gone(ctx)

    def lost(step, kind):
        if kind in gone:
            raise _Stop(step, "not found any more: %s. Reconnect the drive, or choose the folder again in %s." % ("; ".join(gone[kind]), step[0]))

    def chosen(step, kind):
        if ctx.player.get(kind):
            lost(step, kind)
            say(step, "already chosen: %s" % ctx.player.folder(kind))
            return True
        return False
    step = "1 client"
    if not chosen(step, "client"):
        f = intake.find_client(ctx)
        if not f:
            raise _Stop(step, "no DMM client found. Put your DMM client folder (the one with DMM_Symphogear.exe) into %s, or choose it in 1." % place("client"))
        say(step, "found %s; checking it against the original 8.4.0 client..." % f)
        r = intake.choose(ctx, "client", f)
        if not r["Accepted"]:
            raise _Stop(step, "%s is not the original 8.4.0 client: %s" % (f, r["Message"]))
        say(step, "ok: %s" % r["Verdict"])
    step = "2 assets"
    if ctx.player.asset_folders:
        if len(gone.get("assets", [])) == len(ctx.player.asset_folders):
            lost(step, "assets")
        say(step, "already chosen: %s" % "; ".join(ctx.player.asset_folders))
    else:
        a = intake.find_assets(ctx)
        if not a:
            raise _Stop(step, "no asset folder found. Put your asset folder (resource.sgxd-kingpawn.jp) into %s, or choose it in 2." % place("assets"))
        r = intake.choose(ctx, "assets", a[0])
        if not r["Accepted"]:
            raise _Stop(step, r["Message"])
        if len(a) > 1:
            ctx.player.set("assetsExtra", a[1:])
        say(step, "ok: %s" % "; ".join(a))
    step = "3 DMM data"
    if not chosen(step, "dmmdata"):
        d = intake.find_dmmdata(ctx)
        if not d:
            raise _Stop(step, "no DMM database folder found. Copy your AppData\\LocalLow\\PokelaboInc\\DMM_Symphogear folder into %s, or choose it in 3." % place("dmmdata"))
        r = intake.choose(ctx, "dmmdata", d)
        if not r["Accepted"]:
            raise _Stop(step, "%s: %s" % (d, r["Message"]))
        say(step, "ok: %s%s" % (d, with_save(r)))
    step = "4 Android data"
    if not chosen(step, "v9data"):
        v = intake.find_v9data(ctx)
        r = intake.choose(ctx, "v9data", v) if v else None
        if r and r["Accepted"]:
            say(step, "ok: %s%s" % (v, with_save(r)))
        else:
            say(step, "not found (optional: put it into %s to add the 9.0 rows and the Android save)" % place("v9data"))


def start(ctx, log):
    ""
    try:
        setup.follow_move(ctx, log)
    except (ActionError, OSError) as e:
        log("the kit was moved: %s" % e)
    last = ctx.player.get("lastStart")
    if not last:
        return saves.no("no start yet: start the game once from the launcher (Play page), the quick start then repeats it")
    copy = next((c for c in ctx.copies if same_text(c.id, last.get("copy"))), None)
    if not copy:
        return saves.no("the last edition (%s) is not in this kit: start once from the launcher" % last.get("copy"))
    language = last.get("language") if last.get("language") in game.CULTURES else "EN"
    log("quick start: %s, %s" % (copy.name, language))
    return game.start(ctx, copy, language, log)

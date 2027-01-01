""




import json
import os
import subprocess
import time
import winreg

from . import alone, custom, dialogue, intake, options, packs, procs, savedata, saves, setup
from .base import ActionError, read_json
from .lines import line_status
from .options import CULTURES
from .status import app_info

GAME = "DMM_Symphogear.exe"
WINDOW_WAIT = {True: 240, False: 60}



def _state_path(ctx):
    return os.path.join(ctx.log_dir, "state.json")


def _new_state(copy=None):
    s = {"copy": copy, "game": None}
    return s


def _load(ctx):
    s = _new_state()
    try:
        s.update(read_json(_state_path(ctx)))
    except (OSError, ValueError, TypeError):
        pass
    return s


def _save(ctx, s):
    os.makedirs(ctx.log_dir, exist_ok=True)
    p = _state_path(ctx)
    with open(p + ".tmp", "w", encoding="ascii") as f:
        json.dump(s, f, indent=4)
    os.replace(p + ".tmp", p)




def state(ctx, log):
    ""
    s = _load(ctx)
    ours = procs.is_ours(s["game"], GAME)
    foreign = [{"Id": p, "Path": procs.path_of(p)} for p in procs.pids(GAME) if not (ours and p == s["game"]["pid"])]
    r = {"Copy": s["copy"], "GameOurs": ours, "Foreign": foreign, "Notes": [], "Busy": ours or bool(foreign), "Stoppable": ours}
    return r


def wait_until_closed(ctx, log):
    ""
    s, seen = _load(ctx), []
    while procs.is_ours(s["game"], GAME):
        time.sleep(1)
    state(ctx, lambda m: (seen.append(m), log(m)))
    if not seen:
        log("the game was closed")


def stop(ctx, log):
    ""
    s, done = _load(ctx), []

    def note(m):
        done.append(m)
        log(m)
    if procs.stop(s["game"], GAME, close_first=True):
        note("game PID %d stopped" % s["game"]["pid"])
    _save(ctx, _new_state())
    return {"Ok": True, "Steps": done}



def _registry_language(ctx, copy, language):
    ""
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Software\\%s\\%s" % app_info(ctx, copy)) as k:
        winreg.SetValueEx(k, "current_culture_h4082352479", 0, winreg.REG_BINARY, CULTURES[language].encode() + b"\0")



def _wait_for_window(ctx, child, seconds):
    ""
    end = time.monotonic() + seconds
    while time.monotonic() < end and child.poll() is None and not ctx.closing:
        w = procs.main_window(child.pid)
        if w:
            return procs.bring_to_front(w)
        time.sleep(0.5)
    return None


def start(ctx, copy, language, log):
    ""
    try:
        with alone.kit(ctx) as kit, alone.start() as one:
            return _start(ctx, copy, language, log, lambda: (one.release(), kit.release()))
    except alone.Busy as e:
        log("REFUSED: %s" % e)
        return {"Ok": False, "Message": str(e), "Steps": ["REFUSED: %s" % e]}


def _start(ctx, copy, language, log, started):
    ""
    steps = []

    def note(m):
        steps.append(m)
        log(m)

    def refuse(m):
        note("REFUSED: %s" % m)
        return {"Ok": False, "Message": m, "Steps": steps}
    exe = ctx.exe(copy)
    if copy.in_place and not ctx.player.folder("client"):
        return refuse("no client chosen (Setup page, step 1)")
    if not os.path.exists(exe):
        return refuse("client missing: %s%s" % (exe, ". Reconnect the drive, or choose it again (Setup page, step 1)" if copy.in_place else ""))
    running = procs.pids(GAME)
    if running:
        return refuse("a game is already running (%s, PID %d); close it first: only one game can run at a time" % (procs.path_of(running[0]) or "?", running[0]))
    save = english = None
    if copy.in_place:
        ls = line_status(ctx, copy)
        if ls["state"] != "ready":
            return refuse("%s: %s. Set up PROJECT BURST first (Setup page, 5)." % (copy.edition, ls["state"]))
        lost = intake.gone(ctx).get("assets", [])
        if len(lost) == len(ctx.player.asset_folders):
            return refuse("%s (Setup page, step 2)" % ("asset folder not found: %s. Reconnect the drive, or choose it again" % "; ".join(lost) if lost else "no asset folder chosen"))
        for f in lost:
            note("WARNING: asset folder not found: %s. What is only in it will be missing in the game." % f)
        save = saves.chosen_folder(ctx, copy)
        if not save:
            return refuse("%s: no save chosen. Add or choose one in the Saves page." % copy.edition)
        saves.update_builds(ctx, copy, note)
        pack = packs.pack_in_use(ctx)
        english = pack["Installed"] if pack else None
        if language == "EN" and not english:
            return refuse("English needs an installed language pack: install one in the Language page")
    if copy.in_place:
        options.save_language(save, language)
        note("save: %s; language set in its prefs.json: %s" % (save, language))
        if pack:
            for t in pack["Notes"] if english and language == "EN" else []:
                note("note: language pack %s: %s" % (pack["Key"], t))
            problem = packs.update_save_texts(ctx, pack, save, note)
            if problem:
                note("WARNING: %s; quest and help titles stay Japanese" % problem)
        try:
            if setup.is_stale(ctx, copy):
                setup.renew(ctx, copy, note)
                ls = line_status(ctx, copy)
        except (ActionError, OSError, ValueError) as e:
            return refuse("%s: its BepInEx could not be renewed: %s" % (copy.edition, e))
        updated = setup.update_plugin(copy)
        if updated:
            note(updated)
        setup.update_settings(ctx, copy, english)
        note("line settings written: assets %s, English %s" % ("; ".join(ctx.player.asset_folders), english or "(no pack)"))
        if dialogue.supported(copy):
            dialogue.warn(ctx, note)
    else:
        _registry_language(ctx, copy, language)
        note("language set: %s" % language)
    try:
        switches = custom.prepare(ctx, copy, note)
    except (ActionError, OSError) as e:
        return refuse("a custom module could not be made ready (Modules page: switch it off or add it again): %s" % e)
    switches["SGXD_CHAPTER_CREDITS"] = str(int(bool(ctx.player.setting("chapterCredits"))))
    switches["SGXD_TAP_SPARKLES"] = str(int(bool(ctx.player.setting("tapSparkles"))))
    switches["SGXD_RADIO"] = str(int(bool(ctx.player.setting("radio"))))
    os.makedirs(ctx.log_dir, exist_ok=True)
    s = _new_state(copy.id)
    if ctx.closing:
        stop(ctx, note)
        return refuse("the launcher is closing")
    note("starting the game...")
    window = options.window_arguments(ctx)
    argv, env = [exe, "/viewer_id=1000001", "/onetime_token=offline"] + window, {}
    if copy.in_place:
        d = copy.root
        argv += ["--doorstop-enabled", "true", "--doorstop-target-assembly", os.path.join(d, "BepInEx", "core", "BepInEx.Unity.IL2CPP.dll"),
                 "--doorstop-clr-runtime-coreclr-path", os.path.join(d, "dotnet", "coreclr.dll"), "--doorstop-clr-corlib-dir", os.path.join(d, "dotnet"),
                 "-logFile", os.path.join(ctx.log_dir, "game_%s.log" % copy.line)]
        env = {"SGXD_EXTRACTED": os.path.join(d, "data"), "DOORSTOP_DISABLE": None, "SGXD_ASSET_FOLDERS": None, "SGXD_LANG_EN": None,
               "SGXD_SAVE_DIR": save, "SGXD_SAVE_BUILDS": savedata.builds_dir(ctx)}
        if ls["first_start"]:
            note("first start of %s: BepInEx prepares its files (about a minute, internet once)" % copy.edition)
    env.update(switches)
    word = {"1": "on", "0": "off"}
    note("settings: subtitles %s, radio screen %s" % (word[switches["SGXD_SUBTITLES"]], word[switches["SGXD_RADIO"]]))
    if window:
        note("window: %s" % " ".join(window))
    try:
        child = subprocess.Popen(argv, cwd=ctx.client_dir(copy), env=procs.changed_env(ctx, env))
    except OSError as e:
        stop(ctx, note)
        return refuse("the game could not be started: %s" % e)
    s["game"] = procs.record(child)
    _save(ctx, s)
    started()
    front = _wait_for_window(ctx, child, WINDOW_WAIT[copy.in_place])
    code = child.poll()
    if front is None and code is not None and not procs.pids(GAME):
        stop(ctx, note)
        r = refuse("The game closed right after starting (exit code %s)." % (code if 0 <= code < 65536 else "0x%08X" % (code & 0xFFFFFFFF))
                   + (" See logs\\game_%s.log." % copy.line if copy.in_place else ""))
        return dict(r, Logs=ctx.log_dir)
    note("game PID %d; %s" % (child.pid, "no window yet" if front is None else "window brought to the front: %s" % front))
    ctx.player.set("lastStart", {"copy": copy.id, "language": language, "at": time.strftime("%Y-%m-%dT%H:%M:%S")})
    return {"Ok": True, "Message": "started" if front is not None else "started, but no window yet", "Steps": steps, "GamePid": child.pid}

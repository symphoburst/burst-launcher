""
import os

from . import alone, custom, dialogue, editor, fonts, game, icon, intake, lines, options, ownupdate, packinstall, packmake, packs, procs, pyenv, quick, saves, setup, shortcuts, status, update, updateinstall
from .base import ActionError, read_text, same_text
from .player import SETTING_DEFAULTS, SWITCHES


def config_info(ctx, args, log):
    return {"mode": ctx.mode, "archive": ctx.archive, "home": ctx.home, "playerConfig": ctx.player.path,
            "editions": [{"id": c.id, "name": c.name, "edition": c.edition, "line": c.line, "root": c.root} for c in ctx.editions()]}


def play_overview(ctx, args, log):
    ""
    copies = []
    for c in ctx.play_list():
        on = c.in_place
        copies.append({"id": c.id, "name": c.name, "edition": c.edition, "line": c.line, "inPlace": on, "dev": not on,
                       "lineState": lines.line_status(ctx, c)["state"] if on else None,
                       "save": saves.chosen(ctx, c) if on else None,
                       "saveFolderOk": bool(on and saves.chosen_folder(ctx, c))})
    pc = ctx.player.all()
    return {"mode": ctx.mode, "copies": copies,
            "gone": intake.gone(ctx), "player": {k: pc.get(k) for k in ("client", "assets", "assetsExtra", "dmmdata", "v9data")},
            "pack": {"name": packs.in_use(ctx), "folderOk": bool(packs.folder_in_use(ctx))},
            "python": pyenv.python_state(ctx) if ctx.mode == "kit" else None,
            "missing": ctx.missing_modules(), "last": pc.get("lastStart")}


def settings_get(ctx, args, log):
    name = args.get("name")
    return {"name": name, "value": dialogue.read(ctx)[name] if name in dialogue.KEYS else ctx.player.setting(name)}


def settings_set(ctx, args, log):
    name, value = args.get("name"), args.get("value")
    if name in dialogue.KEYS:

        with alone.kit(ctx):
            dialogue.change(ctx, name, value)
            return settings_get(ctx, args, log)
    if name not in SETTING_DEFAULTS:
        raise ActionError("bad setting name '%s'" % name)
    if name in SWITCHES:
        if not isinstance(value, bool):
            raise ActionError("the setting '%s' is on or off" % name)
    elif not options.window_setting_ok(name, value):
        raise ActionError("the setting '%s' cannot be '%s'" % (name, value))
    ctx.player.set_setting(name, value)
    return settings_get(ctx, args, log)


def settings_all(ctx, args, log):
    ""
    r = dict({k: ctx.player.setting(k) for k in SETTING_DEFAULTS}, **dialogue.read(ctx), dialogue=dialogue.state(ctx))
    usable = fonts.game_fonts()
    for k in ("storyFont", "battleFont"):
        r[k] = fonts.find(r[k], usable) or r[k]
    previews = {k: {"windows": usable[k]["windows"], "japanese": usable[k]["japanese"]}
                for k in sorted(usable, key=str.casefold)}
    return dict(r, mixedSample=fonts.MIXED_SAMPLE, fonts=previews, sizes=options.sizes(), game=options.overview(ctx))


def options_set(ctx, args, log):
    return options.change(ctx, _edition(ctx, args), args.get("id"), args.get("value"))


def about_info(ctx, args, log):
    def first(*names):
        for n in names:
            f = os.path.join(ctx.home, n)
            if os.path.exists(f):
                return read_text(f)
        return None
    kit = ctx.kit or {}
    return {"mode": ctx.mode, "home": ctx.home, "playerConfig": ctx.player.path, "saves": ctx.player.saves_dir,
            "packs": ctx.player.packs_dir, "version": ownupdate.version(ctx) or None, "kitEdition": kit.get("edition"),
            "licence": first("LICENSE.txt", "LICENSE"), "notices": first("NOTICES.txt")}


def setup_overview(ctx, args, log):
    ""
    kinds = []
    for k in intake.KINDS:
        saved = ctx.player.get(k)
        kinds.append({"kind": k, "saved": saved, "found": None if saved else intake.find(ctx, k)})
    extra = ctx.player.get("assetsExtra") or []
    return {"mode": ctx.mode, "kinds": kinds, "gone": intake.gone(ctx), "assetsExtra": len(extra) if isinstance(extra, list) else 1, "missing": ctx.missing_modules(),
            "python": pyenv.python_state(ctx) if ctx.mode == "kit" else None,
            "editions": [{"id": c.id, "name": c.name, "edition": c.edition, "state": lines.line_status(ctx, c)["state"]} for c in ctx.editions()]}


def intake_clear(ctx, args, log):
    intake.clear(ctx, args.get("kind"))
    return {"Ok": True}


def _edition(ctx, args):
    e = args.get("edition")
    for c in ctx.editions():
        if same_text(c.id, e) or same_text(c.edition, e):
            return c
    raise ActionError("unknown edition '%s'" % (e or ""))


def saves_overview(ctx, args, log):
    e = _edition(ctx, args)
    return {"edition": e.edition, "dir": saves.line_dir(ctx, e), "warning": saves.UNLOCK_WARNING, "kinds": saves.kinds(ctx, e), "profiles": saves.profiles(ctx, e), "deleted": saves.deleted(ctx, e)}


def saves_add(ctx, args, log):
    return saves.add(ctx, _edition(ctx, args), args.get("kind"), args.get("name"), log, source=args.get("from"),
                     complete=bool(args.get("complete")), player_name=str(args.get("playerName", "Player")))


def saves_choose(ctx, args, log):
    if procs.game_running():
        return saves.no(saves.GAME_RUNS)
    saves.choose(ctx, _edition(ctx, args), args.get("name"))
    return {"Ok": True}


def kit_shortcuts(ctx, args, log):
    shortcuts.update(ctx, log)
    return {"Ok": True}


def run_start(ctx, args, log):
    copy = next((c for c in ctx.play_list() if same_text(c.id, args.get("copy"))), None)
    if not copy:
        raise ActionError("unknown copy '%s'" % (args.get("copy") or ""))
    language = args.get("language") or "EN"
    if language not in game.CULTURES:
        raise ActionError("bad language '%s'" % language)
    return game.start(ctx, copy, language, log)


ACTIONS = {
    "config.info": config_info,
    "player.config": lambda ctx, args, log: ctx.player.all(),
    "play.overview": play_overview,
    "status.report": lambda ctx, args, log: status.report(ctx),
    "python.install": lambda ctx, args, log: pyenv.install(ctx, log),
    "setup.quick": lambda ctx, args, log: quick.install(ctx, log),
    "icon.path": lambda ctx, args, log: {"path": icon.game_icon(ctx)},
    "python.state": lambda ctx, args, log: pyenv.python_state(ctx),
    "settings.get": settings_get,
    "settings.set": settings_set,
    "settings.all": settings_all,
    "options.set": options_set,
    "about.info": about_info,
    "run.state": lambda ctx, args, log: game.state(ctx, log),
    "run.start": run_start,
    "run.stop": lambda ctx, args, log: game.stop(ctx, log),
    "setup.overview": setup_overview,
    "intake.check": lambda ctx, args, log: intake.choose(ctx, args.get("kind"), args.get("path")),
    "intake.clear": intake_clear,
    "setup.install": lambda ctx, args, log: setup.install(ctx, log),
    "setup.uninstall": lambda ctx, args, log: setup.uninstall(ctx, log),
    "kit.shortcuts": kit_shortcuts,
    "saves.kinds": lambda ctx, args, log: saves.kinds(ctx, _edition(ctx, args)),
    "saves.list": lambda ctx, args, log: saves.profiles(ctx, _edition(ctx, args)),
    "saves.overview": saves_overview,
    "saves.builds": lambda ctx, args, log: {"updated": saves.update_builds(ctx, _edition(ctx, args), log)},
    "saves.add": saves_add,
    "saves.copy": lambda ctx, args, log: saves.complete_copy(ctx, _edition(ctx, args), args.get("from"), args.get("name"), log),
    "saves.choose": saves_choose,
    "saves.backup": lambda ctx, args, log: saves.backup(ctx, _edition(ctx, args), args.get("name"), log),
    "saves.backups": lambda ctx, args, log: saves.backups(ctx, _edition(ctx, args), args.get("name")),
    "saves.restore": lambda ctx, args, log: saves.restore(ctx, _edition(ctx, args), args.get("name"), args.get("backup"), log),
    "saves.delete": lambda ctx, args, log: saves.delete(ctx, _edition(ctx, args), args.get("name"), log),
    "custom.overview": lambda ctx, args, log: custom.overview(ctx),
    "custom.add": lambda ctx, args, log: custom.add(ctx, args.get("path"), log),
    "custom.switch": lambda ctx, args, log: custom.switch(ctx, args.get("id"), args.get("on"), log),
    "custom.remove": lambda ctx, args, log: custom.remove(ctx, args.get("id"), log),
    "packs.install": lambda ctx, args, log: packinstall.install(ctx, args.get("key"), log),
    "update.state": lambda ctx, args, log: updateinstall.state(ctx),
    "update.check": lambda ctx, args, log: update.check(ctx, log),
    "update.install": lambda ctx, args, log: updateinstall.install(ctx, log, args.get("add")),
    "update.back": lambda ctx, args, log: updateinstall.back(ctx, log),
    "update.arrived": lambda ctx, args, log: updateinstall.arrived(ctx, log),
    "update.tidy": lambda ctx, args, log: updateinstall.tidy(ctx, log),
    "packs.add": lambda ctx, args, log: packinstall.add(ctx, args.get("path"), log),
    "packs.make": lambda ctx, args, log: packmake.make(ctx, args.get("key"), args.get("id"), args.get("language"), args.get("author"), log),
    "packs.share": lambda ctx, args, log: packmake.share(ctx, args.get("key"), args.get("path"), log),
    "packs.delete": lambda ctx, args, log: packinstall.delete(ctx, args.get("key"), log),
    "packs.use": lambda ctx, args, log: packinstall.use(ctx, args.get("key"), log),
    "packs.remove": lambda ctx, args, log: packinstall.remove(ctx, args.get("key"), log),
    "packs.list": lambda ctx, args, log: packs.all_packs(ctx),
    "packs.edit": lambda ctx, args, log: editor.edit(ctx, args.get("key"), log),
    "packs.overview": lambda ctx, args, log: editor.overview(ctx),
}


def _alone(action):
    def run(ctx, args, log):
        with alone.kit(ctx):
            return action(ctx, args, log)
    return run



for _name in ("python.install", "setup.quick", "setup.install", "setup.uninstall", "saves.builds", "saves.add", "saves.copy", "saves.choose", "saves.backup",
              "saves.restore", "saves.delete", "custom.add", "custom.switch", "custom.remove", "packs.install", "packs.add", "packs.use", "packs.remove",
              "packs.delete", "update.install", "update.back"):
    ACTIONS[_name] = _alone(ACTIONS[_name])

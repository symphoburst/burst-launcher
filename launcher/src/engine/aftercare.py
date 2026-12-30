""

import os

from . import packinstall, packs, pyenv, setup
from .base import ActionError, module_part, read_json, same_text


def built_with(ctx):
    ""
    d = next((c.plugin_module for c in ctx.editions() if c.plugin_module), None)
    return module_part(d, "builder/") if d else None


def _pack(ctx, log, busy):
    ""

    p = packs.pack_in_use(ctx)
    if not p:
        return []
    found = packs.all_packs(ctx)
    own = p["Own"] or p["Key"].lower().endswith("-own") or any(x["Own"] and same_text(x["Id"], p["Id"]) for x in found)
    now = p
    if p["Gone"]:
        now = None if own else next((x for x in found if not x["Own"] and not x["Gone"] and same_text(x["Id"], p["Id"])), None)
    if not now:
        return []
    try:
        was = read_json(os.path.join(now["Installed"], ".complete")).get("builder") if now["Installed"] else None
    except (OSError, ValueError, AttributeError):
        was = None
    new = built_with(ctx)
    other = bool(was and new and was != new)
    if own:
        return ["Your language pack %s was built by an earlier version of the builder. It still works; Install on the Language page builds it again." % p["Key"]] if other else []
    if other or not now["Installed"]:
        busy("building %s from your own files (about 20 seconds) ..." % now["Key"])
        r = packinstall.install(ctx, now["Key"], log)
        if not r["Ok"]:
            return ["The language pack %s could not be built: %s. The game keeps using %s; press Update again, or Install on the Language page." % (now["Key"], r["Message"].rstrip("."), p["Key"])]
    elif now is p:
        return []
    if now is not p:
        packinstall.use(ctx, now["Key"], log)
    return ["The language pack %s was built from your files and is used." % now["Key"] if other or not now["Installed"] else "The language pack %s is used again." % now["Key"]]


def run(ctx, log, busy=lambda text: None):
    ""
    said = []
    for line in ctx.editions():
        try:
            if setup.is_stale(ctx, line):
                busy("renewing BepInEx for %s ..." % line.edition)
                setup.renew(ctx, line, log)
                said.append("%s has a new BepInEx: its next start takes about a minute longer and may need internet once." % line.edition)
        except (ActionError, OSError, ValueError) as e:
            said.append("BepInEx for %s could not be renewed (%s). The next start tries it again." % (line.edition, str(e).rstrip(".")))
    try:
        said += _pack(ctx, log, busy)
    except (ActionError, OSError, ValueError) as e:
        said.append("The language pack could not be looked after: %s" % e)
    for s in said:
        log(s)
    return said


def packages(ctx):
    ""
    st = pyenv.python_state(ctx) if ctx.mode == "kit" else None
    return st["Outdated"] if st and st["Ready"] else []

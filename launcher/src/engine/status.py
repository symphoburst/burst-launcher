""
import os
import re
import shutil
from concurrent.futures import ThreadPoolExecutor

from .base import read_json, read_text, run, subfolders
from .lines import line_status


def manifests(ctx):
    ""
    dirs = list(ctx.module_dirs.values()) if ctx.module_dirs is not None else subfolders(ctx.modules_dir)
    out = {}
    for d in dirs:
        f = os.path.join(d, "module.json")
        if os.path.exists(f):
            m = read_json(f)
            m["dir"] = d
            out[m["id"]] = m
    return out


def module_check(ctx, module, copy=None):
    ""

    def result(lines, ok=True, skipped=False, version=module.get("version")):
        return {"ok": ok, "skipped": skipped, "version": version, "lines": lines, "warns": sum(l.lower().startswith("warn:") for l in lines)}

    cmd = (module.get("commands") or {}).get("check")
    if not cmd:
        return result(["info: no check command"])

    argv = [w.replace("{module}", module["dir"]).replace("{python}", ctx.python) for w in cmd.split()]
    if not shutil.which(argv[0], path=ctx.env.get("PATH")):
        why = "the kit's Python is not set up yet (Setup page, step 0)" if argv[0] == ctx.python else "%s is not there" % argv[0]
        return result(["info: not checked: " + why], skipped=True)
    env = dict(ctx.env, SGXD_PYTHON=ctx.python, **{k: v for k, v in ctx.folders.items() if v})
    if copy:
        env.update(SGXD_COPY=copy.root, SGXD_NATIVE_PORT=copy.root)
    try:
        code, lines = run(argv, env)
    except OSError as e:
        return result(["fail: could not run the check: %s" % e], ok=False)
    lines = [l for l in lines if l.strip()]
    version = module.get("version")
    for l in lines:
        m = re.match(r"version:\s*(.+)$", l, re.I)
        if m:
            version = m.group(1).strip()
    return result(lines, ok=code == 0, version=version)


def _row(kind, name, state, version, detail, checks=()):
    return {"Kind": kind, "Name": name, "State": state, "Version": version, "Detail": detail, "Checks": list(checks)}


def _tool_row(ctx):
    name = "Python (the kit's own, Setup 0)" if ctx.mode == "kit" else "Python (native-port venv)"
    if not os.path.exists(ctx.python):
        return _row("tool", name, "missing", "", ctx.python)
    try:
        version = re.sub(r"^Python ", "", " ".join(run([ctx.python, "--version"], ctx.env)[1]))
    except OSError:
        version = "?"
    return _row("tool", name, "found", version, ctx.python)


def app_info(ctx, copy):
    ""
    try:
        l = read_text(os.path.join(ctx.client_dir(copy), "DMM_Symphogear_Data", "app.info")).splitlines()
    except OSError:
        l = []
    return (l[0].strip(), l[1].strip()) if len(l) >= 2 else ("PokelaboInc", "DMM_Symphogear")


def copy_save_dir(ctx, copy):
    ""
    company, product = app_info(ctx, copy)
    return os.path.join(ctx.env.get("USERPROFILE", ""), "AppData", "LocalLow", company, product)


def _copy_row(ctx, c, mods):
    if c.in_place:
        ls = line_status(ctx, c)
        sha = (((ls["record"] or {}).get("plugin") or {}).get("sha1") or "")[:8]
        return _row("edition", c.name, ls["state"], sha, ls["detail"])
    if not os.path.exists(ctx.exe(c)):
        return _row("copy", c.name, "missing", "", c.root)
    s = copy_save_dir(ctx, c)
    try:
        n = sum(1 for f in os.scandir(s) if f.is_file() and f.name.lower().endswith(".db"))
    except OSError:
        n = 0
    detail = "%s  |  save folder %s: %d .db files" % (c.root, os.path.basename(s), n)
    state, version, checks = "found (not configured)" if c.discovered else "found", "", []
    if c.plugin in mods:
        r = module_check(ctx, mods[c.plugin], c)
        checks, version = r["lines"], r["version"]
        if r["skipped"]:
            state = "found (not checked)"
        elif not r["ok"]:
            state = "problem"
        elif r["warns"]:
            state = "found (warnings)"
    return _row("copy", c.name, state, version, detail, checks)


def _module_row(ctx, m):
    r = module_check(ctx, m)
    state = "not checked" if r["skipped"] else "problem" if not r["ok"] else "ok (warnings)" if r["warns"] else "ok"
    return _row("module", m["id"], state, r["version"], m.get("title"), r["lines"])


def report(ctx):
    mods = manifests(ctx)
    missing = [_row("module", m["id"], "missing", m["version"], "not in " + ctx.module_dirs[m["id"]])
               for m in (ctx.kit.get("modules") or [] if ctx.kit else []) if m["id"] not in mods]
    listed = [m["id"] for m in ctx.kit.get("modules") or []] if ctx.kit else []
    missing += [_row("module", i, "missing", "", "not here yet: get the modules on the Setup page") for i in ctx.missing_modules() if i not in listed]

    listed = [mods[i] for i in sorted(mods) if ctx.mode == "kit" or not i.startswith("plugin-")]
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = [pool.submit(_tool_row, ctx)] + [pool.submit(_copy_row, ctx, c, mods) for c in ctx.copies]
        jobs += [pool.submit(_module_row, ctx, m) for m in listed]
        return missing + [j.result() for j in jobs]

""


import os
import re
import sys
import time

from . import procs
from .base import read_text, run


MODULES = {"pycryptodome": "Crypto"}
TESTED = (3, 15)


def _wanted(ctx):
    ""
    more = [os.path.join(ctx.repo, "data", "line-" + e.line, "python-requirements.txt") for e in ctx.editions()]
    return [os.path.join(ctx.repo, "data", "python-requirements.txt")] + [f for f in more if os.path.exists(f)]


def python_state(ctx):
    ""
    there = os.path.exists(ctx.python)
    version, packages, outdated = "", False, []
    if there:
        out = _ask(ctx, "import sys; print(sys.version.split()[0])")
        version = out[0] if out else ""
        want = _pins(ctx)
        out = _ask(ctx, "import %s; print('ok'); from importlib import metadata as m; have = {d.name.lower(): d.version for d in m.distributions() if d.name}; "
                        "print(*[have.get(n, '-') for n in %r], sep='\\n')" % (", ".join(["sys"] + [MODULES.get(n.lower(), n) for n, _ in want]), [n.lower() for n, _ in want]))
        packages = out[:1] == ["ok"]
        outdated = ["%s %s" % (n, v) for (n, v), have in zip(want, out[1:]) if have != v]
    return {"Venv": there, "Version": version, "Packages": packages, "Outdated": outdated, "Ready": there and packages, "Path": ctx.python}


def _pins(ctx):
    ""
    try:
        return [p for f in _wanted(ctx) for p in re.findall(r"^([A-Za-z0-9._-]+)==([^\s\\;]+)", read_text(f), re.M)]
    except OSError:
        return []


def _ask(ctx, code):
    try:
        return run([ctx.python, "-I", "-c", code], ctx.env, stderr=False)[1]
    except OSError:
        return []


def find_python(ctx, minimum):
    ""

    found = []
    try:
        for l in run(["py.exe", "-0p"], ctx.env, stderr=False)[1]:
            m = re.search(r"([A-Za-z]:\\.*python\.exe)\s*$", l, re.I)
            if m:
                found.append(m.group(1))
    except OSError:
        pass
    for d in ctx.env.get("PATH", "").split(os.pathsep):
        if d.strip() and "\\windowsapps" not in d.lower():
            found.append(os.path.join(d.strip().strip('"'), "python.exe"))
    found.append(os.path.join(sys.base_prefix, "python.exe"))
    best, seen = None, set()
    for p in found:
        if p.lower() in seen or not os.path.exists(p):
            continue
        seen.add(p.lower())
        try:
            out = run([p, "-I", "-c", "import sys, struct; print('%d.%d.%d %d' % (sys.version_info[:3] + (struct.calcsize('P') * 8,)))"], ctx.env, stderr=False)[1]
        except OSError:
            continue
        m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+) 64", out[-1].strip()) if out else None
        v = tuple(map(int, m.groups())) if m else None
        if v and v >= minimum and (not best or (v[:2] <= TESTED, v) > (best[1][:2] <= TESTED, best[1])):
            best = (p, v)
    return best


def install(ctx, log):
    ""

    def refuse(message):
        log("REFUSED: %s" % message)
        return {"Ok": False, "Message": message}
    if ctx.mode != "kit":
        return refuse("dev mode uses native-port's venv (%s)" % ctx.python)
    wanted = _wanted(ctx)
    if not os.path.exists(wanted[0]):
        return refuse("missing %s" % wanted[0])
    venv = os.path.dirname(os.path.dirname(ctx.python))
    there = os.path.exists(ctx.python)
    if there and _ask(ctx, "import pip; print('ok')") == ["ok"]:
        log("the kit's Python is there: %s" % ctx.python)
    else:
        least = str((ctx.kit.get("python") or {}).get("min") or "3.12")
        base = find_python(ctx, tuple(map(int, least.split("."))))
        if not base:
            return refuse("no Python %s or later (64-bit) found: install it from python.org, then press this again" % least)
        if there:
            log("the kit's Python does not work any more: it is made anew")
        log("making the kit's Python from %s (%s) in %s ..." % (base[0], ".".join(map(str, base[1])), venv))
        code, out = procs.stream(ctx, [base[0], "-I", "-m", "venv"] + (["--clear"] if there else []) + [venv], {}, lambda line: None)
        if code or not os.path.exists(ctx.python):
            return refuse("venv not made: %s" % " ".join(out[-2:]))
    log("installing the Python packages the modules need (pinned, internet once)...")

    def progress(line):
        if re.match("Collecting|Successfully|Requirement already|ERROR", line, re.I):
            log("  " + line)
    code, _ = procs.stream(ctx, [ctx.python, "-I", "-m", "pip", "install", "--disable-pip-version-check", "--require-hashes", "--only-binary=:all:", "--no-deps"] + [a for f in wanted for a in ("-r", f)],
                           {"PIP_CONFIG_FILE": "nul", "PIP_NO_INPUT": "1"}, progress)
    st = python_state(ctx)
    if code or not st["Ready"] or st["Outdated"]:
        return refuse("the packages are not installed (pip exit %d)" % code)
    ctx.player.set("python", {"venv": venv, "version": st["Version"], "installed": time.strftime("%Y-%m-%dT%H:%M:%S")})
    log("the kit's Python is ready: %s, %s" % (st["Version"], " and ".join(n for n, _ in _pins(ctx))))
    return {"Ok": True, "Message": "ready"}

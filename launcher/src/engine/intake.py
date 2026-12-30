""

import os
import re
import time

from .base import ActionError, file_sha1, read_json, subfolders
from .config import GAME_EXE

KINDS = ("client", "assets", "dmmdata", "v9data")
OPTIONAL = ("dmmdata", "v9data")
DMM_DATA = os.path.join("AppData", "LocalLow", "PokelaboInc", "DMM_Symphogear")

PROGRAM_FILES = re.compile(r"(DMM_Symphogear\.exe|UnityCrashHandler64\.exe|UnityPlayer\.dll|GameAssembly\.dll|WinPixEventRuntime\.dll"
                           r"|uninstall\.bat|DMM_Symphogear_Data/Plugins/.*)", re.I)


def _first(path, rels, test):
    ""
    for rel in rels:
        d = os.path.join(path, rel) if rel else path
        if test(d):
            return os.path.abspath(d)
    return None


def _has(folder, *rel):
    return os.path.exists(os.path.join(folder, *rel))


def sqlite_header(file):
    ""
    try:
        with open(file, "rb") as f:
            return f.read(15) == b"SQLite format 3"
    except OSError:
        return False



def resolve_client(path):
    return _first(path, ("", "DMM_Symphogear", r"DMM\DMM_Symphogear"), lambda d: _has(d, GAME_EXE))


def resolve_assets(path):
    subs = (r"Standalone\Asset", r"Standalone\Bundle", r"Standalone\Sound", r"Common\Asset", r"Android\Asset")
    return _first(path, ("", "resource.sgxd-kingpawn.jp", r"cdn\resource.sgxd-kingpawn.jp", r"jp.co.pokelabo.sgxd\files", "files", "assets"),
                  lambda d: any(_has(d, s) for s in subs))


def resolve_dmmdata(path):
    return _first(path, ("", "DMM_Symphogear", r"PokelaboInc\DMM_Symphogear", r"LocalLow\PokelaboInc\DMM_Symphogear", DMM_DATA),
                  lambda d: _has(d, "CardMst.db") and _has(d, "QuestMst.db"))


def resolve_v9data(path):
    return _first(path, ("", "files", r"jp.co.pokelabo.sgxd\files", r"data\jp.co.pokelabo.sgxd\files", r"Android\data\jp.co.pokelabo.sgxd\files"),
                  lambda d: sqlite_header(os.path.join(d, "CardMst.db")))



def _check_client(ctx, path, res):
    d = resolve_client(path)
    if not d:
        return "This is not a DMM client folder: DMM_Symphogear.exe was not found in it (choose the folder that contains DMM_Symphogear.exe)."
    res["Folder"] = d
    ref = read_json(os.path.join(ctx.repo, "data", "client_8.4.0.sha1.json"))
    targets = ref["patchTargets"]
    differs, missing, patched = [], [], []
    for rel, want in ref["sha1"].items():
        f = os.path.join(d, *rel.split("/"))
        if not os.path.exists(f):
            missing.append(rel)
        elif file_sha1(f) != want:

            kept = rel in targets and os.path.exists(f + ".orig") and file_sha1(f + ".orig") == want
            (patched if kept else differs).append(rel)

    for rel, size in ref["sizes"].items():
        if rel in ref["sha1"]:
            continue
        f = os.path.join(d, *rel.split("/"))
        if not os.path.exists(f):
            if len(missing) < 40:
                missing.append(rel)
        elif os.path.getsize(f) != int(size):
            differs.append(rel)
    bep = _has(d, "winhttp.dll") and _has(d, "BepInEx", "core")

    ours = []
    if bep and _has(d, "BepInEx", "plugins", "SgxdOffline.dll"):
        ours = [n for n in differs if not PROGRAM_FILES.fullmatch(n) and n not in targets]
        differs = [n for n in differs if n not in ours]
    res.update(Mismatch=differs, Missing=missing, Patched=patched, BepInEx=bep)
    n = len(ref["sha1"])
    details = res["Details"]
    details.append("checked %d files by SHA-1 and %d by size against the original 8.4.0 client" % (n, len(ref["sizes"]) - n))
    if differs or missing:
        res["Verdict"] = "unknown"
        details.append("differs: " + "; ".join(differs[:8] + [m + " (missing)" for m in missing[:8]])
                       + ("; ... %d changed, %d missing in all" % (len(differs), len(missing)) if len(differs) + len(missing) > 16 else ""))
        return ("Not accepted: this is not the original DMM 8.4.0 client. %d file(s) differ and %d are missing (first: %s). Use the unmodified 8.4.0 DMM client folder."
                % (len(differs), len(missing), ", ".join((differs + missing)[:3])))
    if patched or bep:
        res["Verdict"] = "patched"
        details.append("patched by BURST: %d patched file(s) (%s), originals kept as .orig; BepInEx present: %s"
                       % (len(patched), ", ".join(p.split("/")[-1] for p in patched), bep))
        if ours:
            details.append("%d data file(s) modified by BURST (baked UI / product rename), e.g. %s" % (len(ours), "; ".join(ours[:3])))
        return ("Not accepted: this client already carries BepInEx or older patches (%d patched file(s), BepInEx in the client: %s). Use the unmodified 8.4.0 client folder: "
                "the launcher only adds winhttp.dll to it and keeps everything else in its own folder. (Patched files have their original next to them as .orig.)" % (len(patched), bep))
    res["Verdict"] = "original"
    return "Original 8.4.0 DMM client."


def _count(folder, seconds):
    ""
    end, n, size, complete, todo = time.monotonic() + seconds, 0, 0, True, [folder]
    while todo:
        try:
            with os.scandir(todo.pop()) as it:
                for e in it:
                    try:
                        if e.is_dir():
                            todo.append(e.path)
                            continue
                        n += 1
                        size += e.stat().st_size
                    except OSError:
                        complete = False
                    if time.monotonic() > end:
                        return n, size, False
        except OSError:
            complete = False
    return n, size, complete


def _check_assets(ctx, path, res):
    ""
    d = resolve_assets(path)
    if not d:
        return (r"This does not look like the game's asset folder: none of Standalone\Asset, Standalone\Bundle, Standalone\Sound, Common\Asset was found in it "
                "(choose the folder named resource.sgxd-kingpawn.jp, or its parent).")
    if ";" in d:
        return "The path of this folder has a semicolon (;) in it, which the game's settings use between folders: rename the folder, then choose it again."
    t0 = time.monotonic()
    n, size, complete = _count(d, 4)
    res.update(Folder=d, Verdict="assets", Files=n, Bytes=size, CountComplete=complete)
    least = "" if complete else "at least "
    res["Details"] += ["layout ok: %s present" % ", ".join(p for p in ("Standalone", "Common", "Android") if _has(d, p)),
                       "%s%d files, %s%s GB (counted for %s s%s; no completeness check: missing files are fine)"
                       % (least, n, least, _num(size / 2**30, 2), _num(time.monotonic() - t0, 1), "" if complete else ", stopped")]
    return "Asset folder accepted (layout only; incomplete sets are fine)."


def _num(x, digits):
    return ("%.*f" % (digits, x)).rstrip("0").rstrip(".")


def _databases(folder):
    return sum(1 for n in os.listdir(folder) if n.lower().endswith(".db") and os.path.isfile(os.path.join(folder, n)))


def _check_dmmdata(ctx, path, res):
    d = resolve_dmmdata(path)
    if not d:
        return ("This is not the DMM client's database folder: CardMst.db and QuestMst.db were not found (choose AppData\\LocalLow\\PokelaboInc\\DMM_Symphogear, "
                "or the DMM archive's folder that holds AppData).")
    res["Folder"] = d
    if sqlite_header(os.path.join(d, "CardMst.db")):
        return "These databases are not encrypted: this is a 9.0 Android data folder, not the DMM one (it goes in 4)."
    n = _databases(d)
    res["HasSave"] = _has(d, "UserData.db")
    res["Details"] += ["%d databases" % n, "a save is in it (UserData.db): it can be used as is or imported" if res["HasSave"]
                       else "no save in it (UserData.db missing): new player, Android saves or an import"]
    if n < 150:
        res["Verdict"] = "incomplete"
        return "Only %d databases: the DMM folder has about 219 after the game's download. Not accepted." % n
    res["Verdict"] = "dmmdata"
    return "DMM database folder accepted (it is only read)."


def _check_v9data(ctx, path, res):
    d = resolve_v9data(path)
    if not d:
        return "This is not the 9.0 Android data: no plain CardMst.db in it, jp.co.pokelabo.sgxd\\files or files (choose the Android package's folder)."
    res["HasSave"] = _has(d, "UserData.db")
    res.update(Folder=d, Verdict="v9data")
    res["Details"] += ["%d databases" % _databases(d), "a save is in it (UserData.db)" if res["HasSave"] else "no save in it"]
    return "9.0 Android data accepted (it is only read)."



_CHECKS = {"client": (_check_client, "notclient", "original", {"Mismatch": [], "Missing": [], "Patched": [], "BepInEx": False}),
           "assets": (_check_assets, "notassets", "assets", {"Files": 0, "Bytes": 0, "CountComplete": False}),
           "dmmdata": (_check_dmmdata, "notdmmdata", "dmmdata", {"HasSave": False}),
           "v9data": (_check_v9data, "notv9data", "v9data", {"HasSave": False})}


def check(ctx, kind, path):
    ""
    if kind not in _CHECKS:
        raise ActionError("bad kind '%s'" % kind)
    fn, verdict, good, more = _CHECKS[kind]
    t0 = time.monotonic()
    res = {"Verdict": verdict, "Path": path, "Folder": None, "Message": "", "Details": [], "Seconds": 0, "Accepted": False, **more}
    message = fn(ctx, path, res) if path and os.path.exists(path) else "The folder does not exist."
    res.update(Message=message, Seconds=round(time.monotonic() - t0, 1), Accepted=res["Verdict"] == good)
    return res


def choose(ctx, kind, path):
    ""
    r = check(ctx, kind, path)
    if r["Accepted"]:
        v = {"path": r["Folder"], "verdict": r["Verdict"], "checked": time.strftime("%Y-%m-%dT%H:%M:%S")}
        if "HasSave" in r:
            v["save"] = r["HasSave"]
        ctx.player.set(kind, v)
    return r


def gone(ctx):
    ""
    tests = {"client": lambda d: _has(d, GAME_EXE), "assets": resolve_assets, "dmmdata": lambda d: _has(d, "CardMst.db"), "v9data": lambda d: _has(d, "CardMst.db")}
    out = {}
    for kind, there in tests.items():
        paths = ctx.player.asset_folders if kind == "assets" else [ctx.player.folder(kind)]
        lost = [p for p in paths if p and not there(p)]
        if lost:
            out[kind] = lost
    return out


def clear(ctx, kind):
    if kind not in OPTIONAL:
        raise ActionError("only the optional folders can be cleared")
    ctx.player.set(kind, None)



def default_place(ctx, kind):
    return os.path.join(ctx.home, "game", {"client": "client", "assets": "assets", "dmmdata": "dmm-data", "v9data": "android-data"}[kind])


def _found(paths, resolve):
    return next((d for d in map(resolve, paths) if d), None)


def find_client(ctx):
    d = default_place(ctx, "client")
    return _found([d] + subfolders(d), resolve_client)


def inside(path, parent):
    ""
    a, b = (os.path.abspath(p).rstrip("\\").lower() + "\\" for p in (path, parent))
    return a.startswith(b)


def find_assets(ctx):
    ""
    out = []
    for base in (default_place(ctx, "assets"), default_place(ctx, "v9data")):
        for c in [base] + subfolders(base):
            d = resolve_assets(c)
            if d and ";" not in d and not any(inside(d, o) or inside(o, d) for o in out):
                out.append(d)
    return out


def find_dmmdata(ctx):
    c = ctx.player.folder("client")
    near = [os.path.join(c, "..", "..", DMM_DATA), os.path.join(c, "..", DMM_DATA)] if c else []
    return _found(near + [default_place(ctx, "dmmdata"), os.path.join(ctx.env.get("USERPROFILE", ""), DMM_DATA)], resolve_dmmdata)


def find_v9data(ctx):
    return _found([default_place(ctx, "v9data")] + ctx.player.asset_folders, resolve_v9data)


def find(ctx, kind):
    if kind == "assets":
        return next(iter(find_assets(ctx)), None)
    return {"client": find_client, "dmmdata": find_dmmdata, "v9data": find_v9data}[kind](ctx)

""





import json
import os
import re
import zipfile

from . import compat, savedata
from .base import ActionError, read_json, read_text, same_text, subfolders

SAFE_PART = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
SAFE_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


def installed_dir(ctx, key):
    ""
    if not SAFE_KEY.fullmatch(key) or ".." in key:
        raise ActionError("unsafe pack name: %s" % key)
    return os.path.join(ctx.player.packs_dir, "installed", key)


def is_installed(folder):
    ""
    return all(os.path.exists(os.path.join(folder, n)) for n in ("burst_lang.json", ".complete"))


def zip_info(folder):
    ""
    try:
        j = read_json(os.path.join(folder, "module.json"))
        name, sha = str(j["zip"]), str(j["zipSha256"]).lower()
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if re.search(r"[\\/:]", name) or not name.lower().endswith(".zip"):
        return None
    z = os.path.join(folder, name)
    return (z, sha) if os.path.exists(z) else None


def read_source(folder):
    ""
    zi = zip_info(folder)
    credits, tested = None, None
    try:
        if zi:
            with zipfile.ZipFile(zi[0]) as z:
                j = json.loads(z.read("pack.json").decode("utf-8-sig"))
                if "story/sources.tsv" in z.namelist():
                    credits = z.read("story/sources.tsv").decode("utf-8-sig")
                if "module.json" in z.namelist():
                    tested = json.loads(z.read("module.json").decode("utf-8-sig")).get("testedWith")
        else:
            j = read_json(os.path.join(folder, "pack.json"))
            src = os.path.join(folder, "story", "sources.tsv")
            if os.path.exists(src):
                credits = read_text(src)
            if os.path.exists(os.path.join(folder, "module.json")):
                tested = read_json(os.path.join(folder, "module.json")).get("testedWith")
        if j.get("form") != "release 1":
            return None
        pid, version, rel = str(j["id"]), str(j["version"]), j["release"]
        if not all(SAFE_PART.fullmatch(p) and ".." not in p for p in (pid, version)):
            return None
        pre = rel.get("prebuilt") or None
        rows = [r.split("\t") for r in re.split(r"\r?\n", credits or "")[1:]]
        return {"Id": pid, "Version": version, "Key": "%s-%s" % (pid, version), "Language": j.get("language"), "LanguageName": j.get("languageName") or j.get("language"), "Source": folder,
                "Zip": zi[0] if zi else None, "ZipSha256": zi[1] if zi else None, "Game": j.get("game"),
                "Scripts": int(rel.get("story_scripts") or 0), "Rows": int(rel.get("story_english_rows") or 0),
                "Prebuilt": bool(pre), "Client": pre.get("client") if pre else "",
                "Credits": [r[4] for r in rows if len(r) >= 5 and r[4]], "TestedWith": tested or j.get("testedWith"),
                "Own": False, "Gone": False, "Notes": []}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, zipfile.BadZipFile):
        return None


def in_use(ctx):
    return ctx.player.get("langPack") or None


def _left_over(folder):
    ""
    key, src = os.path.basename(folder), os.path.join(folder, "source")
    p = read_source(src) if os.path.isdir(src) else None
    if not p:
        try:
            m = read_json(os.path.join(folder, "burst_lang.json"))
        except (OSError, ValueError):
            m = {}
        m = m if isinstance(m, dict) else {}
        p = {"Id": str(m.get("pack") or key), "Version": str(m.get("version") or ""), "Language": None, "Source": None, "Zip": None, "ZipSha256": None,
             "Game": None, "Scripts": 0, "Rows": 0, "Client": "", "Credits": [], "TestedWith": None, "Own": False, "Notes": []}
    return dict(p, Key=key, Prebuilt=False, Gone=True)


def all_packs(ctx):
    ""

    supplied = [p for p in map(read_source, ctx.packs) if p]
    ids = {p["Id"].lower() for p in supplied}
    own = [p for p in (read_source(d) for d in subfolders(ctx.player.packs_dir)
                       if os.path.basename(d).lower() != "installed" and not os.path.basename(d).startswith(".")) if p]
    for p in own:
        p.update(Own=True, Notes=compat.notes(ctx, p["TestedWith"]))
        if p["Id"].lower() in ids:
            p["Key"] += "-own"
    left = [_left_over(d) for d in subfolders(os.path.join(ctx.player.packs_dir, "installed"))
            if is_installed(d) and not d.lower().endswith((".new", ".old", ".src"))]
    use, seen, out = in_use(ctx), set(), []
    for p in own + supplied + left:
        if p["Key"].lower() in seen or not SAFE_KEY.fullmatch(p["Key"]) or ".." in p["Key"]:
            continue
        seen.add(p["Key"].lower())
        inst = installed_dir(ctx, p["Key"])
        p["Installed"] = inst if is_installed(inst) else None
        p["InUse"] = same_text(p["Key"], use)
        out.append(p)
    return out


def pack_in_use(ctx):
    ""
    return next((p for p in all_packs(ctx) if p["InUse"] and p["Installed"]), None)


def folder_in_use(ctx):
    ""
    p = pack_in_use(ctx)
    return p["Installed"] if p else None


def update_save_texts(ctx, pack, save_folder, log):
    ""

    name = os.path.basename(save_folder)
    s = savedata.game_set(ctx, save_folder)
    if not s:
        log("database texts: %s has no known game-data set; it shows them in Japanese" % name)
        return None
    db = os.path.join(pack["Installed"], "db")
    if os.path.exists(os.path.join(db, s["hash"][:16].lower(), "manifest.json")):
        return None
    log("database texts for game data %s (save %s)..." % (s["set"], name))
    source = os.path.join(pack["Installed"], "source")
    if not os.path.isdir(source):
        source = pack["Source"]
    if not source or not pack["Language"]:
        return "database texts not built: the pack %s was made from is gone; install a pack again" % pack["Key"]
    ok, lines = savedata.run(ctx, ["build-lang", pack["Language"], "--set", s["set"], "--out", db], log, pack=source)
    return None if ok else "database texts not built: %s" % (lines[-1] if lines else "?")

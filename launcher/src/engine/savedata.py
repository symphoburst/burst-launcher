""
import os

from . import files
from .base import read_json, read_text
from .procs import stream

MARKER = "active_profile.txt"
WHOLE = "dmm_plain.whole.txt"


def builds_dir(ctx):
    return os.path.join(ctx.player.saves_dir, "_builds")


def tool(ctx, *parts):
    return os.path.join(ctx.folders.get("SGXD_SAVE_DATA") or "", *parts)


def _fresh_copies(ctx, build, log):
    ""


    b = builds_dir(ctx)
    plain = os.path.join(b, "dmm_plain")
    whole = os.path.join(b, WHOLE)
    if os.path.lexists(plain) and not os.path.exists(whole):
        log("the last build may have been cut off: the DMM databases are decrypted again")
        files.delete_folder(plain)
        split = os.path.join(b, "gamedata", "check_split.json")
        if os.path.exists(split):
            os.remove(split)
    if os.path.exists(whole):
        os.remove(whole)
    own = os.path.join(b, "profiles", build, "import")
    if os.path.lexists(own):
        files.delete_folder(own)
    return whole


def run(ctx, args, log, pack=None):
    ""
    script = tool(ctx, "scripts", "profile.py")
    if not os.path.exists(script):
        return False, ["save-data missing: %s" % script]
    os.makedirs(builds_dir(ctx), exist_ok=True)
    p, whole = ctx.player, None
    if args[0] in ("build", "import"):
        whole = _fresh_copies(ctx, args[args.index("--as") + 1] if "--as" in args else args[1], log)
    code, lines = stream(ctx, [ctx.python, "-u", "-I", script] + args, {
        "SGXD_DMM_DATA": p.folder("dmmdata"), "SGXD_V9_DATA": p.folder("v9data") or "none", "SGXD_CLIENT": p.folder("client"),
        "SGXD_ASSET_FOLDERS": ";".join(p.asset_folders) or None, "SGXD_SAVE_BUILDS": builds_dir(ctx), "SGXD_SAVE_DIR": None,
        "PYTHONIOENCODING": "utf-8", "XDU_LANG_PACK": pack or None}, log)
    if code == 0 and whole:
        with open(whole, "w", encoding="utf-8") as f:
            f.write("made by burst-launcher\n")
    return code == 0, lines


def marker(save_folder):
    ""
    try:
        return read_text(os.path.join(save_folder, MARKER)).splitlines()
    except OSError:
        return None


def game_set(ctx, save_folder):
    ""
    m = marker(save_folder)
    try:
        g = read_json(os.path.join(builds_dir(ctx), "profiles", m[0].strip(), "build.json"))["game_data"]["set"]
        return {"set": g, "hash": read_json(os.path.join(builds_dir(ctx), "gamedata", g, "manifest.json"))["hash"]}
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None

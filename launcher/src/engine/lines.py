""
import os

from .base import file_sha1, read_json, same_text

LOADER = "winhttp.dll"
DAMAGED = "setup record damaged: press Set up"
PLUGIN = os.path.join("BepInEx", "plugins", "SgxdOffline.dll")
OLD_FILES = ("BepInEx/core", "dotnet/coreclr.dll")


def loader_records(ctx):
    ""

    out, others = [], ctx.player.get("otherLoaders")
    for r in [ctx.player.get("loader")] + (others if isinstance(others, list) else []):
        if isinstance(r, dict) and isinstance(r.get("client"), str) and not any(same_text(r["client"], o["client"]) for o in out):
            out.append(r)
    return out


def record(root):
    ""
    f = os.path.join(root, "burst_line.json")
    if not os.path.exists(f):
        return None, False
    try:
        r = read_json(f)
    except (OSError, ValueError):
        r = None
    return (r if isinstance(r, dict) else None), True


def loader_state(ctx):
    ""
    client = ctx.player.folder("client")
    rec = next((r for r in loader_records(ctx) if same_text(r["client"], client)), None)
    f = os.path.join(client, LOADER) if client else None
    present = bool(f and os.path.exists(f))
    ours = bool(present and rec and same_text(rec.get("client"), client) and same_text(file_sha1(f), rec.get("sha1")))
    return {"client": client, "record": rec, "present": present, "ours": ours}


def missing_files(root, rec):
    ""
    if rec.get("renewing"):
        return []
    listed = rec.get("files")
    return [n for n in [PLUGIN] + list(listed if isinstance(listed, list) else OLD_FILES) if not os.path.exists(os.path.join(root, n))]


def line_status(ctx, line):
    client = ctx.player.folder("client")
    rec, there = record(line.root)
    ld = loader_state(ctx)
    if not client:
        state = "no client chosen"
    elif there and not rec:
        state = DAMAGED
    elif not rec:
        state = "not set up"
    elif not ld["present"]:
        state = "loader missing"
    elif ld["record"] and not ld["ours"]:
        state = "another %s is in the client" % LOADER
    else:
        lost = missing_files(line.root, rec)
        state = "%d file%s missing (%s): press Set up" % (len(lost), "" if len(lost) == 1 else "s", os.path.basename(lost[0])) if lost else "ready"
    first = bool(rec) and not os.path.exists(os.path.join(line.root, "BepInEx", "interop"))
    loader = ("added by the launcher" if ld["ours"] else "present") if ld["present"] else "not in the client"
    detail = "client %s  |  files in %s  |  loader %s" % (client or "(none)", line.root, loader)
    if first:
        detail += "  |  first start pending (~1 min, internet once)"
    return {"state": state, "record": rec, "loader": ld, "first_start": first, "detail": detail}

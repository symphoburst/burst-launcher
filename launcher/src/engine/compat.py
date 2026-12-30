""

from . import ownupdate


def installed(ctx):
    ""
    if not ctx.kit:
        return {}
    have = {m["id"]: str(m["version"]) for m in ctx.kit.get("modules") or []}
    if ownupdate.version(ctx):
        have["launcher"] = ownupdate.version(ctx)
    return have


def notes(ctx, tested):
    ""

    if not isinstance(tested, dict):
        return []
    have, out = installed(ctx), []
    for id, versions in tested.items():
        versions = [v.strip()[:40] for v in (versions if isinstance(versions, list) else [versions]) if isinstance(v, str) and v.strip()]
        if id == "plugin":
            id = next((i for i in have if i.startswith("plugin-")), id)
            versions = [v for v in versions if v.split("-")[0] == have.get(id, "").split("-")[0]]
        if id in have and versions and have[id] not in versions:
            out.append("tested with %s %s, you have %s: it may not work fully" % (id, " / ".join(versions[-3:]), have[id]))
    return out

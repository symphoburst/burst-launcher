""





import contextlib
import hashlib
import http.client
import json
import msvcrt
import os
import shutil
import time
import zipfile

from . import aftercare, files, ownupdate, packinstall, packs, procs, update
from .base import ActionError, read_json, same_text
from .packs import SAFE_PART

PREVIOUS = "kit.previous.json"
TRIES = 3
SPARE = 50 * 1000 * 1000
GAME_RUNS = "a game is running; close it first"
CHANGED = "The kit was changed by another launcher window. Close this one and start it again."


class Cancelled(ActionError):
    pass


def _stopped(ctx):
    if ctx.closing or ctx.cancel.is_set():
        raise Cancelled("Cancelled. Nothing was changed; what was downloaded is kept for the next time.")


def _path(ctx, name):
    return os.path.join(ctx.home, name)


def _write(path, data):
    ""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
        f.flush()
        os.fsync(f.fileno())
    files.rename(tmp, path, os.replace)


@contextlib.contextmanager
def _alone(ctx):
    ""
    d = _path(ctx, "updates")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, ".lock"), "a+b") as f:
        f.seek(0)
        try:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as e:
            raise ActionError("Another launcher window is updating already.") from e
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def _ready(ctx):
    if procs.game_running():
        raise ActionError(GAME_RUNS)
    if read_json(ctx.config_path) != ctx.kit:
        raise ActionError(CHANGED)



def _sha256(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _is_file(path, item):
    return os.path.isfile(path) and os.path.getsize(path) == item["Size"] and _sha256(path) == item["Sha256"]


def _download(ctx, item, to, progress):
    ""
    part = to + ".part"
    for n in range(1, TRIES + 1):
        _stopped(ctx)
        h, got = hashlib.sha256(), 0
        try:
            with update.open_url(item["Url"]) as r, open(part, "wb") as f:
                while chunk := r.read1(1 << 18):
                    _stopped(ctx)
                    got += len(chunk)
                    if got > item["Size"]:
                        break
                    h.update(chunk)
                    try:
                        f.write(chunk)
                    except OSError as e:
                        raise ActionError("%s could not be written: %s. Nothing was changed." % (os.path.basename(to), e.strerror or e)) from e
                    progress(got)
            if got < item["Size"]:
                raise OSError("the connection was cut")
        except (OSError, ValueError, http.client.HTTPException) as e:
            code = getattr(e, "code", None)
            if n < TRIES and not (isinstance(code, int) and code < 500):
                time.sleep(update.PAUSE)
                continue
            raise ActionError("%s could not be downloaded (%s). Nothing was changed; press Update again to go on." % (item["Title"], update.explain(e))) from e
        if got != item["Size"] or h.hexdigest() != item["Sha256"]:
            os.remove(part)
            raise ActionError("%s is not the published file (its size or SHA-256 differs). Nothing was changed." % item["Title"])
        files.rename(part, to, os.replace)
        return


def _module_dir(ctx, id, version):
    for p in (id, version):
        if not SAFE_PART.fullmatch(p) or ".." in p:
            raise ActionError("unsafe module name: %s" % p)
    return os.path.join(ctx.modules_dir, id, version)


def _kept(ctx, item, kits):
    ""
    d = _module_dir(ctx, item["Id"], item["Version"])
    if not any(m["id"] == item["Id"] and m["version"] == item["Version"] and m.get("sha256") == item["Sha256"] for k in kits for m in k.get("modules") or []):
        return False
    try:
        j = read_json(os.path.join(d, "module.json"))
        if j.get("form") == "zipped":
            return os.path.basename(j["zip"]) == j["zip"] and _is_file(os.path.join(d, j["zip"]), item)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False
    return packinstall.changed(d) == 0


def _unpack(ctx, item, path):
    ""
    new = os.path.join(ctx.modules_dir, item["Id"], ".new")
    if os.path.lexists(new):
        files.delete_folder(new)
    try:
        with zipfile.ZipFile(path) as z:
            need = sum(i.file_size for i in z.infolist())
            names = z.namelist()
            raw = z.read("module.json")
        j = json.loads(raw.decode("utf-8-sig"))
        if j["id"] != item["Id"] or str(j["version"]) != item["Version"] or not isinstance(j["files"], dict):
            raise ActionError("it holds another module")
        pack = "pack.json" in names
        _space(ctx, item["Size"] if pack else need)
        os.makedirs(new)
        if pack:
            name = "%s-%s.zip" % (item["Id"], item["Version"])
            shutil.copyfile(path, os.path.join(new, name))
            if not _is_file(os.path.join(new, name), item):
                raise ActionError("the copy is not complete")
            shutil.copyfile(os.path.join(ctx.repo, "data", "check_zip_module.py"), os.path.join(new, "check_module.py"))
            stub = {"id": j["id"], "version": j["version"], "title": j.get("title"), "form": "zipped", "zip": name, "zipSha256": item["Sha256"], "source": j.get("source"),
                    "commands": {"check": "{python} -I {module}\\check_module.py"}}
            if "requires" in j:
                stub["requires"] = j["requires"]
            _write(os.path.join(new, "module.json"), stub)
        else:
            packinstall.unpack(path, item["Sha256"], new)
            with open(os.path.join(new, "module.json"), "wb") as f:
                f.write(raw)
    except (ActionError, OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError, NotImplementedError, zipfile.BadZipFile) as e:
        raise ActionError("%s cannot be used: %s. Nothing was changed." % (item["Title"], str(e).rstrip("."))) from e
    return new, j, pack


def _space(ctx, need):
    free = shutil.disk_usage(ctx.home).free
    if free < need + SPARE:
        raise ActionError("not enough space on the disk: %s needed, %s free" % (update.size_text(need + SPARE), update.size_text(free)))


def _place(ctx, item, new):
    ""
    to, old = _module_dir(ctx, item["Id"], item["Version"]), os.path.join(ctx.modules_dir, item["Id"], ".old")
    if os.path.lexists(old):
        files.delete_folder(old)
    there = os.path.lexists(to)
    if there:
        if files.has_links(to):
            raise ActionError("%s holds links: not replaced" % to)
        files.rename(to, old)
    try:
        files.rename(new, to)
    except OSError:
        if there:
            files.rename(old, to)
        raise
    if there:
        files.delete_folder(old)



def _previous(ctx):
    try:
        k = read_json(_path(ctx, PREVIOUS))
        return k if isinstance(k, dict) and k.get("mode") == "kit" and k.get("edition") == ctx.kit.get("edition") else None
    except (OSError, ValueError):
        return None


def _ids(kit):
    return {(m["id"], m["version"]) for m in (kit or {}).get("modules") or []}


def _new_kit(ctx, lst, got, launcher):
    kit = json.loads(json.dumps(ctx.kit))
    mods = kit["modules"] = kit.get("modules") or []
    for item, j, pack in got:
        e = {"id": item["Id"], "version": item["Version"], "zip": "%s-%s.zip" % (item["Id"], item["Version"]), "sha256": item["Sha256"], "source": j.get("source")}
        at = next((n for n, m in enumerate(mods) if m["id"] == item["Id"]), None)
        if at is None:
            mods.append(e)
        else:
            mods[at] = e
        if pack and item["Id"] not in (kit.get("packs") or []):
            kit["packs"] = (kit.get("packs") or []) + [item["Id"]]
    if not launcher:
        kit["updateNumber"] = max(lst["Number"], kit.get("updateNumber") or 0)
    return kit


def _switch(ctx, kit):
    ""
    trial = _path(ctx, "kit.new.json")
    _write(trial, kit)
    try:
        t = type(ctx)(trial, ctx.env)
        lost = [i for i, d in t.module_dirs.items() if not os.path.exists(os.path.join(d, "module.json"))]
        if set(lost) - set(ctx.missing_modules()):
            raise ActionError("%s is not there" % ", ".join(lost))
        _ready(ctx)
        before = _previous(ctx)
        _write(_path(ctx, PREVIOUS), dict(ctx.kit, launcher=dict(ctx.kit.get("launcher") or {}, version=ownupdate.version(ctx))))
        files.rename(trial, ctx.config_path, os.replace)
    finally:
        if os.path.exists(trial):
            os.remove(trial)
    dropped = _ids(before) - _ids(ctx.kit) - _ids(kit)
    ctx.reload()
    if dropped:
        update.remember(ctx, old=[list(p) for p in dropped | set(_old(ctx))])


def install(ctx, log, add=None):
    ""
    if ctx.mode == "kit":
        if procs.game_running():
            return {"Ok": False, "Message": GAME_RUNS}
        ctx.cancel.clear()
        ctx.progress = None
        with _alone(ctx):
            _ready(ctx)
            try:
                r = _install(ctx, log, add)
                if r["Ok"]:
                    _after(ctx, r, log)
                return r
            except Cancelled as e:
                log("cancelled")
                return {"Ok": True, "State": "cancelled", "Message": str(e), "Items": []}
            except OSError as e:
                raise ActionError("The update stopped: %s. The version you had is still in use." % (e.strerror or e)) from e
            finally:
                ctx.progress = None
    return update.check(ctx, log)


def _after(ctx, r, log):
    ""
    p = ctx.progress or {"Items": [], "Notes": "", "SizeText": "", "Done": 1, "Total": 1}

    def busy(text):
        ctx.progress = dict(p, Text=text, Final=True)
    r["After"] = [] if ctx.missing_modules() else aftercare.run(ctx, log, busy)
    r["Packages"] = aftercare.packages(ctx)


def _install(ctx, log, add):
    r = update.check(ctx, log, add)
    if not r["Ok"] or r["State"] != "updates":
        return r
    items = r["Items"]
    launcher = next((i for i in items if i["Id"] == "launcher"), None)
    own, r["Launcher"], r["Restart"] = None, None, None
    if launcher and not ownupdate.can_swap(ctx):
        items, r["Launcher"] = [i for i in items if i is not launcher], launcher["Version"]
    elif launcher:
        r["Restart"] = launcher["Version"]
        if ownupdate.waiting(ctx).get("sha256") == launcher["Sha256"]:
            items = [i for i in items if i is not launcher]
        else:
            own = launcher
    r["Items"] = items
    if not items:
        return dict(r, State="restart" if r["Restart"] else "launcher")
    _stopped(ctx)
    base, hand = _path(ctx, os.path.join("updates", "download")), _path(ctx, "updates")
    os.makedirs(base, exist_ok=True)
    kits, total, done, zips = [ctx.kit, _previous(ctx) or {}], sum(i["Size"] for i in items), 0, []

    def show(text, n):
        ctx.progress = {"Items": items, "Notes": r["Notes"], "SizeText": r["SizeText"], "Text": text, "Done": n, "Total": total}
    show("checking what is here ...", 0)
    for i in items:
        name = "%s-%s.zip" % (i["Id"], i["Version"])
        zips.append("kept" if i is not own and _kept(ctx, i, kits) else next((p for p in (os.path.join(hand, name), os.path.join(base, name)) if _is_file(p, i)), None))
    _space(ctx, sum(i["Size"] for i, z in zip(items, zips) if not z))
    for n, i in enumerate(items):
        if not zips[n]:
            zips[n] = os.path.join(base, "%s-%s.zip" % (i["Id"], i["Version"]))
            log("downloading %s %s (%s) ..." % (i["Id"], i["Version"], i["SizeText"]))
            _download(ctx, i, zips[n], lambda got, i=i, done=done: show("downloading %s ..." % i["Title"], done + got))
        done += i["Size"]
        show("checking %s ..." % i["Title"], done)
    got, part = [], None
    for i, z in zip(items, zips):
        _stopped(ctx)
        if i is own:
            part = ownupdate.unpack(ctx, i, z, r["Number"])
            continue
        folder = _module_dir(ctx, i["Id"], i["Version"])
        if z == "kept":
            log("%s %s is still here from before" % (i["Id"], i["Version"]))
            j = read_json(os.path.join(folder, "module.json"))
            got.append((i, j, j.get("form") == "zipped"))
            continue
        show("installing %s ..." % i["Title"], total)
        new, j, pack = _unpack(ctx, i, z)
        _place(ctx, i, new)
        log("%s %s: checked and unpacked" % (i["Id"], i["Version"]))
        got.append((i, j, pack))
    _stopped(ctx)
    had = bool(ctx.kit.get("modules"))
    if own:
        ownupdate.make_room(ctx)
    _switch(ctx, _new_kit(ctx, r, got, launcher or add))
    if own:
        ownupdate.place(ctx, part)
        log("the launcher %s is ready: it is used from the next start" % own["Version"])
    log("updated: %s" % ", ".join("%s %s" % (i["Id"], i["Version"]) for i in items) if had else "the modules are here: %s" % ", ".join(i["Id"] for i in items))
    try:
        files.delete_folder(base)
    except (OSError, ActionError) as e:
        log("the downloads could not be tidied up: %s" % e)
    return dict(r, State="updated")



def _back(ctx):
    ""
    k = _previous(ctx) if ctx.mode == "kit" else None
    if not k or not k.get("modules") or k.get("version") != ctx.kit.get("version"):
        return None, None
    try:
        whole = all(os.path.exists(os.path.join(_module_dir(ctx, i, v), "module.json")) for i, v in _ids(k))
        own = (k.get("launcher") or {}).get("version")
    except (ActionError, KeyError, TypeError, AttributeError):
        return None, None
    own = own if own and own != ownupdate.version(ctx) and own == ownupdate.before(ctx) else None
    return (k, own) if whole and (own or _ids(k) != _ids(ctx.kit)) else (None, None)


def _all_changes(ctx, k, own):
    return _changes(ctx.kit, k) + (["The launcher: %s \u2192 %s" % (ownupdate.version(ctx), own)] if own else [])


def _changes(a, b):
    a, b = dict(_ids(a)), dict(_ids(b))
    return ["%s: %s \u2192 %s" % (i, a.get(i, "(none)"), b.get(i, "(none)")) for i in sorted(set(a) | set(b)) if a.get(i) != b.get(i)]


def state(ctx):
    ""
    k, own = _back(ctx)
    return dict(update.state(ctx), Back=_all_changes(ctx, k, own) if k else [], Missing=ctx.missing_modules(), Waiting=ownupdate.waiting(ctx).get("version"))


def back(ctx, log):
    ""
    if ctx.mode != "kit":
        return {"Ok": False, "Message": "there is nothing to go back to"}
    with _alone(ctx):
        _ready(ctx)
        k, own = _back(ctx)
        if not k:
            return {"Ok": False, "Message": "there is nothing to go back to"}
        for line in _all_changes(ctx, k, own):
            log("going back: %s" % line)
        try:
            _switch(ctx, k)
            if own:
                ownupdate.place_before(ctx)
            else:
                ownupdate.discard(ctx, _path(ctx, "launcher.new"))
        except OSError as e:
            raise ActionError("Not changed: %s" % (e.strerror or e)) from e
        r = {"Ok": True, "Restart": own}
        try:
            _after(ctx, r, log)
        finally:
            ctx.progress = None
    return r


def arrived(ctx, log):
    ""
    r = {"Ok": True, "Arrived": None, "Failed": None, "After": [], "Packages": []}
    if ctx.mode != "kit" or not ownupdate.leftovers(ctx):
        return r
    with _alone(ctx):
        for m in ownupdate.failed(ctx, log):
            r["Failed"] = str(m.get("version") or "")
            if m.get("sha256"):
                update.remember(ctx, badLauncher=m["sha256"])
        m = ownupdate.mark_here(ctx)
        if not m:
            return r
        ownupdate.top_files(ctx, log)
        n = m.get("number")
        kit = read_json(ctx.config_path)
        if isinstance(n, int) and n > (kit.get("updateNumber") or 0):
            _write(ctx.config_path, dict(kit, updateNumber=n))
            ctx.reload()
        ownupdate.opened(ctx)
        r["Arrived"] = str(m.get("version") or "")
        log("the launcher %s is in use" % r["Arrived"])
        if not procs.game_running():
            try:
                _after(ctx, r, log)
            finally:
                ctx.progress = None
    return r


def _old(ctx):
    u = ctx.player.get("update")
    old = u.get("old") if isinstance(u, dict) else None
    return [tuple(p) for p in old if isinstance(p, list) and len(p) == 2 and all(isinstance(x, str) for x in p)] if isinstance(old, list) else []


def tidy(ctx, log):
    ""
    old = _old(ctx) if ctx.mode == "kit" else []
    if not old or procs.game_running():
        return {"Ok": True}
    left = []
    with _alone(ctx):
        keep = _ids(ctx.kit) | _ids(_previous(ctx)) | _ids(read_json(ctx.config_path))
        for id, version in old:
            try:
                d = _module_dir(ctx, id, version)
                if (id, version) not in keep and os.path.lexists(d):
                    files.delete_folder(d)
                    log("older version removed: %s %s" % (id, version))
                built = packs.installed_dir(ctx, "%s-%s" % (id, version))
                if (id, version) not in keep and packs.is_installed(built) and not same_text(os.path.basename(built), packs.in_use(ctx)):
                    files.delete_folder(built)
                    log("the pack built from it is removed: %s" % built)
            except (OSError, ActionError) as e:
                log("%s %s stays for now: %s" % (id, version, e))
                left.append([id, version])
        update.remember(ctx, old=left or None)
    return {"Ok": True}

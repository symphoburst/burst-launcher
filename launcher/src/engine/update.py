""




import http.client
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from . import ownupdate
from .base import ActionError, read_json
from .packs import SAFE_PART

FORM = 1
MAX_LIST = 1024 * 1024
MAX_FILE = 2 * 1024 * 1024 * 1024
WAIT = 10
LIMIT = 30
PAUSE = 1
SHA = re.compile(r"[0-9a-f]{64}")



def allowed(url):
    ""
    try:
        u = urllib.parse.urlsplit(url)
        return bool(u.hostname) and (u.scheme == "https" or (u.scheme == "http" and u.hostname == "127.0.0.1")) and not u.username
    except (ValueError, TypeError, AttributeError):
        return False


class _Redirect(urllib.request.HTTPRedirectHandler):
    ""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl) or (req.full_url.startswith("https:") and not newurl.lower().startswith("https:")):
            raise urllib.error.URLError("it leads to an address that is not allowed")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_url(url):
    if not allowed(url):
        raise ActionError("the update address is not usable: %s" % str(url)[:200])
    return urllib.request.build_opener(_Redirect).open(urllib.request.Request(url, headers={"User-Agent": "burst-launcher", "Cache-Control": "no-cache"}), timeout=WAIT)


def explain(e):
    ""
    if isinstance(e, urllib.error.HTTPError):
        return "the page answered with error %d" % e.code
    reason = getattr(e, "reason", None) or e
    if isinstance(reason, TimeoutError) or "timed out" in str(reason):
        return "no answer in time"
    return str(reason) or type(e).__name__


def fetch_list(url):
    end, data = time.monotonic() + LIMIT, b""
    try:
        with open_url(url) as r:
            while chunk := r.read1(65536):
                data += chunk
                if len(data) > MAX_LIST:
                    raise ActionError("the update list is too large to be one")
                if time.monotonic() > end:
                    raise TimeoutError("timed out")
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise ActionError("The update page could not be reached (%s). Are you online? Nothing was changed." % explain(e)) from e
    try:
        return json.loads(data.decode("utf-8-sig"))
    except ValueError as e:
        raise ActionError("The update page did not answer with an update list. Nothing was changed.") from e



def _text(v, limit=2000):
    return v.strip()[:limit] if isinstance(v, str) else ""


def _number(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def _entry(e, id=None):
    ""
    id = id or e.get("id")
    version, sha, size = e.get("version"), str(e.get("sha256") or "").lower(), _number(e.get("size"))
    for part in (id, version):
        if not isinstance(part, str) or not SAFE_PART.fullmatch(part) or ".." in part or part.endswith("."):
            raise ValueError("a name or version that cannot be used")
    if not allowed(e.get("url")) or not SHA.fullmatch(sha) or not size or size > MAX_FILE:
        raise ValueError("%s has no usable download" % id)
    return {"Id": id, "Title": _text(e.get("title"), 200) or id, "Version": version, "Url": e["url"], "Sha256": sha, "Size": size, "SizeText": size_text(size),
            "Notes": _text(e.get("notes")), "Optional": e.get("optional") is True}


def read_list(data, edition):
    ""
    if not isinstance(data, dict) or _number(data.get("form")) is None:
        raise ActionError("The update page did not answer with an update list. Nothing was changed.")
    page = data["page"] if allowed(data.get("page")) else None
    if data["form"] > FORM:
        return {"Later": True, "Page": page}
    try:
        if data.get("edition") != edition:
            raise ValueError("it is for another edition")
        number, modules = _number(data.get("number")), [_entry(m) for m in data.get("modules") or []]
        if number is None or len({m["Id"].lower() for m in modules} | {"launcher"}) != len(modules) + 1:
            raise ValueError("no number, or a module twice")
        launcher = _entry(data["launcher"], "launcher") if data.get("launcher") else None
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise ActionError("The update list has a mistake (%s). Nothing was changed; please tell whoever publishes it." % e) from e
    return {"Later": False, "Page": page, "Number": number, "Date": _text(data.get("date"), 20), "Notes": _text(data.get("notes")), "Launcher": launcher, "Modules": modules}



def compare(ctx, lst, add=None):
    ""

    if add:
        return [dict(m, Have=None) for m in lst["Modules"] if m["Id"] == add]
    have = {m["id"]: str(m["version"]) for m in ctx.kit.get("modules") or []}
    newer, gone, out = lst["Number"] > (_number(ctx.kit.get("updateNumber")) or 0), ctx.missing_modules(), []
    for m in lst["Modules"]:
        now = have.get(m["Id"])
        if m["Id"] in gone or (newer and (not m["Optional"] if now is None else now != m["Version"])):
            out.append(dict(m, Have=None if m["Id"] in gone else now))
    now = ownupdate.version(ctx)
    if newer and lst["Launcher"] and lst["Launcher"]["Version"] != now and not refused(ctx, lst):
        out.append(dict(lst["Launcher"], Title="The launcher", Have=now or None))
    return out


def refused(ctx, lst):
    ""
    u = ctx.player.get("update")
    return lst["Launcher"]["Version"] if lst["Launcher"] and isinstance(u, dict) and u.get("badLauncher") == lst["Launcher"]["Sha256"] else None


def state(ctx):
    ""
    u = ctx.player.get("update")
    return {"Checked": _text(u.get("checked"), 30) if isinstance(u, dict) else ""}


def remember(ctx, **changes):
    ctx.player.change("update", lambda u: {k: v for k, v in dict(u if isinstance(u, dict) else {}, **changes).items() if v is not None})


def extras(ctx, lst):
    ""
    have = {m["id"] for m in ctx.kit.get("modules") or []}
    return [m for m in lst["Modules"] if m["Optional"] and m["Id"] not in have]


def _by_hand(ctx, url, log):
    ""
    try:
        return fetch_list(url)
    except ActionError:
        f = os.path.join(ctx.home, "updates", os.path.basename(urllib.parse.urlsplit(url).path) or "list.json")
        try:
            if os.path.getsize(f) > MAX_LIST:
                raise ValueError
            data = read_json(f)
        except (OSError, ValueError):
            data = None
        if data is None:
            raise
        log("the update page cannot be reached: using the list in %s" % f)
        return data


def check(ctx, log, add=None):
    ""
    if ctx.mode != "kit":
        return {"Ok": False, "Message": "This is the development version: it uses the archive's own folders, so there is nothing to update."}
    url = ctx.kit.get("updateUrl")
    if not url:
        return {"Ok": False, "Message": "This kit has no update address: get a newer kit where you got this one."}
    log("looking for updates ...")
    lst = read_list(_by_hand(ctx, url, log), ctx.kit.get("edition"))
    remember(ctx, checked=time.strftime("%Y-%m-%dT%H:%M:%S"))
    if lst["Later"]:
        log("the update list is made for a newer launcher")
        return {"Ok": True, "State": "newkit", "Page": lst["Page"], "Items": [], "Notes": ""}
    items = compare(ctx, lst, add)
    for i in items:
        log("%s: %s -> %s (%s)" % (i["Id"], i["Have"] or "missing", i["Version"], i["SizeText"]))
    if not items:
        log("no updates: this is the newest version")
    return {"Ok": True, "State": "updates" if items else "newest", "Page": lst["Page"], "Number": lst["Number"], "Date": lst["Date"], "Notes": lst["Notes"],
            "Items": items, "Extras": extras(ctx, lst), "Refused": refused(ctx, lst), "SizeText": size_text(sum(i["Size"] for i in items))}


def size_text(n):
    return "%.1f MB" % (n / 1e6) if n >= 1e6 else "%d KB" % max(1, round(n / 1e3))

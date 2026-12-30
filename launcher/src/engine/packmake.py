""



import hashlib
import json
import os
import re
import shutil
import struct
import zipfile

from . import custom, files, packs
from .base import ActionError, read_text, same_text, subfolders
from .intake import inside

WORK = "translate"
GUIDE = "HOW TO TRANSLATE.txt"
GUIDE_SOURCE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "pack_guide.txt")
COLUMNS = ("key", "where", "japanese", "reference", "translation")
SOURCE_ID = "own"
MO_FILES = ("messages.mo", "gettext/en_US/LC_MESSAGES/messages.mo")
MENU, PROGRAM = "menu", "program"


PARTS = (("menus", "ui/ui.po", MENU, ()), ("menus", "ui/code_literals.po", PROGRAM, ()), ("menus", "ui/place_texts.tsv", None, ("place",)),
         ("titles", "db/story_titles.tsv", None, ("kind", "id")), ("titles", "db/help_titles.po", "help", ()),
         ("names", "db/character_names.tsv", None, ("kind",)), ("names", "story/names.tsv", None, ("kind",)),
         ("cards", "db/card_names.tsv", None, ("kind", "card")), ("music", "db/music_titles.tsv", "title", ()),
         ("music", "db/music_effects.tsv", "effect", ()), ("music", "db/music_credits.tsv", "credit", ()))
JAPANESE = ("ui/place_texts.tsv", "db/story_titles.tsv", "story/names.tsv")

NEW_ROWS = {("menus", MENU): "ui/ui.po", ("names", "name"): "db/character_names.tsv", ("names", "cv"): "db/character_names.tsv", ("names", "label"): "story/names.tsv",
            ("music", "title"): "db/music_titles.tsv", ("music", "effect"): "db/music_effects.tsv", ("music", "credit"): "db/music_credits.tsv",
            **{("cards", k): "db/card_names.tsv" for k in ("attack", "skill", "memoria", "form")}}



_KEY = b"SampleSecretKey"
_XOR = [bytes(b if b in (0, k) else b ^ k for b in range(256)) for k in _KEY]


def decode_script(data):
    ""
    d = bytearray(data)
    for i, table in enumerate(_XOR):
        d[i::len(_KEY)] = d[i::len(_KEY)].translate(table)
    size, out, i, n = struct.unpack_from("<I", d, 0)[0], bytearray(), 4, len(d)
    while i < n:
        c = d[i]
        i += 1
        if c < 0x80:
            out += d[i:i + c + 1]
            i += c + 1
            continue
        length, start = (c & 15) + 3, len(out) - ((c >> 4 & 7) << 8 | d[i]) - 1
        i += 1
        if start < 0:
            raise ValueError("damaged story file")
        for k in range(length):
            out.append(out[start + k])
    if len(out) != size:
        raise ValueError("damaged story file")
    return out.decode("utf-8")


def script_rows(text):
    ""
    lines = text.split("\n")
    head = lines[0].lstrip("\ufeff").rstrip("\r").split("\t")
    if "English" not in head or "Text" not in head:
        return []
    at, en, out = head.index("Text"), head.index("English"), []
    for row, line in enumerate(lines[1:], 1):
        c = line.rstrip("\r").split("\t")
        if len(c) <= at or not c[at].strip():
            continue
        if c[0].startswith(("//", "*")):
            continue
        what = c[1]
        if c[0].startswith("SceneTitle"):
            what = "(title)"
        elif c[0].startswith("DivaEffect"):
            what = "(caption)"
        elif c[0] == "Selection":
            what = "(choice)"
        rest = c[:en] + c[en + 1:]
        while rest and rest[-1] == "":
            rest.pop()
        out.append((row, hashlib.sha1("\t".join(rest).encode("utf-8")).hexdigest()[:12], what, c[at]))
    return out


def find_scripts(asset_folders):
    ""
    out = {}
    for a in asset_folders:
        for d in subfolders(os.path.join(a, "Common", "Asset", "Utage")):
            scenario = os.path.join(d, "Scenario")
            for n in sorted(os.listdir(scenario)) if os.path.isdir(scenario) else ():
                if n.endswith(".tsv.utage"):
                    out.setdefault("%s/%s" % (os.path.basename(d), n[:-10]), os.path.join(scenario, n))
    return out



def _write(path, data):
    ""
    data = data.encode("utf-8") if isinstance(data, str) else data
    try:
        with open(path, "rb") as f:
            if f.read() == data:
                return False
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)
    return True


def read_po(text):
    ""
    out, field = [], None
    for line in text.splitlines():
        m = re.match(r'\s*(?:(msgid|msgstr)\s+)?(".*")\s*$', line)
        if not m:
            field = None if not line.startswith("#") else field
            continue
        if m[1] == "msgid":
            out.append(["", ""])
        if m[1]:
            field = ("msgid", "msgstr").index(m[1])
        if field is None or not out:
            raise ValueError("not a .po file: %s" % line[:60])
        out[-1][field] += json.loads(m[2])
    return [e for e in out if e[0]]


def write_po(entries):
    q = lambda s: json.dumps(s, ensure_ascii=False)
    head = 'msgid ""\nmsgstr ""\n"Language: en_US\\n"\n"MIME-Version: 1.0\\n"\n"Content-Type: text/plain; charset=UTF-8\\n"\n"Content-Transfer-Encoding: 8bit\\n"\n'
    return head + "".join("\nmsgid %s\nmsgstr %s\n" % (q(a), q(b)) for a, b in entries)


def _empty_mo():
    text = b"Language: en_US\nContent-Type: text/plain; charset=UTF-8\n"
    return struct.pack("<7I", 0x950412DE, 0, 1, 28, 36, 0, 0) + struct.pack("<4I", 0, 44, len(text), 45) + b"\0" + text + b"\0"


def _key(sheet, parts):
    return hashlib.sha1("\t".join((sheet,) + tuple(parts)).encode("utf-8")).hexdigest()[:10] + "-" + sheet


class PackFile:
    ""

    def __init__(self, sheet, name, what, same, text):
        self.sheet, self.name, self.what, self.po, self.same = sheet, name, what, name.endswith(".po"), same
        self.rows, self.cells = [], []
        if self.po:
            for ja, en in read_po(text or ""):
                self._row([what, _esc(ja)], ja, en, (what, ja))
            return
        lines = [l.split("\t") for l in (text or "").split("\n") if l]
        self.head = lines[0] if lines else []
        if lines and not {"japanese", "english", *same} <= set(self.head):
            raise ValueError("%s: the first line does not name its columns" % name)
        for c in lines[1:]:
            c += [""] * (len(self.head) - len(c))
            tell = [c[self.head.index(n)] for n in same]
            ja, en = c[self.head.index("japanese")], c[self.head.index("english")]
            self._row([" ".join(t for t in tell if t) or what, ja], c, "" if en == ja else en, (*(tell or [what]), ja))

    def _row(self, shown, cell, en, tell):
        self.rows.append([_key(self.sheet, tell), *shown, _esc(en) if self.po else en])
        self.cells.append(cell)

    def add(self, what, ja):
        if self.po:
            return self._row([what, ja], _unesc(ja), "", (what, _unesc(ja)))
        c = [""] * len(self.head)
        c[self.head.index("japanese")] = ja
        if "kind" in self.head:
            c[self.head.index("kind")] = what
        self._row([what, ja], c, "", (*([c[self.head.index(n)] for n in self.same] or [what]), ja))

    def text(self, blank=False):
        ""
        if self.po:
            return write_po([(cell, "" if blank else _unesc(r[3])) for cell, r in zip(self.cells, self.rows)])
        out = ["\t".join(self.head)]
        for cell, r in zip(self.cells, self.rows):
            c = list(cell)
            if blank:
                for n in ("source", "source_id", "note"):
                    if n in self.head:
                        c[self.head.index(n)] = ""
            en = "" if blank else r[3]
            c[self.head.index("english")] = en or (r[2] if self.name in JAPANESE else "")
            out.append("\t".join(c))
        return "\n".join(out) + "\n"



def _esc(s):
    return s.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")


def _unesc(s):
    return re.sub(r"\\([nrt\\])", lambda m: {"n": "\n", "r": "\r", "t": "\t", "\\": "\\"}[m[1]], s)


def _quote(s):
    return '"%s"' % s.replace('"', '""') if s.startswith('"') else s


def _unquote(s, always):
    ""
    if len(s) > 1 and re.fullmatch(r'"(?:[^"]|"")*"', s) and (always or re.search(r'""|[,;]', s[1:-1])):
        return s[1:-1].replace('""', '"')
    return s


def write_sheet(path, rows):
    _write(path, "\ufeff" + "".join("\t".join(map(_quote, r)) + "\r\n" for r in [COLUMNS, *rows]))


def read_sheet(path):
    ""
    name = os.path.basename(path)
    with open(path, "rb") as f:
        raw = f.read()
    try:
        text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    except UnicodeDecodeError:
        raise ActionError("%s cannot be read: save it as text with the encoding UTF-8 (or \"Unicode text\")" % path) from None
    lines = [l for l in re.split(r"\r?\n", text) if l.strip()]
    if not lines:
        return []
    always = lines[0].startswith('"')
    head = [_unquote(c, always).strip().lower() for c in lines[0].split("\t")]
    if "key" not in head or "translation" not in head:
        raise ActionError("%s: its first line must name the columns (%s), with a tab between them; it was saved in another form" % (path, ", ".join(COLUMNS)))
    out, none = [], dict.fromkeys(COLUMNS, "")
    for n, line in enumerate(lines[1:], 2):
        c = line.split("\t")
        if '"' in line:
            c = [_unquote(x, always) if x[:1] == '"' else x for x in c]
        if len(c) > len(head) and any(c[len(head):]):
            raise ActionError("%s, line %d: there are more columns than in the first line (a tab inside a text?)" % (name, n))
        r = {**none, **dict(zip(head, c)), "line": n}
        if r["translation"].isspace():
            r["translation"] = ""
        out.append(r)
    return out



def _reader(p):
    ""
    if p["Zip"]:
        with zipfile.ZipFile(p["Zip"]) as z:
            data = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
        return sorted(data), lambda n: data[n].decode("utf-8-sig") if n in data else None
    names = [os.path.relpath(os.path.join(d, f), p["Source"]).replace(os.sep, "/") for d, _, fs in os.walk(p["Source"]) for f in fs]
    return sorted(names), lambda n: read_text(os.path.join(p["Source"], *n.split("/"))) if n in names else None


def _plain(s, limit=80):
    ""
    return re.sub(r"\s+", " ", re.sub(r"[<>{}\x00-\x1f]", " ", s or "")).strip()[:limit]


def _template(names, read, out, base, id, language, author):
    ""
    put = lambda name, data: _write(os.path.join(out, *name.split("/")), data)
    parts = []
    for sheet, name, what, same in PARTS:
        text = read(name)
        if text is None:
            continue
        f = PackFile(sheet, name, what, same, text)
        if name == "ui/ui.po":
            have = {r[0] for r in f.rows}
            more = PackFile(sheet, name, what, same, read("ui/global_1.2.0.po") or "")
            for r, cell in zip(more.rows, more.cells):
                if r[0] not in have:
                    f.rows.append(r)
                    f.cells.append(cell)
        parts.append(f)
        put(name, f.text(blank=True))
    for name in ("ui/ui.po", "ui/code_literals.po", "db/help_titles.po"):
        if name not in names:
            put(name, write_po([]))
    put("ui/global_1.2.0.po", write_po([]))
    put("story/sources.tsv", "source_id\tpriority\ttype\tstate\tcredit\tscene_credit\n%s\t1\tfan\tok\t%s\tFan translation: %s\n" % (SOURCE_ID, author, author))
    put("story/scene_credits.tsv", "folder\tscript\tchapter\tsource_id\tcredit\n")
    put("story/scene_scripts.tsv", read("story/scene_scripts.tsv") or "quest_id\tquest_scene_id\tscene_no\tscripts\tsummary_ja\n")
    for n in names:
        if re.fullmatch(r"texts/popups/[^/\\:]+\.txt", n):
            put(n, read(n))
    put("texts/credits_header.txt", "### Translation\n<b><size=32>%s translation</size></b>\n\n<color=lightblue>Story</color>\n{story}\n\n<color=lightblue>Menus, names and titles</color>\n%s\n\n"
        "<color=lightblue>Offline build</color>\nProject BURST\n" % (language, author))

    pre = {n: _empty_mo() for n in MO_FILES}
    pre["messages.po"] = write_po([])
    for n in ("ui/scene_texts.tsv", "ui/literals.tsv"):
        lines = [l.split("\t") for l in (read("prebuilt/" + n) or "").splitlines() if l]
        if not lines:
            raise ActionError("%s has no %s: it cannot be used as a pattern" % (base["Key"], n))
        for c in lines[1:]:
            if n == "ui/scene_texts.tsv":
                c[1:4] = "", "0", "0"
            else:
                c[3] = c[2]
        pre[n] = "".join("\t".join(c) + "\n" for c in lines)
    if "ui/place_texts.tsv" in names:
        pre["ui/place_texts.tsv"] = next(f for f in parts if f.name == "ui/place_texts.tsv").text(blank=True)
    for n, data in pre.items():
        put("prebuilt/" + n, data)
    sha = lambda d: hashlib.sha256(d.encode("utf-8") if isinstance(d, str) else d).hexdigest()
    put("pack.json", json.dumps({
        "id": id, "language": "en", "languageName": language, "author": author, "version": "0.1", "game": base["Game"], "form": "release 1",
        "release": {"story_scripts": 0, "story_english_rows": 0,
                    "prebuilt": {"parts": ["L1 catalog", "L2 scene texts", "L3 code literals"], "client": base["Client"],
                                 "files": {n: sha(d) for n, d in sorted(pre.items())}}}}, ensure_ascii=False, indent=2) + "\n")
    return parts


def _scenes(text, scripts):
    ""
    out, seen, used = [], set(), set()
    for line in (text or "").splitlines()[1:]:
        c = line.split("\t")
        if len(c) < 4:
            continue
        mine = [s for s in c[3].split() if s in scripts and s not in seen]
        seen.update(mine)
        no = re.sub(r"[^A-Za-z0-9._-]", "_", c[2]).strip("._-") or "scene"
        name = no if no not in used else "%s_%s" % (no, re.sub(r"\D", "", c[1]))
        used.add(name)
        if mine:
            out.append((no.rsplit("-", 1)[0], name, mine))
    rest = {}
    for s in sorted(set(scripts) - seen):
        rest.setdefault(s.split("/")[0], []).append(s)
    return out + [("other", folder, mine) for folder, mine in sorted(rest.items())]


def _story_reference(names, read):
    ""
    out = {}
    for n in names:
        m = re.fullmatch(r"story/([^/]+)/([^/_][^/]*)\.tsv", n)
        for line in read(n).split("\n")[1:] if m else ():
            c = line.split("\t", 3)
            if len(c) == 4:
                out["%s/%s:%s:%s" % (m[1], m[2], c[0], c[1])] = c[3]
    return out


def make(ctx, key, id, language, author, log):
    ""
    refuse = lambda message: {"Ok": False, "Message": message}
    id, language, author = (id or "").strip(), _plain(language, 40), _plain(author) or "the maker of this pack"
    if not language:
        return refuse("give the language a name, for example English")
    if not custom.safe_id(id) or not packs.SAFE_PART.fullmatch(id) or same_text(id, "installed"):
        return refuse("the short name may only have letters without accents, digits, dots, - and _ (for example my-english)")
    all_, home = packs.all_packs(ctx), ctx.player.packs_dir
    target, stage = os.path.join(home, id), os.path.join(home, ".new")
    if os.path.lexists(target) or any(same_text(p["Id"], id) for p in all_):
        return refuse("there is a pack named %s already" % id)
    base = next((p for p in all_ if same_text(p["Key"], key)), None)
    if not base or base["Gone"] or not base["Prebuilt"]:
        return refuse("a pack that is here is needed as the pattern: choose one in the list, for example the English pack")
    if not ctx.player.asset_folders:
        return refuse("choose your asset folders first (Setup page, 2): the Japanese story is read from your own files")
    scripts = find_scripts(ctx.player.asset_folders)
    if not scripts:
        return refuse("your asset folders have no story files (Common\\Asset\\Utage)")
    try:
        if os.path.lexists(stage):
            files.delete_folder(stage)
        os.makedirs(stage)
        log("the menus, names and titles (pattern: %s)..." % base["Key"])
        names, read = _reader(base)
        sheets = {}
        for f in _template(names, read, stage, base, id, language, author):
            for row in f.rows:
                r = sheets.setdefault(f.sheet, {}).setdefault(row[0], [*row, ""])
                r[3] = r[3] or row[3]
        work = os.path.join(stage, WORK)
        for sheet, rows in sheets.items():
            write_sheet(os.path.join(work, sheet + ".tsv"), rows.values())
        log("the story from your own files: %d files (about half a minute)..." % len(scripts))
        known, lines, bad, scenes = _story_reference(names, read), 0, 0, 0
        for chapter, name, mine in _scenes(read("story/scene_scripts.tsv"), scripts):
            rows = []
            for s in mine:
                try:
                    with open(scripts[s], "rb") as h:
                        found = script_rows(decode_script(h.read()))
                except (OSError, ValueError, IndexError, struct.error):
                    bad += 1
                    continue
                for row, check, what, ja in found:
                    k = "%s:%d:%s" % (s, row, check)
                    rows.append((k, what, ja, known.get(k, ""), ""))
            if rows:
                write_sheet(os.path.join(work, "story", chapter, name + ".tsv"), rows)
                lines, scenes = lines + len(rows), scenes + 1
        if bad:
            log("%d story file(s) could not be read and are left out" % bad)
        shutil.copyfile(GUIDE_SOURCE, os.path.join(stage, GUIDE))
        files.rename(stage, target)
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        raise ActionError("the new pack could not be made: %s" % e) from e
    finally:
        if os.path.lexists(stage) and not files.has_links(stage):
            files.delete_folder(stage)
    log("new pack: %s" % target)
    log("%d texts for menus, names, cards, music and titles, %d story lines in %d scenes. Fill in the column \"translation\" of the tables in %s, then press Install."
        % (sum(map(len, sheets.values())), lines, scenes, os.path.join(target, WORK)))
    return {"Ok": True, "Key": next((p["Key"] for p in packs.all_packs(ctx) if p["Own"] and same_text(p["Source"], target)), None), "Folder": target}



STORY_KEY = re.compile(r"([A-Za-z0-9_-]{1,64})/([A-Za-z0-9_-]{1,64}):(\d{1,6}):([0-9a-f]{12})")


def _collect_part(folder, sheet, log):
    ""
    path = os.path.join(folder, WORK, sheet + ".tsv")
    if not os.path.isfile(path):
        return 0, 0
    known = {}
    parts = {}
    for s, name, what, same in PARTS:
        if s == sheet and os.path.isfile(os.path.join(folder, *name.split("/"))):
            f = parts[name] = PackFile(s, name, what, same, read_text(os.path.join(folder, *name.split("/"))))
            for r in f.rows:
                known.setdefault(r[0], []).append(r)
    lost, own = [], 0
    for r in read_sheet(path):
        rows = known.get(r["key"])
        if not r["key"] and r["japanese"] and r["translation"]:
            f = parts.get(NEW_ROWS.get((sheet, r["where"] or (MENU if sheet == "menus" else ""))))
            if f:
                there = next((x for x in f.rows if x[1] == (r["where"] or MENU) and x[2] == r["japanese"]), None)
                if not there:
                    f.add(r["where"] or MENU, r["japanese"])
                    there = f.rows[-1]
                    known.setdefault(there[0], []).append(there)
                rows, own = [there], own + 1
        if rows:
            for x in rows:
                x[3] = r["translation"]
        elif r["translation"]:
            lost.append(str(r["line"]))

    db, story = parts.get("db/character_names.tsv"), parts.get("story/names.tsv")
    if db and story:
        there = {r[2]: r for r in story.rows if r[1] == "name"}
        for r in db.rows:
            if r[1] == "name" and r[3]:
                if r[2] not in there:
                    story.add("name", r[2])
                    there[r[2]] = story.rows[-1]
                there[r[2]][3] = r[3]
    if lost:
        log("%s.tsv: %d line(s) are not used, their key or \"where\" is not known: %s" % (sheet, len(lost), ", ".join(lost[:10])))
    for name, f in parts.items():
        _write(os.path.join(folder, *name.split("/")), f.text())
    if own:
        log("%s.tsv: %d line(s) of your own" % (sheet, own))
    return sum(bool(v[0][3]) for v in known.values()), len(known)


def _collect_story(folder, log):
    ""
    scripts, total, lost = {}, 0, 0
    for d, _, names in os.walk(os.path.join(folder, WORK, "story")):
        for n in sorted(names):
            if not n.lower().endswith((".tsv", ".txt")) or n.startswith(("~", ".")):
                continue
            for r in read_sheet(os.path.join(d, n)):
                m = STORY_KEY.fullmatch(r["key"])
                if not m:
                    lost += bool(r["translation"])
                    continue
                total += 1
                mine = scripts.setdefault((m[1], m[2]), {})
                if r["translation"]:
                    mine[int(m[3])] = (m[4], r["translation"])
    for (sub, script), rows in scripts.items():
        path = os.path.join(folder, "story", sub, script + ".tsv")
        if rows:
            _write(path, "row\tja\tsource_id\tenglish\n" + "".join("%d\t%s\t%s\t%s\n" % (n, c, SOURCE_ID, t) for n, (c, t) in sorted(rows.items())))
        elif os.path.isfile(path):
            os.remove(path)
    if lost:
        log("story: %d line(s) are not used, their key was changed" % lost)
    return sum(map(len, scripts.values())), total


def has_work(folder):
    return bool(folder) and os.path.isdir(os.path.join(folder, WORK))


def collect(folder, log):
    ""
    if not has_work(folder):
        return
    if files.has_links(folder):
        raise ActionError("%s holds links: not changed" % folder)
    try:
        said = []
        for sheet in dict.fromkeys(p[0] for p in PARTS):
            done, total = _collect_part(folder, sheet, log)
            if total:
                said.append("%s %s of %s" % (sheet, "{:,}".format(done), "{:,}".format(total)))
        done, total = _collect_story(folder, log)
        said.append("story lines %s of %s" % ("{:,}".format(done), "{:,}".format(total)))
        path = os.path.join(folder, "pack.json")
        j = json.loads(read_text(path))
        built = [d for d in subfolders(os.path.join(folder, "story"))]
        counts = [read_text(e.path).count("\n") - 1 for d in built for e in os.scandir(d) if e.name.endswith(".tsv") and not e.name.startswith("_")]
        j["release"].update(story_scripts=len(counts), story_english_rows=sum(counts))
        _write(path, json.dumps(j, ensure_ascii=False, indent=2) + "\n")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise ActionError("the worksheets could not be read: %s" % e) from e
    log("translated: %s" % ", ".join(said))


def share(ctx, key, path, log):
    ""
    p = next((x for x in packs.all_packs(ctx) if x["Own"] and same_text(x["Key"], key)), None)
    if not p:
        return {"Ok": False, "Message": "%s is not a pack of your own" % (key or "")}
    if not path or not path.lower().endswith(".zip"):
        return {"Ok": False, "Message": "choose a .zip file to write"}
    src = p["Source"]
    if inside(path, src) or files.has_links(src):
        return {"Ok": False, "Message": "the zip cannot be written into the pack's own folder, and the pack may not hold links"}
    collect(src, log)
    n, new = 0, path + ".new"
    try:
        with zipfile.ZipFile(new, "w", zipfile.ZIP_DEFLATED) as z:
            for d, subs, names in os.walk(src):
                if d == src:
                    subs[:] = [s for s in subs if s.lower() != WORK]
                for f in sorted(names):
                    if f == GUIDE or f.endswith(".tmp"):
                        continue
                    full = os.path.join(d, f)
                    z.write(full, "%s/%s" % (p["Id"], os.path.relpath(full, src).replace(os.sep, "/")))
                    n += 1
        os.replace(new, path)
    except (OSError, ValueError) as e:
        if os.path.exists(new):
            os.remove(new)
        raise ActionError("%s could not be written: %s" % (path, e)) from e
    log("%s: %d files, %s KB. Others add it with \"Add ...\" on the Language page." % (path, n, "{:,}".format(os.path.getsize(path) // 1024)))
    if has_work(src):
        log("Not in it: the folder %s, which holds the game's own Japanese story. Keep it, and do not pass it on." % WORK)
    return {"Ok": True, "Path": path, "Files": n}

""







import hashlib
import json
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    try:
        with open(os.path.join(HERE, "module.json"), encoding="utf-8") as f:
            m = json.load(f)
        name = m["zip"]
        if os.path.basename(name) != name:
            raise ValueError("zip is not a plain file name")
    except (OSError, ValueError, KeyError) as e:
        print(f"fail: module.json unreadable: {e}")
        return 1
    print(f"version: {m.get('version', '?')}")
    path = os.path.join(HERE, name)
    if not os.path.isfile(path):
        print(f"fail: missing {name}")
        return 1
    if sha256_file(path) != str(m.get("zipSha256", "")).lower():
        print(f"fail: changed {name}")
        return 1
    fails = 0
    try:
        z = zipfile.ZipFile(path)
        inner = json.loads(z.read("module.json").decode("utf-8"))
        listed = inner.get("files", {})
        have = {i.filename for i in z.infolist() if not i.filename.endswith("/")}
        for rel, want in listed.items():
            if rel not in have:
                print(f"fail: missing in the zip: {rel}")
                fails += 1
                continue
            h = hashlib.sha256()
            with z.open(rel) as f:
                for b in iter(lambda: f.read(1 << 20), b""):
                    h.update(b)
            if h.hexdigest() != want:
                print(f"fail: changed in the zip: {rel}")
                fails += 1
        for rel in sorted(have - set(listed) - {"module.json"})[:20]:
            print(f"fail: not part of the module: {rel}")
            fails += 1
        if not fails:
            print(f"ok: {inner.get('id')} {inner.get('version')}: {len(listed)} files in {name}, as built")
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as e:
        print(f"fail: {name}: {e}")
        return 1
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())

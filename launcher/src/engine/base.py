""
import hashlib
import json
import os
import subprocess

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class ActionError(Exception):
    ""


def read_text(path):
    ""
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def read_json(path):
    return json.loads(read_text(path))


def resolve(base, path):
    ""
    if not path:
        return None
    return os.path.normpath(os.path.join(base, path))


def same_text(a, b):
    ""
    return a is not None and b is not None and str(a).lower() == str(b).lower()


def file_sha1(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha1").hexdigest()


def module_part(folder, *prefixes):
    ""
    try:
        listed = read_json(os.path.join(folder, "module.json"))["files"]
        part = sorted("%s %s" % (n, s) for n, s in listed.items() if n.startswith(prefixes))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return hashlib.sha256("\n".join(part).encode()).hexdigest() if part else None


def subfolders(path):
    ""
    try:
        with os.scandir(path) as it:
            return sorted((e.path for e in it if e.is_dir()), key=lambda p: os.path.basename(p).lower())
    except OSError:
        return []


def decode(raw, program=""):
    ""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        python = os.path.basename(program).lower().startswith("py")
        return raw.decode(("mbcs" if python else "oem") if os.name == "nt" else "latin-1", "replace")


def run(argv, env, stderr=True):
    ""

    p = subprocess.run(argv, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT if stderr else subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
    return p.returncode, decode(p.stdout, argv[0]).splitlines()

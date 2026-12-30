""

import os
import shutil
import stat
import time

from .base import ActionError


def rename(a, b, how=os.rename):
    ""
    for n in range(20):
        try:
            return how(a, b)
        except PermissionError:
            if n == 19:
                raise
            time.sleep(0.25)


def is_link(path):
    st = os.lstat(path)
    return bool(getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT) or stat.S_ISLNK(st.st_mode)


def has_links(folder):
    ""
    try:
        if is_link(folder):
            return True
        with os.scandir(folder) as it:
            return any(has_links(e.path) if e.is_dir(follow_symlinks=False) else is_link(e.path) for e in it)
    except OSError:
        return True


def delete_folder(folder):
    if has_links(folder):
        raise ActionError("%s holds links: not deleted" % folder)
    shutil.rmtree(folder)


def copy_folder(src, dst, leave=()):
    ""
    if os.path.lexists(dst):
        raise ActionError("%s is already there: nothing copied" % dst)
    try:
        shutil.copytree(src, dst, ignore=lambda d, names: [n for n in names if d == src and n in leave or is_link(os.path.join(d, n))])
    except (OSError, shutil.Error) as e:
        if os.path.isdir(dst):
            shutil.rmtree(dst, ignore_errors=True)
        raise ActionError("copy %s -> %s failed: %s" % (src, dst, e)) from e

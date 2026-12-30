""




import argparse
import ctypes
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import engine
from engine import game

YES_NO, WARNING, FOREGROUND, YES = 0x4, 0x30, 0x10000, 6


def ask(message):
    text = "Not started: %s\n\nOpen the launcher?" % message
    return ctypes.windll.user32.MessageBoxW(None, text, "PROJECT BURST quick start", YES_NO | WARNING | FOREGROUND) == YES


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=None)
    config = ap.parse_args().config
    log = lambda line: None
    try:
        ctx = engine.Context(config)
        os.makedirs(ctx.log_dir, exist_ok=True)

        def log(line):
            with open(os.path.join(ctx.log_dir, "quickstart.log"), "a", encoding="utf-8") as f:
                f.write("[%s] %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S"), line))
        log("---- quick start (%s mode)" % ctx.mode)
        r = engine.quick_start(ctx, log)
        if r["Ok"]:
            game.wait_until_closed(ctx, log)
            return 0
        message = r["Message"]
    except Exception as e:
        message = str(e) or type(e).__name__
    log("not started: %s" % message)
    if ask(message):
        subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "launcher.py")] + (["--config", config] if config else []))
    return 1


if __name__ == "__main__":
    sys.exit(main())

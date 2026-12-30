""




import os
import sys
import threading

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import engine


class BackendError(Exception):
    ""


class Backend:
    actions = sorted(engine.ACTIONS)

    def __init__(self, config=None, env=None):
        self.config = config
        self.env = env
        self.ctx = None
        self._running = threading.Lock()

    @property
    def mode(self):
        return self.ctx.mode if self.ctx else None

    def start(self):
        try:
            self.ctx = engine.Context(self.config, self.env)
        except Exception as e:
            raise BackendError("the launcher's config cannot be read: %s" % _text(e)) from e
        try:
            engine.follow_move(self.ctx, lambda line: None)
        except (engine.ActionError, OSError):
            pass

    def alive(self):
        return self.ctx is not None

    def progress(self):
        ""
        return self.ctx.progress if self.ctx else None

    def cancel(self):
        ""
        if self.ctx:
            self.ctx.cancel.set()

    def cancel_work(self):
        ""
        if self.ctx:
            engine.cancel_children(self.ctx)

    def start_again(self):
        ""
        engine.ownupdate.start_again(self.ctx)

    def close(self):
        ""
        ctx, self.ctx = self.ctx, None
        if ctx:
            engine.end_children(ctx)
            if self._running.acquire(timeout=10):
                self._running.release()

    def call(self, fn, args=None, on_log=None):
        ""
        action = engine.ACTIONS.get(fn)
        if action is None:
            raise BackendError("unknown action '%s'" % fn)
        with self._running:
            ctx = self.ctx
            if ctx is None:
                raise BackendError("the engine is not running")
            ctx.cancel.clear()
            try:
                return action(ctx, args or {}, on_log or (lambda line: None))
            except Exception as e:
                raise BackendError(_text(e)) from e


def _text(e):
    ""
    return str(e) if isinstance(e, engine.ActionError) else "%s: %s" % (type(e).__name__, e)

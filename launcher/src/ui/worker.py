""





import queue
import sys
import threading


class Worker:
    def __init__(self, root, backend, on_log=None, on_busy=None):
        self.root = root
        self.backend = backend
        self.on_log = on_log
        self.on_busy = on_busy
        self._jobs = queue.Queue()
        self._ui = queue.Queue()
        self.pending = 0
        self._closing = False
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        self.root.after(40, self.poll)


    def run(self, fn, done=None, fail=None, log=None):
        ""

        self.pending += 1
        self._notify()
        self._jobs.put((fn, done, fail, log))

    def call(self, name, args=None, done=None, fail=None, log=None):
        ""
        self.run(lambda lg: self.backend.call(name, args, on_log=lg), done, fail, log)

    def close(self):
        self._closing = True
        self._jobs.put(None)


    def _notify(self):
        if self.on_busy:
            self.on_busy(self.pending)

    def _loop(self):
        while True:
            job = self._jobs.get()
            if job is None:
                return
            fn, done, fail, log = job
            lg = lambda line, log=log: self._ui.put(("log", line, log))
            try:
                res = fn(lg)
                self._ui.put(("done", res, done))
            except Exception as e:
                self._ui.put(("fail", e, fail))

    def poll(self):
        try:
            while not self._closing:
                try:
                    item = self._ui.get_nowait()
                except queue.Empty:
                    break
                try:
                    self._deliver(*item)
                except Exception:
                    self.root.report_callback_exception(*sys.exc_info())
        finally:
            if not self._closing:
                self.root.after(40, self.poll)

    def _deliver(self, kind, payload, cb):
        if kind == "log":
            if self.on_log:
                self.on_log(payload)
            if cb:
                cb(payload)
            return
        self.pending -= 1
        self._notify()
        if kind == "done" and cb:
            cb(payload)
        elif kind == "fail":
            if cb:
                cb(payload)
            elif self.on_log:
                self.on_log("ERROR: %s" % payload)

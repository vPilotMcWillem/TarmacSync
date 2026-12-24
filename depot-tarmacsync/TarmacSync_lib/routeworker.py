# -*- coding: utf-8 -*-
"""Where the heavy work runs (airport data, route planner, map): in ONE separate Python process that stays, as TarmacPilot's geoworker.py does.  Inside
X-Plane a background thread hardly gets time, because Python is only free while callbacks run.

One request is worked on at a time, the others wait their turn (an airport first).  The plugin writes a request (8 bytes length + pickle) to the process and, from the flight loop, takes what has arrived:
it never waits and needs no thread for it.  The process ends when the pipe closes (plugin stopped, X-Plane gone).
Without a separate Python (XPPython3 ships one) the same work runs in a thread.  Plain data both ways, no X-Plane calls."""
import importlib
import os
import pickle
from collections import deque
import subprocess
import sys
import threading
import time
import traceback

TIMEOUT_S = 90.0            # a big airport: read and planned well within this
PIPE_BYTES = 8 * 1024 * 1024
FAILURES = 3                # so often a process that failed is started again, then the thread does the work
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)


def _frame(value):
    data = pickle.dumps(value, pickle.HIGHEST_PROTOCOL)
    return len(data).to_bytes(8, "little") + data


def _pipe():
    """(our reading end, the end for the process).  Windows: with room for a whole map, so one poll takes it all."""
    if os.name == "nt":
        import _winapi
        import msvcrt
        read, write = _winapi.CreatePipe(None, PIPE_BYTES)
        ours, theirs = msvcrt.open_osfhandle(read, os.O_RDONLY), msvcrt.open_osfhandle(write, 0)
    else:
        ours, theirs = os.pipe()
    return os.fdopen(ours, "rb", 0), theirs


def _waiting(pipe):
    """Bytes that can be read now without waiting; -1: the other side is gone."""
    fd = pipe.fileno()
    if os.name == "nt":
        import ctypes
        import msvcrt
        from ctypes import wintypes
        count = wintypes.DWORD()
        peek = ctypes.windll.kernel32.PeekNamedPipe
        peek.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD),
                         ctypes.c_void_p]
        return count.value if peek(msvcrt.get_osfhandle(fd), None, 0, None, ctypes.byref(count), None) else -1
    import select
    return 65536 if select.select([fd], [], [], 0)[0] else 0


class Backend:
    """One request at a time.  send() hands it over, poll() (flight loop) calls back with what came: {"early": ..} any
    number of times, then {"answer": ..} or {"error": text}.  {"stage": text} lines are written to the log here."""

    def __init__(self, handler, find_exe):
        self.handler, self.find_exe = handler, find_exe       # handler(job, send): the work, for the thread
        self.proc, self.thread, self.callback = None, None, None
        self.inbox, self.buf, self.since, self.failures = [], bytearray(), 0.0, 0
        self.said, self.queue, self.out, self.doing = set(), deque(), None, None

    def busy(self):
        """Work the bar waits for.  A look at the traffic is not: it answers at once and nothing depends on it."""
        return (self.callback is not None and self.doing != "traffic") or any(j["do"] != "traffic" for j, _c in self.queue)

    def pending(self, do=None):
        """Anything (or a request of this kind) not answered yet."""
        if do is None:
            return self.callback is not None or bool(self.queue)
        return (self.callback is not None and self.doing == do) or any(j["do"] == do for j, _c in self.queue)

    def say(self, text, once=None):
        if once is None or once not in self.said:
            self.said.add(once)
            print("TarmacSync: " + text)

    def send(self, job, callback):
        """An airport goes before what already waits: the bar needs it first."""
        (self.queue.appendleft if job["do"] == "airport" else self.queue.append)((job, callback))
        self._next()
        return True

    def _next(self):
        if self.callback is not None or not self.queue:
            return
        exe = self.find_exe(self.queue[0][0]["root"]) if self.failures < FAILURES else None
        if exe == "wait":                               # findpython.WAIT: poll() asks again
            return
        job, callback = self.queue.popleft()
        self.callback, self.since, self.doing = callback, time.monotonic(), job["do"]
        if exe:
            try:
                self._write(exe, job)
                self.thread = None
            except Exception as exc:                    # noqa - gone or not startable: a new one next time
                self._fail("could not use the separate Python (%r)" % (exc,))
        else:
            self.say("no separate Python: the work is done in X-Plane itself (slow)", "no exe")
            self._in_thread(dict(job, thread=True))

    def _write(self, exe, job):
        if self.proc is None or self.proc.poll() is not None:
            self.kill()
            self.out, theirs = _pipe()
            try:
                from . import findpython            # here: the separate process runs this file by itself
                self.proc = subprocess.Popen([exe, *findpython.options(), os.path.abspath(__file__), "--serve"], stdin=subprocess.PIPE,
                                             env=findpython.environment(),
                                             stdout=theirs, stderr=subprocess.DEVNULL, bufsize=0, creationflags=FLAGS)
            finally:
                os.close(theirs)
            self.say("route planner started as a separate process (%d)" % self.proc.pid, "started %d" % self.proc.pid)
        self.buf = bytearray()
        data = memoryview(_frame(job))
        while data:
            data = data[self.proc.stdin.write(data):]

    def _in_thread(self, job):
        inbox = self.inbox = []

        def work():
            try:
                inbox.append({"answer": self.handler(job, inbox.append)})
            except Exception:                           # noqa - a strange airport never stops X-Plane
                inbox.append({"error": traceback.format_exc()})
        self.thread = threading.Thread(target=work, name="TarmacSync-route", daemon=True)
        self.thread.start()

    def _arrived(self):
        """The messages that are there now (never waits for the process)."""
        if self.thread is not None:
            out = []
            while self.inbox:
                out.append(self.inbox.pop(0))
            return out
        if self.proc is None:
            return []
        tries = 0
        while True:
            n = _waiting(self.out)
            if n > 0:
                self.buf += os.read(self.out.fileno(), min(n, PIPE_BYTES))
                continue
            need = 8 + int.from_bytes(self.buf[:8], "little") if len(self.buf) >= 8 else 8
            if n < 0 or not self.buf or len(self.buf) >= need or tries >= 20:
                break
            tries += 1
            time.sleep(0.0005)                          # in the middle of a message: the rest follows at once
        out = []
        while len(self.buf) >= 8:
            size = int.from_bytes(self.buf[:8], "little")
            if len(self.buf) < 8 + size:
                break
            out.append(pickle.loads(bytes(self.buf[8:8 + size])))
            del self.buf[:8 + size]
        if not out and (n < 0 or self.proc.poll() is not None):
            out.append({"error": "the route planner process ended"})
            self.failures += 1
            self.kill()
        return out

    def poll(self):
        """True when something was handed to the callback."""
        self._next()
        if self.callback is None:
            return False
        messages = self._arrived()
        for message in messages:
            if "stage" in message:
                self.say(message["stage"])
                continue
            callback = self.callback
            if callback is None:
                break
            if "early" not in message:
                self.callback = None
            callback(message)
        if self.callback and self.thread is None and not messages and time.monotonic() - self.since > TIMEOUT_S:
            self._fail("the route planner took too long")          # the slow thread is given all the time it needs
        self._next()
        return bool(messages)

    def _fail(self, why):
        self.failures += 1
        self.kill()
        callback, self.callback = self.callback, None
        if callback:
            callback({"error": why})

    def kill(self):
        proc, self.proc = self.proc, None
        if proc is None:
            return
        for pipe in (proc.stdin, self.out):
            try:
                pipe.close()
            except Exception:                           # noqa
                pass
        try:
            proc.kill()
            proc.wait(timeout=1.0)
        except Exception:                               # noqa
            pass

    def stop(self):
        self.queue.clear()
        self.callback = None
        self.kill()


def serve(handler):
    """The separate process: one request after the other, until the plugin closes the pipe."""
    inp, out = sys.stdin.buffer, sys.stdout.buffer
    sys.stdout = sys.stderr                             # nothing else may end up in the answers

    def read(n):
        data = b""
        while len(data) < n:
            part = inp.read(n - len(data))
            if not part:
                raise EOFError
            data += part
        return data

    def send(message):
        out.write(_frame(message))
        out.flush()

    try:
        while True:
            job = pickle.loads(read(int.from_bytes(read(8), "little")))
            try:
                reply = {"answer": handler(job, send)}
            except Exception:                           # noqa
                reply = {"error": traceback.format_exc()}
            send(reply)
    except (EOFError, OSError):
        return                                          # the plugin or X-Plane is gone


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    product = os.path.dirname(here)                     # .../TarmacSync
    sys.path = [p for p in sys.path if os.path.abspath(p or ".") != here]
    sys.path.insert(0, os.path.dirname(product))
    serve(importlib.import_module(os.path.basename(product) + ".TarmacSync_lib.ownroute").handle)

# -*- coding: utf-8 -*-
"""Heavy work in a background thread must really stay in the background.

In X-Plane every Python thread shares one engine (the global interpreter lock): while a background thread computes, each of
X-Plane's calls into Python has to wait for it, and the frame rate drops.  Heavy loops therefore call breathe(): after a
short slice of work the thread sleeps a moment and X-Plane runs freely.  On X-Plane's own thread breathe() does nothing."""
import threading
import time

SLICE_S = 0.0012            # work at most this long ...
PAUSE_S = 0.0022            # ... then give X-Plane this long
CHECK_EVERY = 16            # the clock is read once per this many calls: breathe() must cost next to nothing

_local = threading.local()


def background_thread():
    """True in a thread that must give way (every TarmacPilot worker thread)."""
    known = getattr(_local, "background", None)
    if known is None:
        known = _local.background = threading.current_thread().name.lower().startswith("tarmacpilot")
        _local.calls, _local.since = 0, time.perf_counter()
    return known


def breathe(weight=1):
    if not background_thread():
        return
    _local.calls += weight
    if _local.calls < CHECK_EVERY:
        return
    _local.calls = 0
    now = time.perf_counter()
    if now - _local.since >= SLICE_S:
        time.sleep(PAUSE_S)
        _local.since = time.perf_counter()

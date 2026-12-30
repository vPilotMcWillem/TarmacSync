# -*- coding: utf-8 -*-
"""What was worked out before, kept in Output/TarmacSync/cache so it is there at once the next time: per airport the lists
(ICAO.json, written by aptdata), the taxi network (ICAO.net), the map (ICAO.map), the last route (ICAO.route), where the
last pushback ended (ICAO.push) and the taxiway names of OpenStreetMap (ICAO.osm).

Every file starts with what it was made from (the apt.dat: path, size, time) and by which code (a hash of the source files of
that kind, so a new version rebuilds only what it changed).  The files are pickles read by a reader that accepts only plain
data and the route planner's own classes: nothing in such a file can call anything else.  Written to a temporary file and
moved into place; a damaged or old file is simply made again.  The last used KEEP airports are kept.  No X-Plane calls."""
import collections
import hashlib
import io
import os
import pickle

HERE = os.path.dirname(os.path.abspath(__file__))
KEEP = 20
KINDS = ("json", "net", "map", "route", "push", "osm")
MAX_BYTES = 64 * 1024 * 1024
_SAFE = {("array", "array"), ("array", "_array_reconstructor"), ("collections", "deque"), ("collections", "defaultdict"),
         ("collections", "OrderedDict"), ("collections", "Counter"), ("builtins", "set"), ("builtins", "frozenset")}
_CODE = {}


def folder(root):
    return os.path.join(root, "Output", "TarmacSync", "cache")


def file_signature(path):
    try:
        st = os.stat(path)
    except (OSError, TypeError, ValueError):
        return None
    return [os.path.abspath(path), st.st_size, int(st.st_mtime)]


def code(*names):
    """A short hash of these source files (a folder: all its .py files), relative to TarmacSync_lib."""
    if names not in _CODE:
        digest = hashlib.sha1()
        for name in names:
            path = os.path.join(HERE, name)
            files = [os.path.join(path, f) for f in sorted(os.listdir(path)) if f.endswith(".py")] if os.path.isdir(path) else [path]
            for f in files:
                with open(f, "rb") as h:
                    digest.update(h.read().replace(b"\r\n", b"\n"))
        _CODE[names] = digest.hexdigest()[:12]
    return _CODE[names]


class _Reader(pickle.Unpickler):
    def find_class(self, module, name):
        if (module, name) in _SAFE:
            return super().find_class(module, name)
        ours = __name__.rsplit(".", 1)[0] + ".route."
        if module.startswith(ours) and "." not in name:
            found = super().find_class(module, name)
            if isinstance(found, type) and found.__module__ == module:       # a class of that module, never a function
                return found
        raise pickle.UnpicklingError("not allowed in a cache file: %s.%s" % (module, name))


def load(root, icao, kind):
    """(what it was made from, the data) or None."""
    path = os.path.join(folder(root), "%s.%s" % (icao, kind))
    try:
        with open(path, "rb") as f:
            raw = f.read(MAX_BYTES)
        meta, data = _Reader(io.BytesIO(raw)).load()
        os.utime(path)
        return meta, data
    except Exception:                               # noqa - missing, damaged or from another Python: made again
        return None


def save(root, icao, kind, meta, data):
    path = os.path.join(folder(root), "%s.%s" % (icao, kind))
    tmp = "%s.%d.tmp" % (path, os.getpid())
    try:
        raw = pickle.dumps((meta, data), pickle.HIGHEST_PROTOCOL)
        os.makedirs(folder(root), exist_ok=True)
        with open(tmp, "wb") as f:
            f.write(raw)
        os.replace(tmp, path)
    except Exception:                               # noqa - no cache then
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False
    prune(folder(root))
    return True


def prune(where, keep=KEEP):
    """Only the `keep` airports used last stay."""
    try:
        used = collections.defaultdict(list)
        for name in os.listdir(where):
            icao, _dot, kind = name.partition(".")
            if kind in KINDS:
                used[icao].append(os.path.join(where, name))
        old = sorted(used.values(), key=lambda files: max(os.path.getmtime(f) for f in files), reverse=True)[keep:]
        for files in old:
            for f in files:
                os.remove(f)
    except OSError:
        pass

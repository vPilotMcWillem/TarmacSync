# -*- coding: utf-8 -*-
"""One airport from X-Plane's apt.dat, for the TarmacSync settings lists and the stand-alone taxi bar.

Only real data, nothing invented:
  stands    row 1300 (name, position, kind) and 1301 (biggest aircraft, use, airlines)
  runways   row 100  (both ends with their thresholds)
  holds     per runway end, for departure: the taxiways (row 1202, not 'runway') with a row 1204 'departure' hold-short
            zone of that runway from which you really enter its strip, and whose entry is nearest to this threshold (none
            so: all entries); position = the zone node farthest from the runway centre line; "left" = metres of runway
            from the entry; sorted from the start of the take-off run
  exits     per runway end, for arrival: the names of the taxiways that lead off that runway in landing direction
            (a runway that has none that way: all that lead off it)
  taxiways  every taxiway name of row 1202 with its edges (for the VIA check and "which taxiway am I on")

Where an airport stands in a big apt.dat is remembered (with the file it was read from, and in an index made once per
file in the background), so the file is not searched again.

The files are searched in the order X-Plane uses them (as TarmacPilot airport.apt_files does; copied so TarmacSync also
works without TarmacPilot). The first package that has the airport wins. The result is cached per ICAO, keyed by the
size and time of the apt.dat it came from. Pure Python, no X-Plane calls: runs in a background thread."""
import bisect
import hashlib
import json
import math
import mmap
import os
import random
import re

from . import store

CACHE_VERSION = 4
STILL_GOOD = (3, 4)         # the stands, runways and taxiways of these versions are the same: shown while they are read again
INDEX_MIN_BYTES = 20 * 1024 * 1024
ENTRY_WALK_M = 400.0        # from a hold-short zone to the runway over the same or unnamed pieces
OTHER_WALK_M = 250.0        # ... or, when that never gets there, over another taxiway straight towards the runway
SAME_PLACE_M = 50.0         # a holding point without a number this close to a numbered one is the same place
EXIT_WALK_M = 400.0
EXIT_MIN_M, EXIT_MIN_PART = 900.0, 0.4      # no exit this soon after the threshold (as the route's arrivalplan) / short runways
NAME_JUNK = re.compile(r"^(GATE|STAND|STAND NO\.?|PARKING|RAMP|POS(ITION)?)\s+", re.I)


def apt_files(root):
    """apt.dat files in the order X-Plane uses them: scenery_packs.ini, Global Airports, the default."""
    files = []
    try:
        with open(os.path.join(root, "Custom Scenery", "scenery_packs.ini"), encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("SCENERY_PACK ") and not line.startswith("SCENERY_PACK_DISABLED"):
                    rel = line[len("SCENERY_PACK "):].strip().replace("\\", "/")
                    base = rel if os.path.isabs(rel) else os.path.join(root, *rel.strip("/").split("/"))
                    files.append(os.path.join(base, "Earth nav data", "apt.dat"))
    except OSError:
        pass
    files.append(os.path.join(root, "Global Scenery", "Global Airports", "Earth nav data", "apt.dat"))
    files.append(os.path.join(root, "Resources", "default scenery", "default apt dat", "Earth nav data", "apt.dat"))
    seen, out = set(), []
    for p in files:
        key = os.path.normcase(os.path.abspath(p))
        if key not in seen and os.path.isfile(p):
            seen.add(key)
            out.append(p)
    return out


def find_block(path, icao, cache=None):
    """The lines of airport `icao` in one apt.dat file (list of split rows), or None.  cache: the cache folder."""
    found = locate(path, icao, cache)
    return rows_of(found[0]) if found else None


def rows_of(data):
    """The rows below the airport's own header line."""
    return [line.split() for line in data.decode("utf-8", "replace").splitlines()[1:] if line.strip()]


def _head(code):
    return re.compile(rb"(?:^|\n)1[ \t]+-?\d+[ \t]+\d+[ \t]+\d+[ \t]+" + code + rb"(?=[ \t\r\n])")


def _index_file(path, cache):
    return os.path.join(cache, "index-%s.idx" % hashlib.sha1(os.path.normcase(os.path.abspath(path)).encode()).hexdigest()[:12])


_INDEX = {}                                         # index file -> what is in it


def _indexed(path, cache):
    """{icao: [start, stop]} of this apt.dat from its index, or None without a valid one."""
    name = _index_file(path, cache)
    signature = store.file_signature(path)
    data = _INDEX.get(name)
    if not data or data.get("signature") != signature:
        try:
            with open(name, encoding="utf-8") as f:
                data = _INDEX[name] = json.load(f)
        except (OSError, ValueError):
            return None
    return data.get("at") if isinstance(data, dict) and data.get("signature") == signature else None


def locate(path, icao, cache=None, at=None):
    """(the bytes of airport `icao` in this apt.dat, [start, stop]) or None.  at: where it was last time (checked)."""
    code = re.escape(icao.encode("ascii"))
    index = _indexed(path, cache) if cache else None
    if at is None and index is not None:
        if icao not in index:
            return None
        at = index[icao]
    try:
        with open(path, "rb") as f:
            if at:
                f.seek(at[0])
                data = f.read(at[1] - at[0])
                first = data[:200].split(None, 5)
                if len(data) == at[1] - at[0] and first[:1] == [b"1"] and first[4:5] == [icao.encode("ascii")]:
                    return data, at
            if os.fstat(f.fileno()).st_size == 0:
                return None
            with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
                hit = _head(code).search(m)
                if not hit:
                    return None
                begin = hit.start() + (1 if m[hit.start():hit.start() + 1] == b"\n" else 0)
                stop = re.compile(rb"\n(?:1|16|17|99)[ \t\r\n]").search(m, m.find(b"\n", begin))
                at = [begin, stop.start() if stop else len(m)]
                data = m[at[0]:at[1]]
    except (OSError, ValueError):
        return None
    return data, at


def index(path, cache, pause=lambda: None):
    """Once per apt.dat file, in the background: where every airport in it starts and ends."""
    if _indexed(path, cache) is not None:
        return False
    signature = store.file_signature(path)
    try:
        if not signature or signature[1] < INDEX_MIN_BYTES:
            return False
        mark = re.compile(rb"\n(1|16|17|99)(?:[ \t]+-?\d+[ \t]+\d+[ \t]+\d+[ \t]+(\S+))?(?=[ \t\r\n])")
        at, open_one = {}, None
        with open(path, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
            for n, hit in enumerate(mark.finditer(m)):
                if open_one:
                    at.setdefault(open_one[0], [open_one[1], hit.start()])
                open_one = (hit.group(2).decode("utf-8", "replace"), hit.start() + 1) if hit.group(1) == b"1" and hit.group(2) else None
                if not n % 200:
                    pause()
            if open_one:
                at.setdefault(open_one[0], [open_one[1], len(m)])
        os.makedirs(cache, exist_ok=True)
        name = _index_file(path, cache)
        with open(name + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"signature": signature, "at": at}, f)
        os.replace(name + ".tmp", name)
    except (OSError, ValueError):
        return False
    return True


def _m(lat0, a, b):
    """Local flat metres (east, north) of point b=(lat, lon) seen from a=(lat, lon)."""
    k = math.cos(math.radians(lat0))
    return ((b[1] - a[1]) * 111320.0 * k, (b[0] - a[0]) * 110540.0)


def parse(rows):
    """Split apt.dat rows of one airport -> the airport dict (see the module text)."""
    stands, runways, nodes, edges = {}, [], {}, []
    cur_edge = last = None
    for q in rows:
        c = q[0]
        try:
            if c == "100" and len(q) >= 20:
                runways.append({"width": float(q[1]), "ends": [{"name": q[8], "lat": float(q[9]), "lon": float(q[10])},
                                         {"name": q[17], "lat": float(q[18]), "lon": float(q[19])}]})
            elif c == "1300" and len(q) >= 7:
                name = " ".join(q[6:]).strip()
                last = None
                if name and name not in stands:
                    last = {"lat": float(q[1]), "lon": float(q[2]), "hdg": float(q[3]), "kind": q[4].lower(), "cats": q[5].lower().split("|")}
                    stands[name] = last
            elif c == "1301" and last is not None:
                last.update(size=(q[1].upper() if len(q) > 1 else ""), use=(q[2].lower() if len(q) > 2 else ""), airlines=[w.lower() for w in q[3:]])
                last = None
            elif c == "1201" and len(q) >= 5:
                nodes[int(q[4])] = (float(q[1]), float(q[2]))
            elif c == "1202" and len(q) >= 5:
                cur_edge = {"a": int(q[1]), "b": int(q[2]), "runway": q[4].startswith("runway"),
                            "name": " ".join(q[5:]).strip(), "dep": [], "oneway": q[3] == "oneway"}
                edges.append(cur_edge)
                continue
            elif c == "1204" and len(q) >= 3 and cur_edge is not None:
                if q[1] == "departure":
                    cur_edge["dep"] += [r for r in q[2].split(",") if r]
                continue
        except (ValueError, IndexError):
            pass
        cur_edge = None
    return build(stands, runways, nodes, edges)


def build(stands, runways, nodes, edges):
    ends = {e["name"]: e for r in runways for e in r["ends"]}
    widths = {e["name"]: r.get("width", 45.0) for r in runways for e in r["ends"]}
    axis = {}                                       # runway end -> (its threshold, the other threshold)
    for r in runways:
        a, b = r["ends"]
        axis[a["name"]] = ((a["lat"], a["lon"]), (b["lat"], b["lon"]))
        axis[b["name"]] = ((b["lat"], b["lon"]), (a["lat"], a["lon"]))
    hold_lists, exit_lists = runway_lists(runways, nodes, edges)
    taxi_edges = []
    for e in edges:
        if e["runway"] or not e["name"]:
            continue
        a, b = nodes.get(e["a"]), nodes.get(e["b"])
        if a and b:
            taxi_edges.append([e["name"], a[0], a[1], b[0], b[1]])
    return {
        "stands": [dict(p, name=n) for n, p in sorted(stands.items(), key=lambda kv: _natural(kv[0]))],
        "runways": [{"name": n, "lat": e["lat"], "lon": e["lon"], "width": widths[n]} for n, e in sorted(ends.items(), key=lambda kv: _natural(kv[0]))],
        "holds": hold_lists,
        "exits": exit_lists,
        "taxiways": sorted({t[0] for t in taxi_edges}, key=_natural),
        "taxi_edges": taxi_edges,
    }


# ---------------------------------------------------------------- holding points and exits of each runway
def runway_lists(runways, nodes, edges):
    """({runway end: departure holding points}, {runway end: exit names}) - see the module text."""
    taxi = [e for e in edges if not e["runway"] and e["a"] in nodes and e["b"] in nodes and e["a"] != e["b"]]
    near, named = {}, {}                            # node -> [(edge, other node)]; node -> a taxiway name there
    for e in taxi:
        e["ends"] = (nodes[e["a"]], nodes[e["b"]])
        for n, o in ((e["a"], e["b"]), (e["b"], e["a"])):
            near.setdefault(n, []).append((e, o))
            if e["name"]:
                named.setdefault(n, e["name"])
    holds, exits = {}, {}
    for r in runways:
        for this, far in (r["ends"], r["ends"][::-1]):
            thr, other = (this["lat"], this["lon"]), (far["lat"], far["lon"])
            length = math.hypot(*_m(thr[0], thr, other))
            if length < 50.0:
                continue
            end, half = this["name"], r.get("width", 45.0) / 2.0
            where = _Frame(thr, other, nodes)
            on = _runway_nodes(end, edges, where, length, half)
            found = _entries(end, taxi, near, named, on, where, length)
            listed = _departure_points(found, length)
            if listed:
                holds[end] = [{"name": name, "lat": nodes[node][0], "lon": nodes[node][1],
                               "left": int(max(0.0, min(length, length - along)))}
                              for along, _hold_along, name, node in listed]
            names = _exit_names(near, on, where, length, half)
            if names:
                exits[end] = names
    return holds, exits


class _Frame(dict):
    """node -> (metres off the centre line of one runway, metres along it from the threshold), worked out when asked."""

    def __init__(self, thr, other, nodes):
        super().__init__()
        self.thr, self.other, self.nodes = thr, other, nodes

    def __missing__(self, n):
        self[n] = _off_axis(self.thr, self.other, self.nodes[n])
        return self[n]


def _runway_key(name):
    return name.strip().upper().lstrip("0")


def _runway_nodes(end, edges, where, length, half):
    """The taxi network nodes on this runway: those of its runway pieces; a runway without any: those inside its strip."""
    want = _runway_key(end)
    on = {n for e in edges if e["runway"] and want in [_runway_key(w) for w in e["name"].split("/")]
          for n in (e["a"], e["b"]) if n in where.nodes}
    if not on:
        on = {n for e in edges for n in (e["a"], e["b"])
              if n in where.nodes and where[n][0] <= half and -10.0 <= where[n][1] <= length + 10.0}
    return {n for n in on if where[n][0] <= half + 60.0 and -100.0 <= where[n][1] <= length + 100.0}


def _walk(near, starts, on, limit, may):
    """The first runway node reached from `starts` over the pieces may(edge, from, to) allows, else None."""
    queue = sorted((0.0, str(n), n) for n in starts)
    seen = set()
    while queue:
        cost, _key, n = queue.pop(0)
        if n in on:
            return n
        if n in seen:
            continue
        seen.add(n)
        for e, o in near.get(n, ()):
            if o in seen or (e["oneway"] and n != e["a"]) or not may(e, n, o):
                continue
            step = distance_m(*e["ends"][0] + e["ends"][1])
            if cost + step <= limit:
                bisect.insort(queue, (cost + step, str(o), o))
    return None


def _entries(end, taxi, near, named, on, where, length):
    """{taxiway name: [(metres along the runway where it enters, along of the hold position, off, hold node)]}."""
    zones = {}                                      # name -> [hold-short edges of this runway]
    for e in taxi:
        if end not in e["dep"]:
            continue
        name = e["name"] or named.get(e["a"]) or named.get(e["b"])
        if name:
            zones.setdefault(name, []).append(e)
    found = {}
    for name, pieces in zones.items():
        for strict in (True, False):
            for e in pieces:
                hold = max((e["a"], e["b"]), key=lambda n: where[n][0])
                if strict:
                    node = _walk(near, (e["a"], e["b"]), on, ENTRY_WALK_M,
                                 lambda x, n, o: not x["name"] or x["name"] == name)
                elif -50.0 <= where[hold][1] <= length + 50.0:
                    node = _walk(near, (e["a"], e["b"]), on, OTHER_WALK_M,
                                 lambda x, n, o: where[o][0] <= where[n][0] + 5.0)
                else:
                    node = None
                if node is not None:
                    found.setdefault(name, []).append((where[node][1], where[hold][1], where[hold][0], hold))
            if name in found:
                break
    return found


def _departure_points(found, length):
    """[(entry along, hold along, name, hold node)] of this take-off direction, from the start of the run."""
    mine = {name: [v for v in values if v[0] <= length / 2.0 + 1.0] for name, values in found.items()}
    mine = {name: values for name, values in mine.items() if values} or found
    numbered = [(v[1], v[2]) for name, values in mine.items() if re.search(r"\d", name) for v in values]
    out = []
    for name, values in mine.items():
        if not re.search(r"\d", name):              # a through taxiway: not where a numbered holding point already is
            double = [v[0] for v in values
                      if any(math.hypot(v[1] - a, v[2] - off) <= SAME_PLACE_M for a, off in numbered)]
            values = [v for v in values if not any(abs(v[0] - d) <= 30.0 for d in double)]
        if not values:
            continue
        first = min(v[0] for v in values)           # the entry that leaves the most runway; its farthest hold position
        along, hold_along, _off, node = max((v for v in values if v[0] <= first + 30.0), key=lambda v: v[2])
        out.append((along, hold_along, name, node))
    return sorted(out, key=lambda v: (round(v[0]), round(v[1]), _natural(v[2])))


def _exit_names(near, on, where, length, half):
    """Taxiway names that lead off the runway, not back towards the threshold, in landing order."""
    found, turning = {}, {}                         # name -> metres along the runway where it leaves; turning back
    for start, onward in [(n, ahead) for ahead in (True, False) for n in on]:
        base = where[start][1]
        out = found if onward else turning
        queue = [(0.0, str(start), start, "")]
        seen = set()
        while queue:
            cost, _key, n, name = queue.pop(0)
            if (n, name) in seen:
                continue
            seen.add((n, name))
            for e, o in near.get(n, ()):
                if o in on or (e["oneway"] and n != e["a"]):
                    continue
                if n == start:                      # the first piece must not point back (more than 120 degrees)
                    step = distance_m(*e["ends"][0] + e["ends"][1])
                    if (where[o][1] - base < -0.5 * step) == onward:
                        continue
                label = name or e["name"]
                if label and where[o][0] > half + 2.0:
                    if base < out.get(label, float("inf")) and -100.0 <= base <= length + 100.0:
                        out[label] = base
                    continue
                reach = cost + distance_m(*e["ends"][0] + e["ends"][1])
                if reach <= EXIT_WALK_M:
                    bisect.insort(queue, (reach, str(o), o, label))
    usable = {n: a for n, a in found.items() if a >= min(EXIT_MIN_M, EXIT_MIN_PART * length)}
    return [n for n, a in sorted((usable or found or turning).items(), key=lambda kv: (round(kv[1]), _natural(kv[0])))]


def saved_choice(airport, side, mode):
    """The settings choice without a holding point / exit that is not in the list of its runway (saved earlier)."""
    field, lists = ("hp", "holds") if mode == "departure" else ("exit", "exits")
    value = (side or {}).get(field)
    if not value or not isinstance(airport, dict):
        return side or {}
    listed = (airport.get(lists) or {}).get(side.get("rwy") or "") or ()
    if any((x["name"] if mode == "departure" else x) == value for x in listed):
        return side
    return dict(side, **{field: ""})


def _natural(text):
    return [int(t) if t.isdigit() else t.upper() for t in re.split(r"(\d+)", str(text))]


def _off_axis(thr, other, p):
    """(distance of p from the runway centre line, distance along it from the threshold) in metres."""
    ax, ay = _m(thr[0], thr, other)
    px, py = _m(thr[0], thr, p)
    length = math.hypot(ax, ay) or 1.0
    ux, uy = ax / length, ay / length
    along = px * ux + py * uy
    return abs(px * uy - py * ux), along


def _packs(root):
    """A hash of scenery_packs.ini: another order or a new package means the airport has to be looked for again."""
    try:
        with open(os.path.join(root, "Custom Scenery", "scenery_packs.ini"), "rb") as f:
            return hashlib.sha1(f.read()).hexdigest()[:12]
    except OSError:
        return ""


def _read_cache(cache):
    try:
        with open(cache, encoding="utf-8") as f:
            data = json.load(f)
        if data.get("signature") != store.file_signature(data.get("source")):
            return None
        os.utime(cache)
        return data
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def _still_good(data):
    """A list from an older version of this code: what has not changed, until it is read again."""
    return dict(data, holds={}, exits={}, stale=True)


def cached(root, icao, cache_dir=None):
    """The airport from the cache only (no search: quick enough for the flight loop), or None.  "stale": read it again."""
    icao = (icao or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{3,7}", icao):
        return None
    data = _read_cache(os.path.join(cache_dir or store.folder(root), icao + ".json"))
    if not data or data.get("version") not in STILL_GOOD:
        return None
    if data["version"] == CACHE_VERSION and data.get("packs") == _packs(root):
        return data
    return _still_good(data)


def load(root, icao, cache_dir=None):
    """The airport dict for `icao` (with "icao" and "source"), from the cache or apt.dat; None when no apt.dat has it."""
    icao = (icao or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{3,7}", icao):
        return None
    folder = cache_dir or store.folder(root)
    cache = os.path.join(folder, icao + ".json")
    old, packs = _read_cache(cache), _packs(root)
    if old and old.get("version") == CACHE_VERSION and old.get("packs") == packs:
        return old
    for path in apt_files(root):
        at = old.get("at") if old and old.get("source") == os.path.abspath(path) else None
        found = locate(path, icao, folder, at)
        if found is None:
            continue
        data = parse(rows_of(found[0]))
        if not data["runways"] and not data["stands"]:
            continue                                # an empty placeholder in a scenery package: look further
        data.update(version=CACHE_VERSION, icao=icao, source=os.path.abspath(path), signature=store.file_signature(path),
                    at=found[1], packs=packs)
        try:
            os.makedirs(folder, exist_ok=True)
            tmp = "%s.%d.tmp" % (cache, os.getpid())
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, cache)
            store.prune(folder)
        except OSError:
            pass
        return data
    return None


def norm_stand(text):
    """A gate name as written in a remark or a field compared with apt.dat names: 'Gate D7' == 'D7' == 'd 7'."""
    t = NAME_JUNK.sub("", str(text or "").strip())
    return re.sub(r"[\s\-_]+", "", t).upper()


def match_stand(airport, text):
    """The apt.dat stand name meant by `text` (a remark such as 'D7'), or None."""
    if not airport or not text:
        return None
    want = norm_stand(text)
    for s in airport["stands"]:
        if norm_stand(s["name"]) == want:
            return s["name"]
    return None


STAND_AT_M, STAND_AT_DEG = 40.0, 45.0        # this close to a stand point, with the nose the way of the stand = parked on it


def stands_here(airport, lat, lon, hdg):
    """[(metres, name)] of the stands the aircraft can be parked on, the nearest first; [] = on no stand."""
    out = []
    for s in (airport or {}).get("stands") or ():
        if abs(s["lat"] - lat) > 0.001:
            continue
        d = distance_m(lat, lon, s["lat"], s["lon"])
        if d <= STAND_AT_M and abs((s.get("hdg", hdg) - hdg + 180.0) % 360.0 - 180.0) <= STAND_AT_DEG:
            out.append((d, s["name"]))
    return sorted(out)


def wrong_stand(airport, planned, lat, lon, hdg):
    """(the stand the aircraft is parked on, the stand of the flight plan) when these differ, else None.
    None too when the aircraft is on no stand, or when this airport has no stand with the planned name."""
    want, here = match_stand(airport, planned), stands_here(airport, lat, lon, hdg)
    if not want or not here:
        return None
    near = next((d for d, name in here if name == want), None)       # two names for one place (E24, E24L): not wrong
    return None if near is not None and near <= here[0][0] + 10.0 else (here[0][1], want)


# ICAO wingspan letter of the types that are flown most; a type that is not here gets no stand chosen
TYPES = {
    "A": "C152 C172 C182 C206 PA28 SR20 SR22 DA40 DA42 BE58 TBM9 TBM8 PC12 C25A C510 E50P EA50 LJ35 "
         "C150 C170 C177 C185 C210 C310 P28A P28B P28R P28T PA18 PA34 PA44 PA46 P46T DA20 DV20 DA62 DR40 BE33 BE35 BE36 M20P M20T RV7 RV8 RV10 TBM7 SF50",
    "B": "C208 BE20 B350 BE9L SW4 E110 E120 J328 JS32 JS41 E135 E145 E45X CRJ2 CRJ1 C25B C25C C56X C680 C68A C700 C750 CL30 CL35 CL60 LJ45 LJ60 E55P E545 E550 FA50 FA20 H25B PC24",
    "C": "A318 A319 A320 A321 A19N A20N A21N B731 B732 B733 B734 B735 B736 B737 B738 B739 B37M B38M B39M B3XM B712 B721 B722 BCS1 BCS3 "
         "E170 E175 E75L E75S E190 E195 E290 E295 CRJ7 CRJ9 CRJX MD81 MD82 MD83 MD87 MD88 MD90 DC91 DC93 DC95 F70 F100 F50 RJ70 RJ85 RJ1H B461 B462 B463 "
         "AT43 AT45 AT46 AT72 AT75 AT76 DH8A DH8B DH8C DH8D SB20 SF34 SU95 GLF4 GLF5 GLF6 GLEX GL5T GL7T FA7X FA8X F900 F2TH A748",
    "D": "B752 B753 B762 B763 B764 A306 A30B A310 A3ST DC10 MD11 DC85 DC86 DC87 B703 L101 C130 A400 T204 IL62",
    "E": "A332 A333 A338 A339 A342 A343 A345 A346 A359 A35K B741 B742 B743 B744 B74S B772 B77L B773 B77W B788 B789 B78X B778 IL96 IL86",
    "F": "A388 B748 A124 A225 C5M B779",
}
SIZE = {t: letter for letter, names in TYPES.items() for t in names.split()}
PROPS = set("C208 BE20 B350 BE9L SW4 E110 E120 JS32 JS41 AT43 AT45 AT46 AT72 AT75 AT76 DH8A DH8B DH8C DH8D SB20 SF34 F50 A748 C130 A400".split())

# small and business aircraft: these stand with general aviation, not at an airline gate
PRIVATE = set(TYPES["A"].split()) | set("C208 BE20 B350 BE9L C25B C25C C56X C680 C68A C700 C750 CL30 CL35 CL60 LJ45 LJ60 E55P E545 E550 FA50 FA20 "
                                        "H25B PC24 GLF4 GLF5 GLF6 GLEX GL5T GL7T FA7X FA8X F900 F2TH".split())
MILITARY = set("C130 A400 C5M".split())


def suited(airport: dict | None, ac_type: str | None) -> list[dict]:
    """The stands that suit this aircraft: big enough, at most one class bigger, and meant for its kind of flying.

    When nothing suits, first the class may be bigger, then the use may differ.  All stands when the type is not known."""
    kind = str(ac_type or "").strip().upper()
    stands, size = list((airport or {}).get("stands") or ()), SIZE.get(kind)
    if not size:
        return stands
    wrong = {"airline", "cargo", "military"} if kind in PRIVATE else {"general_aviation"} | (set() if kind in MILITARY else {"military"})

    def fits(s: dict, bigger: int) -> bool:
        cats, room = set(s.get("cats") or ()), s.get("size") or ""
        return not (cats and cats <= {"helos", "fighters"}) and (not room or 0 <= ord(room[0]) - ord(size) <= bigger)

    for bigger, any_use in ((1, False), (5, False), (5, True)):
        found = [s for s in stands if fits(s, bigger) and (any_use or s.get("use") not in wrong)]
        if found:
            return found
    return stands


def pick_stand(airport, ac_type, airline=None, seed=None):
    """A real stand of this airport for this aircraft, for a flight without a known gate; None when nothing fits or the type
    is not known.  Only airline stands (or without a stated use) that are big enough; first those of this airline, then those
    open to all; gates before remote stands; no bigger than needed.  Of equally good ones any (the same for the same seed)."""
    size, best = SIZE.get(str(ac_type or "").strip().upper()), {}
    airline = str(airline or "").strip().lower()
    private = str(ac_type or "").strip().upper() in PRIVATE
    for s in suited(airport, ac_type) if private else (airport or {}).get("stands") or ():
        if not size or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _\-]*", s["name"]) or s.get("kind") == "hangar":
            continue                                # the name has to survive the remarks of SimBrief
        if s.get("use") not in (None, "", "none", "general_aviation" if private else "airline"):
            continue
        cats = set(s.get("cats") or ())
        need = {"heavy"} if size in "DEF" else {"turboprops", "jets", "heavy"} if str(ac_type).strip().upper() in PROPS else {"jets", "heavy"}
        if not private and cats and "all" not in cats and not cats & need:
            continue
        room = s.get("size") or ""
        if room and room < size:
            continue
        own = s.get("airlines") or []
        rank = (0 if airline and airline in own else 2 if own else 1, 0 if s.get("use") in ("airline", "general_aviation") else 1,
                0 if s.get("kind") == "gate" else 1, ord(room) - ord(size) if room else 9)
        best.setdefault(rank, []).append(s["name"])
    return random.Random(seed).choice(sorted(best[min(best)])) if best else None


def item(items, name):
    return next((x for x in items or () if x["name"] == name), None)


def nearest_taxiway(airport, lat, lon, within_m=45.0):
    """Name of the taxiway centre line nearest to (lat, lon) within `within_m`, else ''."""
    best = None
    for name, la1, lo1, la2, lo2 in (airport or {}).get("taxi_edges") or ():
        if abs(la1 - lat) > 0.01 or abs(lo1 - lon) > 0.015:
            continue
        ax, ay = _m(lat, (lat, lon), (la1, lo1))
        bx, by = _m(lat, (lat, lon), (la2, lo2))
        dx, dy = bx - ax, by - ay
        seg = dx * dx + dy * dy
        t = 0.0 if seg == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / seg))
        d = math.hypot(ax + t * dx, ay + t * dy)
        if d <= within_m and (best is None or d < best[0]):
            best = (d, name)
    return best[1] if best else ""


def distance_m(a_lat, a_lon, b_lat, b_lon):
    x, y = _m(a_lat, (a_lat, a_lon), (b_lat, b_lon))
    return math.hypot(x, y)


def centre(airport):
    pts = [(r["lat"], r["lon"]) for r in (airport or {}).get("runways") or ()]
    if not pts:
        pts = [(s["lat"], s["lon"]) for s in (airport or {}).get("stands") or ()]
    if not pts:
        return None
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))

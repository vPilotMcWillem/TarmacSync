# -*- coding: utf-8 -*-
"""One airport from X-Plane's apt.dat, for the TarmacSync settings lists and the stand-alone taxi bar.

Only real data, nothing invented:
  stands    row 1300 (name, position)
  runways   row 100  (both ends with their thresholds)
  holds     per runway end: the taxiways (row 1202, not 'runway') that carry a row 1204 'departure' hold-short zone of
            that runway; position = the zone node farthest from the runway centre line; sorted from the threshold
  taxiways  every taxiway name of row 1202 with its edges (for the VIA check and "which taxiway am I on")

The files are searched in the order X-Plane uses them (as TarmacPilot airport.apt_files does; copied so TarmacSync also
works without TarmacPilot). The first package that has the airport wins. The result is cached per ICAO, keyed by the
size and time of the apt.dat it came from. Pure Python, no X-Plane calls: runs in a background thread."""
import json
import math
import mmap
import os
import re

CACHE_VERSION = 1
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


def find_block(path, icao):
    """The lines of airport `icao` in one apt.dat file (list of split rows), or None."""
    head = re.compile(rb"(?:^|\n)1[ \t]+-?\d+[ \t]+\d+[ \t]+\d+[ \t]+" + re.escape(icao.encode("ascii")) + rb"[ \t\r\n]")
    end = re.compile(rb"\n(?:1|16|17|99)[ \t\r\n]")
    try:
        with open(path, "rb") as f:
            if os.fstat(f.fileno()).st_size == 0:
                return None
            with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
                hit = head.search(m)
                if not hit:
                    return None
                start = m.find(b"\n", hit.start() + 1)
                stop = end.search(m, start)
                data = m[start:stop.start() if stop else len(m)]
    except (OSError, ValueError):
        return None
    return [line.split() for line in data.decode("utf-8", "replace").splitlines() if line.strip()]


def _m(lat0, a, b):
    """Local flat metres (east, north) of point b=(lat, lon) seen from a=(lat, lon)."""
    k = math.cos(math.radians(lat0))
    return ((b[1] - a[1]) * 111320.0 * k, (b[0] - a[0]) * 110540.0)


def parse(rows):
    """Split apt.dat rows of one airport -> the airport dict (see the module text)."""
    stands, runways, nodes, edges = {}, [], {}, []
    cur_edge = None
    for q in rows:
        c = q[0]
        try:
            if c == "100" and len(q) >= 20:
                runways.append({"ends": [{"name": q[8], "lat": float(q[9]), "lon": float(q[10])},
                                         {"name": q[17], "lat": float(q[18]), "lon": float(q[19])}]})
            elif c == "1300" and len(q) >= 7:
                name = " ".join(q[6:]).strip()
                if name and name not in stands:
                    stands[name] = (float(q[1]), float(q[2]))
            elif c == "1201" and len(q) >= 5:
                nodes[int(q[4])] = (float(q[1]), float(q[2]))
            elif c == "1202" and len(q) >= 5:
                cur_edge = {"a": int(q[1]), "b": int(q[2]), "runway": q[4].startswith("runway"),
                            "name": " ".join(q[5:]).strip(), "dep": []}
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
    axis = {}                                       # runway end -> (its threshold, the other threshold)
    for r in runways:
        a, b = r["ends"]
        axis[a["name"]] = ((a["lat"], a["lon"]), (b["lat"], b["lon"]))
        axis[b["name"]] = ((b["lat"], b["lon"]), (a["lat"], a["lon"]))
    # an unnamed hold-short edge takes the name of a named taxiway that shares a node with it
    by_node = {}
    for e in edges:
        if e["name"] and not e["runway"]:
            for n in (e["a"], e["b"]):
                by_node.setdefault(n, e["name"])
    holds = {}                                      # runway end -> {taxiway name: (lat, lon), distance off the axis}
    for e in edges:
        if e["runway"] or not e["dep"]:
            continue
        name = e["name"] or by_node.get(e["a"]) or by_node.get(e["b"]) or ""
        if not name:
            continue
        for rwy in e["dep"]:
            if rwy not in axis:
                continue
            thr, other = axis[rwy]
            for n in (e["a"], e["b"]):
                p = nodes.get(n)
                if p is None:
                    continue
                off, along = _off_axis(thr, other, p)
                best = holds.setdefault(rwy, {}).get(name)
                if best is None or off > best[1]:
                    holds[rwy][name] = (p, off, along)
    hold_lists = {}
    for rwy, by_name in holds.items():
        hold_lists[rwy] = [{"name": n, "lat": v[0][0], "lon": v[0][1]}
                           for n, v in sorted(by_name.items(), key=lambda kv: (kv[1][2], kv[0]))]
    taxi_edges = []
    for e in edges:
        if e["runway"] or not e["name"]:
            continue
        a, b = nodes.get(e["a"]), nodes.get(e["b"])
        if a and b:
            taxi_edges.append([e["name"], a[0], a[1], b[0], b[1]])
    return {
        "stands": [{"name": n, "lat": p[0], "lon": p[1]} for n, p in sorted(stands.items(), key=lambda kv: _natural(kv[0]))],
        "runways": [{"name": n, "lat": e["lat"], "lon": e["lon"]} for n, e in sorted(ends.items(), key=lambda kv: _natural(kv[0]))],
        "holds": hold_lists,
        "taxiways": sorted({t[0] for t in taxi_edges}, key=_natural),
        "taxi_edges": taxi_edges,
    }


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


def _signature(path):
    st = os.stat(path)
    return [os.path.abspath(path), st.st_size, int(st.st_mtime)]


def load(root, icao, cache_dir=None):
    """The airport dict for `icao` (with "icao" and "source"), from the cache or apt.dat; None when no apt.dat has it."""
    icao = (icao or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{3,7}", icao):
        return None
    cache = os.path.join(cache_dir or os.path.join(root, "Output", "TarmacSync", "cache"), icao + ".json")
    files = apt_files(root)
    try:
        with open(cache, encoding="utf-8") as f:
            data = json.load(f)
        src = data.get("source")
        if (data.get("version") == CACHE_VERSION and src in [os.path.abspath(p) for p in files]
                and data.get("signature") == _signature(src)):
            return data
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    for path in files:
        rows = find_block(path, icao)
        if rows is None:
            continue
        data = parse(rows)
        if not data["runways"] and not data["stands"]:
            continue                                # an empty placeholder in a scenery package: look further
        data.update(version=CACHE_VERSION, icao=icao, source=os.path.abspath(path), signature=_signature(path))
        try:
            os.makedirs(os.path.dirname(cache), exist_ok=True)
            tmp = cache + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, cache)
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

# -*- coding: utf-8 -*-
"""One airport from X-Plane's apt.dat, for the TarmacSync settings lists and the stand-alone taxi bar.

Only real data, nothing invented:
  stands    row 1300 (name, position, kind) and 1301 (biggest aircraft, use, airlines)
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
import random
import re

CACHE_VERSION = 3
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
    cur_edge = last = None
    for q in rows:
        c = q[0]
        try:
            if c == "100" and len(q) >= 20:
                runways.append({"ends": [{"name": q[8], "lat": float(q[9]), "lon": float(q[10])},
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
        "stands": [dict(p, name=n) for n, p in sorted(stands.items(), key=lambda kv: _natural(kv[0]))],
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
    "A": "C152 C172 C182 C206 PA28 SR20 SR22 DA40 DA42 BE58 TBM9 TBM8 PC12 C25A C510 E50P EA50 LJ35",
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


def pick_stand(airport, ac_type, airline=None, seed=None):
    """A real stand of this airport for this aircraft, for a flight without a known gate; None when nothing fits or the type
    is not known.  Only airline stands (or without a stated use) that are big enough; first those of this airline, then those
    open to all; gates before remote stands; no bigger than needed.  Of equally good ones any (the same for the same seed)."""
    size, best = SIZE.get(str(ac_type or "").strip().upper()), {}
    airline = str(airline or "").strip().lower()
    for s in (airport or {}).get("stands") or ():
        if not size or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _\-]*", s["name"]) or s.get("kind") == "hangar":
            continue                                # the name has to survive the remarks of SimBrief
        if s.get("use") not in (None, "", "none", "airline"):
            continue
        cats = set(s.get("cats") or ())
        need = {"heavy"} if size in "DEF" else {"turboprops", "jets", "heavy"} if str(ac_type).strip().upper() in PROPS else {"jets", "heavy"}
        if cats and "all" not in cats and not cats & need:
            continue
        room = s.get("size") or ""
        if room and room < size:
            continue
        own = s.get("airlines") or []
        rank = (0 if airline and airline in own else 2 if own else 1, 0 if s.get("use") == "airline" else 1,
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

# -*- coding: utf-8 -*-
"""The map of the airport that unfolds from the taxi bar (click the aircraft).  Moved here from TarmacPilot's wayfinder.

Everything comes from apt.dat.  X-Plane's own airport comes first: its taxi lines and pavement.  A scenery add-on (the file aptdata
reads) adds its pavement, and its runways and stands count, because the aircraft stands there: pavement (row 110), runways (100), painted
taxi lines (120, line types 1, 7, 51, 57), green centre line lights (101), the taxi network (1202, only when nothing is
painted) and the stands (1300).  The blue route is the line TarmacPilot really follows (Output/TarmacPilot/taxi_line.json);
without TarmacPilot there is no such line and none is drawn.

build() is heavy and runs in the planner process (routeworker.py).  It gives the corners in metres, once; drawing is a plain
X-Plane window with OpenGL, which turns, moves and zooms those corners itself: each frame only sets where the view is."""
import json
import math
import os
import re
import time
from array import array
from bisect import bisect_left, bisect_right
from ctypes import CFUNCTYPE, c_float, c_int, c_uint, c_void_p
from itertools import chain as joined
from typing import Any

from . import aptdata, gldirect, letters, store, units

try:
    import xp
except ImportError:                                 # outside X-Plane (tests)
    xp = None

LINE_FILE = os.path.join("Output", "TarmacPilot", "taxi_line.json")
KY = 110540.0
PAINTED, GREEN = {1, 7, 51, 57}, 101
FINE_M, COARSE_M, COARSE_FROM_M = 1.5, 8.0, 250.0   # how exact the pavement is drawn; coarse from this half range
MIN_M, MAX_M, START_M = 20.0, 12000.0, 310.0        # half of the shortest side of the map, metres
TILE_M = 1000.0                                     # the corners are kept in squares of this size: only those in view are drawn
NAMES_AGAIN_S, NAMES_TURN, NAMES_MOVE_PX = 0.7, 10.0, 40.0      # when the names are placed again
NEAR_M = 30.0                                       # a taxiway this close to the route line lies on it, or joins it
TERMINAL_NEAR_M = 200.0              # stands of one terminal follow each other within this distance
NAME_APART_PX, STAND_FROM = 220, 0.45               # the same name again after this far; stand numbers from this scale (pixels per metre)
LOD_M = (0.0, 3.0, 8.0, 20.0, 60.0, 150.0)          # point spacing of the prepared detail levels
POINT_PX, CLICK_PX = 3.0, 5
HEAD_PX, FOOT_PX, SIDE_PX = 26, 25, 8               # head and foot grow with the letters
AHEAD_AT = 0.33                                     # [C]: the aircraft this far up the map, from below
LETTER_PX, LETTER_MIN, LETTER_MAX = 8.5, 0.8, 3.0  # height of a capital at size 1; the size follows the bar and its text setting
ZOOM_FROM_M, ZOOM_MAX = 600.0, 1.7                  # zoomed in closer than this the names grow too

_hex = lambda t: tuple(int(t[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
ASPHALT, UNPAVED = _hex("#6C757D") + (1.0,), _hex("#343A40") + (0.95,)
RUNWAY, NETWORK = ASPHALT, (0.58, 0.63, 0.72, 1.0)
YELLOW, ROUTE, ROUTE_EDGE = _hex("#FFB323"), _hex("#0FB5E8"), _hex("#343A40") + (1.0,)
WHITE, GREY = _hex("#EDFAFF"), _hex("#B3BCBD")
SIGN_RUNWAY = _hex("#0F5FD6") + (0.95,)     # the runway: yellow on blue, as in the taxi bar
SIGN, SIGN_NOW, LETTERS_NOW = _hex("#343A40") + (0.95,), YELLOW + (1.0,), _hex("#0A0F1C")      # yellow on dark grey; as in the taxi bar: the taxiway of now dark on yellow


# ---------------------------------------------------------------- reading apt.dat (in the planner process)
class Pause:
    """Only without a separate Python: every thread in X-Plane shares one engine, so work a moment, then let X-Plane run."""

    def __init__(self, work_s=0.0012, rest_s=0.0022):
        self.work, self.rest, self.since = work_s, rest_s, time.perf_counter()

    def __call__(self):
        if time.perf_counter() - self.since >= self.work:
            time.sleep(self.rest)
            self.since = time.perf_counter()


def _curve(p0, p3, h0, h1, n):
    """Points 1..n of the bezier from p0 to p3 (h0, h1 = its control points)."""
    out = []
    for k in range(1, n + 1):
        t = k / n
        u = 1.0 - t
        a, b, c, d = u ** 3, 3 * u * u * t, 3 * u * t * t, t ** 3
        out.append((a * p0[0] + b * h0[0] + c * h1[0] + d * p3[0], a * p0[1] + b * h0[1] + c * h1[1] + d * p3[1]))
    return out


def _piece(a, b, step_m, proj):
    """From node a to node b (point, control point or None): the points after a.  The control point of b is mirrored."""
    p0, p3 = a[0], b[0]
    if a[1] is None and b[1] is None:
        return [p3]
    h1 = (2 * p3[0] - b[1][0], 2 * p3[1] - b[1][1]) if b[1] is not None else p3
    x0, y0 = proj(*p0)
    x1, y1 = proj(*p3)
    n = max(2, min(40, int(math.ceil(math.hypot(x1 - x0, y1 - y0) / step_m))))
    return _curve(p0, p3, a[1] if a[1] is not None else p0, h1, n)


def features(rows, proj, pause=lambda: None):
    """(pavement polygons as lists of rings, the first one outside; painted and green taxi lines), both in metres."""
    polys, lines = [], []
    kind, nodes, rings = None, [], []

    def end_ring():
        if len(nodes) >= 3:
            pts = []
            for a, b in zip(nodes, nodes[1:] + nodes[:1]):
                pts += _piece(a, b, 6.0, proj)
            ring = [proj(*q) for q in pts]
            if len(ring) >= 3:
                rings.append(ring)

    def end_line(closed):
        run = []
        for a, b in zip(nodes, nodes[1:] + (nodes[:1] if closed else [])):
            if a[2] in PAINTED or a[3] == GREEN:    # the style belongs to the piece that starts here
                run = run or [proj(*a[0])]
                run += [proj(*q) for q in _piece(a, b, 3.0, proj)]
                continue
            if len(run) > 1:
                lines.append(run)
            run = []
        if len(run) > 1:
            lines.append(run)

    for q in rows:
        c = q[0]
        if c in ("110", "120", "130"):
            pause()
            if rings:
                polys.append(rings)
            kind, nodes, rings = c, [], []
            continue
        if kind is None:
            continue
        if c in ("111", "112", "113", "114", "115", "116"):
            curved = c in ("112", "114", "116")
            try:
                p = (float(q[1]), float(q[2]))
                h = (float(q[3]), float(q[4])) if curved else None
                tail = [int(v) for v in q[5 if curved else 3:]]
            except (ValueError, IndexError):
                continue
            style = next((v for v in tail if v < 100), 0)
            light = next((v for v in tail if v >= 100), 0)
            nodes.append((p, h, style, light))
            if c in ("113", "114", "115", "116"):
                if kind == "110":
                    end_ring()
                elif kind == "120":
                    end_line(c in ("113", "114"))
                nodes = []
            continue
        if rings:
            polys.append(rings)
        kind, nodes, rings = None, [], []
    if rings:
        polys.append(rings)
    return polys, lines


def simplify(ring, tol):
    """Douglas-Peucker on a closed ring: the same shape within tol metres, with fewer points."""
    if len(ring) < 8:
        return list(ring)

    def thin(pts):
        keep, todo = {0, len(pts) - 1}, [(0, len(pts) - 1)]
        while todo:
            i, j = todo.pop()
            (x1, y1), (x2, y2) = pts[i], pts[j]
            dx, dy = x2 - x1, y2 - y1
            length = math.hypot(dx, dy)
            far, at = tol, None
            for k in range(i + 1, j):
                px, py = pts[k][0] - x1, pts[k][1] - y1
                d = abs(px * dy - py * dx) / length if length > 1e-9 else math.hypot(px, py)
                if d > far:
                    far, at = d, k
            if at is not None:
                keep.add(at)
                todo += [(i, at), (at, j)]
        return [pts[k] for k in sorted(keep)]
    half = len(ring) // 2
    out = thin(ring[:half + 1])[:-1] + thin(ring[half:] + ring[:1])[:-1]
    return out if len(out) >= 3 else list(ring)


def fill_rings(rings, union=False, pause=lambda: None):
    """Triangles [(p, q, r)] that fill what lies inside rings[0] and in none of the other rings (union=True: inside any
    of the rings).  Even-odd per ring, cut into trapezoids from south to north, so a ring may cross itself or another."""
    def kind(inside):
        return 0 if (inside if union else len(inside) == 1 and 0 in inside) else None
    return _trapezoids(rings, lambda: kind, 1, pause)[0]


def pavement(polys, pause=lambda: None):
    """(asphalt, unpaved) triangles of all areas together, no two on the same spot: a see-through map then has no dark
    spots or lines where areas overlap.  polys = [[outer ring, holes...]]: asphalt is inside an area and in none of its
    holes; unpaved is the rest of what lies in a hole (one area's holes never cover another's asphalt)."""
    of = [(a, i > 0) for a, rings in enumerate(polys) for i in range(len(rings))]     # per ring: its area, a hole or not

    def kind(inside):
        outers, holed = set(), set()
        for n in inside:
            area, hole = of[n]
            (holed if hole else outers).add(area)
        return 0 if not outers <= holed else 1 if holed else None
    return _trapezoids([r for rings in polys for r in rings], lambda: kind, 2, pause)


def _zip(out, south, north, y0, y1):
    """The triangles of a trapezoid with points (x, west to east) along its south and its north side."""
    i = j = 0
    while i < len(south) - 1 or j < len(north) - 1:
        if j == len(north) - 1 or (i < len(south) - 1 and south[i + 1] <= north[j + 1]):
            out.append(((south[i], y0), (south[i + 1], y0), (north[j], y1)))
            i += 1
        else:
            out.append(((south[i], y0), (north[j + 1], y1), (north[j], y1)))
            j += 1


def _trapezoids(rings, rule, kinds, pause):
    """One list of triangles per kind.  rule()(the rings a spot is inside) = its kind, or None for nothing.  Trapezoids
    that lie against each other share their corners, so there is no hairline between them and no overlap."""
    edges = []                                      # (south y, north y, x at the south end, dx per metre north, ring)
    for n, ring in enumerate(rings):
        for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
            if ay != by:
                if ay > by:
                    ax, ay, bx, by = bx, by, ax, ay
                edges.append((ay, by, ax, (bx - ax) / (by - ay), n))
    edges.sort()
    levels = sorted({y for e in edges for y in e[:2]}, reverse=True)     # the lowest is taken first
    out, active, opened, k = [[] for _ in range(kinds)], [], {}, 0
    kind_of = rule()

    def x(i, y):
        e = edges[i]
        return e[2] + (y - e[0]) * e[3]

    def side(pair, y, points):
        """One side of the trapezoid at height y: its corners, and those of its neighbours that lie between."""
        west, east = x(pair[0], y), x(pair[1], y)
        if east <= west:
            return [west]
        return [west] + points[bisect_right(points, west):bisect_left(points, east)] + [east]

    def turn(y, here):
        """The trapezoids that end at y are made, those that begin there get their south side."""
        ending = [pair for pair in opened if pair not in here]
        starting = [pair for pair in here if pair not in opened]
        points = sorted({x(i, y) for pair in ending + starting for i in pair[:2]})
        for pair in ending:
            south, below = opened[pair]
            _zip(out[pair[2]], below, side(pair, y, points), south, y)
        return {pair: opened[pair] if pair in opened else (y, side(pair, y, points)) for pair in here}

    y0 = levels.pop() if levels else 0.0
    while levels:
        pause()
        y1 = levels.pop()
        active = [i for i in active if edges[i][1] > y0]
        while k < len(edges) and edges[k][0] <= y0:
            active.append(k)
            k += 1
        half = (y0 + y1) / 2.0
        active.sort(key=lambda i: edges[i][2] + (half - edges[i][0]) * edges[i][3])
        cut = y1                                    # the lowest place in this strip where two edges cross
        for i, j in zip(active, active[1:]):
            low, high = x(i, y0) - x(j, y0), x(i, y1) - x(j, y1)
            if low > 1e-6 or high > 1e-6:
                y = y0 + (y1 - y0) * low / (low - high)
                if y0 + 1e-4 < y < min(cut, y1 - 1e-4):
                    cut = y
        if cut < y1:
            levels += [y1, cut]
            continue
        inside, here, left, now = set(), [], None, None
        for i in active:
            inside ^= {edges[i][4]}
            new = kind_of(inside) if inside else None
            if new != now:
                if now is not None:
                    here.append((left, i, now))     # between the same two edges: one trapezoid goes on
                left, now = i, new
        opened, y0 = turn(y0, dict.fromkeys(here)), y1
    turn(y0, {})
    return out


def tiles(groups, size=TILE_M):
    """Groups of points (triangles, or the two ends of a piece) -> [(x0, y0, x1, y1, flat array)] per square of the airport."""
    cells = {}
    for g in groups:
        cell = cells.setdefault((int(g[0][0] // size), int(g[0][1] // size)), [])
        cell.extend(joined.from_iterable(g))
    out = []
    for flat in cells.values():
        xs, ys = flat[0::2], flat[1::2]
        out.append((min(xs), min(ys), max(xs), max(ys), array("f", flat)))
    return out


SAME_PLACE_M = 30.0         # the runways of X-Plane's own airport and of the add-on are the same ones up to here


def own_file(root):
    return os.path.join(root, "Global Scenery", "Global Airports", "Earth nav data", "apt.dat")


def own_rows(root, airport, rows):
    """The rows of X-Plane's own version of an airport that comes from an add-on; None when there is none, or when any runway
    of the add-on is not at the same place there: then nothing of it would fit."""
    path = own_file(root)
    if os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(airport["source"])):
        return None
    found = aptdata.locate(path, airport["icao"], store.folder(root)) if os.path.isfile(path) else None
    if not found:
        return None

    def ends(lines):
        out = {}
        for q in lines:
            if q[0] == "100" and len(q) >= 20:
                out[q[8].lstrip("0")] = (float(q[9]), float(q[10]))
                out[q[17].lstrip("0")] = (float(q[18]), float(q[19]))
        return out
    own = aptdata.rows_of(found[0])
    try:
        here, there = ends(rows), ends(own)
    except ValueError:
        return None
    if not here or any(n not in there or aptdata.distance_m(*p, *there[n]) > SAME_PLACE_M for n, p in here.items()):
        return None
    return own


def build(root, airport, pause=lambda: None):
    """The map of an airport that aptdata has read, or None: plain data, everything in metres east / north of its centre."""
    mid = aptdata.centre(airport)
    rows = None
    if mid:
        found = aptdata.locate(airport["source"], airport["icao"], store.folder(root), airport.get("at"))
        rows = aptdata.rows_of(found[0]) if found else None
    if rows is None:
        return None
    proj = projection(mid)
    polys, lines = features(rows, proj, pause)
    own = own_rows(root, airport, rows)
    if own:
        own_polys, own_lines = features(own, proj, pause)
        polys, lines = polys + own_polys, own_lines or lines
    layers = {}
    for name, tol in (("fine", FINE_M), ("coarse", COARSE_M)):
        thin = []
        for rings in polys:
            thin.append([simplify(r, tol) for r in rings])
            pause()
        asphalt, unpaved = pavement(thin, pause)
        layers[name] = (tiles(asphalt), tiles(unpaved))
    runways = []
    for q in rows:
        if q[0] == "100" and len(q) >= 20:
            try:
                runways.append((proj(float(q[9]), float(q[10])), proj(float(q[18]), float(q[19])), float(q[1])))
            except ValueError:
                pass
    network = [] if lines else [[proj(e[1], e[2]), proj(e[3], e[4])] for e in airport.get("taxi_edges") or ()]
    out = {"icao": airport["icao"], "mid": mid, "layers": layers, "runways": runways,
           "stands": [proj(s["lat"], s["lon"]) for s in airport["stands"]],
           "stand_names": [stand_number(s["name"]) for s in airport["stands"]],
           "stand_keys": [terminal_key(s["name"]) for s in airport["stands"]],
           "edges": [(e[0], proj(e[1], e[2]), proj(e[3], e[4])) for e in airport.get("taxi_edges") or ()],
           "ends": [(r["name"], proj(r["lat"], r["lon"])) for r in airport["runways"]]}
    for key, found in (("lines", lines), ("network", network)):
        kept = Lines(found)
        out[key] = {}
        for step in LOD_M:                          # every detail level prepared here, not while drawing
            out[key][step] = tiles(kept.pieces(step))
            pause()
    return out


def projection(mid):
    lat0, lon0 = mid
    kx = 111320.0 * math.cos(math.radians(lat0))
    return lambda lat, lon: ((lon - lon0) * kx, (lat - lat0) * KY)


MAP_LAYERS = 3              # raise when the layers are made or drawn differently: an older map is then never shown


def _made_from(root, airport):
    return [airport.get("signature"), MAP_LAYERS, store.file_signature(own_file(root)), store.code("airmap.py", "aptdata.py")]


def keep(root, airport, data):
    store.save(root, airport["icao"], "map", _made_from(root, airport), data)


def kept(root, airport):
    """(the saved map of this airport, True when it is of this code) or (None, False).  One made by an older version of
    this code, from the same apt.dat, is good enough to show while it is made again."""
    found = store.load(root, airport.get("icao"), "map")
    if not found or list(found[0][:2]) != _made_from(root, airport)[:2]:
        return None, False
    return found[1], found[0] == _made_from(root, airport)


def ready(data):
    """What build() gave, ready to draw in this Python."""
    return data and dict(data, proj=projection(data["mid"]))


def read(root, airport):
    """build() and ready() in one (the planner process does the first, X-Plane the second)."""
    return ready(build(root, airport, Pause()))


def stand_number(name):
    """Only the number of a stand: 'International Ramp 39' -> '39', 'Gate D7' -> 'D7'."""
    words = str(name).split()
    return next((w for w in reversed(words) if any(ch.isdigit() for ch in w)), words[-1] if words else "")[:6]


def terminal_key(name):
    """What the stands of one terminal or pier have in common: 'C8' -> C, 'T4 19' -> T4, 'Gate 512' -> 5 (its hundreds)."""
    number = stand_number(name)
    words = [w.upper() for w in str(name).split() if w != number and w.upper() not in ("GATE", "STAND", "RAMP", "PARKING")]
    letters_, digits = re.match(r"([A-Za-z]*)(\d*)", number).groups()
    return " ".join(words + [letters_.upper() or (digits[0] if len(digits) == 3 else "")]).strip()


def own_terminal(stands, at):
    """Of [(number, point, terminal_key)] only (number, point) of the terminal the aircraft is at: the nearest stand and
    those with the same key that follow on from it.  No stand near: none."""
    near = min(stands, key=lambda s: math.hypot(s[1][0] - at[0], s[1][1] - at[1]), default=None)
    if near is None or math.hypot(near[1][0] - at[0], near[1][1] - at[1]) > TERMINAL_NEAR_M:
        return []
    left, queue, out = [s for s in stands if s is not near and s[2] == near[2]], [near], []
    while queue:
        s = queue.pop()
        out.append(s[:2])
        joins = [q for q in left if math.hypot(q[1][0] - s[1][0], q[1][1] - s[1][1]) <= TERMINAL_NEAR_M]
        left = [q for q in left if q not in joins]
        queue += joins
    return out


HOLD_OWN_M = 400.0                      # a name of a holding point is not written again on its taxiway nearer than this
STRIPE_PX, STRIPE_APART_PX = 7.0, 2.5   # the two red stripes of a holding point: half their length, half the space between
STRIPES = _hex("#FF3B30") + (1.0,)
HARD_STRIPES = YELLOW + (1.0,)          # a holding point where one stops: the same two stripes, thin and yellow
HARD_NEAR_M = 15.0                      # a red one this close is the same holding point: only the yellow one


def hard_marks(data, hard):
    """[(point, unit vector along the taxiway)] in metres; hard = ((lat, lon, lat, lon of a point farther along), ...)."""
    out = []
    for lat, lon, lat2, lon2 in hard:
        a, b = data["proj"](lat, lon), data["proj"](lat2, lon2)
        d = math.dist(a, b)
        if d > 0.1:
            out.append((a, ((b[0] - a[0]) / d, (b[1] - a[1]) / d)))
    return out


def all_stripes(red, hard):
    """[(point, unit, colour, line width)]: the red stripes of the holding points, and the yellow ones in their place."""
    out = [(p, u, STRIPES, 2.0) for p, u in red if all(math.dist(p, q) > HARD_NEAR_M for q, _u in hard)]
    return out + [(p, u, HARD_STRIPES, 1.5) for p, u in hard]


def across(edges, name, p):
    """The unit vector along the taxiway at the holding point p: of the nearest piece, its own name first."""
    best = None
    for n, a, b in edges:
        dx, dy = b[0] - a[0], b[1] - a[1]
        long = math.hypot(dx, dy)
        if long < 0.5:
            continue
        f = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (long * long)))
        off = math.hypot(a[0] + f * dx - p[0], a[1] + f * dy - p[1]) + (0.0 if n.upper() == name else 15.0)
        if best is None or off < best[0]:
            best = off, (dx / long, dy / long)
    return best[1] if best else (0.0, 1.0)


def route_names(data, lines, names, runway, options=(), holds=None):
    """[(name, point, kind)] worth reading on this route, the most important first: its runway, its taxiways (names, as in the
    taxi bar) and the taxiways that join it, the other ways one could go; those at the junction itself.
    options = the ways TarmacPilot gave in a list of the taxi bar: also when they start a little farther away.
    holds = {name: point}: the holding points of this runway; their names stand there, near the runway, not halfway their taxiway."""
    holds = holds or {}
    here = lambda q: q[1].upper() in holds and math.dist(q[2], holds[q[1].upper()]) < HOLD_OWN_M
    ends = [(n, p, "runway") for n, p in data["ends"] if n == runway]
    names = {n.upper() for n in names if n}
    cells = {(int(x // NEAR_M) + i, int(y // NEAR_M) + j) for x, y in joined.from_iterable(lines) for i in (-1, 0, 1) for j in (-1, 0, 1)}
    near = lambda p: (int(p[0] // NEAR_M), int(p[1] // NEAR_M)) in cells
    own, other = [], []
    for name, a, b in data["edges"]:
        mid, length = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0), math.hypot(b[0] - a[0], b[1] - a[1])
        if name.upper() in names:
            if not cells or near(mid):
                own.append((-length, name, mid, "route"))
        elif near(a) != near(b):                    # one end on the route, the other away from it: a side road
            if near(b):
                a, b = b, a
            f = min(0.5, 60.0 / max(length, 1.0))
            other.append((-length, name, (a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])), "side"))
    for name in {n.upper() for n in options} - names - set(holds) - {q[1].upper() for q in other}:
        way = [p for line in lines for p in line[::5]]
        found = [(min(math.hypot(p[0] - q[0], p[1] - q[1]) for q in way), p) for n, a, b in data["edges"] if n.upper() == name for p in (a, b)] if way else []
        if found:
            other.insert(0, (-1e9, name, min(found)[1], "side"))
    return (ends + [(n, p, "hold") for n, p in holds.items()] + [q[1:] for q in sorted(own) if not here(q)]
            + [q[1:] for q in sorted(other) if not here(q)])


def route_view(data, line, names, runway, options=(), holds=(), hold=""):
    """What the map shows of a route, here and on the /bar page: (its pieces in metres, where it ends or None,
    {name: point} of the holding points, [(point, direction of the taxiway)] for their stripes, the names).
    line = as read_line, holds = ((name, lat, lon), ...), hold = the holding point of this route."""
    pts = [[data["proj"](*p) for p in part] for part in (line or {}).get("lines") or () if len(part) > 1]
    end = pts[-1][-1] if pts else None
    held = {n.upper(): data["proj"](lat, lon) for n, lat, lon in holds}
    if hold and end and math.dist(held.get(hold.upper(), end), end) < HOLD_OWN_M:
        held[hold.upper()] = end
    stripes = [(p, across(data["edges"], n, p)) for n, p in held.items()]
    return pts, end, held, stripes, route_names(data, pts, names, runway, options, held)


RUNWAY_MIN_PX, RUNWAY_RIM_PX = 5.0, 1.5     # a runway: at least this wide on the map, and the white edge on each side of it
RUNWAY_DASH_M, RUNWAY_DASH_PX = 30.0, 9.0   # a dash of its centre line, and as long as the space after it: at least so many pixels


def runway_shape(a, b, wide, scale):
    """A runway from a to b in metres at this scale: (its white edge, the runway itself: both triangles, the dashes: lines)."""
    long = math.dist(a, b)
    if long < 1.0:
        return [], [], []
    ux, uy = (b[0] - a[0]) / long, (b[1] - a[1]) / long
    half = max(wide, RUNWAY_MIN_PX / scale) / 2.0

    def box(h):
        p, q, r, s = [(e[0] - k * h * uy, e[1] + k * h * ux) for e, k in ((a, 1), (a, -1), (b, -1), (b, 1))]
        return [p, q, r, p, r, s]
    dash, dashes = max(RUNWAY_DASH_M, RUNWAY_DASH_PX / scale), []
    for k in range(int((long - dash) / (2.0 * dash))):
        dashes += [(a[0] + m * ux, a[1] + m * uy) for m in ((2 * k + 1) * dash, (2 * k + 2) * dash)]
    return box(half + RUNWAY_RIM_PX / scale), box(half), dashes


RUNWAY_STEPS, RUNWAY_EDGE_PX = 60, 24       # the runway sign: places tried along the runway, room to the edge of the map


def sign_half(high):
    return 0.9 * high


def other_end(name):
    """The name of the same runway from the other side: 24 -> 06, 18L -> 36R; "" when it is no runway number."""
    number, side = name.rstrip("LRC"), name[len(name.rstrip("LRC")):]
    if not number.isdigit():
        return ""
    return "%02d%s" % ((int(number) + 17) % 36 + 1, {"L": "R", "R": "L"}.get(side, side))


def along_runway(view, p, q):
    """The first point of the runway from its start p to its other end q that is in the view, else p: its sign stays on the map."""
    for i in range(RUNWAY_STEPS + 1):
        f = i / float(RUNWAY_STEPS)
        at = (p[0] + f * (q[0] - p[0]), p[1] + f * (q[1] - p[1]))
        if view.inside(view.point(at), RUNWAY_EDGE_PX):
            return at
    return p


def place_names(view, names, stands, width, aircraft, high=LETTER_PX, beside=(), keep=()):
    """[(text, x, y, half width, kind, the point on the ground)] that fit in the view without covering each other or the aircraft; high = of a capital.
    beside = the points with something to see (the stripes of a holding point): the name stands next to it, not on it.
    keep = points no name may cover (the stripes of a hard holding point)."""
    tall = sign_half(high)
    r = aircraft[2] if len(aircraft) > 2 else 20.0
    out, boxes, at = [], [(aircraft[0] - r, aircraft[1] - r, aircraft[0] + r, aircraft[1] + r)], {}
    b = view.bounds
    kept = [view.point(p) for p in keep]
    boxes += [(x - STRIPE_PX, y - STRIPE_PX, x + STRIPE_PX, y + STRIPE_PX) for x, y in kept]

    def put(text, x, y, kind):
        w = width(text) / 2.0 + 0.5 * high
        box = (x - w, y - tall, x + w, y + tall)
        if box[0] < b[0] or box[1] < b[1] or box[2] > b[2] or box[3] > b[3]:
            return False
        if any(box[0] < q[2] and q[0] < box[2] and box[1] < q[3] and q[1] < box[3] for q in boxes):
            return False
        boxes.append(box)
        out.append((text, x, y, w, kind, spot))
        at.setdefault(text, []).append((x, y))
        return True
    for text, p, kind in names:
        x, y, spot = *view.point(p), p
        if view.inside((x, y)) and all(math.hypot(x - i, y - j) > NAME_APART_PX for i, j in at.get(text, ())):
            dx, dy = width(text) / 2.0 + 0.5 * high + STRIPE_PX + 4, tall + STRIPE_PX + 4
            ways = ((dx, 0), (-dx, 0), (0, dy), (0, -dy)) if p in beside or any(abs(x - i) < dx and abs(y - j) < dy for i, j in kept) else ((0, 0),)
            if not any(put(text, x + i, y + j, kind) for i, j in ways) and math.hypot(x - aircraft[0], y - aircraft[1]) < 2.0 * r:
                put(text, aircraft[0] + r + width(text) / 2.0 + 0.5 * high + 2, y, kind)       # beside the aircraft that stands on it
    if view.scale >= STAND_FROM:
        for text, p in stands:
            x, y, spot = *view.point(p), p
            if len(out) < 120 and view.inside((x, y)):
                put(text, x, y + tall + 3, "stand")
    return out


def read_line(root):
    """TarmacPilot's route line: {"icao", "route_id", "lines": [[(lat, lon), ...], ...]} or None."""
    try:
        with open(os.path.join(root, LINE_FILE), encoding="utf-8") as f:
            data = json.load(f)
        data["lines"] = [[(float(a), float(b)) for a, b in line] for line in data["lines"]]
        return data
    except (OSError, ValueError, TypeError, KeyError):
        return None


# ---------------------------------------------------------------- geometry
def clip_poly(pts, bounds):
    """A convex polygon cut to (left, bottom, right, top) (Sutherland-Hodgman)."""
    for axis, limit, sign in ((0, bounds[0], 1.0), (0, bounds[2], -1.0), (1, bounds[1], 1.0), (1, bounds[3], -1.0)):
        out = []
        for a, b in zip(pts[-1:] + pts[:-1], pts):
            da, db = (a[axis] - limit) * sign, (b[axis] - limit) * sign
            if (da >= 0) != (db >= 0):
                f = da / (da - db)
                out.append((a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])))
            if db >= 0:
                out.append(b)
        pts = out
        if not pts:
            break
    return pts


class View:
    """What the map shows: the point in the middle, pixels per metre, the heading that is up, and the drawing area."""

    def __init__(self, at, heading, half_m, bounds):
        self.at, self.bounds, self.heading = at, bounds, heading
        self.scale = min(bounds[2] - bounds[0], bounds[3] - bounds[1]) / (2.0 * half_m)
        h = math.radians(heading)
        self.cs, self.sn = math.cos(h) * self.scale, math.sin(h) * self.scale
        self.mid = ((bounds[0] + bounds[2]) / 2.0, (bounds[1] + bounds[3]) / 2.0)
        r = math.hypot(bounds[2] - bounds[0], bounds[3] - bounds[1]) / (2.0 * self.scale)      # to the corners, any heading
        self.box = (at[0] - r, at[1] - r, at[0] + r, at[1] + r)

    def point(self, p):
        dx, dy = p[0] - self.at[0], p[1] - self.at[1]
        return self.mid[0] + dx * self.cs - dy * self.sn, self.mid[1] + dx * self.sn + dy * self.cs

    def inside(self, p, m=0):
        b = self.bounds
        return b[0] + m <= p[0] <= b[2] - m and b[1] + m <= p[1] <= b[3] - m


def pan(sx, sy, scale, heading):
    """Dragging the map (sx, sy) pixels: how far its middle moves, in metres east / north."""
    h = math.radians(heading)
    c, s = math.cos(h), math.sin(h)
    rx, ry = -sx / max(scale, 1e-9), -sy / max(scale, 1e-9)
    return rx * c + ry * s, -rx * s + ry * c


def fit(lines, at, heading, width, height, margin=1.16, low=80.0, high=MAX_M):
    """The half range that shows the whole route with the aircraft in the middle."""
    small, half = max(1.0, min(width, height)), low
    h = math.radians(heading)
    c, s = math.cos(h), math.sin(h)
    for p in joined.from_iterable(lines):
        dx, dy = p[0] - at[0], p[1] - at[1]
        half = max(half, abs(dx * c - dy * s) * small / max(1.0, width) * margin, abs(dx * s + dy * c) * small / max(1.0, height) * margin)
    return min(half, high)


class Lines:
    """One kind of lines.  Each knows its box and, per detail level, its thinned points."""

    def __init__(self, lines):
        self.all = [(min(p[0] for p in c), min(p[1] for p in c), max(p[0] for p in c), max(p[1] for p in c), c) for c in lines if len(c) > 1]
        self.levels = {}

    def level(self, spacing):
        step = max(v for v in LOD_M if v <= max(spacing, 0.0))
        got = self.levels.get(step)
        if got is None:
            got = []
            for x0, y0, x1, y1, pts in self.all:
                kept = [pts[0]]
                for p in pts[1:-1]:
                    if abs(p[0] - kept[-1][0]) + abs(p[1] - kept[-1][1]) >= step:
                        kept.append(p)
                got.append((x0, y0, x1, y1, kept + [pts[-1]]))
            self.levels[step] = got
        return got

    def pieces(self, spacing):
        """The two ends of every piece at this detail level."""
        return [(a, b) for x0, y0, x1, y1, pts in self.level(spacing) for a, b in zip(pts, pts[1:])]


# the aircraft of the house style (TarmacXP view_any_aircraft.svg), nose up, the right half mirrored; convex pieces
_BODY = ((0, -62), (6, -58), (9, -42), (9, 12), (8, 40), (0, 55), (-8, 40), (-9, 12), (-9, -42), (-6, -58))
_WING, _TAIL = ((9, -14), (62, 14), (62, 26), (9, 12)), ((8, 40), (24, 52), (24, 61), (0, 55))
AIRCRAFT = (_BODY, _WING, tuple((-x, y) for x, y in _WING), _TAIL, tuple((-x, y) for x, y in _TAIL))
AIRCRAFT_HALF_M = 22.0               # half the length of an airliner; on the map never smaller than AIRCRAFT_PX
AIRCRAFT_PX = 15.0


def aircraft_marks(x, y, r, bounds):
    """Corners of triangles: the aircraft of the bar with its nose up, r = half its length; only what lies inside bounds."""
    k, out = r / 62.0, []
    for part in AIRCRAFT:
        pts = clip_poly([(x + px * k, y - py * k) for px, py in part], bounds)
        for a, b in zip(pts[1:], pts[2:]):
            out += [pts[0], a, b]
    return out


GRIP_PX = 24                        # the bottom right corner with the yellow stripes resizes the map, as the bar


def grip_sizes(k: float) -> tuple[float, float, float]:
    """(from the edge, between the stripes, thickness) of the three yellow stripes, as on the bar."""
    return max(2.5, 4.5 * k), max(2.8, 4.2 * k), max(1.3, 1.9 * k)


def window_geo(bar, bounds, size=None):
    """Under the bar and exactly as wide; above it when there is more room there.  All (left, top, right, bottom).
    size = (width, height) as dragged by the pilot: its shape is kept at the width of the bar."""
    left, top, right, bottom = bar
    want = max(220, min(560, int((right - left) * 0.5)))
    below, above = bottom - bounds[3], bounds[1] - top
    under = below >= want or below >= above
    if size is not None:
        want = round(size[1] * (right - left) / max(1, size[0]))
    if under:
        return left, bottom, right, bottom - max(120, min(want, below))
    return left, top + max(120, min(want, above)), right, top


def north_mark(bounds: tuple[float, float, float, float], heading: float, high: float
               ) -> tuple[tuple[float, float], list[tuple[float, float]], tuple[float, float, float, float]]:
    """The north arrow with 360 beyond its point, on the edge of the map where north is: (the middle of the text, the
    corners of the arrow's triangles with its tip last, the dark patch behind both), the patch wholly inside bounds."""
    dx, dy = -math.sin(math.radians(heading)), math.cos(math.radians(heading))      # north on the screen
    tw, th, pad = letters.width("360", high) / 2.0, high / 2.0, 0.3 * high
    base = abs(dx) * tw + abs(dy) * th + pad            # from the middle of the text: never touching it, at any angle
    arrow = [((a * high - base - 2.0 * high) * dx - s * high * dy, (a * high - base - 2.0 * high) * dy + s * high * dx)  # a: north
             for a, s in ((0, -.2), (1, -.2), (1, .2), (0, -.2), (1, .2), (0, .2), (1, -.6), (1, .6), (2, 0))]
    xs, ys = [p[0] for p in arrow] + [-tw, tw], [p[1] for p in arrow] + [-th, th]
    box = (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)
    left, bottom, right, top = bounds
    mx, my = (left + right) / 2.0, (bottom + top) / 2.0
    far = min(((right - mx - box[2]) if dx > 0 else (mx + box[0] - left)) / max(abs(dx), 1e-9),
              ((top - my - box[3]) if dy > 0 else (my + box[1] - bottom)) / max(abs(dy), 1e-9))
    x, y = mx + far * dx, my + far * dy
    return (x, y), [(x + a, y + b) for a, b in arrow], (x + box[0], y + box[1], x + box[2], y + box[3])


# ---------------------------------------------------------------- the window
def _packed(verts):
    flat = array("f", joined.from_iterable(verts))
    return flat, (c_float * len(flat)).from_buffer(flat), len(flat) // 2


def native_box(refs, bounds):
    """(x, y, width, height) in screen pixels of an area given in window units, for glScissor; as XPPython3's own windows do."""
    model, project, port = [0.0] * 16, [0.0] * 16, [0] * 4
    xp.getDatavf(refs[0], model, 0, 16)
    xp.getDatavf(refs[1], project, 0, 16)
    xp.getDatavi(refs[2], port, 0, 4)

    def native(x, y):                               # written out: the bars ask this every frame
        ex, ey, ez, ew = (model[i] * x + model[4 + i] * y + model[12 + i] for i in (0, 1, 2, 3))
        nx = project[0] * ex + project[4] * ey + project[8] * ez + project[12] * ew
        ny = project[1] * ex + project[5] * ey + project[9] * ez + project[13] * ew
        return (nx * 0.5 + 0.5) * port[2] + port[0], (ny * 0.5 + 0.5) * port[3] + port[1]
    (x0, y0), (x1, y1) = native(bounds[0], bounds[1]), native(bounds[2], bounds[3])
    left, low = round(min(x0, x1)), round(min(y0, y1))
    return left, low, round(max(x0, x1)) - left, round(max(y0, y1)) - low


QUICK = {"glVertexPointer": (c_int, c_uint, c_int, c_void_p), "glDrawArrays": (c_uint, c_int, c_int), "glColor4f": (c_float,) * 4,
         "glLineWidth": (c_float,), "glPushMatrix": (), "glPopMatrix": (), "glTranslatef": (c_float,) * 3, "glRotatef": (c_float,) * 4,
         "glScalef": (c_float,) * 3, "glPointSize": (c_float,), "glEnable": (c_uint,), "glDisable": (c_uint,),
         "glColorPointer": (c_int, c_uint, c_int, c_void_p), "glScissor": (c_int,) * 4, "glMatrixMode": (c_uint,),
         "glEnableClientState": (c_uint,), "glDisableClientState": (c_uint,), "glPushAttrib": (c_uint,), "glPopAttrib": (),
         "glPushClientAttrib": (c_uint,), "glPopClientAttrib": ()}


class Quick:
    """The GL calls made many times a frame, straight into the library PyOpenGL loaded: PyOpenGL asks for an error after
    every call, which costs far more than the call itself.  Without that library (and for all other calls): PyOpenGL."""

    def __init__(self, GL):
        self.GL = GL
        try:
            from OpenGL import platform
            found = {} if getattr(GL, "direct", False) is True else {   # gldirect: already direct
                n: CFUNCTYPE(None, *kinds)((n, platform.PLATFORM.GL)) for n, kinds in QUICK.items()}
        except Exception:                           # noqa - then as before
            found = {}
        self.__dict__.update(found)

    def __getattr__(self, name):
        return getattr(self.GL, name)


def _draw(GL, mode, packed):
    if packed[2]:
        GL.glVertexPointer(2, GL.GL_FLOAT, 0, packed[1])
        GL.glDrawArrays(mode, 0, packed[2])


class MapWindow:
    """The window under a bar.  data = read(); here() -> (lat, lon, heading); remember(half_m) saves the zoom."""
    low, high = MIN_M, MAX_M                        # as far as one zooms in and out (half of the shortest side)
    mag = staticmethod(lambda: None)                # the magnetic heading for the footer; none = not shown
    plain = staticmethod(lambda: None)              # (width, height) without a size of its own; none = it has none

    def __init__(self, geo, here, remember, half_m=None, opacity=lambda: 92, size=lambda: 1.0, mag=lambda: None,
                 resize=lambda w, h, done: None, above=lambda: False, plain=lambda: None):
        self.plain = plain
        self.resize, self.above, self.sizing = resize, above, None      # above: the map stands on top of the bar
        self.here, self.remember, self.opacity, self.size, self.mag = here, remember, opacity, size, mag
        self.half, self.auto = half_m or START_M, half_m is None
        self.data, self.text = None, "Reading the airport..."
        self.weather, self.foot = (), (None, None)      # the weather lines, longest first; the footer as laid out
        self.route, self.route_lines, self.route_end, self.holds, self.stripes = None, [], None, {}, []
        self.hard, self.hard_at = (), []            # hard holding points as given, and in metres
        self.moved, self.drag, self.now = (0.0, 0.0), None, (1.0, 0.0)
        self.key, self.ready, self.failed = None, None, False
        self.ahead = False                          # [C]: the aircraft low on the map, more of what is ahead
        self.names, self.current = [], ""
        self.packed, self.route_flat = {}, None     # the arrays of the airport (made once), and of the route line
        self.quick = None
        self.refs = [xp.findDataRef("sim/graphics/view/" + n) for n in ("modelview_matrix", "projection_matrix", "viewport")]
        self.id = xp.createWindowEx(*geo, 1, self.draw, self.click, None, lambda *a: xp.CursorArrow, self.wheel, None,
                                    xp.WindowDecorationNone, xp.WindowLayerFlightOverlay, None)     # as the bar: the list lies on top

    def close(self):
        wid, self.id = self.id, None
        if wid is not None:
            xp.destroyWindow(wid)

    def place(self, geo):
        if tuple(xp.getWindowGeometry(self.id)) != tuple(geo):
            xp.setWindowGeometry(self.id, *geo)

    def show(self, data, line, names=(), runway="", options=(), current="", holds=(), hold=""):
        """Once a second: the airport, TarmacPilot's route line (None = no line), the taxiways on the bar, the yellow one and the runway.
        holds = ((name, lat, lon), ...) the holding points of that runway, hold = the one of this route: where the line ends."""
        if current.upper() != self.current:
            self.current, self.key = current.upper(), None
        if data is not self.data:
            self.data, self.key, self.route, self.packed = data, None, None, {}
        mark = (id(line), id(data), tuple(names), runway, tuple(options), tuple(holds), hold, self.hard)
        if data is not None and mark != self.route:
            again = self.route is not None and self.route[:2] == mark[:2]
            self.route, self.key = mark, None
            pts, self.route_end, self.holds, self.stripes, self.names = route_view(data, line, names, runway, options, holds, hold)
            self.hard_at = hard_marks(data, self.hard)
            self.route_lines = Lines(pts)
            flat = self.route_lines.pieces(0.0)
            self.route_flat = _packed(joined.from_iterable(flat)) if flat else None
            if pts and self.auto and not again:
                l, t, r, b = xp.getWindowGeometry(self.id)
                lat, lon, hdg = self.here()
                self.half = fit(pts, data["proj"](lat, lon), hdg, r - l - 2 * SIDE_PX, t - b - (HEAD_PX + FOOT_PX) * self.grown())

    def grown(self) -> float:
        """The size of the letters: 1 at a bar of 68 pixels with the standard text size.  On a map dragged to a size of its
        own they grow and shrink with its shortest side, as far as head, foot, airport and buttons fit."""
        k = max(LETTER_MIN, min(LETTER_MAX, self.size()))
        plain = self.plain()
        if plain is None:
            return k
        left, top, right, bottom = xp.getWindowGeometry(self.id)
        wide, tall = right - left, top - bottom
        fits = min(wide / 220.0, tall / 120.0)              # at size 1 all fits the smallest window of window_geo
        return min(LETTER_MAX, fits, k * min(wide, tall) / min(plain))

    def aircraft_size(self, scale):
        return self.grown() * max(AIRCRAFT_PX, min(22.0, AIRCRAFT_HALF_M * scale))

    def name_high(self):
        """Height of the names on the map: with the bar, and with zooming in."""
        return LETTER_PX * self.grown() * max(1.0, min(ZOOM_MAX, (ZOOM_FROM_M / self.half) ** 0.35))

    def signs(self):
        """The names, the taxiway that is yellow in the taxi bar first: it always gets its place."""
        now = [(n, p, "now") for n, p, kind in self.names if kind in ("route", "hold") and n.upper() == self.current]
        return now + [q for q in self.names if q[2] not in ("route", "hold") or q[0].upper() != self.current]

    def stands_here(self):
        """The stand numbers worth showing: those of the terminal the aircraft is at."""
        d = self.data
        lat, lon, _heading = self.here()
        return own_terminal(list(zip(d["stand_names"], d["stands"], d["stand_keys"])), d["proj"](lat, lon))

    # -- drawing
    def runways(self, scale):
        """The edges, the runways and their dashes, ready to draw; made again after a zoom."""
        if self.packed.get("runway_scale") != scale:
            shapes = [runway_shape(a, b, w, scale) for a, b, w in self.data["runways"]]
            self.packed["runway_scale"] = scale
            self.packed["runways"] = [_packed([p for s in shapes for p in s[i]]) for i in (0, 1, 2)]
        return self.packed["runways"]

    def place_labels(self, view, aircraft):
        """Which names, and where against their point on the ground; their corners are made here, round (0, 0)."""
        d, high = self.data, self.name_high()
        ends = {n: p for n, p in d["ends"]}
        signs = [(n, along_runway(view, p, ends[other_end(n)]), kind) if kind == "runway" and other_end(n) in ends else (n, p, kind)
                 for n, p, kind in self.signs()]
        found = place_names(view, signs, self.stands_here() if view.scale >= STAND_FROM else (),
                            lambda t: letters.width(t, high), aircraft, high, set(self.holds.values()),
                            [p for p, _u in self.hard_at])
        tall, out = sign_half(high), []
        for text, x, y, w, kind, p in found:
            px, py = view.point(p)
            sign = None if kind == "stand" else _packed([(-w, -tall), (w, -tall), (w, tall), (-w, -tall), (w, tall), (-w, tall)])
            out.append((p, x - px, y - py, w, kind, sign, _packed(letters.lines(text, 0.5 * high - w, -high / 2.0, high))))
        return out, high, tall

    def labels(self, view, aircraft):
        """The placed names.  Placed again after a zoom or another route, and now and then while the picture moves; in
        between they move along with the ground, upright."""
        now, key = time.monotonic(), (self.half, view.bounds, self.grown())
        again = self.key is None or self.key != key
        if not again:
            at, heading, since = self.placed
            moved = math.hypot(view.at[0] - at[0], view.at[1] - at[1]) * view.scale
            turned = abs((view.heading - heading + 180.0) % 360.0 - 180.0)
            again = moved > NAMES_MOVE_PX or turned > NAMES_TURN or (now - since > NAMES_AGAIN_S and (moved > 1.0 or turned > 1.0))
        if again:
            self.ready, self.key, self.placed = self.place_labels(view, aircraft), key, (view.at, view.heading, now)
        return self.ready

    def arrays(self, key, step):
        """The squares of one kind with their C arrays, made the first time."""
        got = self.packed.get((key, step))
        if got is None:
            found = self.data["layers"][step] if key == "layers" else (self.data[key][step],)
            got = self.packed[(key, step)] = [[(x0, y0, x1, y1, (flat, (c_float * len(flat)).from_buffer(flat), len(flat) // 2))
                                               for x0, y0, x1, y1, flat in part] for part in found]
        return got

    def draw(self, wid, ref):
        if self.failed:
            return
        try:
            self.paint(wid)
        except Exception as exc:                    # noqa - never break X-Plane over a picture
            self.failed = True
            print("TarmacSync: map:", repr(exc))

    def paint(self, wid):
        GL = gldirect.load()
        if self.quick is None or self.quick.GL is not GL:
            self.quick = Quick(GL)
        GL = self.quick
        left, top, right, bottom = xp.getWindowGeometry(wid)
        k = self.grown()
        xp.setGraphicsState(0, 0, 0, 0, 1, 0, 0)
        culled = bool(GL.glIsEnabled(GL.GL_CULL_FACE))      # X-Plane leaves it on: filled areas would not show
        if culled:
            GL.glDisable(GL.GL_CULL_FACE)
        GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
        try:
            a = self.see_through()
            GL.glColor4f(*(_hex("#16243F") + (a,)))
            back = _packed([(left, bottom), (right, bottom), (right, top), (left, bottom), (right, top), (left, top)])
            _draw(GL, GL.GL_TRIANGLES, back)
            if self.data is not None:
                self.paint_map(GL, (left + SIDE_PX, bottom + FOOT_PX * k, right - SIDE_PX, top - HEAD_PX * k))
            self.paint_frame(GL, left, top, right, bottom, k)
        finally:
            GL.glDisableClientState(GL.GL_VERTEX_ARRAY)
            if culled:
                GL.glEnable(GL.GL_CULL_FACE)
            GL.glLineWidth(1.0)

    def see_through(self):
        """The Opacity slider of the settings, 0..1: for the background and the pavement."""
        return max(0.0, min(1.0, self.opacity() / 100.0))

    def write(self, GL, verts, color, high):
        """Letters: smooth lines, thicker when they are higher."""
        GL.glEnable(GL.GL_LINE_SMOOTH)
        GL.glColor4f(*(color + (1.0,)))
        GL.glLineWidth(max(1.3, 0.17 * high))
        _draw(GL, GL.GL_LINES, verts)
        GL.glDisable(GL.GL_LINE_SMOOTH)

    def paint_grip(self, GL, right, bottom, k):
        """The three yellow stripes in the bottom right corner: there the map is resized."""
        edge, step, thick = grip_sizes(k)
        x, y = right - edge, bottom + edge
        GL.glEnable(GL.GL_LINE_SMOOTH)
        GL.glColor4f(*(YELLOW + (1.0,)))
        GL.glLineWidth(thick)
        _draw(GL, GL.GL_LINES, _packed([p for i in (1, 2, 3) for p in ((x - i * step, y), (x, y + i * step))]))
        GL.glDisable(GL.GL_LINE_SMOOTH)

    def paint_frame(self, GL, left, top, right, bottom, k):
        """The airport at the top, [+] [C] [-], the scale and the stripes."""
        self.paint_grip(GL, right, bottom, k)
        high = LETTER_PX * k
        self.write(GL, _packed(letters.lines(self.data["icao"] if self.data is not None else self.text, left + 10, top - 8 * k - high, high)), GREY, high)
        if self.data is not None:
            y = top - 8 * k - high
            self.write(GL, _packed(letters.lines("[+]", right - 90 * k, y, high) + letters.lines("[C]", right - 60 * k, y, high)
                               + letters.lines("[-]", right - 30 * k, y, high)), WHITE, high)
            self.write(GL, self.footer(left, right, bottom, k, high), WHITE, high)

    def scale_text(self):
        return units.distance(int(self.half), 1, down=True)

    def footer(self, left, right, bottom, k, high):
        """The weather and the magnetic heading at the bottom left, the scale at the bottom right; laid out only when something changed."""
        scale = self.scale_text()
        mag = self.mag()
        hdg = "" if mag is None else "HDG %03d" % (int(mag + 0.5) % 360 or 360)      # whole degrees, 360 for north
        key = (scale, self.weather, hdg, left, right, bottom, k)
        if self.foot[0] != key:
            edge, step, _thick = grip_sizes(k)
            at = right - edge - 3 * step - 4 - letters.width(scale, high)       # clear of the stripes
            found = letters.lines(scale, at, bottom + 8 * k, high)
            room = at - (left + 10) - 2 * high          # never over the scale
            fits = ("  ".join(p for p in (t, hdg) if p) for t in self.weather + ("",))     # the weather gives way first
            line = next((t for t in fits if letters.width(t, high) <= room), "")
            if line:
                found = found + letters.lines(line, left + 10, bottom + 8 * k, high)
            self.foot = key, _packed(found)
        return self.foot[1]

    def paint_map(self, GL, bounds):
        lat, lon, heading = self.here()
        x, y = self.data["proj"](lat, lon)
        ex, ey = self.moved
        if self.ahead:                              # worked out each frame: it holds when turning and zooming
            tall = bounds[3] - bounds[1]
            scale = min(bounds[2] - bounds[0], tall) / (2.0 * self.half)
            ax, ay = pan(0.0, (AHEAD_AT - 0.5) * tall, scale, heading)
            ex, ey = ex + ax, ey + ay
        view = View((x + ex, y + ey), heading, self.half, bounds)
        self.now = (view.scale, heading)
        at = view.point((x, y))
        names, high, tall = self.labels(view, at + (self.aircraft_size(view.scale),))
        GL.glPushAttrib(GL.GL_ENABLE_BIT | GL.GL_SCISSOR_BIT | GL.GL_TRANSFORM_BIT)    # all put back below
        try:
            GL.glEnable(GL.GL_SCISSOR_TEST)
            GL.glScissor(*native_box(self.refs, bounds))            # nothing outside the map area
            GL.glMatrixMode(GL.GL_MODELVIEW)
            self.paint_ground(GL, view)
            self.paint_names(GL, view, names, high, tall)
            GL.glColor4f(*(WHITE + (1.0,)))
            _draw(GL, GL.GL_TRIANGLES, _packed(aircraft_marks(at[0], at[1], self.aircraft_size(view.scale), bounds)))
            self.paint_north(GL, bounds, heading)                   # last: over runways and names
        finally:
            GL.glPopAttrib()

    def paint_north(self, GL: Any, bounds: tuple[float, float, float, float], heading: float) -> None:
        """The north arrow and 360 on the edge of the map: magnetic north, as HDG in the footer; without it the map's north."""
        mag, high = self.mag(), self.name_high()
        (x, y), arrow, (l, b, r, t) = north_mark(bounds, heading if mag is None else mag, high)
        GL.glColor4f(*(_hex("#16243F") + (1.0,)))
        _draw(GL, GL.GL_TRIANGLES, _packed([(l, b), (r, b), (r, t), (l, b), (r, t), (l, t)]))
        GL.glColor4f(*(WHITE + (1.0,)))
        _draw(GL, GL.GL_TRIANGLES, _packed(arrow))
        self.write(GL, _packed(letters.lines("360", x - letters.width("360", high) / 2.0, y - high / 2.0, high)), WHITE, high)

    def turn(self, GL, view):
        """OpenGL from here on in metres on the ground: moved, turned and scaled as the view."""
        GL.glTranslatef(view.mid[0], view.mid[1], 0.0)
        GL.glRotatef(view.heading, 0.0, 0.0, 1.0)
        GL.glScalef(view.scale, view.scale, 1.0)
        GL.glTranslatef(-view.at[0], -view.at[1], 0.0)

    def paint_ground(self, GL, view):
        """Everything that is fixed on the airport: the corners stay in metres, OpenGL moves, turns and scales them."""
        left, low, right, high = view.box

        def squares(part, mode):
            for x0, y0, x1, y1, packed in part:
                if x1 >= left and x0 <= right and y1 >= low and y0 <= high:
                    _draw(GL, mode, packed)

        def width(color, pixels):
            GL.glColor4f(*color)
            GL.glLineWidth(pixels)                                  # in pixels, whatever the scale
        GL.glPushMatrix()
        try:
            self.turn(GL, view)
            asphalt, unpaved = self.arrays("layers", "fine" if self.half <= COARSE_FROM_M else "coarse")
            see = self.see_through()
            for part, color in ((unpaved, UNPAVED), (asphalt, ASPHALT)):    # they never lie on each other: pavement()
                GL.glColor4f(*(color[:3] + (color[3] * see,)))
                squares(part, GL.GL_TRIANGLES)
            step = max(v for v in LOD_M if v <= POINT_PX / max(view.scale, 1e-6))
            width(NETWORK, 2.0)
            squares(self.arrays("network", step)[0], GL.GL_LINES)
            width(YELLOW + (1.0,), 2.0)
            squares(self.arrays("lines", step)[0], GL.GL_LINES)
            for part, color, mode in zip(self.runways(view.scale), (WHITE + (1.0,), RUNWAY, WHITE + (1.0,)),
                                         (GL.GL_TRIANGLES, GL.GL_TRIANGLES, GL.GL_LINES)):
                width(color, 1.5)
                _draw(GL, mode, part)
            if self.route_flat:
                for color, pixels in ((ROUTE_EDGE, 6.5), (ROUTE + (1.0,), 3.8)):
                    width(color, pixels)
                    _draw(GL, GL.GL_LINES, self.route_flat)
            if self.half <= 1500 and self.data["stands"]:
                if "stands" not in self.packed:
                    self.packed["stands"] = _packed(self.data["stands"])
                GL.glColor4f(*(GREY + (1.0,)))
                _draw(GL, GL.GL_POINTS, self.packed["stands"])
        finally:
            GL.glPopMatrix()

    def paint_names(self, GL, view, names, high, tall):
        """The end of the route, the signs and the names: upright, in screen units."""
        for p, (ux, uy), colour, wide in all_stripes(self.stripes, self.hard_at):
            (x, y), (i, j) = view.point(p), view.point((p[0] + 100.0 * ux, p[1] + 100.0 * uy))
            if view.inside((x, y), 6):
                k = 1.0 / max(1e-6, math.hypot(i - x, j - y))
                i, j = (i - x) * k, (j - y) * k                 # along the taxiway on the screen; the stripes lie across it
                GL.glColor4f(*colour)
                GL.glLineWidth(wide)
                _draw(GL, GL.GL_LINES, _packed([(x + s * STRIPE_APART_PX * i + e * STRIPE_PX * -j, y + s * STRIPE_APART_PX * j + e * STRIPE_PX * i)
                                                for s in (-1, 1) for e in (-1, 1)]))
        if self.route_end is not None and self.route_end not in self.holds.values():
            ex, ey = view.point(self.route_end)
            if view.inside((ex, ey), 6):
                GL.glColor4f(*(YELLOW + (1.0,)))
                GL.glLineWidth(2.5)
                _draw(GL, GL.GL_LINES, _packed([(ex - 6, ey - 6), (ex + 6, ey + 6), (ex - 6, ey + 6), (ex + 6, ey - 6)]))
        shown = []
        for p, dx, dy, w, kind, sign, text in names:
            x, y = view.point(p)
            x, y = x + dx, y + dy
            if view.inside((x - w, y - tall)) and view.inside((x + w, y + tall)):
                shown.append((x, y, kind, sign, text))

        def put(x, y, draw):
            GL.glPushMatrix()
            GL.glTranslatef(x, y, 0.0)
            draw()
            GL.glPopMatrix()
        for x, y, kind, sign, text in shown:
            if sign:
                GL.glColor4f(*(SIGN_NOW if kind == "now" else SIGN_RUNWAY if kind == "runway" else SIGN))
                put(x, y, lambda: _draw(GL, GL.GL_TRIANGLES, sign))
        for x, y, kind, sign, text in shown:
            color = LETTERS_NOW if kind == "now" else WHITE if kind == "stand" else YELLOW
            put(x, y, lambda: self.write(GL, text, color, high))

    # -- mouse: wheel or [+] [-] = zoom, [C] = the aircraft low on the map, drag = move, a click = the aircraft in the middle again
    def zoom(self, steps):
        self.auto = False
        self.half = max(self.low, min(self.high, self.half * 0.82 ** steps))
        self.remember(self.half)

    def wheel(self, wid, x, y, wheel, clicks, ref):
        self.zoom(clicks)
        return 1

    def click(self, wid, x, y, status, ref):
        if status == xp.MouseDown:
            left, top, right, bottom = xp.getWindowGeometry(wid)
            k = self.grown()
            self.drag = self.sizing = None
            edge, step, _thick = grip_sizes(k)
            reach = max(GRIP_PX, edge + 3 * step)               # every stripe takes hold
            if x >= right - reach and y <= bottom + reach:
                self.sizing = (x, y, right - left, top - bottom, self.above(), False)
            elif y >= top - HEAD_PX * k and x >= right - 94 * k:
                if right - 63 * k <= x < right - 33 * k:
                    self.moved, self.ahead = (0.0, 0.0), True
                else:
                    self.zoom(1 if x < right - 63 * k else -1)
            else:
                self.drag = (x, y, False)
        elif self.sizing is not None:
            x0, y0, wide, tall, above, moved = self.sizing      # from the start, so that the limits do not drift
            moved = moved or abs(x - x0) + abs(y - y0) > CLICK_PX
            done = status != xp.MouseDrag
            self.sizing = None if done else (x0, y0, wide, tall, above, moved)
            if moved:
                self.resize(wide + x - x0, tall + (y - y0 if above else y0 - y), done)
        elif self.drag is not None and status == xp.MouseDrag:
            dx, dy = x - self.drag[0], y - self.drag[1]
            if self.drag[2] or abs(dx) + abs(dy) > CLICK_PX:
                ex, ey = pan(dx, dy, *self.now)
                self.moved = (self.moved[0] + ex, self.moved[1] + ey)
                self.drag = (x, y, True)
        elif self.drag is not None:
            if not self.drag[2]:
                self.moved, self.ahead = (0.0, 0.0), False
            self.drag = None
        return 1

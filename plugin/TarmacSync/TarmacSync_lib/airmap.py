# -*- coding: utf-8 -*-
"""The airport map that unfolds from the taxi bar (click the aircraft).  Moved here from TarmacPilot's wayfinder.

Everything comes from the airport's own apt.dat (the same file aptdata reads): pavement (row 110), runways (100), painted
taxi lines (120, line types 1, 7, 51, 57), green centre line lights (101), the taxi network (1202, only when nothing is
painted) and the stands (1300).  The blue route is the line TarmacPilot really follows (Output/TarmacPilot/taxi_line.json);
without TarmacPilot there is no such line and none is drawn.

read() is heavy and runs in a background thread; the rest is drawing in a plain X-Plane window with OpenGL."""
import json
import math
import os
import time
from array import array
from ctypes import c_float
from itertools import chain as joined

from . import aptdata, letters

try:
    import xp
except ImportError:                                 # outside X-Plane (tests)
    xp = None

LINE_FILE = os.path.join("Output", "TarmacPilot", "taxi_line.json")
KY = 110540.0
PAINTED, GREEN = {1, 7, 51, 57}, 101
FINE_M, COARSE_M, COARSE_FROM_M = 1.5, 8.0, 250.0   # how exact the pavement is drawn; coarse from this half range
MIN_M, MAX_M, START_M = 20.0, 12000.0, 310.0        # half of the shortest side of the map, metres
MAX_TRIANGLES = 3000                                # a guard for the frame rate
MAX_STANDS = 200
NEAR_M = 30.0                                       # a taxiway this close to the route line lies on it, or joins it
NAME_APART_PX, STAND_FROM = 220, 0.45               # the same name again after this far; stand numbers from this scale (pixels per metre)
LOD_M = (0.0, 3.0, 8.0, 20.0, 60.0, 150.0)          # point spacing of the prepared detail levels
POINT_PX, SAME_PX, CLICK_PX = 3.0, 2.0, 5
HEAD_PX, FOOT_PX, SIDE_PX = 26, 25, 8               # head and foot grow with the letters
LETTER_PX, LETTER_MIN, LETTER_MAX = 8.5, 0.8, 3.0  # height of a capital at size 1; the size follows the bar and its text setting
ZOOM_FROM_M, ZOOM_MAX = 600.0, 1.7                  # zoomed in closer than this the names grow too

_hex = lambda t: tuple(int(t[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
ASPHALT, UNPAVED = _hex("#6C757D") + (1.0,), _hex("#343A40") + (0.95,)
RUNWAY, NETWORK = (0.70, 0.71, 0.76, 1.0), (0.58, 0.63, 0.72, 1.0)
YELLOW, ROUTE, ROUTE_EDGE = _hex("#FFB323"), _hex("#0FB5E8"), _hex("#343A40") + (1.0,)
WHITE, GREY = _hex("#EDFAFF"), _hex("#B3BCBD")
SIGN, SIGN_NOW, LETTERS_NOW = _hex("#343A40") + (0.95,), YELLOW + (1.0,), _hex("#0A0F1C")      # yellow on dark grey; as in the taxi bar: the taxiway of now dark on yellow


# ---------------------------------------------------------------- reading apt.dat (background thread)
class Pause:
    """Every Python thread in X-Plane shares one engine: work a moment, then let X-Plane run."""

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


def triangulate(ring, pause=lambda: None):
    """Ear clipping of a simple polygon -> [(p, q, r)]; a broken ring is finished as a fan."""
    pts = list(ring)
    if len(pts) < 3:
        return []
    if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1])) < 0:
        pts.reverse()
    out, at, tries = [], 0, 0
    while len(pts) > 3:
        pause()
        n = len(pts)
        if tries >= n:
            return out + [(pts[0], pts[k], pts[k + 1]) for k in range(1, n - 1)]
        at %= n
        a, b, c = pts[at - 1], pts[at], pts[(at + 1) % n]
        (ax, ay), (bx, by), (cx, cy) = a, b, c
        ear = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax) > 0
        if ear:
            x0, x1, y0, y1 = min(ax, bx, cx), max(ax, bx, cx), min(ay, by, cy), max(ay, by, cy)
            for q in pts:
                px, py = q
                if (x0 <= px <= x1 and y0 <= py <= y1 and q != a and q != b and q != c
                        and (bx - ax) * (py - ay) - (by - ay) * (px - ax) >= 0
                        and (cx - bx) * (py - by) - (cy - by) * (px - bx) >= 0
                        and (ax - cx) * (py - cy) - (ay - cy) * (px - cx) >= 0):
                    ear = False
                    break
        if ear:
            out.append((a, b, c))
            del pts[at]
            tries = 0
            at = max(0, at - 1) if at % 2 else at       # not always the same corner: no long thin fans
        else:
            at, tries = at + 1, tries + 1
    return out + [tuple(pts)]


def _boxed(tris):
    return [(min(p[0] for p in t), min(p[1] for p in t), max(p[0] for p in t), max(p[1] for p in t), t) for t in tris]


def read(root, airport):
    """The map of an airport that aptdata has read, or None: everything in metres east / north of its centre."""
    mid = aptdata.centre(airport)
    rows = aptdata.find_block(airport["source"], airport["icao"]) if mid else None
    if rows is None:
        return None
    pause = Pause()
    lat0, lon0 = mid
    kx = 111320.0 * math.cos(math.radians(lat0))
    proj = lambda lat, lon: ((lon - lon0) * kx, (lat - lat0) * KY)
    polys, lines = features(rows, proj, pause)
    layers = {}
    for name, tol in (("fine", FINE_M), ("coarse", COARSE_M)):
        layers[name] = []
        for rings in polys:
            outer = simplify(rings[0], tol)
            xs, ys = [p[0] for p in outer], [p[1] for p in outer]
            holes = [t for r in rings[1:] for t in triangulate(simplify(r, tol), pause)]
            layers[name].append(((min(xs), min(ys), max(xs), max(ys)), _boxed(triangulate(outer, pause)), _boxed(holes)))
            pause()
    runways = []
    for q in rows:
        if q[0] == "100" and len(q) >= 20:
            try:
                runways.append((proj(float(q[9]), float(q[10])), proj(float(q[18]), float(q[19])), float(q[1])))
            except ValueError:
                pass
    network = [] if lines else [[proj(e[1], e[2]), proj(e[3], e[4])] for e in airport.get("taxi_edges") or ()]
    out = {"icao": airport["icao"], "proj": proj, "layers": layers, "runways": runways,
           "lines": Lines(lines), "network": Lines(network), "stands": [proj(s["lat"], s["lon"]) for s in airport["stands"]],
           "stand_names": [stand_number(s["name"]) for s in airport["stands"]],
           "edges": [(e[0], proj(e[1], e[2]), proj(e[3], e[4])) for e in airport.get("taxi_edges") or ()],
           "ends": [(r["name"], proj(r["lat"], r["lon"])) for r in airport["runways"]]}
    for step in LOD_M:                              # prepared here, not while drawing
        out["lines"].level(step)
        pause()
    return out


def stand_number(name):
    """Only the number of a stand: 'International Ramp 39' -> '39', 'Gate D7' -> 'D7'."""
    words = str(name).split()
    return next((w for w in reversed(words) if any(ch.isdigit() for ch in w)), words[-1] if words else "")[:6]


def route_names(data, lines, names, runway, options=()):
    """[(name, point, kind)] worth reading on this route, the most important first: its runway, its taxiways (names, as in the
    taxi bar) and the taxiways that join it, the other ways one could go; those at the junction itself.
    options = the ways TarmacPilot gave in a list of the taxi bar: also when they start a little farther away."""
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
    for name in {n.upper() for n in options} - names - {q[1].upper() for q in other}:
        way = [p for line in lines for p in line[::5]]
        found = [(min(math.hypot(p[0] - q[0], p[1] - q[1]) for q in way), p) for n, a, b in data["edges"] if n.upper() == name for p in (a, b)] if way else []
        if found:
            other.insert(0, (-1e9, name, min(found)[1], "side"))
    return ends + [q[1:] for q in sorted(own)] + [q[1:] for q in sorted(other)]


def sign_half(high):
    return 0.9 * high


def place_names(view, names, stands, width, aircraft, high=LETTER_PX):
    """[(text, x, y, half width, kind)] that fit in the view without covering each other or the aircraft; high = of a capital."""
    tall = sign_half(high)
    r = aircraft[2] if len(aircraft) > 2 else 20.0
    out, boxes, at = [], [(aircraft[0] - r, aircraft[1] - r, aircraft[0] + r, aircraft[1] + r)], {}
    b = view.bounds

    def put(text, x, y, kind):
        w = width(text) / 2.0 + 0.5 * high
        box = (x - w, y - tall, x + w, y + tall)
        if box[0] < b[0] or box[1] < b[1] or box[2] > b[2] or box[3] > b[3]:
            return False
        if any(box[0] < q[2] and q[0] < box[2] and box[1] < q[3] and q[1] < box[3] for q in boxes):
            return False
        boxes.append(box)
        out.append((text, x, y, w, kind))
        at.setdefault(text, []).append((x, y))
        return True
    for text, p, kind in names:
        x, y = view.point(p)
        if view.inside((x, y)) and all(math.hypot(x - i, y - j) > NAME_APART_PX for i, j in at.get(text, ())):
            if not put(text, x, y, kind) and math.hypot(x - aircraft[0], y - aircraft[1]) < 2.0 * r:
                put(text, aircraft[0] + r + width(text) / 2.0 + 0.5 * high + 2, y, kind)       # beside the aircraft that stands on it
    if view.scale >= STAND_FROM:
        for text, p in stands:
            x, y = view.point(p)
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
def clip_line(x1, y1, x2, y2, xmin, ymin, xmax, ymax):
    """The part of a line inside the rectangle (Liang-Barsky), or None."""
    dx, dy = x2 - x1, y2 - y1
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x1 - xmin), (dx, xmax - x1), (-dy, y1 - ymin), (dy, ymax - y1)):
        if abs(p) < 1e-12:
            if q < 0:
                return None
            continue
        if p < 0:
            t0 = max(t0, q / p)
        else:
            t1 = min(t1, q / p)
        if t0 > t1:
            return None
    return x1 + t0 * dx, y1 + t0 * dy, x1 + t1 * dx, y1 + t1 * dy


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
        self.at, self.bounds = at, bounds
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


def fit(lines, at, heading, width, height, margin=1.16):
    """The half range that shows the whole route with the aircraft in the middle."""
    small, half = max(1.0, min(width, height)), 80.0
    h = math.radians(heading)
    c, s = math.cos(h), math.sin(h)
    for p in joined.from_iterable(lines):
        dx, dy = p[0] - at[0], p[1] - at[1]
        half = max(half, abs(dx * c - dy * s) * small / max(1.0, width) * margin, abs(dx * s + dy * c) * small / max(1.0, height) * margin)
    return min(half, MAX_M)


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

    def screen(self, view, same=None):
        """The ends of all pieces in view, on the screen.  same = pieces on the same dots of this size are drawn once."""
        out, seen = [], set()
        vx, vy = view.at
        cx, cy = view.mid
        cs, sn = view.cs, view.sn
        left, low, right, high = view.box
        xmin, ymin, xmax, ymax = view.bounds
        for x0, y0, x1, y1, pts in self.level(POINT_PX / max(view.scale, 1e-6)):
            if x1 < left or x0 > right or y1 < low or y0 > high:
                continue
            px = py = None
            last = len(pts) - 1
            for k, (ex, ey) in enumerate(pts):
                dx, dy = ex - vx, ey - vy
                qx, qy = cx + dx * cs - dy * sn, cy + dx * sn + dy * cs
                if px is None:
                    px, py = qx, qy
                    continue
                if k < last and -POINT_PX < qx - px < POINT_PX and -POINT_PX < qy - py < POINT_PX:
                    continue
                piece = (px, py, qx, qy)
                px, py = qx, qy
                if not (xmin <= piece[0] <= xmax and ymin <= piece[1] <= ymax and xmin <= qx <= xmax and ymin <= qy <= ymax):
                    piece = clip_line(*(piece + (xmin, ymin, xmax, ymax)))
                    if piece is None:
                        continue
                if same:
                    a, b = (int(piece[0] // same), int(piece[1] // same)), (int(piece[2] // same), int(piece[3] // same))
                    key = (a, b) if a < b else (b, a)
                    if a == b or key in seen:
                        continue
                    seen.add(key)
                out.append(piece[:2])
                out.append(piece[2:])
        return out


def pavement(layers, view):
    """[(colour, triangle corners on the screen)]: the asphalt, and on it the unpaved islands."""
    vx, vy = view.at
    cx, cy = view.mid
    cs, sn, scale = view.cs, view.sn, view.scale
    left, low, right, high = view.box
    xmin, ymin, xmax, ymax = view.bounds
    seen = [L for L in layers if L[0][2] >= left and L[0][0] <= right and L[0][3] >= low and L[0][1] <= high]
    out, budget = [], MAX_TRIANGLES
    for which, color in ((1, ASPHALT), (2, UNPAVED)):
        verts = []
        for L in seen:
            for x0, y0, x1, y1, tri in L[which]:
                if x1 < left or x0 > right or y1 < low or y0 > high or ((x1 - x0) * scale < 1.5 and (y1 - y0) * scale < 1.5):
                    continue
                pts = []
                for ex, ey in tri:
                    dx, dy = ex - vx, ey - vy
                    pts.append((cx + dx * cs - dy * sn, cy + dx * sn + dy * cs))
                (ax, ay), (bx, by), (ex, ey) = pts
                if ((ax < xmin and bx < xmin and ex < xmin) or (ax > xmax and bx > xmax and ex > xmax)
                        or (ay < ymin and by < ymin and ey < ymin) or (ay > ymax and by > ymax and ey > ymax)):
                    continue
                if budget <= 0:
                    break
                budget -= 1
                if (xmin <= ax <= xmax and xmin <= bx <= xmax and xmin <= ex <= xmax
                        and ymin <= ay <= ymax and ymin <= by <= ymax and ymin <= ey <= ymax):
                    verts += pts
                    continue
                pts = clip_poly(pts, view.bounds)
                for k in range(1, len(pts) - 1):
                    verts += (pts[0], pts[k], pts[k + 1])
        out.append((color, verts))
    return out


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


def window_geo(bar, bounds):
    """Under the bar and exactly as wide; above it when there is more room there.  All (left, top, right, bottom)."""
    left, top, right, bottom = bar
    want = max(220, min(560, int((right - left) * 0.5)))
    below, above = bottom - bounds[3], bounds[1] - top
    if below >= want or below >= above:
        return left, bottom, right, bottom - max(120, min(want, below))
    return left, top + max(120, min(want, above)), right, top


# ---------------------------------------------------------------- the window
def _packed(verts):
    flat = array("f", joined.from_iterable(verts))
    return flat, (c_float * len(flat)).from_buffer(flat), len(flat) // 2


def _draw(GL, mode, packed):
    if packed[2]:
        GL.glVertexPointer(2, GL.GL_FLOAT, 0, packed[1])
        GL.glDrawArrays(mode, 0, packed[2])


class MapWindow:
    """The window under the taxi bar.  data = read(); here() -> (lat, lon, heading); remember(half_m) saves the zoom."""

    def __init__(self, geo, here, remember, half_m=None, opacity=lambda: 92, size=lambda: 1.0):
        self.here, self.remember, self.opacity, self.size = here, remember, opacity, size
        self.half, self.auto = half_m or START_M, half_m is None
        self.data, self.text = None, "Reading the airport..."
        self.route, self.route_lines, self.route_end = None, [], None
        self.moved, self.drag, self.now = (0.0, 0.0), None, (1.0, 0.0)
        self.key, self.ready, self.failed = None, None, False
        self.names, self.current = [], ""
        self.id = xp.createWindowEx(*geo, 1, self.draw, self.click, None, lambda *a: xp.CursorArrow, self.wheel, None,
                                    xp.WindowDecorationNone, xp.WindowLayerFlightOverlay, None)     # as the bar: the list lies on top

    def close(self):
        wid, self.id = self.id, None
        if wid is not None:
            xp.destroyWindow(wid)

    def place(self, geo):
        if tuple(xp.getWindowGeometry(self.id)) != tuple(geo):
            xp.setWindowGeometry(self.id, *geo)

    def show(self, data, line, names=(), runway="", options=(), current=""):
        """Once a second: the airport, TarmacPilot's route line (None = no line), the taxiways on the bar, the yellow one and the runway."""
        if current.upper() != self.current:
            self.current, self.key = current.upper(), None
        if data is not self.data:
            self.data, self.key, self.route = data, None, None
        mark = (id(line), id(data), tuple(names), runway, tuple(options))
        if data is not None and mark != self.route:
            again = self.route is not None and self.route[:2] == mark[:2]
            self.route, self.key = mark, None
            pts = [[data["proj"](*p) for p in part] for part in (line or {}).get("lines") or () if len(part) > 1]
            self.route_lines, self.route_end = Lines(pts), pts[-1][-1] if pts else None
            self.names = route_names(data, pts, names, runway, options)
            if pts and self.auto and not again:
                l, t, r, b = xp.getWindowGeometry(self.id)
                lat, lon, hdg = self.here()
                self.half = fit(pts, data["proj"](lat, lon), hdg, r - l - 2 * SIDE_PX, t - b - (HEAD_PX + FOOT_PX) * self.grown())

    def grown(self):
        """The size of the letters: 1 at a bar of 68 pixels with the standard text size."""
        return max(LETTER_MIN, min(LETTER_MAX, self.size()))

    def aircraft_size(self, scale):
        return self.grown() * max(AIRCRAFT_PX, min(22.0, AIRCRAFT_HALF_M * scale))

    def name_high(self):
        """Height of the names on the map: with the bar, and with zooming in."""
        return LETTER_PX * self.grown() * max(1.0, min(ZOOM_MAX, (ZOOM_FROM_M / self.half) ** 0.35))

    def signs(self):
        """The names, the taxiway that is yellow in the taxi bar first: it always gets its place."""
        now = [(n, p, "now") for n, p, kind in self.names if kind == "route" and n.upper() == self.current]
        return now + [q for q in self.names if q[2] != "route" or q[0].upper() != self.current]

    # -- drawing
    def prepare(self, view, aircraft):
        """All corners on the screen: computed again only when the picture moves 2 pixels or turns 1 degree."""
        d, high = self.data, self.name_high()
        stands = [q for q in (view.point(p) for p in d["stands"]) if view.inside(q, 3)] if self.half <= 1500 else []
        out = {"pavement": [(c, _packed(v)) for c, v in pavement(d["layers"]["fine" if self.half <= COARSE_FROM_M else "coarse"], view)]}
        out["runways"] = [(max(3.0, min(60.0, w * view.scale)), clip_line(*(view.point(a) + view.point(b) + tuple(view.bounds))))
                          for a, b, w in d["runways"]]
        out["network"] = _packed(d["network"].screen(view))
        out["lines"] = _packed(d["lines"].screen(view, SAME_PX))
        out["route"] = _packed(self.route_lines.screen(view)) if self.route_lines else None
        out["stands"] = _packed(stands[:MAX_STANDS])
        out["names"] = place_names(view, self.signs(), zip(d["stand_names"], d["stands"]) if view.scale >= STAND_FROM else (), lambda t: letters.width(t, high), aircraft, high)
        out["signs"] = []
        for color, kinds in ((SIGN, ("route", "side", "runway")), (SIGN_NOW, ("now",))):
            verts = []
            for _, x, y, w, kind in out["names"]:
                if kind in kinds:
                    l, r, lo, hi = x - w, x + w, y - sign_half(high), y + sign_half(high)
                    verts += [(l, lo), (r, lo), (r, hi), (l, lo), (r, hi), (l, hi)]
            out["signs"].append((color, _packed(verts)))
        out["letters"], out["high"] = [], high
        for color, kinds in ((YELLOW, ("route", "side", "runway")), (LETTERS_NOW, ("now",)), (WHITE, ("stand",))):
            verts = []
            for text, x, y, w, kind in out["names"]:
                if kind in kinds:
                    verts += letters.lines(text, x - w + 0.5 * high, y - high / 2.0, high)
            out["letters"].append((color, _packed(verts)))
        return out

    def draw(self, wid, ref):
        if self.failed:
            return
        try:
            self.paint(wid)
        except Exception as exc:                    # noqa - never break X-Plane over a picture
            self.failed = True
            print("TarmacSync: map:", repr(exc))

    def paint(self, wid):
        from OpenGL import GL
        left, top, right, bottom = xp.getWindowGeometry(wid)
        k = self.grown()
        xp.setGraphicsState(0, 0, 0, 0, 1, 0, 0)
        culled = bool(GL.glIsEnabled(GL.GL_CULL_FACE))      # X-Plane leaves it on: filled areas would not show
        if culled:
            GL.glDisable(GL.GL_CULL_FACE)
        GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
        try:
            a = max(0.0, min(1.0, self.opacity() / 100.0))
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

    def write(self, GL, verts, color, high):
        """Letters: smooth lines, thicker when they are higher."""
        GL.glEnable(GL.GL_LINE_SMOOTH)
        GL.glColor4f(*(color + (1.0,)))
        GL.glLineWidth(max(1.3, 0.17 * high))
        _draw(GL, GL.GL_LINES, verts)
        GL.glDisable(GL.GL_LINE_SMOOTH)

    def paint_frame(self, GL, left, top, right, bottom, k):
        """The airport at the top, [+] [-] and the scale."""
        high = LETTER_PX * k
        self.write(GL, _packed(letters.lines(self.data["icao"] if self.data is not None else self.text, left + 10, top - 8 * k - high, high)), GREY, high)
        if self.data is not None:
            y = top - 8 * k - high
            self.write(GL, _packed(letters.lines("[+]", right - 60 * k, y, high) + letters.lines("[-]", right - 30 * k, y, high)
                                   + letters.lines("%d m" % int(self.half), left + 10, bottom + 8 * k, high)), WHITE, high)

    def paint_map(self, GL, bounds):
        lat, lon, heading = self.here()
        x, y = self.data["proj"](lat, lon)
        view = View((x + self.moved[0], y + self.moved[1]), heading, self.half, bounds)
        self.now = (view.scale, heading)
        key = (round(view.at[0] * view.scale / 2.0), round(view.at[1] * view.scale / 2.0), round(heading), self.half, bounds, self.grown())
        if key != self.key:
            self.ready, self.key = self.prepare(view, view.point((x, y)) + (self.aircraft_size(view.scale),)), key
        got = self.ready
        for color, verts in got["pavement"]:
            GL.glColor4f(*color)
            _draw(GL, GL.GL_TRIANGLES, verts)

        def lines(verts, color, width):
            GL.glColor4f(*color)
            GL.glLineWidth(width)
            _draw(GL, GL.GL_LINES, verts)
        for width, piece in got["runways"]:
            if piece is not None:
                lines(_packed([piece[:2], piece[2:]]), RUNWAY, min(width, 10.0))
        lines(got["network"], NETWORK, 2.0)
        lines(got["lines"], YELLOW + (1.0,), 2.0)
        if got["route"]:
            lines(got["route"], ROUTE_EDGE, 6.5)
            lines(got["route"], ROUTE + (1.0,), 3.8)
        GL.glColor4f(*(GREY + (1.0,)))
        _draw(GL, GL.GL_POINTS, got["stands"])
        if self.route_end is not None:
            ex, ey = view.point(self.route_end)
            if view.inside((ex, ey), 6):
                lines(_packed([(ex - 6, ey - 6), (ex + 6, ey + 6), (ex - 6, ey + 6), (ex + 6, ey - 6)]), YELLOW + (1.0,), 2.5)
        for color, verts in got["signs"]:
            GL.glColor4f(*color)
            _draw(GL, GL.GL_TRIANGLES, verts)
        for color, verts in got["letters"]:
            self.write(GL, verts, color, got["high"])
        at = view.point((x, y))
        GL.glColor4f(*(WHITE + (1.0,)))
        _draw(GL, GL.GL_TRIANGLES, _packed(aircraft_marks(at[0], at[1], self.aircraft_size(view.scale), bounds)))

    # -- mouse: wheel or [+] [-] = zoom, drag = move, a click = the aircraft in the middle again
    def zoom(self, steps):
        self.auto = False
        self.half = max(MIN_M, min(MAX_M, self.half * 0.82 ** steps))
        self.remember(self.half)

    def wheel(self, wid, x, y, wheel, clicks, ref):
        self.zoom(clicks)
        return 1

    def click(self, wid, x, y, status, ref):
        if status == xp.MouseDown:
            left, top, right, bottom = xp.getWindowGeometry(wid)
            k = self.grown()
            if y >= top - HEAD_PX * k and x >= right - 64 * k:
                self.zoom(1 if x < right - 33 * k else -1)
            else:
                self.drag = (x, y, False)
        elif self.drag is not None and status == xp.MouseDrag:
            dx, dy = x - self.drag[0], y - self.drag[1]
            if self.drag[2] or abs(dx) + abs(dy) > CLICK_PX:
                ex, ey = pan(dx, dy, *self.now)
                self.moved = (self.moved[0] + ex, self.moved[1] + ey)
                self.drag = (x, y, True)
        elif self.drag is not None:
            if not self.drag[2]:
                self.moved = (0.0, 0.0)
            self.drag = None
        return 1

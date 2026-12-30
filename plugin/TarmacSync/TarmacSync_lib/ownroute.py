# -*- coding: utf-8 -*-
"""TarmacSync's own taxi route, without TarmacPilot: from the stand (behind the pushback) to the holding point, and from
the runway exit to the stand.  The route itself is TarmacPilot's (TarmacSync_lib/route: generated copies); this file
only decides when to plan and turns the answer into the dicts of taxi_route.json and taxi_line.json.

All planning runs outside X-Plane's Python (routeworker.py: one separate process, as TarmacPilot has): handle() is the
work done there, Planner is what stays in the plugin and only looks where the aircraft is on the finished route.
Real traffic weighs in the choice of the route as in TarmacPilot (traffic.py, in the same separate process).

No X-Plane calls; the only network is the traffic's, never in X-Plane's own Python."""
import math
import os
import time

from . import airmap, aptdata, crosscheck, findpython, routeworker, standalone, store, traffic, weather
from .route import arrivalplan, candidates, centerline, holding, netcache, pushback, pushpose, taxichoice, taxiexport
from .route import yellowarc
from .route.config import (DEFAULT_NOSE_OFFSET, DEFAULT_WHEELBASE, DELTA_CAP_DEG, FLOW_FOLLOW_MIN_PIECES, FLOW_PLAN_AGAIN,
                           GATE_HEADING_DEG, GATE_RADIUS_M, PUSH_RAY_M, PUSH_RAY_SKIP_M, PUSH_SECTOR_DEG)
from .route.airport import Net
from .route import driveline, standjoin
from .route.breathe import breathe
from .route.geo import point_segment
from .route.hpflow import crossed_runways
from .route.painted import KINK_MAX_DEG, _angle, _blend, _boxes, _diff, _to_segment, _unit, sharpest
from .route.router import Router, build_instructions
from .route.speed import path_physical_screen

HIDE = "hide"               # update(): this taxi is over, show nothing (None: no route of our own, the simple bar)
OFF_ROUTE_M = 60.0          # clearly off the route: plan again ...
STEER_MAX_DEG = 60.0            # a nose wheel of an aircraft that gives no angle of its own
LEFT_STILL_S = 3.0              # standing this long ...
LEFT_LOST_M = 5.0               # ... with the nose wheel (and the main gear) this far beside the line: planned again from it
LEFT_MOVED_M = 8.0              # a line from where the pushback should end: the aircraft this far from where it was planned
LEFT_TURNED_DEG = 60.0          # ... or the nose this far off the way the line runs there (towed, turned on the spot)
LEFT_END_M = 60.0               # not at the end of the line: there it is driven
LOOK_M = 30.0               # a joined route: looked this far beyond what was rolled, so no later part of it is taken
ROLLOUT_DEG = 45.0          # nose within this of the runway heading: still rolling out
ON_PIECE_M = 15.0           # this close to a piece of the chosen route, nose along it: we are on it
AGAIN_S = 4.0               # ... but not more often than this
RETRY_MOVE_M = 50.0         # no route from here: try again after the aircraft has moved this far
PREPARE_M = 80000.0         # in the air: this close to the destination its airport is read and the exits are worked out
KEEP_AIRPORTS = 3
TRAFFIC_ASK_S = 5.0         # so often the traffic is asked after (the services themselves: TarmacPilot's intervals)
STILL_KT = 1.0              # a new plan because of the traffic only below this speed
RELOAD_S = 10.0             # a reload of the scripts: rolling on for this long is not being moved


# ---------------------------------------------------------------- apt.dat and the taxi network, kept for the next time
_ROOT = [""]


def find_block(path, icao):
    """The same text as TarmacPilot's airport.find_airport_block, but read where it was found before."""
    found = aptdata.locate(path, icao, store.folder(_ROOT[0]) if _ROOT[0] else None)
    return found[0].decode("utf-8", "replace") + "\n" if found else None


def read_block(root, icao, paths):
    """(apt.dat, the lines of the airport) from the same file the settings lists come from."""
    airport = aptdata.load(root, icao)
    if not airport:
        return None, None
    found = aptdata.locate(airport["source"], icao, store.folder(root), airport.get("at"))
    return (airport["source"], found[0].decode("utf-8", "replace") + "\n") if found else (None, None)


netcache.load_airport_cache = read_block
netcache.find_airport_block = find_block


def _net_from(root, airport):
    glob = os.path.join(root, "Global Scenery", "Global Airports", "Earth nav data", "apt.dat")
    return [airport.get("signature"), store.file_signature(glob), store.code("route")]


def load_net(root, icao):
    """TarmacPilot's taxi network of an airport, or None."""
    _ROOT[0] = root
    airport = aptdata.load(root, icao)
    if not airport:
        return None
    made_from = _net_from(root, airport)
    found = store.load(root, icao, "net")
    if found and found[0] == made_from:
        return same_stands(found[1], airport)
    built = netcache.build(root, icao)
    if not built:
        return None
    store.save(root, icao, "net", made_from, built[0])
    return same_stands(built[0], airport)


def same_stands(net, airport):
    """A stand name can be twice in the airport data (Sydney has two stands 11, 669 m apart).  The route goes to the one that the
    bar, the list and the map show: that of aptdata."""
    for s in airport.get("stands") or ():
        if s["name"] in net.stands:
            net.stands[s["name"]] = (s["lat"], s["lon"], s["hdg"], s["kind"])
    return net


# ---------------------------------------------------------------- geometry
def _metres(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def nearest_on(pts, p, lo=0.0, hi=float("inf")):
    """(distance, metres along pts) of the point of the line nearest to p; only pieces between lo and hi along it."""
    best, s = (float("inf"), 0.0), 0.0
    for a, b in zip(pts, pts[1:]):
        length = _metres(a, b)
        if length > 1e-9 and s + length >= lo and s <= hi:
            dx, dy = b[0] - a[0], b[1] - a[1]
            t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (length * length)))
            d = math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)
            if d < best[0]:
                best = (d, s + t * length)
        s += length
    return best


def length_of(pts):
    return sum(_metres(a, b) for a, b in zip(pts, pts[1:]))


def cut(pts, lo, hi):
    """The part of the line between lo and hi metres along it."""
    out, s = [], 0.0
    for a, b in zip(pts, pts[1:]):
        length = _metres(a, b)
        if length > 1e-9 and s + length >= lo and s <= hi:
            at = lambda m: (a[0] + (b[0] - a[0]) * (m - s) / length, a[1] + (b[1] - a[1]) * (m - s) / length)
            if not out:
                out.append(at(max(s, lo)))
            out.append(at(min(s + length, hi)))
        s += length
    return out


CROSSING_M = 150.0                      # shorter on the departure runway and off it again: only crossed
NO_GATE_M = 50.0                        # no holding position known where the line would turn onto the runway: this far before its edge


def runway_entry(net, pts, rwy):
    """Metres along the line where it turns onto its departure runway before its last piece (to taxi along it), else None."""
    on = lambda p: rwy in str(net.runway_at(p[0], p[1], None, 0.0) or "").split("/")
    if on(pts[0]):
        return None                     # it already stands there
    began, s = None, 0.0
    for a, b in zip(pts, pts[1:]):
        length = _metres(a, b)
        steps = max(1, math.ceil(length / 5.0))
        for k in range(1, steps + 1):
            at = s + length * k / steps
            if on((a[0] + (b[0] - a[0]) * k / steps, a[1] + (b[1] - a[1]) * k / steps)):
                began = at if began is None else began
                if at - began > CROSSING_M:
                    return began
            else:
                began = None
        s += length
    return None


def gate_cut(net, pts, rwy):
    """A departure line ends at the holding position of its runway, as far as the airport data has one, and never goes onto that
    runway to taxi along it: that needs a clearance."""
    entry = runway_entry(net, pts, rwy)
    if entry is None:
        return _gate_cut(net, pts, rwy)
    before = cut(pts, 0.0, entry)
    held = _gate_cut(net, before, rwy) if len(before) > 1 else before
    return held if held is not before else cut(pts, 0.0, max(1.0, entry - NO_GATE_M))


def _gate_cut(net, pts, rwy):
    gates = getattr(net, "hold_gates", None) or []
    total = length_of(pts)
    tail = cut(pts, max(0.0, total - 700.0), total)
    if len(tail) < 2:
        return pts
    other = {g.runway for g in gates if rwy not in g.runway.split("/")}
    heading = math.degrees(math.atan2(tail[1][0] - tail[0][0], tail[1][1] - tail[0][1]))
    ahead, _gate = holding.last_before_runway(gates, tail[0][0], tail[0][1], heading, tail, 800.0, other)
    if ahead is None or ahead <= 0.0:
        return pts
    return cut(pts, 0.0, total - length_of(tail) + ahead)


END_GATE_M = (20.0, 40.0)                 # the holding position of the departure: so far before / after the end of our line


def marks(net, chain, s0, total, kind, rwy, path=()):
    """{"xrwy": [[runway, metres along the bar]] of the runways our own route crosses, "hard": [metres] of the holding
    position before each of them and before the departure runway, "hard_map": the same points for the map}; only the keys
    with something in them.  From our own route and our own airport data; a holding position it has not is not invented."""
    try:
        return _marks(net, chain, s0, total, kind, rwy, path)
    except Exception:                       # never at the cost of the bar
        return {}


def _marks(net, chain, s0, total, kind, rwy, path):
    starts = [0.0]
    for a, b in zip(chain, chain[1:]):
        starts.append(starts[-1] + _metres(a, b))
    crossed = []                            # (metres along the chain, runway)
    for x1, y1, x2, y2, length, half, _hdg, name in (r[:8] for r in net.runways):
        axis = _metres((x1, y1), (x2, y2))
        if axis <= 1.0:
            continue
        ux, uy = (x2 - x1) / axis, (y2 - y1) / axis
        side = lambda p: (p[1] - y1) * ux - (p[0] - x1) * uy
        left = not (kind == "arrival" and rwy in name.split("/"))   # the landing runway counts once we are off it
        last = None
        for k, p in enumerate(chain):
            d = side(p)
            if abs(d) <= 1.5:
                continue                    # on the centre line: not yet on either side
            if last is not None and side(chain[last]) * d < 0 and left:
                for j in range(last, k):    # the piece where the other side is reached
                    da, db = side(chain[j]), side(chain[j + 1])
                    if da != db and (da * db <= 0):
                        f = da / (da - db)
                        cx = chain[j][0] + f * (chain[j + 1][0] - chain[j][0])
                        cy = chain[j][1] + f * (chain[j + 1][1] - chain[j][1])
                        if -5.0 <= (cx - x1) * ux + (cy - y1) * uy <= axis + 5.0:
                            crossed.append((starts[j] + f * (starts[j + 1] - starts[j]), name))
                        break
            left = left or abs(d) > half
            last = k
    found = {}                              # runway -> [(metres, point, direction)] of the holding positions on our route
    for j, (a, b) in enumerate(zip(chain, chain[1:])):
        length = starts[j + 1] - starts[j]
        if length < 0.05:
            continue
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        for g in getattr(net, "hold_gates", None) or ():
            if ux * g.ix + uy * g.iy < holding.INWARD_COS:
                continue
            f = holding._cross(a[0], a[1], b[0], b[1], *g.ends())
            if f is not None:
                hit = (starts[j] + f * length, (a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])), (ux, uy))
                for end in str(g.runway).split("/"):
                    found.setdefault(end, []).append(hit)
    end = s0 + total
    crossed = sorted(c for c in crossed if s0 < c[0] <= end)
    holds, before = [], {}
    for at, name in crossed:
        ahead = [h for n in name.split("/") for h in found.get(n, ())
                 if max(s0, before.get(name, 0.0), at - holding.MAX_WALK_M) <= h[0] < at]
        if not ahead:                       # no holding position: where our line enters the 1204 zone of that runway
            ahead = _zone_start(net, chain, starts, path, name, max(s0, before.get(name, 0.0)), at)
        if ahead:
            holds.append(max(ahead))
        before[name] = at
    if kind == "departure":
        ahead = [h for h in found.get(rwy, ()) if max(s0, end - END_GATE_M[0]) <= h[0] <= end + END_GATE_M[1]]
        if ahead:
            holds.append(min(ahead, key=lambda h: abs(h[0] - end)))
    holds.sort()
    bar = lambda s: round(min(total, s - s0), 1)
    geo = lambda x, y: (net.lat0 + y / net.ky, net.lon0 + x / net.kx)
    out = {}
    if crossed:
        out["xrwy"] = [[name, bar(at)] for at, name in crossed]
    if holds:
        out["hard"] = [bar(h[0]) for h in holds]
        out["hard_map"] = [(*geo(*p), *geo(p[0] + 10.0 * ux, p[1] + 10.0 * uy)) for _s, p, (ux, uy) in holds]
    return out


def _zone_start(net, chain, starts, path, name, lo, at):
    """[(metres, point, direction)] where our line goes into the hold short zone (apt.dat row 1204) of this runway, in
    the last run of such pieces before the crossing; [] when the data has none there."""
    hot = getattr(net, "hot_edges", None) or {}
    out, inside = [], False
    for j, tr in enumerate(path[:len(chain) - 1]):
        if starts[j] >= at:
            break
        zone = tr[0] in hot and bool(holding._zone_runways(hot[tr[0]], name))
        if zone and not inside:
            a, b = chain[j], chain[j + 1]
            length = starts[j + 1] - starts[j]
            if length >= 0.05:
                out = [(starts[j], a, ((b[0] - a[0]) / length, (b[1] - a[1]) / length))]
            else:
                zone = False
        inside = zone
    return [h for h in out if lo <= h[0] < at and at - h[0] <= holding.MAX_WALK_M]


def turns_ahead(plan, x, y, heading):
    """[[metres along the bar, degrees (+ = right), "lat lon"]] of the bends of more than 25 degrees of the plan's taxiways,
    or None when the aircraft is not on them or does not point along them."""
    chain, starts = plan["chain"], [0.0]
    for a, b in zip(chain, chain[1:]):
        starts.append(starts[-1] + _metres(a, b))
    pieces = [(i, a, b) for i, (a, b) in enumerate(zip(chain, chain[1:])) if _metres(a, b) > 0.5]
    bearing = lambda a, b: math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))
    turn = lambda to, frm: (to - frm + 180.0) % 360.0 - 180.0
    if not pieces or nearest_on(chain, (x, y))[0] > ON_PIECE_M:
        return None
    here = [p for p in pieces if starts[p[0]] <= plan["s"] + 0.5]
    if abs(turn(heading, bearing(*(here or pieces[:1])[-1][1:]))) > 100.0:
        return None
    out = []
    for (_i, a, b), (j, c, d) in zip(pieces, pieces[1:]):
        angle = turn(bearing(c, d), bearing(a, b))
        if abs(angle) > 25.0:
            net = plan["net"]
            out.append([round(starts[j] - plan["s0"], 1), round(angle),
                        "%.4f %.4f" % (net.lat0 + c[1] / net.ky, net.lon0 + c[0] / net.kx)])
    return out


def build_line(net, path, nose, wheelbase, at_stand_push, from_exit=False, heading=None, lead=False):
    """(SmoothPath, points from where the aircraft joins it) on the yellow line, or (None, None)."""
    smooth = centerline.green_centerline_path(net, path, wheelbase, True)[0] \
        or centerline.green_centerline_path(net, path, wheelbase, False)[0]
    if smooth is None:
        return None, None
    pts = list(smooth.p)
    first = net.trav(*path[0])[4]
    start = at_stand_push or nose
    d, s = nearest_on(pts, start, 0.0, first + 5.0)
    if at_stand_push and d > PAINT_OFF_M:                   # the pushback ends on paint beside the network: along it
        got = from_paint(net, cut(pts, s, float("inf")) or pts, at_stand_push, wheelbase)
        if got:
            return smooth, got
    if d < 25.0 or not (at_stand_push or from_exit):         # no pushback to come: from the nose wheel, however far
        pts = cut(pts, s, float("inf")) or pts
        if not at_stand_push and _metres(nose, pts[0]) > 1.0:
            pts.insert(0, nose)
        if not (at_stand_push or from_exit) and heading is not None:       # standing on a painted line: along it
            got = along_own_line(net, pts, nose, heading, wheelbase, lead)
            if got and not starts_back(got, heading):
                pts = got
    return smooth, pts


def starts_back(line, heading):
    """True when the first metres of this line lead back past the tail: the aircraft cannot set off that way."""
    return len(line) > 1 and abs(_diff(_angle(line[0], cut(line, 0.0, 6.0)[-1]), heading)) > 90.0


def rollout_line(net, router, rwy, nose, line):
    """While on the landing runway: from the nose wheel along its centre line to where `line` begins on it."""
    axis = router.runway_axis(rwy)
    if axis is None or len(line) < 2:
        return line
    (tx, ty), (ux, uy), _length = axis
    along = lambda p: (p[0] - tx) * ux + (p[1] - ty) * uy
    first, last = along(nose), along(line[0])
    if last <= first + 5.0 or abs((line[0][1] - ty) * ux - (line[0][0] - tx) * uy) > 30.0:
        return line                             # it begins at the nose wheel already, or not on this runway
    join = min(first + 40.0, last)
    steps = max(1, int((last - join) // 5.0) + 1)
    way = [nose] + [(tx + ux * s, ty + uy * s) for s in (join + (last - join) * k / steps for k in range(steps))]
    return way + [tuple(p) for p in line]


# ---------------------------------------------------------------- the painted line under the aircraft
OWN_ON_M, OWN_DEG = 4.0, 25.0   # the nose wheel stands this close to a painted line that runs this way
OWN_PUSHED_M = 8.0              # ... after the pushback: a few metres beside it is still on it
OWN_AWAY_M = 8.0                # ... and the route line goes this far beside it ...
OWN_AWAY_WITHIN_M = 80.0        # ... right from the start
OWN_BESIDE_M = 90.0             # what is left out of the route lies at most this far beside the paint (parallel lanes)
OWN_MAX_M = 2000.0
OWN_GAP_M, OWN_SIDE_M, OWN_ON_DEG = 10.0, 2.5, 15.0      # from one drawn piece of the paint onto the next
OWN_LEAD_M = 15.0               # from the nose wheel onto the paint
OWN_RADIUS_M = 35.0             # the arc from the paint into the route
PAINT_PUSH_M = 300.0            # a gate without a taxiway close behind: its pushback ends on paint at most this far back
PAINT_MIN_M = 40.0              # ... on a line at least this long, no loose mark
PAINT_OFF_M = 3.0               # this far beside the paint or the network is beside it
LEAD_M, LEAD_DEG, LEAD_TRIES = 150.0, 75.0, 300 # from the nose wheel onto a line ahead: so far, so much off the nose
LEAD_KINK_DEG = 7.0             # ... turning at most this per 1.5 m


def _own_way(chains, nose, heading, on=OWN_ON_M):
    """The painted line under the nose wheel, followed ahead: [points every 2 m or less], the first one abreast of the
    nose wheel.  None: no painted line there."""
    best = None
    for c, (x0, x1, y0, y1, chain) in enumerate(chains):
        if not (x0 - on <= nose[0] <= x1 + on and y0 - on <= nose[1] <= y1 + on):
            continue
        for line in (chain, chain[::-1]):
            for i, (a, b) in enumerate(zip(line, line[1:])):
                length = math.dist(a, b)
                if length < 0.05 or abs(_diff(_angle(a, b), heading)) > OWN_DEG:
                    continue
                t = max(0.0, min(1.0, ((nose[0] - a[0]) * (b[0] - a[0]) + (nose[1] - a[1]) * (b[1] - a[1])) / length ** 2))
                at = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                off = math.dist(nose, at)
                if off <= on and (best is None or off < best[0]):
                    best = (off, c, at, line[i + 1:])
    if best is None:
        return None
    _off, used, at, rest = best
    way, walked, seen = [at], 0.0, {used}
    while walked < OWN_MAX_M:
        for q in rest:
            p = way[-1]
            length = math.dist(p, q)
            if length < 0.05:
                continue
            if len(way) > 1 and length > 1.0 and abs(_diff(_angle(p, q), _angle(way[-2], p))) > 45.0:
                return way                  # a sharp corner is not this line going on
            n = int(math.ceil(length / 2.0))
            way += [(p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n) for k in range(1, n + 1)]
            walked += length
        if len(way) < 2:
            return None
        end, ahead, nxt = way[-1], _angle(way[-2], way[-1]), None
        ux, uy = math.sin(math.radians(ahead)), math.cos(math.radians(ahead))
        for c, (x0, x1, y0, y1, chain) in enumerate(chains):
            if c in seen or not (x0 - OWN_GAP_M <= end[0] <= x1 + OWN_GAP_M and y0 - OWN_GAP_M <= end[1] <= y1 + OWN_GAP_M):
                continue
            for line in (chain, chain[::-1]):
                for i, (a, b) in enumerate(zip(line, line[1:])):
                    if math.dist(a, b) < 0.05:
                        continue
                    off = abs(_diff(_angle(a, b), ahead))
                    before = (a[0] - end[0]) * ux + (a[1] - end[1]) * uy
                    beyond = (b[0] - end[0]) * ux + (b[1] - end[1]) * uy
                    if (off <= OWN_ON_DEG and before <= OWN_GAP_M and beyond > 0.5
                            and abs((a[0] - end[0]) * uy - (a[1] - end[1]) * ux) <= OWN_SIDE_M
                            and (nxt is None or off < nxt[0])):
                        nxt = (off, c, line[i + 1:])
        if nxt is None:
            return way
        seen.add(nxt[1])
        rest = nxt[2]
    return way


def paint_of(net):
    """The painted yellow lines of the airport: apt.dat and scenery, in metres."""
    return [c for name in ("paint", "scenery_lines") for c in getattr(getattr(net, name, None), "lines", None) or []]


def _paint_points(chains, at, reach):
    """(chain, a, b, point) every 3 m or less of the painted lines within `reach` of `at`."""
    for c, (x0, x1, y0, y1, chain) in enumerate(chains):
        if not (x0 - reach <= at[0] <= x1 + reach and y0 - reach <= at[1] <= y1 + reach):
            continue
        for a, b in zip(chain, chain[1:]):
            steps = max(1, int(math.ceil(math.dist(a, b) / 3.0)))
            for k in range(steps + 1):
                p = (a[0] + (b[0] - a[0]) * k / steps, a[1] + (b[1] - a[1]) * k / steps)
                if math.dist(at, p) <= reach:
                    yield c, a, b, p


def paint_push_point(net, stand):
    """(x, y) where the pushback of a gate ends when the taxi network lies too far behind it: on the first painted line
    straight behind the stand, else on the nearest one in the sector behind the tail.  None: no such line, or a painted
    line lies nearer ahead (there one drives off forward)."""
    x, y = net.proj(stand[0], stand[1])
    chains = _boxes([c for c in paint_of(net) if len(c) > 1 and length_of(c) >= PAINT_MIN_M])

    def straight(way):                  # the nearest painted line that crosses the ray from the stand, or None
        ux, uy, best = math.sin(math.radians(way)), math.cos(math.radians(way)), None
        for x0, x1, y0, y1, chain in chains:
            if x0 - PAINT_PUSH_M > x or x1 + PAINT_PUSH_M < x or y0 - PAINT_PUSH_M > y or y1 + PAINT_PUSH_M < y:
                continue
            for a, b in zip(chain, chain[1:]):
                if math.dist(a, b) < 0.05 or min(abs(_diff(_angle(a, b), way)), abs(_diff(_angle(b, a), way))) <= OWN_DEG:
                    continue            # along the axis: the lead-in of the stand, no line to end on
                f = holding._cross(x, y, x + ux * PAINT_PUSH_M, y + uy * PAINT_PUSH_M, a[0], a[1], b[0], b[1])
                if f is not None and f * PAINT_PUSH_M >= PUSH_RAY_SKIP_M and (best is None or f * PAINT_PUSH_M < best):
                    best = f * PAINT_PUSH_M
        return None if best is None else (x + ux * best, y + uy * best)
    tail = float(stand[2]) + 180.0
    found = straight(tail)
    if found is None:
        near = [(math.dist((x, y), p), p) for _c, _a, _b, p in _paint_points(chains, (x, y), PAINT_PUSH_M)
                if math.dist((x, y), p) >= PUSH_RAY_SKIP_M and abs(_diff(_angle((x, y), p), tail)) <= PUSH_SECTOR_DEG]
        found = min(near)[1] if near else None
    front = straight(float(stand[2]))
    if found is None or (front is not None and math.dist((x, y), front) < min(PUSH_RAY_M, math.dist((x, y), found))):
        return None
    return found


def lines_behind(lines, stand):
    """[(name, metres, (lat, lon))] of the lines straight behind a stand (lat, lon, heading), the nearest first: where the
    line from the stand, the way the tail points, crosses them.  Each name once; a line without a name ("") only where no
    other crossing lies within OWN_GAP_M: there it is the same line."""
    flat = airmap.projection((stand[0], stand[1]))
    way = float(stand[2]) + 180.0
    ux, uy = math.sin(math.radians(way)), math.cos(math.radians(way))
    best = {}
    for number, (name, points) in enumerate(lines):
        key = name or number                # without a name: each way by itself
        for p, q in zip(points, points[1:]):
            a, b = flat(*p), flat(*q)
            if math.dist(a, b) < 0.05 or min(abs(_diff(_angle(a, b), way)), abs(_diff(_angle(b, a), way))) <= OWN_DEG:
                continue                    # along the axis: the lead-in of the stand, no line to end on
            f = holding._cross(0.0, 0.0, ux * PAINT_PUSH_M, uy * PAINT_PUSH_M, a[0], a[1], b[0], b[1])
            if f is None or f * PAINT_PUSH_M < PUSH_RAY_SKIP_M or (key in best and best[key][1] <= f * PAINT_PUSH_M):
                continue
            g = holding._cross(a[0], a[1], b[0], b[1], 0.0, 0.0, ux * PAINT_PUSH_M, uy * PAINT_PUSH_M) or 0.0
            best[key] = (name, f * PAINT_PUSH_M, (p[0] + (q[0] - p[0]) * g, p[1] + (q[1] - p[1]) * g))
    found = [line for line in best.values() if line[0]]
    for line in sorted((line for line in best.values() if not line[0]), key=lambda line: line[1]):
        if all(abs(line[1] - other[1]) > OWN_GAP_M for other in found):
            found.append(line)
    return sorted(found, key=lambda line: line[1])


PLACES = {2: ("L", "R"), 3: ("L", "M", "R"), 4: ("L", "ML", "MR", "R"), 5: ("L", "ML", "M", "MR", "R")}
COMPASS = ("north", "east", "south", "west")


def line_rows(found, heads, stand_hdg):
    """[(text, name, (lat, lon))] of the list under GO, from L to R as seen the way the route goes.  found: lines_behind;
    heads: for each the bearing its route begins with (None: no route, left out).  text: number,direction,place."""
    got = [(line, head) for line, head in zip(found, heads) if head is not None]
    places = PLACES.get(len(got))
    if not places:
        return []
    if sum(math.sin(math.radians(head - stand_hdg - 180.0)) for _line, head in got) > 0:
        got.reverse()                       # the tail points to the left of the route: the farthest line is L
    return [(",".join(filter(None, (name, COMPASS[int((head + 45.0) % 360.0 // 90.0)], place))), name, at)
            for ((name, _d, at), head), place in zip(got, places)]


def way_rows(lines, name, at):
    """[(text, name, at, bearing)] of the list under GO with one line behind the stand: its two directions there."""
    flat = airmap.projection(at)
    near = [(_to_segment((0.0, 0.0), a, b), _angle(a, b)) for n, points in lines if n == name
            for a, b in ((flat(*p), flat(*q)) for p, q in zip(points, points[1:])) if math.dist(a, b) >= 0.05]
    if not near:
        return []
    ways = sorted((min(near)[1] % 360.0, (min(near)[1] + 180.0) % 360.0), key=lambda h: int((h + 45.0) % 360.0 // 90.0))
    return [(",".join(filter(None, (name, COMPASS[int((h + 45.0) % 360.0 // 90.0)]))), name, at, h) for h in ways]


def from_paint(net, route, push, wheelbase):
    """The route line from a pushback that ends on paint: over that line until it meets the route.  `route` begins beside
    `push`.  None: `push` is on no painted line, or on the taxi network (then as always)."""
    if any(not e[3] and point_segment(push[0], push[1], e[5], e[6], e[7], e[8]) <= PAINT_OFF_M for e in net.edges):
        return None
    on = [(_to_segment(push, a, b), _angle(a, b)) for c in paint_of(net) for a, b in zip(c, c[1:])
          if math.dist(a, b) >= 0.05 and abs(a[0] - push[0]) < 100.0 and abs(a[1] - push[1]) < 100.0]
    if not on or min(on)[0] > PAINT_OFF_M:
        return None
    line = [push] + list(route)
    towards = _angle(push, cut(line, 0.0, 200.0)[-1])
    for way in sorted((min(on)[1], min(on)[1] + 180.0), key=lambda h: abs(_diff(h, towards))):
        got = along_own_line(net, line, push, way, wheelbase, paint=paint_of(net))
        if got:
            return got
    return line


def _lead_ways(chains, nose, heading, wheelbase):
    """The nose wheel stands on no painted line: ([points], metres) of one smooth way from it onto a painted line ahead,
    and on along that line.  The nearest line first, one way per line."""
    found = []
    for c, a, b, p in _paint_points(chains, nose, LEAD_M):
        d = math.dist(nose, p)
        if d >= OWN_LEAD_M and abs(_diff(_angle(nose, p), heading)) <= LEAD_DEG and math.dist(a, b) >= 0.05:
            found += [(d, c, p, way) for way in (_angle(a, b), _angle(b, a)) if abs(_diff(way, heading)) <= LEAD_DEG]
    taken, tries = set(), 0
    for _d, c, p, way in sorted(found):
        if c in taken or tries >= LEAD_TRIES:
            continue
        breathe()
        tries += 1
        unit = lambda h: (math.sin(math.radians(h)), math.cos(math.radians(h)))
        arc = _blend(nose, unit(heading), p, unit(way))
        if sharpest(arc) > LEAD_KINK_DEG or not path_physical_screen(centerline.SmoothPath(list(arc), None), wheelbase, DELTA_CAP_DEG)[0]:
            continue
        on = _own_way(chains, p, way)
        if on:
            taken.add(c)
            yield arc + on[1:]


def along_own_line(net, route, nose, heading, wheelbase, lead=False, paint=None):
    """The route line `route` (from the nose wheel), but over the painted line the aircraft stands on until that line
    meets the route; from there the same points as before.  None: no such line, or the route already follows it, or
    it does not lead there - then the route line stays as it is.  The line stood on is looked for in every line of the
    check (crosscheck.all_lines), never on a runway; `paint`: these lines only (the pushback from the stand).  lead
    (after the pushback): standing on no painted line, first onto the nearest one ahead."""
    paint = paint or crosscheck.all_lines(net)
    if heading is None or len(route) < 2 or not paint or net.runway_at(nose[0], nose[1], None, 0.0):
        return None
    chains = _boxes(paint)
    way = _own_way(chains, nose, heading, OWN_PUSHED_M if lead else OWN_ON_M)
    if way is not None:
        if math.dist(nose, way[0]) <= OWN_ON_M:
            return _meet_route(net, route, way, nose, wheelbase, OWN_LEAD_M, True)
        seen = [way[0]] + list(route[1:])                       # the route as seen from the line it is beside
        return (_meet_route(net, seen, _ease_onto(way, nose, heading), nose, wheelbase, 0.5, True)
                or _ease_onto_route(seen, way, nose, heading))
    for way in _lead_ways(_boxes(paint_of(net)), nose, heading, wheelbase) if lead else ():   # on no line: as ever
        got = _meet_route(net, route, way, nose, wheelbase, 0.5)
        if got:
            return got
    return None


def _ease_onto(way, nose, heading):
    """The nose wheel stands a few metres beside its line: one smooth way onto it, then on along it."""
    walked = 0.0
    for i in range(1, len(way) - 1):
        walked += math.dist(way[i - 1], way[i])
        if walked >= 2.0 * OWN_LEAD_M:
            ahead = (math.sin(math.radians(heading)), math.cos(math.radians(heading)))
            return _blend(nose, ahead, way[i], _unit(way[i - 1], way[i + 1])) + way[i + 1:]
    return way


def _ease_onto_route(route, way, nose, heading):
    """A few metres beside a line that the route itself runs over: one smooth way onto the route.  None: it does not."""
    ahead = cut(route, 2.0 * OWN_LEAD_M, OWN_AWAY_WITHIN_M)
    if len(ahead) < 2 or any(min(_to_segment(p, a, b) for a, b in zip(way, way[1:])) > PAINT_OFF_M for p in ahead):
        return None
    return _ease_onto(route, nose, heading)


def _meet_route(net, route, way, nose, wheelbase, skip, turn_off=False, not_to=None):
    """The line over `way` until that meets the route; None when it does not.  turn_off: also where the route turns off
    short of this line, as it does from a lane beside it; and where this line bends away to one side and the route
    turns to the other, straight on into that turn.  not_to: only a route that leaves to the other side than this."""
    at, cells, cell = [0.0], {}, 2.0 * OWN_AWAY_M
    for i, (a, b) in enumerate(zip(route, route[1:])):
        at.append(at[-1] + math.dist(a, b))
        if at[i] > OWN_MAX_M + OWN_BESIDE_M:
            break
        for ix in range(int((min(a[0], b[0]) - OWN_AWAY_M) // cell), int((max(a[0], b[0]) + OWN_AWAY_M) // cell) + 1):
            for iy in range(int((min(a[1], b[1]) - OWN_AWAY_M) // cell), int((max(a[1], b[1]) + OWN_AWAY_M) // cell) + 1):
                cells.setdefault((ix, iy), []).append(i)
    along, away, meet = 0.0, False, None
    for p, q in zip(way, way[1:]):
        breathe()
        near = set(cells.get((int(p[0] // cell), int(p[1] // cell)), ())) | set(cells.get((int(q[0] // cell), int(q[1] // cell)), ()))
        if away:
            for i in sorted(near):
                a, b = route[i], route[i + 1]
                if math.dist(a, b) < 0.05 or abs(_diff(_angle(a, b), _angle(p, q))) > 100.0:
                    continue                                                    # never back along the route
                f = holding._cross(p[0], p[1], q[0], q[1], a[0], a[1], b[0], b[1])
                if f is not None:
                    g = holding._cross(a[0], a[1], b[0], b[1], p[0], p[1], q[0], q[1]) or 0.0
                elif _to_segment(q, a, b) <= 1.0 and abs(_diff(_angle(a, b), _angle(p, q))) <= 20.0:
                    f, g = 1.0, max(0.0, min(1.0, math.dist(a, q) / math.dist(a, b)))
                else:
                    continue
                meet = (along + f * math.dist(p, q), at[i] + g * (at[i + 1] - at[i]), _diff(_angle(a, b), _angle(p, q)))
                break
        elif along <= OWN_AWAY_WITHIN_M:
            away = min((_to_segment(q, route[i], route[i + 1]) for i in near), default=OWN_AWAY_M + 1.0) > OWN_AWAY_M
        else:
            return None
        if meet:
            break
        along += math.dist(p, q)
    if not_to is not None and (meet is None or meet[2] * not_to >= 0.0):
        return None
    if meet is not None:
        if turn_off:                    # never first the other way: the line bends off before it meets the route
            got = _straight_on(net, route, way, meet[0], nose, wheelbase, skip)
            if got:
                return got
        return _onto_route(net, route, at, way, meet, nose, wheelbase, skip)
    meet = _turn_off(route, at, way) if turn_off else None
    return None if meet is None else _onto_route(net, route, at, way, meet, nose, wheelbase, skip)


def _straight_on(net, route, way, until, nose, wheelbase, skip):
    """Where `way` bends off within `until` metres: straight on from there into a route that turns to the other side.
    None: it does not bend, or the route does not turn that way."""
    first, along = _angle(way[0], way[min(len(way) - 1, 10)]), 0.0
    for k, (p, q) in enumerate(zip(way, way[1:])):
        side = _diff(_angle(p, q), first)
        if abs(side) > OWN_ON_DEG:
            j = k                       # back to where the bend begins: still turning over the last 20 m
            while j > 10 and _diff(_angle(way[j], way[j + 1]), _angle(way[j - 10], way[j - 9])) * side > 0.6:
                j -= 1
            p, (ux, uy) = way[j], _unit(way[max(0, j - 10)], way[j]) if j else _unit(way[0], way[1])
            on = [(p[0] + ux * m, p[1] + uy * m) for m in range(2, int(OWN_BESIDE_M) + 1, 2)]
            return _meet_route(net, route, way[:j + 1] + on, nose, wheelbase, skip, not_to=side)
        along += math.dist(p, q)
        if along >= until:
            break
    return None


def _turn_off(route, at, way):
    """(metres along `way`, metres along `route`, angle) where `way` passes the line of the first piece the route has
    turned off on (65 degrees or more), at most OWN_BESIDE_M before that piece begins.  None: no such place."""
    first = _angle(way[0], way[min(len(way) - 1, 10)])
    for i, (a, b) in enumerate(zip(route, route[1:])):
        if at[i] > OWN_MAX_M:
            return None
        if math.dist(a, b) < 0.05 or not 65.0 <= abs(_diff(_angle(a, b), first)) <= 100.0:
            continue
        u, along = _unit(a, b), 0.0
        back = (a[0] - u[0] * OWN_BESIDE_M, a[1] - u[1] * OWN_BESIDE_M)
        for p, q in zip(way, way[1:]):
            f = holding._cross(p[0], p[1], q[0], q[1], back[0], back[1], a[0], a[1])
            if f is not None:
                x, y = p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f
                return along + f * math.dist(p, q), at[i] - math.dist((x, y), a), _diff(_angle(a, b), _angle(p, q))
            along += math.dist(p, q)
        return None
    return None


def _point_on(points, s, d):
    """The point d metres along the line with the running lengths s."""
    for i in range(len(s) - 1):
        if s[i + 1] >= d and s[i + 1] > s[i]:
            t = max(0.0, (d - s[i]) / (s[i + 1] - s[i]))
            a, b = points[i], points[i + 1]
            return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
    return points[len(s) - 1]


def _onto_route(net, route, at, way, meet, nose, wheelbase, skip=None):
    """Nose wheel - paint - one smooth arc - the route.  None when that cannot be driven or comes onto a runway."""
    on_way, on_route, angle = meet
    s = [0.0]
    for a, b in zip(way, way[1:]):
        s.append(s[-1] + math.dist(a, b))
    for wider in (1.0, 1.6, 2.4):
        reach = wider * max(12.0, OWN_RADIUS_M * math.tan(math.radians(min(abs(angle), 100.0)) / 2.0))
        leave, join = on_way - reach, on_route + reach
        if leave < OWN_LEAD_M or join >= at[-1] - 3.0:
            return None
        p, q = _point_on(way, s, leave), _point_on(route, at, join)
        arc = _blend(p, _unit(_point_on(way, s, leave - 3.0), p), q, _unit(q, _point_on(route, at, join + 3.0)))
        front = [nose] + [w for w, d in zip(way, s) if (OWN_LEAD_M if skip is None else skip) <= d < leave - 0.5] + arc
        first = next(k for k, d in enumerate(at) if d > join + 0.5)
        check = list(front)
        for point, d in zip(route[first:], at[first:]):
            if d > join + 20.0:
                break
            check.append(point)
        if sharpest(check) <= KINK_MAX_DEG and path_physical_screen(centerline.SmoothPath(list(check), None), wheelbase, DELTA_CAP_DEG)[0]:
            break
    else:
        return None
    pieces = list(zip(front, front[1:]))
    boxes = [(min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])) for a, b in pieces]
    for point, d in zip(route, at):
        if d >= on_route:
            break
        breathe()
        x, y = point
        if not any(x0 - OWN_BESIDE_M <= x <= x1 + OWN_BESIDE_M and y0 - OWN_BESIDE_M <= y <= y1 + OWN_BESIDE_M
                   and point_segment(x, y, a[0], a[1], b[0], b[1]) <= OWN_BESIDE_M
                   for (x0, x1, y0, y1), (a, b) in zip(boxes, pieces)):
            return None                                             # more than a lane beside it: not left out
    if any(net.runway_at(x, y, None, 10.0) is not None for x, y in front):
        return None
    return front + list(route[first:])


# ---------------------------------------------------------------- one plan (background thread, pure)
def push_start(net, nose, heading, gs_kt, nose_off):
    """TarmacPilot's gate_push_point: where the pushback ends, else None (the route starts in front of the nose)."""
    nx, ny = nose
    for name, st in net.stands.items():
        x, y = net.proj(st[0], st[1])
        if (st[3] != "tie_down" and math.hypot(nx - x, ny - y) <= GATE_RADIUS_M
                and abs((heading - st[2] + 180.0) % 360.0 - 180.0) <= GATE_HEADING_DEG):
            return pushpose.push_point(net, name) or (paint_push_point(net, st) if st[3] == "gate" else None)
    if gs_kt < 1.0:
        h = math.radians(heading)
        rx, ry = nx - nose_off * math.sin(h), ny - nose_off * math.cos(h)
        if pushpose.taxi_line_behind(net, rx, ry, heading):
            return pushpose.push_point_pose(net, rx, ry, heading)
    return None


LINE_WAY_DEG = 45.0                      # a piece this close to the direction chosen under GO leads that way
OTHER_PLACE_M = 400.0                   # a holding point of the same name further than this from the place in the list: another one


def departure_goals(router, rwy, hp, airport):
    """As TarmacPilot's plan_route: the chosen holding point, else every named entry of the runway."""
    if rwy not in router.runway_ends():
        return None
    if hp:                                  # where its own taxiway holds, also when the last piece to the runway has no name
        entries = router.departure_entries(rwy)
        own = {tr for label, tr in entries if label.split(" (")[0] == hp}
        spot = aptdata.item(((airport or {}).get("holds") or {}).get(rwy), hp)
        p = router.net.proj(spot["lat"], spot["lon"]) if spot else None
        near = sorted((nearest_on([router.net.trav(*tr)[:2], router.net.trav(*tr)[2:4]], p)[0], tr) for _l, tr in entries) if p else []
        there = {near[0][1]} if near and near[0][0] <= 150.0 else set()      # the entry that begins at the place in the list
        if own and there and min(d for d, tr in near if tr in own) > OTHER_PLACE_M:
            return there                    # the same name again, far from the place in the list
        if own:
            return own
        found = {tr for label, tr in router.holds(rwy, near_threshold=True) if label.split(" (")[0] == hp}
        if not found:                       # the settings name it after the neighbouring taxiway: the entry at that place
            if spot:
                near = [(_metres(p, router.net.trav(*tr)[2:4]), tr) for _l, tr in router.holds(rwy, near_threshold=True)]
                found = {min(near)[1]} if near and min(near)[0] <= 150.0 else set()
                found = found or there      # a long last piece with another name
        return found or None
    entries = [tr for _label, tr in router.holds(rwy, near_threshold=True)] or router.unnamed_entries(rwy)
    axis = router.runway_axis(rwy)
    if axis:                                # only the entries of this direction, as in the list: never one near the far end
        (tx, ty), (ux, uy), length = axis
        own = []
        for tr in entries:
            t = router.net.trav(*tr)
            if (t[2] - tx) * ux + (t[3] - ty) * uy <= length / 2.0:
                own.append(tr)
        entries = own or entries            # a field with its only entry at the far end: that one
    return router.departure_goals(rwy, entries) or None


def departure_starts(net, router, q, nose):
    """(where the pushback ends or None, the pieces a departure can start on)."""
    push = None if q["pushed"] else push_start(net, nose, q["hdg"], q["gs_kt"], q["nose_off"])
    stand = None if q["pushed"] or not q.get("line") else net.stands.get(q["stand"])
    if (stand and _metres(nose, net.proj(stand[0], stand[1])) <= GATE_RADIUS_M
            and abs((q["hdg"] - stand[2] + 180.0) % 360.0 - 180.0) <= GATE_HEADING_DEG):
        push = net.proj(*q["line"][:2])     # the line ATC gave: the pushback ends on it
    else:
        stand = None
    starts = router.near_trav(push[0], push[1], None) if push else []
    if not starts:
        push, starts = None, router.near_trav(nose[0], nose[1], q["hdg"])
        if not net.runway_at(nose[0], nose[1], None, 0.0):
            starts = beside_own_line(net, starts, nose, q["hdg"])
    elif stand and len(q["line"]) > 2:      # its direction too: only the pieces that lead that way
        starts = [s for s in starts if abs(_diff(net.trav(*s[0])[5], q["line"][2])) <= LINE_WAY_DEG]
    return push, starts


def beside_own_line(net, starts, nose, heading):
    """Off the stand and off the runway, on a line of its own (every line of the check): the route starts on the pieces that run
    as that line does, the nearest of them, never on one across it.  Standing on no line, or no such piece: all of
    them, as before."""
    lines = crosscheck.all_lines(net)
    if not lines or _own_way(_boxes(lines), nose, heading, OWN_PUSHED_M) is None:
        return starts
    along = [(_to_segment(nose, t[:2], t[2:4]), s) for s in starts for t in (net.trav(*s[0]),)
             if abs(_diff(t[5], heading)) <= OWN_DEG]
    if not along or min(d for d, _s in along) > OWN_BESIDE_M:
        return starts
    nearest = min(d for d, _s in along)
    return [s for d, s in along if d <= nearest + 2.0 * OWN_PUSHED_M]


def solver(net, via, nx, ny, kind="arrival"):
    return lambda starts, goals: candidates._bg_route_candidates(net, starts, goals, tuple(via), kind, nx, ny)


def prepared_path(net, prepared, x, y, rwy, exit_name):
    """On the runway after landing: the prepared route of the chosen exit, else of the first exit still ahead."""
    axis = Router(net).runway_axis(rwy)
    if axis is None:
        return None
    (tx, ty), (ux, uy), _length = axis
    ahead = (x - tx) * ux + (y - ty) * uy
    routes = [r for r in prepared if r["path"]]
    chosen = [r for r in routes if r["exit"] == exit_name and r["along"] > ahead - 30.0]
    routes = chosen or [r for r in routes if r["along"] > ahead]
    return list(routes[0]["path"]) if routes else None


def on_piece(net, path, x, y, heading):
    """The chosen route from the piece the aircraft really stands on (also a runway piece, which is no start for a new
    search), or None."""
    for i, tr in enumerate(path):
        t = net.trav(*tr)
        if (nearest_on([t[:2], t[2:4]], (x, y))[0] <= ON_PIECE_M
                and abs((t[5] - heading + 180.0) % 360.0 - 180.0) <= ROLLOUT_DEG):
            return list(path[i:])
    return None


def exit_ahead(net, router, rwy, path, x, y, heading):
    """True when we roll out on runway rwy and the exit of this route still lies ahead: it starts on that runway and
    the piece that leaves the strip begins beyond (or just at) the aircraft."""
    axis = router.runway_axis(rwy)
    on = lambda px, py: rwy in str(net.runway_at(px, py, None, 0.0) or "").split("/")
    if axis is None or not path or not on(x, y) or not on(*net.trav(*path[0])[:2]):
        return False
    (tx, ty), (ux, uy), _length = axis
    if abs((heading - math.degrees(math.atan2(ux, uy)) + 180.0) % 360.0 - 180.0) > ROLLOUT_DEG:
        return False                        # turned off already, or only crossing this runway
    for tr in path:
        t = net.trav(*tr)
        if not on(t[2], t[3]):
            return (t[0] - tx) * ux + (t[1] - ty) * uy > (x - tx) * ux + (y - ty) * uy - 30.0
    return False


AT_NOSE_M = 150.0


def make(q, early=None):
    """The plan for one request, or None when there is no route.  q: see Planner.request.  early(plan): called at once
    with the route over the taxiways, before its line on the yellow paint is worked out (that takes seconds)."""
    net, kind = q["net"], q["kind"]
    router = Router(net)
    heading, nose_off = q["hdg"], q["nose_off"]
    x, y = net.proj(q["lat"], q["lon"])
    nose = (x + nose_off * math.sin(math.radians(heading)), y + nose_off * math.cos(math.radians(heading)))
    push, on_runway, stand_xy, rest = None, False, None, []
    if q.get("root"):
        crosscheck.prepare(q["root"], net)
    if kind == "departure":
        goals = departure_goals(router, q["rwy"], q["hp"], q["airport"])
        if not goals:
            return None
        push, starts = departure_starts(net, router, q, nose)
    else:
        stand = q["stand"]
        goals, near = router.stand_goals(stand)
        line = router.stand_line_distance(stand)
        if not goals or near is None or line is None or min(near, line) > 400.0:
            return None
        st = net.stands[stand]
        stand_xy = net.proj(st[0], st[1])
        on_runway = bool(net.runway_at(x, y, None, 0.0))
        starts = router.near_trav(nose[0], nose[1], heading)
        if on_runway and q["rwy"] in router.runway_ends():
            prepared = q["prepared"]
            if prepared is None:
                prepared = arrivalplan.prepare(net, q["rwy"], stand, solver(net, q["via"], *stand_xy))
            rest = prepared_path(net, prepared, x, y, q["rwy"], q["exit"])
    starts = [(tuple(tr), float(c)) for tr, c in starts]
    chosen, whole = None, False
    if q["choice"]:
        choice = [tuple(tr) for tr in q["choice"]]
        if kind == "arrival" and exit_ahead(net, router, q["rwy"], choice, x, y, heading):
            chosen, whole = choice, True    # before its exit the route chosen there counts as a whole
        else:
            under = on_piece(net, choice, x, y, heading)
            # on a runway only where we really are on the chosen route: its exit behind us means a normal route further on
            chosen = under if rest else taxichoice.from_here(choice, starts) or under
    if chosen:
        paths = [chosen]
    else:                                   # the route made before landing, as long as we can get onto it: it starts
        paths = [rest] if rest else []      # at the nose wheel, or its exit is still ahead (or is the pilot's own)
        if rest and not q["exit"]:
            t = net.trav(*rest[0])
            if (nearest_on([tuple(t[:2]), tuple(t[2:4])], nose)[0] > AT_NOSE_M
                    and not exit_ahead(net, router, q["rwy"], rest, x, y, heading)):
                paths = []
        if not paths:
            paths = candidates._bg_route_candidates(net, starts, goals, q["via"], kind, *nose) if starts else []
            if not paths and rest:
                paths = [rest]
    paths = [[tuple(tr) for tr in path] for path in paths]
    # where the pushback ended (also after a reload): from the nose wheel onto the first painted line ahead
    lead = kind == "departure" and not push and bool(q.get("after_push"))

    def from_exit(path):                    # the route starts at a runway exit still ahead, not at the nose
        return whole or (bool(rest) and rest == path)

    def done(path, pts):
        return assemble(net, kind, q["rwy"], path, pts, push or nose, push, stand_xy, on_runway, from_exit(path), (x, y))
    if early and paths:
        rough = [tuple(net.trav(*paths[0][0])[:2])] + [tuple(net.trav(*tr)[2:4]) for tr in paths[0]]
        start = push or nose
        if not from_exit(paths[0]):
            s = nearest_on(rough, start, 0.0, net.trav(*paths[0][0])[4])[1]
            rough = cut(rough, s, float("inf")) or rough
            if not push and _metres(nose, rough[0]) > 1.0:
                rough.insert(0, nose)
        plan = done(paths[0], rough)
        if plan:
            early(plan)
    steer = q.get("steer_max", STEER_MAX_DEG)
    drivable = lambda line: path_physical_screen(centerline.SmoothPath(list(line), None), q["wheelbase"], DELTA_CAP_DEG)[0]
    back = lambda line, other: not (push or from_exit(other)) and starts_back(line, heading)

    def rolled(line):
        return rollout_line(net, router, q["rwy"], nose, line) if kind == "arrival" and on_runway else line

    def finish(paths):                                  # the line over one of these ways, and the plan
        best = None
        for path in paths[:6]:                              # the first one an aircraft can drive, else the first one
            smooth, pts = build_line(net, path, nose, q["wheelbase"], push, from_exit(path), heading, lead)
            if pts and len(pts) > 1:
                good = path_physical_screen(smooth, q["wheelbase"], DELTA_CAP_DEG)[0]
                if best is None or good:
                    best = (path, pts)
                if good:
                    break
        if not best:
            return None
        path, pts = best
        line, how, ready, bends, notes = None, "none", False, [], []
        for other in [path] + [p for p in paths[:6] if p != path]:     # the chosen taxiways first; else the next that can be driven
            own = pts if other == path else build_line(net, other, nose, q["wheelbase"], push, from_exit(other), heading, lead)[1]
            if own and len(own) > 1:
                full, on_stand = onto_stand(net, kind, other, rolled(own), q, nose_off, steer)
                if drivable(full) and not back(full, other):
                    path, line, how, ready = other, full, "own", on_stand
                    break
                said = []
                full = driveline.repair(full, q["wheelbase"], said.append)     # only the bend that cannot be driven
                if drivable(full) and not back(full, other):
                    path, line, how, ready = other, full, "repaired", on_stand
                    break
            said = []
            made = driveline.make(net, other, push or nose, net.trav(*other[0])[5] if push else heading, q["gs_kt"] * 0.514444,
                                  kind, q["stand"], q["wheelbase"], nose_off, steer, said.append)
            if not made:
                notes.append(said[-1] if said else "no line")
                continue
            if not (push or from_exit(other)):              # standing on a painted line: along it
                got = along_own_line(net, made["points"], nose, heading, q["wheelbase"], lead)
                if got and not starts_back(got, heading):
                    made["points"] = got
            made["points"] = rolled(made["points"])
            if drivable(made["points"]) and not back(made["points"], other):
                path, line, how, ready, bends = other, made["points"], "whole", made["ready"], made["s_bends"]
                break
        if line is None:                                    # nothing drivable: our own line, TarmacPilot's own check decides
            line, ready = onto_stand(net, kind, path, rolled(pts), q, nose_off, steer)
        plan = assemble(net, kind, q["rwy"], path, line, push or nose, push, stand_xy, on_runway, from_exit(path), (x, y), ready)
        if plan:
            plan["uncut"] = (line, ready)
            plan["stand_xy"] = stand_xy                     # parked there is the end, also when the line stops beside it
            plan["drive"] = {"points": [tuple(p) for p in plan["points"]], "s_bends": bends, "ready": ready, "how": how}
            if path != best[0]:
                plan["note"] = "another way taken: no line that can be driven over the first one"
            elif how == "none":
                plan["note"] = "no line that can be driven" + (" (%s)" % notes[0].strip().splitlines()[-1] if notes else "")
        return plan

    def yellow(plan):
        """The chosen plan with the painted curve in every bend that has one (route/yellowarc.py); all else as it was."""
        line, ready = plan.pop("uncut")
        new = yellowarc.apply(net, plan["path"], line, q["wheelbase"])
        if new == [tuple(p) for p in line]:
            return plan
        again = assemble(net, kind, q["rwy"], plan["path"], new, push or nose, push, stand_xy, on_runway,
                         from_exit(plan["path"]), (x, y), ready)
        if not again:
            return plan
        drive = dict(plan["drive"], points=[tuple(p) for p in again["points"]])
        return dict(plan, **{k: v for k, v in again.items()}, drive=drive)

    plan = finish(paths)
    if plan and q.get("cross", True):                   # crosscheck.py: the same way, drawn with what else is known
        try:
            if crosscheck.beside(net, plan["points"]):
                with crosscheck.corrected(net):
                    other = finish([plan["path"]])
                if crosscheck.accepted(net, plan, other, q["wheelbase"]):
                    other.pop("note", None)
                    plan = dict(other, **({"note": plan["note"]} if "note" in plan else {}))
        except Exception:                               # noqa - then the route as without the check
            pass
    if plan:
        try:
            plan = yellow(plan)
        except Exception:                               # noqa - then the route line as without the painted curves
            plan.pop("uncut", None)
    return plan

def onto_stand(net, kind, path, pts, q, nose_off, steer):
    """(line, True when it ends on the stand): an arrival goes on over the painted way onto its stand."""
    stand = net.stands.get(q["stand"]) if kind == "arrival" else None
    if not stand:
        return pts, False
    made, _why = standjoin.complete_stand_route(net, centerline.SmoothPath(list(pts), None), net.trav(*path[-1]), stand,
                                                q["wheelbase"], steer, 1.0, nose_off)
    return (pts, False) if made is None else ([tuple(p) for p in made.p], True)


def assemble(net, kind, rwy, path, pts, start, push, stand_xy, on_runway, from_exit, at, ready=False):
    """The plan from a route and the points of its line."""
    if kind == "departure":                             # it ends at the holding position: 1 m on, so the line crosses it
        full, pts = pts, gate_cut(net, pts, rwy)
        if len(pts) > 1 and length_of(pts) < length_of(full):
            pts = cut(full, 0.0, length_of(pts) + 1.0)
    elif not ready:                                     # it ends beside the stand: what is left is not part of the line
        total = length_of(pts)
        pts = cut(pts, 0.0, nearest_on(pts, stand_xy, max(0.0, total - 400.0))[1])
    if len(pts) < 2:
        return None
    # the taxi bar measures along the taxiways of the route, from where the line starts to where it ends
    chain = [tuple(net.trav(*path[0])[:2])] + [tuple(net.trav(*tr)[2:4]) for tr in path]
    cum = build_instructions(net, path)[0]
    s0 = 0.0 if from_exit else nearest_on(chain, start, 0.0, net.trav(*path[0])[4])[1]
    s1 = nearest_on(chain, pts[-1], max(s0, length_of(chain) - 700.0))[1]
    total = max(1.0, s1 - s0)
    cum = [max(0.0, min(total, c - s0)) for c in cum]
    if from_exit and kind == "arrival":                 # the bar counts the way along the runway to that exit too
        d, s = nearest_on(pts, chain[0], 0.0, length_of(pts))
        if d <= 40.0 and s > 5.0:                       # the line rounds the corner the chain makes there
            chain = cut(pts, 0.0, s)[:-1] + chain
            lead = length_of(chain) - length_of(chain[-len(path) - 1:])
            total, cum = total + lead, cum[:1] + [c + lead for c in cum[1:]]
    route_id = taxiexport.route_id(path)
    line = taxiexport.line_data(net, list(zip(pts, pts[1:])), route_id)
    line["lines"] = [[tuple(p) for p in part] for part in line["lines"]]
    return {"net": net, "kind": kind, "path": path, "points": pts, "line": line, "route_id": route_id,
            "chain": chain, "s0": s0, "total": total, "cum": cum,
            "marks": marks(net, chain, s0, total, kind, rwy, path), "on_runway": on_runway, "from_push": bool(push), "origin": at, "joined": False, "s": s0}


def keep_driven(old, new):
    """After another holding point while taxiing out: the new plan with the part already driven of the old one in front of
    it, so the bar goes on."""
    ahead = cut(new["chain"], new["s0"], float("inf"))
    first = old.get("join", 0.0)        # joined before: what was driven then is not looked at again
    lo = max(0.0, old["s"] - 100.0, first - ON_PIECE_M)
    d, at = nearest_on(cut(old["chain"], lo, old["s"] + 600.0), ahead[0])
    at, margin = at + lo, 0.5
    if d > ON_PIECE_M:                  # it starts away from the old route: left where the aircraft was last on it
        at, margin = max(first, old.get("on", old["s"])), ON_PIECE_M
    behind = cut(old["chain"], 0.0, at)
    left = at - old["s0"]                                       # metres of the bar driven on the old route
    join = at + _metres(behind[-1], ahead[0])                   # along the chain: where the new route begins
    shown = old["s"] - old["s0"]
    driven = max(join - old["s0"], shown)                       # ... rolled since included, and never less than shown
    s0 = join - driven
    total = driven + new["total"]
    n = max(1, sum(c < left - margin for c in old["cum"]))      # nothing of the old route beyond where it was left
    was, now = old.get("marks") or {}, new.get("marks") or {}
    after = lambda m: min(round(total, 1), round(m + driven, 1))
    xrwy = [[r, m] for r, m in was.get("xrwy", ()) if m < left] + [[r, after(m)] for r, m in now.get("xrwy", ())]
    hard = [(m, p) for m, p in zip(was.get("hard", ()), was.get("hard_map", ())) if m < left]
    hard += [(after(m), p) for m, p in zip(now.get("hard", ()), now.get("hard_map", ()))]
    marked = dict({"xrwy": xrwy} if xrwy else {}, **({"hard": [m for m, _p in hard], "hard_map": [p for _m, p in hard]} if hard else {}))
    new["net"].pieces = {**old["net"].pieces, **new["net"].pieces}
    path, cum = old["path"][:n] + new["path"], old["cum"][:n] + [c + driven for c in new["cum"]]
    route_id = taxiexport.route_id(path)
    at = s0 + shown
    return dict(new, path=path, chain=behind + ahead, s0=s0, s=at, on=at, join=join, pos=old.get("pos"), total=total, cum=cum, marks=marked,
                ahead=(new["path"], new["s0"], driven), route_id=route_id, line=dict(new["line"], route_id=route_id))


# ---------------------------------------------------------------- the work, in the separate process
_NETS, _PREPARED = {}, {}           # of this process: ICAO -> network or None; (ICAO, rwy, stand, via) -> routes from the exits


def _net(root, icao, send):
    if icao not in _NETS:
        began = time.monotonic()
        net = load_net(root, icao)
        while len(_NETS) >= KEEP_AIRPORTS:
            _NETS.pop(next(iter(_NETS)))
        _NETS[icao] = net
        send({"stage": "airport %s %s in %.1f s" % (icao, "read for the route" if net else "has no taxi network", time.monotonic() - began)})
    return _NETS[icao]


def wire(plan):
    """A plan as plain data: the airport network stays where it is, only what the taxi bar asks of it goes along."""
    if plan is None:
        return None
    net = plan["net"]
    if isinstance(net, View):
        return plan
    pieces, shown = {}, crosscheck.named(net)
    for k, tr in enumerate(plan["path"]):
        holds = plan["kind"] == "departure" and k == len(plan["path"]) - 1     # its name is that of the holding point
        t = (net if holds else shown).trav(*tr)
        pieces[tr] = (t[0], t[1], t[8])
    return dict(plan, net=(net.icao, net.lat0, net.lon0, net.kx, net.ky, [tuple(r) for r in net.runways], pieces))


class View:
    """What the plugin still asks of the network, for one route."""
    proj, runway_at = Net.proj, Net.runway_at

    def __init__(self, data):
        self.icao, self.lat0, self.lon0, self.kx, self.ky, self.runways, self.pieces = data

    def trav(self, edge, forward):
        x, y, name = self.pieces[(edge, forward)]
        return (x, y, None, None, None, None, None, None, name)


def _map(job, airport, pause):
    data, current = airmap.kept(job["root"], airport)
    if not current:
        data = airmap.build(job["root"], airport, pause)
        if data:
            airmap.keep(job["root"], airport, data)
    return data


def line_heads(q):
    """For each point of q["points"]: the bearing the departure route begins with when the pushback ends there (None: no
    route)."""
    out = []
    for point in q["points"]:
        plan = make(dict(q, line=point, choice=None))
        if not plan:
            out.append(None)
            continue
        first, then = plan["points"][0], cut(plan["points"], 0.0, OWN_LEAD_M)[-1]
        out.append(math.degrees(math.atan2(then[0] - first[0], then[1] - first[1])) % 360.0)
    return out


def handle(job, send):
    """One request of the plugin: "airport" (stands, runways), "map", "warm" (everything of the arrival airport, kept for
    later), "index" (where the airports stand in the big apt.dat), "plan", "prepare" (the exits, in the air), "choose"
    (another taxiway, holding point or exit), "heads" (the list under GO: which way each route begins) or
    "traffic" (the real traffic there, traffic.py)."""
    pause = airmap.Pause() if job.get("thread") else lambda: None
    if job["do"] == "airport":
        return aptdata.load(job["root"], job["icao"])
    if job["do"] == "map":
        airport = aptdata.load(job["root"], job["icao"])
        return airport and _map(job, airport, pause)
    if job["do"] == "metar":
        return weather.from_files(job["root"], job["icao"])
    if job["do"] == "index":
        return [aptdata.index(path, store.folder(job["root"]), pause) for path in aptdata.apt_files(job["root"])]
    if job["do"] == "warm":
        airport = aptdata.load(job["root"], job["icao"])
        if airport:
            _net(job["root"], job["icao"], send)
            _map(job, airport, pause)
        return bool(airport)
    net = _net(job["root"], job["icao"], send)
    if net is None:
        return None
    if job["do"] == "traffic":
        return traffic.tick(net, job)
    if not job.get("traffic"):
        traffic.clear(net)                  # switched off: nothing of what was seen weighs any more
    key = (job["icao"], job.get("rwy"), job.get("stand"), job.get("via"))
    if job["do"] == "prepare":
        st = net.stands.get(job["stand"])
        if st:
            _PREPARED[key] = arrivalplan.prepare(net, job["rwy"], job["stand"], solver(net, job["via"], *net.proj(st[0], st[1])))
        return True
    crosscheck.prepare(job["root"], net)
    q = dict(job, net=net, airport=aptdata.load(job["root"], job["icao"]), prepared=_PREPARED.get(key))
    if job["do"] == "heads":
        return line_heads(dict(q, cross=False))     # only which way it sets off
    if job["do"] == "choose":                       # picked by the names the bar shows
        shown = net if q.get("list") in ("hold", "exit") else crosscheck.named(net)
        return choose(dict(q, net=shown), lambda answer: send({"early": answer}))
    return wire(make(q, lambda rough: send({"early": wire(rough)})))


def holding_points(q):
    """The box of the holding point: the other holding points of this runway and direction, those of the list in the
    settings, that there is a way to - the nearest to the start of the take-off run first."""
    net, airport, rwy = q["net"], q["airport"], q["rwy"]
    router = Router(net)
    heading = q["hdg"]
    x, y = net.proj(q["lat"], q["lon"])
    nose = (x + q["nose_off"] * math.sin(math.radians(heading)), y + q["nose_off"] * math.cos(math.radians(heading)))
    starts = departure_starts(net, router, q, nose)[1]
    path = [tuple(tr) for tr in q["path"]]
    points = sorted((airport.get("holds") or {}).get(rwy) or (), key=lambda h: -h["left"])
    end = net.trav(*path[-1])
    current = q["hp"] or (end[8] or "").split(" (")[0].strip()
    if points and current not in [h["name"] for h in points]:          # named otherwise there: the point at the route's end
        near = min(points, key=lambda h: _metres(net.proj(h["lat"], h["lon"]), end[2:4]))
        if _metres(net.proj(near["lat"], near["lon"]), end[2:4]) <= 150.0:
            current = near["name"]
    old = crossed_runways(net, path, rwy)
    on_rwy = any(net.trav(*tr)[9] for tr in path)
    options = []
    for h in points:
        if h["name"] == current:
            continue
        goals = departure_goals(router, rwy, h["name"], airport)
        found = goals and starts and candidates._bg_route_candidates(net, starts, goals, q["via"], "departure", *nose)
        if not found:
            continue
        new = [tuple(tr) for tr in found[0]]
        if not on_rwy and any(net.trav(*tr)[9] for tr in new):
            continue                                                    # never along a runway to get there
        options.append({"name": h["name"], "left": h["left"],
                        "crosses": [r for r in crossed_runways(net, new, rwy) if r not in old]})
    if not options:
        return {"state": "no", "hold": True, "text": "No other holding point to reach"}
    return {"state": "list", "hold": True, "title": "Holding point RWY %s:" % rwy, "options": options}


def runway_exits(q):
    """The box of the exit, still on the runway: the other exits of this runway that lie ahead and lead to the stand."""
    net, rwy = q["net"], q["rwy"]
    router = Router(net)
    axis = router.runway_axis(rwy)
    listed = ((q["airport"] or {}).get("exits") or {}).get(rwy) or ()
    out = {"state": "no", "exit": True, "text": "No other exit ahead"}
    if axis is None or not listed:
        return out
    (tx, ty), (ux, uy), _length = axis
    x, y = net.proj(q["lat"], q["lon"])
    ahead = (x - tx) * ux + (y - ty) * uy
    prepared = q["prepared"]
    if prepared is None:
        st = net.stands[q["stand"]]
        prepared = arrivalplan.prepare(net, rwy, q["stand"], solver(net, q["via"], *net.proj(st[0], st[1])))
    need = taxichoice.ahead_needed(q["gs_kt"] * 0.514444)
    current = (net.trav(*q["path"][0])[8] or "").split(" (")[0].strip()
    options = [{"name": r["exit"], "ahead": r["along"] - ahead, "crosses": []} for r in prepared
               if r["path"] and r["exit"] in listed and r["exit"] not in (current, q["exit"]) and r["along"] - ahead >= need]
    return dict(out, state="list", title="Exit RWY %s:" % rwy, options=options) if options else out


def choose(q, early=None):
    """Another taxiway (as TarmacPilot's pi_choice), at the last box of a departure another holding point, at the first box
    on the runway another exit: (the answer for the list, the new plan or None)."""
    if q.get("list") == "hold":
        return holding_points(q), None
    if q.get("list") == "exit":
        return runway_exits(q), None
    net, path, kind, pick = q["net"], q["path"], q["kind"], q["pick"]
    prog = max(q["s0"], q["s"])
    need = taxichoice.ahead_needed(q["gs_kt"] * 0.514444)
    box = taxichoice.box_at(net, path, q["box"] + q["s0"])
    if box is None:
        return {"state": "no", "text": "The route has changed"}, None
    found = taxichoice.options(net, path, box, prog, need, {path[-1]: 0.0}, kind, q["rwy"] if kind == "departure" else None)
    if not pick:
        if not found:
            return {"state": "no", "text": "No other way here"}, None
        return {"state": "list", "options": [{"name": o["name"], "extra": taxichoice.extra_text(o["extra_m"]),
                                              "crosses": list(o["crosses"])} for o in found]}, None
    option = next((o for o in found if o["name"] == pick), None)
    if option is None:
        return {"state": "no", "text": "Too close to turn"}, None
    done = {"state": "done", "text": "Route over " + pick}
    takes = lambda plan: plan is not None and pick in [b[0] for b in taxichoice.boxes(net, plan["path"])]

    def rough(plan):                        # over the taxiways, before the line on the paint: seconds sooner
        if takes(plan):
            early((done, wire(plan)))
    new = make(dict(q, choice=[tuple(tr) for tr in option["path"]]), rough if early else None)
    if not takes(new):
        return {"state": "no", "text": "%s not possible, route unchanged" % pick}, None
    return done, wire(new)


# ---------------------------------------------------------------- the last route, there at once the next time
SAVED_NEAR_M, SAVED_NEAR_DEG = 15.0, 30.0


def _route_from(root, apt):
    return [apt.get("signature"), store.code("route", "ownroute.py", "crosscheck.py"), crosscheck.stamp(root, apt.get("icao"))]


def save_route(root, apt, key, live, plan):
    store.save(root, apt.get("icao"), "route", _route_from(root, apt),
               {"key": key, "at": (live["lat"], live["lon"], float(live.get("hdg") or 0.0)), "plan": plan})


def saved_route(root, apt, key, live):
    """The plan made last time for the same choices with the aircraft in the same place, or None."""
    found = store.load(root, apt.get("icao"), "route")
    if not found or found[0] != _route_from(root, apt):
        return None
    try:
        data = found[1]
        lat, lon, hdg = data["at"]
        if (data["key"] != key or aptdata.distance_m(lat, lon, live["lat"], live["lon"]) > SAVED_NEAR_M
                or abs((hdg - float(live.get("hdg") or 0.0) + 180.0) % 360.0 - 180.0) > SAVED_NEAR_DEG):
            return None
        return data["plan"]
    except (KeyError, TypeError, ValueError):
        return None


def save_push_end(root, icao, live):
    """Where a watched pushback ended, kept so a reload of the scripts still knows it."""
    store.save(root, icao, "push", None, (live["lat"], live["lon"], float(live.get("hdg") or 0.0)))


def after_push(root, icao, live):
    """True while the aircraft stands where its last pushback ended."""
    found = store.load(root, icao, "push")
    if not found:
        return False
    try:
        lat, lon, hdg = found[1]
        return (aptdata.distance_m(lat, lon, live["lat"], live["lon"]) <= SAVED_NEAR_M
                and abs((hdg - float(live.get("hdg") or 0.0) + 180.0) % 360.0 - 180.0) <= SAVED_NEAR_DEG)
    except (TypeError, ValueError):
        return False


def read_memo(data):
    """What Planner.memo() gave, back from its JSON; None when it is not that."""
    try:
        lat, lon, hdg, gs = (float(v) for v in data["at"])
        old = data["old"]
        if old is not None:
            points = lambda rows: [tuple(p) for p in rows]
            icao, lat0, lon0, kx, ky, runways, pieces = old["net"]
            marked = dict(old["marks"])
            if "hard_map" in marked:
                marked["hard_map"] = points(marked["hard_map"])
            net = View((icao, lat0, lon0, kx, ky, points(runways), {(e, f): (x, y, name) for e, f, x, y, name in pieces}))
            old = dict(old, chain=points(old["chain"]), path=points(old["path"]), marks=marked, net=net,
                       pos=tuple(old["pos"]) if old["pos"] else None, s=float(old["s"]), s0=float(old["s0"]))
            if len(old["chain"]) < 2 or any(tr not in net.pieces for tr in old["path"]):
                return None
        return {"icao": data["icao"], "rwy": data["rwy"], "at": (lat, lon, hdg, gs), "stand": data["stand"],
                "pushed": bool(data["pushed"]), "hp_changed": bool(data["hp_changed"]), "old": old}
    except (KeyError, TypeError, ValueError):
        return None


# ---------------------------------------------------------------- the plugin's side
class Planner:
    """update() once a second (flight loop): the taxi dict of our own route, HIDE, or None.  poll() more often."""

    def __init__(self):
        self.root = ""
        self.backend = routeworker.Backend(handle, findpython.find)
        self.wheelbase, self.nose_off = DEFAULT_WHEELBASE, DEFAULT_NOSE_OFFSET
        self.steer_max = STEER_MAX_DEG             # how far the nose wheel of this aircraft turns
        self.traffic_env = None             # the plugin's: (Frame or None, airborne) -> {"on", "ids", "xpilot", ...}
        self.traffic_on = False
        self.osm_lines = {}                 # the plugin's: ICAO -> the taxiways of OpenStreetMap, None while there are none
        self.saved = None                   # read_memo() of before a reload of the scripts, until the new route has it
        self.reset()

    def reset(self):
        """A new flight plan: everything of the last one is forgotten (the airports are kept)."""
        self.key, self.plan, self.done = None, None, set()
        self.keep = None                    # the plan being driven, while a new one is planned behind what was driven
        self.hp_changed = False             # another holding point chosen on this taxi out
        self.restored = False               # the plan carries what was driven before a reload
        self.stand, self.pushed, self.push = None, False, pushback.PushWatch()
        self.choice, self.failed, self.next_at = None, None, 0.0
        self.prepared, self.question, self.answered = None, None, None
        self.headed = (None, None)          # the list under GO: (what for, the bearings)
        self.live, self.tried, self.check = None, None, False
        self.still_since, self.pose, self.recovered = None, None, None
        self.seen, self.traffic_next, self.traffic_planned, self.still_due = None, 0.0, None, False
        self.osm_planned = None             # the airport whose OpenStreetMap the last plan already had

    def traffic_changed(self):
        """The pilot switched real traffic or typed an ID: looked at again, and planned again once standing still."""
        self.seen, self.traffic_next, self.traffic_planned, self.prepared = None, 0.0, None, None
        self.still_due = self.plan is not None

    def soon(self):
        """The pilot changed a choice: plan at once."""
        self.failed, self.next_at = None, 0.0

    def busy(self):
        return self.backend.busy()

    def poll(self):
        """Take what the planner has sent; True when there was something."""
        return self.backend.poll()

    def wait(self, seconds=60.0):
        """Until the planner has answered (tests)."""
        end = time.monotonic() + seconds
        while self.backend.pending() and time.monotonic() < end:
            self.poll()
            time.sleep(0.005)

    def stop(self):
        self.backend.stop()

    # -- across a reload of the scripts
    def memo(self):
        """The stand and the driven part of this taxi out as plain data for JSON, or None."""
        live = self.live
        if not live or not live.get("on_ground"):
            return None
        at = (live["lat"], live["lon"], float(live.get("hdg") or 0.0), float(live.get("gs_kt") or 0.0))
        if self.saved:                      # reloaded again before the new route was there
            found, plan = dict(self.saved, at=at), self.saved["old"]
        else:
            plan = self.plan if self.plan and not self.plan.get("rough") else self.keep
            if not self.key or self.key[0] != "departure" or (plan and plan["kind"] != "departure"):
                return None
            found = {"icao": self.key[1], "rwy": self.key[3], "at": at, "stand": self.stand, "pushed": self.pushed,
                     "hp_changed": self.hp_changed}
        old = None
        if plan:
            net = plan["net"]
            old = {k: plan[k] for k in ("chain", "path", "s", "s0", "cum", "marks", "pos", "join", "on") if k in plan}
            old.setdefault("pos", None)
            old["marks"] = old.get("marks") or {}
            old["net"] = (net.icao, net.lat0, net.lon0, net.kx, net.ky, net.runways,
                          [[e, f, *piece] for (e, f), piece in net.pieces.items()])
        return dict(found, old=old)

    def _recall(self, live):
        """The stand of before the reload, as long as the aircraft has not been moved."""
        m = self.saved
        if not m.get("checked"):
            lat, lon, hdg, gs = m["at"]
            turned = abs((hdg - float(live.get("hdg") or 0.0) + 180.0) % 360.0 - 180.0)
            if (aptdata.distance_m(lat, lon, live["lat"], live["lon"]) > SAVED_NEAR_M + gs * 0.514444 * RELOAD_S
                    or (gs < STILL_KT and turned > SAVED_NEAR_DEG)):
                self.saved = None
                return
            m["checked"] = True
        if self.stand is None:
            self.stand, self.pushed = m["stand"], m["pushed"]

    # -- what to plan
    @staticmethod
    def _side(sel, mode):
        return (sel or {}).get("dep" if mode == "departure" else "arr") or {}

    def update(self, live, sel, dep_apt, arr_apt, flown, now=None):
        now = time.monotonic() if now is None else now
        self.live = live
        if not live:
            return None
        lat, lon, gs = live["lat"], live["lon"], float(live.get("gs_kt") or 0.0)
        hdg = float(live.get("hdg") or 0.0)
        if not live.get("on_ground"):
            self.poll()
            if self.plan and self.plan["kind"] == "departure":
                self.plan = None
            self.keep, self.hp_changed, self.saved = None, False, None
            if flown:
                self._prepare(lat, lon, self._side(sel, "arrival"), arr_apt)
            return None
        if self.saved:
            self._recall(live)
        mode = "arrival" if flown else "departure"
        apt = arr_apt if flown else dep_apt
        side = aptdata.saved_choice(apt, self._side(sel, mode), mode)
        wanted = side.get("stand") if flown else side.get("rwy")
        if not apt or not wanted or not standalone.Standalone._at(apt, lat, lon):
            self.key, self.plan, self.keep, self.hp_changed = None, None, None, False
            if apt and not flown and standalone.Standalone._at(apt, lat, lon):
                self.poll()                         # no runway yet: the real take-offs tell which one is in use
                self._traffic(apt.get("icao"), now, False)
            return None
        track = live.get("track")
        event = self.push.update(now, gs, hdg if track is None else float(track), hdg) if mode == "departure" else None
        if event == "done":
            self.pushed, self.next_at, self.failed = True, 0.0, None
            if apt:
                save_push_end(self.root, apt.get("icao"), live)
            if self.plan:
                self.plan["before_push"] = True     # its route and place are of before the pushback
        if mode == "departure" and gs < 0.5 and not self.push.busy:
            here = aptdata.stands_here(apt, lat, lon, hdg)
            if here and self.stand not in [n for d, n in here if d <= here[0][0] + 10.0]:     # two names, one place
                self.stand, self.pushed = here[0][1], False
        stand = side.get("stand") if flown else self.stand
        line = side.get("line") if mode == "departure" else None       # chosen under GO, for this stand only
        line = (tuple(line["at"]) + ((line["way"],) if "way" in line else ())
                if line and (line["icao"], line["stand"]) == (apt.get("icao"), stand) else None)
        key = (mode, apt.get("icao"), stand, side.get("rwy"), side.get("hp"), tuple(standalone.via_list(side.get("via"))),
               side.get("exit"), line)
        if key != self.key:
            old = self.plan or self.keep            # keep: changed again before the new plan was there
            only_hp = self.key and key[:4] + key[5:] == self.key[:4] + self.key[5:]
            self.keep = old if (only_hp and mode == "departure" and old and old["s"] > old["s0"]
                                and not self.push.busy) else None
            self.hp_changed = self.keep is not None
            self.restored = False
            self.key, self.plan, self.choice, self.failed, self.next_at = key, None, None, None, 0.0
        if key in self.done:
            return HIDE
        self.poll()
        if self.tried == key or self.plan:          # the route first: the traffic never makes it later
            self._traffic(apt.get("icao"), now, False)
        if self.plan is None and self.tried != key and gs < 0.5:
            self.tried = key
            saved = saved_route(self.root, apt, key, live)
            if saved:                                   # shown at once, then planned anew and replaced if different
                self._take(dict(saved, net=View(saved["net"])))
                self.check, self.next_at = True, 0.0
        plan, again = self.plan, self.plan is None or self.check
        if plan:
            net = plan["net"]
            x, y = net.proj(lat, lon)
            off = nearest_on(plan["points"], (x, y))[0]
            plan["joined"] = plan["joined"] or off < 25.0
            if off > OFF_ROUTE_M and (plan["joined"] or _metres((x, y), plan["origin"]) > OFF_ROUTE_M):
                again = True
                if self.hp_changed:
                    self.keep = plan            # off the route after that: the driven part stays too
            if plan["on_runway"] and not net.runway_at(x, y, None, 0.0):
                again = True
            if plan.get("before_push"):
                again = True
            if not again and self._left_behind(plan, apt, now, lat, lon, hdg, gs):
                self.backend.say("the route line was left behind (moved): planned again from the nose wheel")
                again = True
        if self.failed and aptdata.distance_m(lat, lon, *self.failed) < RETRY_MOVE_M:
            again = False
        if again and now >= self.next_at and not self.push.busy and not self.busy():
            self._send_plan(key, live, apt, self.check and self.plan is not None)
            self.check, self.next_at = False, now + AGAIN_S
        elif (not self.busy() and self.plan and gs < STILL_KT and not self.push.busy
              and (self.still_due or self._traffic_news(mode, side) or self._osm_news(mode, side))):
            self.still_due = False
            if self.restored and self.plan["s"] > self.plan["s0"]:
                self.keep = self.plan       # the same route looked at again: what was driven stays
            self._send_plan(key, live, apt, True)
        plan = self.plan
        if plan is None:
            return None
        return self._model(plan, side, live, *plan["net"].proj(lat, lon))

    def _left_behind(self, plan, apt, now, lat, lon, hdg, gs):
        """Standing (or creeping) somewhere the line does not serve: pushed back, towed or moved.  True once per spot."""
        if plan.get("rough") or not plan.get("drive") or self.push.busy or gs > STILL_KT:
            self.still_since, self.pose = None, None
            return False
        net, h = plan["net"], math.radians(hdg)
        x, y = net.proj(lat, lon)
        nose = (x + self.nose_off * math.sin(h), y + self.nose_off * math.cos(h))
        was, self.pose = self.pose, (nose, hdg)
        if was is None or _metres(was[0], nose) > 2.0 or abs((hdg - was[1] + 180.0) % 360.0 - 180.0) > 2.0:
            self.still_since = now
        if now - self.still_since < LEFT_STILL_S or (self.recovered and _metres(self.recovered, nose) <= LEFT_MOVED_M):
            return False
        line = plan["drive"]["points"]
        if _metres(nose, line[-1]) < LEFT_END_M or net.runway_at(nose[0], nose[1], None, 0.0):
            return False
        if plan.get("from_push"):                       # the guessed end of a pushback: only once the aircraft has left
            left = _metres((x, y), plan["origin"]) > LEFT_MOVED_M
        else:
            beside, s = nearest_on(line, nose)
            main = (nose[0] - self.wheelbase * math.sin(h), nose[1] - self.wheelbase * math.cos(h))
            here = cut(line, s - 1.0, s + 1.0) or line[:2]
            a, b = here[0], here[-1]
            runs = math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))
            left = (beside > LEFT_LOST_M and nearest_on(line, main)[0] > LEFT_LOST_M
                    or abs((hdg - runs + 180.0) % 360.0 - 180.0) > LEFT_TURNED_DEG)
        if not left:
            return False
        self.recovered = nose
        stands = [(*net.proj(st["lat"], st["lon"]), st["hdg"]) for st in apt.get("stands") or ()]
        if not pushback.at_gate(nose[0], nose[1], hdg, stands):
            self.pushed = True                          # it has left the stand: no new guess of where a pushback would end
        return True

    def request(self, do, key, live):
        mode, icao, stand, rwy, hp, via, exit_name, line = key
        pushed_here = mode == "departure" and after_push(self.root, icao, live)
        return {"do": do, "root": self.root, "icao": icao, "kind": mode, "stand": stand, "rwy": rwy, "hp": hp, "via": via,
                "exit": exit_name, "line": line, "lat": live["lat"], "lon": live["lon"], "hdg": float(live.get("hdg") or 0.0),
                "gs_kt": float(live.get("gs_kt") or 0.0), "wheelbase": self.wheelbase, "nose_off": self.nose_off, "steer_max": self.steer_max,
                "pushed": self.pushed or pushed_here, "after_push": pushed_here, "choice": self.choice, "traffic": self.traffic_on}

    # -- the real traffic (TarmacPilot's replan_with_traffic)
    def _traffic(self, icao, now, airborne):
        if not self.traffic_env or now < self.traffic_next or self.backend.pending("traffic"):
            return
        seen = self.seen if self.seen and self.seen["icao"] == icao else None
        env = self.traffic_env(traffic.Frame(seen["frame"]) if seen and seen["wants_local"] else None, airborne)
        self.traffic_on = bool(env["on"])
        if not self.traffic_on:
            self.seen = None
            return
        self.traffic_next = now + TRAFFIC_ASK_S

        def got(message):
            answer = message.get("answer")
            if "error" in message:
                self.backend.say("traffic: %s" % message["error"], "traffic error")
            elif answer and self.traffic_on:
                self.seen = answer
                for line in answer["lines"]:
                    self.backend.say(line)
        self.backend.send(dict(env, do="traffic", root=self.root, icao=icao, airborne=airborne), got)

    def _traffic_news(self, mode, side):
        """Enough traffic has come in while we still stand: the departure route is planned again with it, and once more
        when much more is known (FLOW_PLAN_AGAIN).  Never over the pilot's own holding point, VIA or taxiway."""
        seen = self.seen
        if (mode != "departure" or not seen or not self.plan or seen["icao"] != self.plan["net"].icao or not seen["source"]
                or seen["pieces"] < FLOW_FOLLOW_MIN_PIECES or self.choice or side.get("hp")
                or standalone.via_list(side.get("via"))):
            return False
        key = (seen["icao"], seen["source"], sum(seen["pieces"] >= n for n in FLOW_PLAN_AGAIN))
        if self.traffic_planned == key:
            return False
        self.traffic_planned = key
        self.backend.say("route planned again with the taxi traffic now known (%s)" % seen["source"])
        return True

    def _osm_news(self, mode, side):
        """OpenStreetMap has come in after the route was planned: planned again, under the same conditions as for the
        traffic."""
        if (mode != "departure" or not self.plan or self.choice or side.get("hp") or standalone.via_list(side.get("via"))):
            return False
        icao = self.plan["net"].icao
        return self.osm_lines.get(icao) is not None and self.osm_planned != icao

    def heads(self, points):
        """line_heads for these points with the choices of now, worked out once in the planner process; None until there."""
        if not self.key:
            return None
        key = (self.key[:-1], tuple(points))                        # not the chosen line: it changes none of them
        if key != self.headed[0] and self.live and self.plan and not self.plan.get("rough") and not self.busy():
            self.headed = (key, None)

            def got(message):
                if "early" not in message and self.headed[0] == key:
                    self.headed = (key, message.get("answer"))
            self.backend.send(dict(self.request("heads", self.key, self.live), points=list(points)), got)
        return self.headed[1] if self.headed[0] == key else None

    def _send_plan(self, key, live, apt, still=False):
        """still: only to be taken while the aircraft stands (the traffic, or the check of the saved route)."""
        began, at, fresh = time.monotonic(), (live["lat"], live["lon"]), self.plan is None
        if self.osm_lines.get(key[1]) is not None:
            self.osm_planned = key[1]
        what = "%s %s %s %s" % (key[1], key[0], key[2] or "-", ("RWY " + key[3]) if key[3] else "")

        def got(message):
            if key != self.key:
                return                      # the pilot chose something else meanwhile
            if "error" in message:
                self.failed = at            # not tried again from this spot
                self.backend.say("no route %s: %s" % (what, message["error"]), ("error", key))
                return
            early = "early" in message
            plan = message["early" if early else "answer"]
            if early and not fresh:
                return                      # never a rough line in place of a finished one
            if not plan:
                self.failed = at            # an older line, if there is one, simply stays
                self.backend.say("no route %s: the simple bar" % what, ("none", key))
                return
            if still and not fresh and self.live and float(self.live.get("gs_kt") or 0.0) >= STILL_KT:
                self.keep = None
                return                      # rolling meanwhile: the route we are on stays
            self.failed = None
            if not early and apt.get("signature"):
                save_route(self.root, apt, key, live, plan)
            self._take(dict(plan, net=View(plan["net"]), rough=early))
            if not early:
                self.keep = None            # the new route is complete: later plans are as always
                self.saved = None
            self.backend.say("route %s %s in %.1f s" % (what, "found, line follows" if early else "ready",
                                                       time.monotonic() - began), (early, key))
        self.backend.send(self.request("plan", key, live), got)

    def _take(self, plan):
        keep, m = self.keep, self.saved
        if not keep and m and self.key[:2] == ("departure", m["icao"]) and self.key[3] == m["rwy"]:
            if m["old"] and m["old"]["s"] > m["old"]["s0"]:
                keep, self.restored, self.hp_changed = m["old"], True, m["hp_changed"]
        if keep:
            plan = keep_driven(keep, plan)
        old = self.plan
        if old and old["path"] == plan["path"] and not old.get("before_push"):   # the same route, now with its line: keep the place
            plan["s"], plan["joined"] = old["s"], old["joined"]
            plan["on"], plan["pos"] = old.get("on", old["s"]), old.get("pos")
        elif old and "join" in old and "join" in plan:          # the finished route differs from the rough one
            plan["s"], plan["pos"] = max(plan["s"], plan["s0"] + old["s"] - old["s0"]), old.get("pos")
        self.plan = plan

    def _prepare(self, lat, lon, side, apt):
        """In the air near the destination: its airport and the routes from the exits, so they are there at touchdown."""
        centre = aptdata.centre(apt)
        stand, rwy = side.get("stand"), side.get("rwy")
        if not centre or not stand or not rwy or aptdata.distance_m(lat, lon, *centre) > PREPARE_M:
            return
        via = tuple(standalone.via_list(side.get("via")))
        self._traffic(apt.get("icao"), time.monotonic(), True)
        seen = self.seen if self.seen and self.seen["icao"] == apt.get("icao") else None
        key = (apt.get("icao"), rwy, stand, via, seen["stamp"] if seen else None)    # other traffic: worked out again
        if self.prepared == key or self.busy():
            return
        self.prepared = key                                     # once, also when it fails
        self.backend.send({"do": "prepare", "root": self.root, "icao": key[0], "rwy": rwy, "stand": stand, "via": via,
                           "traffic": self.traffic_on}, lambda message: None)

    # -- the dict the bars draw
    def progress(self, plan, x, y):
        """Metres along the chain, looked for near the last answer first (a route can pass close to itself)."""
        if "join" in plan:          # after another holding point: only forward, never back into what was driven
            lo = plan["s"]
            moved = _metres((x, y), plan["pos"] or (x, y))             # since the last place found
            d, s = nearest_on(cut(plan["chain"], lo, max(lo + moved, plan["join"]) + LOOK_M), (x, y))
            if d > OFF_ROUTE_M:                                         # cut a corner: further, but not any later part
                d, s = nearest_on(cut(plan["chain"], lo, max(lo + 3.0 * moved, plan["join"]) + LOOK_M), (x, y))
                d = d if d <= ON_PIECE_M else float("inf")
            s += lo
        else:
            d, s = nearest_on(plan["chain"], (x, y), plan["s"] - 100.0, plan["s"] + 600.0)
            if d > OFF_ROUTE_M:
                d, s = nearest_on(plan["chain"], (x, y))
        if d <= OFF_ROUTE_M:
            plan["s"], plan["pos"] = s, (x, y)
        if d <= ON_PIECE_M:
            plan["on"] = s                      # the last place really on the route
        return max(0.0, min(plan["total"], plan["s"] - plan["s0"]))

    def _model(self, plan, side, live, x, y):
        net, kind, path = plan["net"], plan["kind"], plan["path"]
        prog = self.progress(plan, x, y)
        gs = float(live.get("gs_kt") or 0.0)
        end = plan["points"][-1]
        if kind == "departure":
            reached = _metres((x, y), end) <= standalone.HP_REACHED_M or \
                (plan["total"] - prog <= standalone.HP_REACHED_M and _metres((x, y), end) <= OFF_ROUTE_M)
        else:
            reached = gs < 1.0 and min(_metres((x, y), p) for p in (end, plan.get("stand_xy") or end)
                                       ) <= standalone.STAND_REACHED_M + self.nose_off
        if reached:
            self.done.add(self.key)
            self.plan = None
            return HIDE
        hp = side.get("hp") or (net.trav(*path[-1])[8] if kind == "departure" else "") or ""
        data = taxiexport.model(net, path, (plan["cum"], plan["total"], None), kind, prog, stand=side.get("stand"),
                                runway=side.get("rwy"), hp=hp.split(" (")[0].strip(),
                                planned_arr_rwy=side.get("rwy"), dep=self.stand)
        need = taxichoice.ahead_needed(gs * 0.514444)
        taxiexport.add_choices(data, path, self.push.busy, need)
        boxes = data["segments"]
        plan["lists"] = {}
        if boxes and kind == "departure":       # the last box is the holding point, whatever taxiway it is named after
            boxes[-1]["change"] = bool(boxes[-1]["name"] and not self.push.busy
                                       and data["total_m"] - data["progress_m"] >= need)
            plan["lists"][boxes[-1]["from_m"]] = "hold"
        elif boxes and plan["on_runway"] and net.runway_at(x, y, None, 0.0):
            boxes[0]["change"] = bool(boxes[0]["name"])
            plan["lists"][boxes[0]["from_m"]] = "exit"
        data.update(plan.get("marks") or {})
        if not self.push.busy:
            turns = turns_ahead(plan, x, y, float(live.get("hdg") or 0.0))
            if turns is not None:
                data["turns"] = turns               # there only while on the route: the spoken guidance
        data["source"] = "tarmacsync"
        return data

    def handover(self):
        """Our route as it is given away (Output/TarmacSync/route.json): the whole line from the nose wheel, and every
        taxiway piece in driving order with its two end points.  {} = there is no route; None = the last one given still holds (the new one is being made, or it
        was driven to its end)."""
        if not self.live or not self.live.get("on_ground") or self.key is None:
            return {}
        plan = self.plan
        if plan is None or plan.get("rough"):           # a rough line may still change its taxiways
            return {} if plan is None and self.failed else None
        if not plan.get("drive"):
            return {}
        if "given" in plan:                             # worked out once for this plan
            return plan["given"]
        net, path = plan["net"], plan["ahead"][0] if "ahead" in plan else plan["path"]
        ll = lambda p: [round(net.lat0 + p[1] / net.ky, 7), round(net.lon0 + p[0] / net.kx, 7)]
        points = [net.trav(*tr)[:2] for tr in path] + [plan["chain"][-1]]
        _mode, icao, stand, rwy, hp = self.key[:5]
        given = {"version": 2, "icao": icao, "kind": plan["kind"], "route_id": taxiexport.route_id(path), "rwy": rwy or "",
                "hp": hp or "", "stand": stand or "",
                "pieces": [ll(a) + ll(b) + [net.trav(*tr)[8] or ""] for tr, a, b in zip(path, points, points[1:])],
                 "line": [ll(p) for p in plan["drive"]["points"]], "ready": plan["drive"]["ready"],
                 "s_bends": [[what, ll(first), ll(last)] for what, first, last in plan["drive"]["s_bends"]]}
        plan["given"] = given
        return given

    def line(self, route_id):
        """The route line for the map (as airmap.read_line), or None."""
        plan = self.plan
        return plan["line"] if plan and plan["route_id"] == route_id else None

    # -- another taxiway, clicked in the taxi bar (as TarmacPilot's pi_choice)
    def ask(self, n, route_id, box_m, pick):
        self.question, self.answered = (n, route_id, box_m, pick), None

    def answer(self, n):
        """The answer to question n, or None as long as it is not there."""
        self.poll()
        if self.question and self.question[0] == n and self.plan and self.live and not self.busy():
            (_n, route_id, box, pick), self.question = self.question, None
            plan, key = self.plan, self.key
            if route_id != plan["route_id"]:
                self.answered = {"n": n, "state": "no", "text": "The route has changed"}
            else:
                before = plan, self.choice

                def got(message):
                    reply, new = message.get("early") or message.get("answer") or ({"state": "no", "text": "Not possible here"}, None)
                    if key == self.key:
                        if new:
                            self.keep, self.hp_changed, self.restored = None, False, False        # another taxiway: a route of its own, as always
                            self.choice = new["path"]
                            self._take(dict(new, net=View(new["net"]), rough=bool(message.get("early"))))
                        else:               # also after a rough line that did not work out: the old route stays
                            self.plan, self.choice = before
                    self.answered = dict(reply, n=n)
                path, s0, driven = plan.get("ahead") or (plan["path"], plan["s0"], 0.0)     # without what was driven
                self.backend.send(dict(self.request("choose", key, self.live), path=path, box=box - driven, pick=pick,
                                       s=plan["s"] - plan["s0"] - driven + s0, s0=s0, list=plan.get("lists", {}).get(box)), got)
        return self.answered if self.answered and self.answered.get("n") == n else None

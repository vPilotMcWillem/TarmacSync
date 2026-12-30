# -*- coding: utf-8 -*-
"""THE ROUTE LINE, the pilot's design.  A straight is ONE straight line, laid on the yellow line.  A bend is TWO points,
each with the direction of its straight, and ONE arc between them: the radius that lies best on the yellow line.  Nothing
moves a point of it afterwards.  No X-Plane calls."""
import math

from .breathe import breathe
from .config import (ARC_CUT_MAX_M, ARC_NO_PAINT_M, LINE_ARC_DEFAULT_M, LINE_ARC_MAX_M, LINE_ARC_MIN_M, LINE_FAR_M,
                     LINE_RUN_TOL_M, LINE_SNAP_DEG, LINE_SNAP_M, STRAIGHT_PAINT_TOL_M)
from .holding import _cross as _crossing
from .painted import _boxes
from .snapping import main_gear_path


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _add(a, b, k=1.0):
    return (a[0] + b[0] * k, a[1] + b[1] * k)


def _unit(a):
    d = math.hypot(*a) or 1.0
    return (a[0] / d, a[1] / d)


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _heading(a, b):
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))


def resample(points, step):
    out, walked = [points[0]], 0.0
    for a, b in zip(points, points[1:]):
        length = math.dist(a, b)
        while length > 0.0 and walked + length >= step:
            t = (step - walked) / length
            a = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            out.append(a)
            length, walked = math.dist(a, b), 0.0
        walked += length
    if math.dist(out[-1], points[-1]) > 0.05:
        out.append(points[-1])
    return out


def runs_of(points):
    """Corner indices that keep the line within LINE_RUN_TOL_M (Douglas-Peucker)."""
    keep, stack = {0, len(points) - 1}, [(0, len(points) - 1)]
    while stack:
        a, b = stack.pop()
        u = _unit(_sub(points[b], points[a]))
        worst, at = LINE_RUN_TOL_M, None
        for i in range(a + 1, b):
            d = abs(_cross(u, _sub(points[i], points[a])))
            if d > worst:
                worst, at = d, i
        if at is not None:
            keep.add(at)
            stack += [(a, at), (at, b)]
    return sorted(keep)


class PaintIndex:
    """Small pieces of every painted line, looked up by place."""
    SIZE = 25.0

    def __init__(self, chains):
        self.cells = {}
        for chain in chains:
            breathe(4)
            for a, b in zip(chain, chain[1:]):
                length = math.dist(a, b)
                if length < 0.05:
                    continue
                u = _unit(_sub(b, a))
                for k in range(int(length / 2.0) + 1):
                    p = _add(a, u, min(k * 2.0, length))
                    self.cells.setdefault((int(p[0] // self.SIZE), int(p[1] // self.SIZE)), []).append((p, u))

    def near(self, p, r):
        n = int(r // self.SIZE) + 1
        cx, cy = int(p[0] // self.SIZE), int(p[1] // self.SIZE)
        for i in range(cx - n, cx + n + 1):
            for j in range(cy - n, cy + n + 1):
                for q, u in self.cells.get((i, j), ()):
                    if abs(q[0] - p[0]) <= r and abs(q[1] - p[1]) <= r:
                        yield q, u


def own_chains(net):
    """The scenery's OWN lines (what the pilot sees); the X-Plane global airport lines only when it has (almost) none."""
    def get(name):
        return [list(c) for c in (getattr(getattr(net, name, None), "lines", None) or []) if len(c) > 1]
    own = get("paint") + get("scenery_lines") + get("lights")
    return own if len(own) >= 50 else own + get("stand_paint")


def paint_of(net):
    """(chains, index, boxes) of the airport's lines: made once, kept with the airport until its lines change."""
    stamp = tuple((id(s), len(getattr(s, "lines", ()) or ())) for s in
                  (getattr(net, n, None) for n in ("paint", "scenery_lines", "lights", "stand_paint")))
    kept = getattr(net, "_line_paint", None)
    if kept is None or kept[0] != stamp:
        chains = own_chains(net)
        kept = net._line_paint = (stamp, chains, PaintIndex(chains), _boxes(chains))
    return kept[1], kept[2], kept[3]


def _paint_beside(a, u, length, paint):
    """[(metres along, metres sideways)] of the paint that runs beside the stretch from a in direction u, every 6 m."""
    least = math.cos(math.radians(LINE_SNAP_DEG))
    found, d, last = [], min(30.0, length * 0.2), 0.0
    while d <= length - min(30.0, length * 0.2):
        breathe(8)
        p, best = _add(a, u, d), None
        for q, v in paint.near(p, LINE_SNAP_M):
            if abs(_dot(u, v)) < least or abs(_dot(u, _sub(q, p))) > 2.0:
                continue
            side = _cross(u, _sub(q, p))
            if abs(side) <= LINE_SNAP_M and (best is None or abs(side - last) < abs(best - last)):
                best = side
        if best is not None:
            found.append((d, best))
            last = best
        d += 6.0
    return found


def _fit(found):
    """(sideways at the start, sideways per metre) of the straight line through the paint; points that lie far from it
    (another line) do not count.  The middle value of all pair slopes is used, so single strays do not turn the line."""
    keep = found
    for _round in range(3):
        step = max(1, len(keep) // 40)
        picked = keep[::step]
        slopes = sorted((y2 - y1) / (x2 - x1) for i, (x1, y1) in enumerate(picked) for x2, y2 in picked[i + 1:]
                        if x2 - x1 > 20.0)
        slope = slopes[len(slopes) // 2] if slopes else 0.0
        rest = sorted(y - slope * x for x, y in keep)
        start = rest[len(rest) // 2]
        nearer = [(x, y) for x, y in found if abs(y - start - slope * x) <= STRAIGHT_PAINT_TOL_M]
        if len(nearer) < 3 or nearer == keep:
            break
        keep = nearer
    return start, slope


def _straight(a, b, paint):
    """The straight stretch a-b as (point, direction, length): laid on the yellow line that runs beside it, as ONE
    straight line."""
    u = _unit(_sub(b, a))
    length = math.dist(a, b)
    found = _paint_beside(a, u, length, paint)
    if len(found) < 3:
        return a, u, length
    start, slope = _fit(found)
    across = (-u[1], u[0])
    first, last = _add(a, across, start), _add(_add(a, u, length), across, start + slope * length)
    return first, _unit(_sub(last, first)), math.dist(first, last)


def _meet(p, u, q, v):
    c = _cross(u, v)
    if abs(c) < 0.02:
        return None
    return _add(p, u, _cross(_sub(q, p), v) / c)


def tightest(piece):
    even = resample(list(piece), 6.0)
    worst = 1e9
    for a, b, c in zip(even, even[1:], even[2:]):
        turn = abs((_heading(b, c) - _heading(a, b) + 180.0) % 360.0 - 180.0)
        if turn > 0.06:
            worst = min(worst, 6.0 / math.radians(turn))
    return worst


def tight_spots(points, radius=25.0):
    """Where the line starts to bend tighter than the aircraft can (radius, seen over 6 m)."""
    even = resample(list(points), 6.0)
    spots, inside = [], False
    for a, b, c in zip(even, even[1:], even[2:]):
        now = abs((_heading(b, c) - _heading(a, b) + 180.0) % 360.0 - 180.0) > math.degrees(6.0 / radius)
        if now and not inside:
            spots.append(b)
        inside = now
    return spots


def tight_places(points, radius=25.0):
    """How many places of the line bend tighter than the aircraft can."""
    return len(tight_spots(points, radius))


def _arc(corner, u, v, theta, radius):
    """THE ONE ARC of this bend: it touches both straight lines, in two points."""
    tangent = radius * math.tan(theta / 2.0)
    start, end = _add(corner, u, -tangent), _add(corner, v, tangent)
    sign = 1.0 if _cross(u, v) > 0 else -1.0
    centre = _add(start, (-u[1] * sign, u[0] * sign), radius)
    a0 = math.atan2(start[1] - centre[1], start[0] - centre[0])
    steps = max(4, int(radius * theta / 2.0))
    return [start] + [(centre[0] + radius * math.cos(a0 + sign * theta * i / steps),
                       centre[1] + radius * math.sin(a0 + sign * theta * i / steps)) for i in range(1, steps)] + [end]


def _off_paint(points, paint):
    """How far these points lie from the paint on average (a point without paint near counts as ARC_NO_PAINT_M)."""
    total, seen = 0.0, 0
    for p in points:
        near = min((math.dist(p, q) for q, _v in paint.near(p, ARC_NO_PAINT_M)), default=ARC_NO_PAINT_M)
        seen += near < ARC_NO_PAINT_M
        total += min(near, ARC_NO_PAINT_M)
    return total / max(1, len(points)), seen


def _bend_arc(corner, u, v, theta, room, paint):
    """(radius, arc) of the bend.  Tried: every radius the aircraft can drive that fits between the two straights and
    stays near the corner of the taxiways.  Taken: the one lying best on the yellow line; without paint the usual one."""
    half = math.tan(theta / 2.0)
    most = min(LINE_ARC_MAX_M, room / half)
    inside = 1.0 - math.cos(theta / 2.0)              # an arc of radius R comes R * this far inside the two straights
    if inside > 1e-6:
        most = min(most, max(LINE_ARC_MIN_M, ARC_CUT_MAX_M / inside))
    if most <= LINE_ARC_MIN_M:
        return most, _arc(corner, u, v, theta, most)
    best = None
    radius = LINE_ARC_MIN_M
    while True:
        breathe(4)
        piece = _arc(corner, u, v, theta, radius)
        off, seen = _off_paint(resample(piece, 3.0), paint)
        if seen and (best is None or off < best[0] - 0.02):
            best = (off, radius, piece)
        if radius >= most - 1e-6:
            break
        radius = min(most, radius * 1.07)
    if best is None:
        radius = min(LINE_ARC_DEFAULT_M, most)
        return radius, _arc(corner, u, v, theta, radius)
    return best[1], best[2]


def _ease(end_in, u, start_out, v, back, forth):
    """A smooth way from one straight line onto another that has no real corner with it."""
    s0, s1 = _add(end_in, u, -back), _add(start_out, v, forth)
    d = math.dist(s0, s1)
    n = max(2, int(d / 3.0))
    out = []
    for i in range(n + 1):
        t = i / n
        a, b, c, e = 2 * t**3 - 3 * t**2 + 1, t**3 - 2 * t**2 + t, -2 * t**3 + 3 * t**2, t**3 - t**2
        out.append((a * s0[0] + b * d * u[0] + c * s1[0] + e * d * v[0], a * s0[1] + b * d * u[1] + c * s1[1] + e * d * v[1]))
    return out


END_RAMP_M = 25.0                         # the way from the first and to the last point of the route
EASE_LONGER = (1.5, 2.2)                  # a transition between two lines that is too tight gets more length


def _join(out, piece, u):
    """Add a piece that starts along direction u: what already lies beyond its start goes, so the line never runs back."""
    while len(out) > 1 and _dot(_sub(out[-1], piece[0]), u) > -0.05:
        out.pop()
    out.extend(piece)


S_BEND_KINK_M = 25.0                      # an S-bend that bends tighter than this has a kink: it gets one wide transition
S_BEND_REACH_M = range(20, 101, 4)        # how far before and after the S-bend that transition may begin and end
S_BEND_ON_PAINT_M = 1.5                   # a transition this close to a yellow line (on average) is that painted one
S_BEND_NO_WAY_M = 13.0                    # tighter than this no airliner follows it: then the yellow line does not count
S_BEND_OFF_PAINT_M = 0.5                  # else the transition is not farther from the yellow line than the old way (+ this)
S_BEND_OFF_ROUTE_M = 16.0                 # it stays this close to the taxiways of the route (the corridor is 24 m)


def _open_s_bends(out, turns, paint, fits, found):
    """An S-bend: two or more turns the other way each time, with too little taxiway between them for an arc the aircraft
    can drive.  Its arcs become ONE smooth transition from the straight before it onto the straight behind it: the one on the
    yellow line, else the shortest that is as wide as an ordinary bend.  All the rest of the line stays as it is, and so does
    the S-bend when nothing wide enough fits."""
    k = 0
    while k < len(turns) - 1:
        j = k
        while (j + 1 < len(turns) and turns[j] is not None and turns[j + 1] is not None
               and turns[j][0] * turns[j + 1][0] < 0
               and math.dist(turns[j][1], turns[j + 1][1]) < LINE_ARC_MIN_M * (math.tan(abs(turns[j][0]) / 2.0)
                                                                              + math.tan(abs(turns[j + 1][0]) / 2.0))):
            j += 1
        first, last, k = turns[k], turns[j], max(j, k + 1)
        if first is last:
            continue
        i0 = next((i for i, p in enumerate(out) if p is first[4]), 0)
        i1 = next((i for i, p in enumerate(out) if p is last[5]), 0)
        kink = tightest(out[i0 - 1:i1 + 2]) if 0 < i0 < i1 < len(out) - 1 else S_BEND_KINK_M
        if kink >= S_BEND_KINK_M:
            continue
        (_t, corner_in, u, _v, _s, _e), (_t2, corner_out, _u2, v, _s2, _e2) = first, last
        most_back = _dot(_sub(corner_in, out[i0 - 1]), u)
        most_forth = _dot(_sub(out[i1 + 1], corner_out), v)
        best = painted = None
        for reach in S_BEND_REACH_M:
            breathe(4)
            piece = _ease(corner_in, u, corner_out, v, min(reach, most_back), min(reach, most_forth))
            radius = tightest([_add(piece[0], u, -12.0)] + piece + [_add(piece[-1], v, 12.0)])
            if radius < LINE_ARC_MIN_M:
                continue
            old = [piece[0]] + out[i0:i1 + 1] + [piece[-1]]
            aside = _off_paint(resample(piece, 3.0), paint)[0]
            if kink >= S_BEND_NO_WAY_M and aside > _off_paint(resample(old, 3.0), paint)[0] + S_BEND_OFF_PAINT_M:
                continue
            wider = best is None or best[0] < min(radius, LINE_ARC_DEFAULT_M)        # wide enough: no longer than needed
            nearer = aside <= S_BEND_ON_PAINT_M and (painted is None or aside < painted[2])
            if (wider or nearer) and (fits is None or fits(piece, old)):
                best = (radius, piece) if wider else best
                painted = (radius, piece, aside) if nearer else painted
        best = painted or best
        at = "%.0f, %.0f" % first[1]
        if best is None:
            found.append(("S-bend at %s: no room for a wide transition (pavement, taxiway, yellow line), the line stays as it "
                          "was" % at, first[4], last[5]))
            continue
        found.append(("S-bend at %s: one smooth transition of %.0f m, radius %.0f m" % (
            at, sum(math.dist(a, b) for a, b in zip(best[1], best[1][1:])), best[0]), best[1][0], best[1][-1]))
        out[i0:i1 + 1] = best[1]


BEND_SMOOTH_M = 40.0                      # a taxiway bend behind a kink that is tighter than this gets the wide arc (E6)
BEND_KINK_MAX_DEG = 10.0                  # a turn this small right beside a bend the other way is a kink in the straight
BEND_PAINTED_SHARE = 0.7                  # this much of the middle of an arc along a yellow line: painted as that curve
BEND_STRAIGHT_M = 0.5                     # the wide arc takes off the straights only what lies this close to them
BEND_SAME_PLACE_M = 4.0                   # off the pavement this close to where the old way was too: the same place


def _painted_curve(arc, paint):
    """Is this bend painted as it is: along the middle of the arc a yellow line close by runs the same way.  (The yellow
    lines of the two straights come close to any arc but run another way there.)"""
    even = resample(arc, 2.0)
    middle = range(len(even) // 4, max(len(even) // 4 + 1, len(even) - len(even) // 4 - 1))
    least = math.cos(math.radians(LINE_SNAP_DEG))
    on = sum(any(math.dist(even[i], q) <= S_BEND_ON_PAINT_M and abs(_dot(_unit(_sub(even[i + 1], even[i])), w)) >= least
                 for q, w in paint.near(even[i], S_BEND_ON_PAINT_M)) for i in middle if i + 1 < len(even))
    return on >= BEND_PAINTED_SHARE * len(middle)


def _widen_kinked_bends(out, turns, paint, fits, at_stand, found):
    """A kink of a few degrees right beside a bend the other way cuts the straight short, so the arc of that bend has no
    room and gets tight (28-12 EHAM, Q to A).  Kink and bend then get ONE arc of the usual radius between the straights
    before and behind them.  The line stays where the yellow line is painted as that tight curve, at the route's own
    stand, and where the wide arc does not fit."""
    for first, last in zip(turns, turns[1:]):
        if first is None or last is None or first[0] * last[0] >= 0:
            continue
        kink, bend = sorted((first, last), key=lambda t: abs(t[0]))
        if abs(kink[0]) > math.radians(BEND_KINK_MAX_DEG) or math.dist(first[1], last[1]) >= LINE_ARC_DEFAULT_M * (
                math.tan(abs(kink[0]) / 2.0) + math.tan(abs(bend[0]) / 2.0)):
            continue                                                    # no kink, or room for both
        where = {id(p): i for i, p in enumerate(out)}
        ends = [where[id(p)] for p in bend[4:6] if id(p) in where]
        if len(ends) != 2 or not 0 < ends[0] < ends[1] < len(out) - 1:
            continue
        i0, i1 = ends
        if (tightest(out[i0 - 1:i1 + 2]) >= BEND_SMOOTH_M or _painted_curve(out[i0:i1 + 1], paint)
                or (at_stand is not None and at_stand(out, i0, i1))):
            continue
        (_t, c_in, u, _v, _s, _e), (_t2, c_out, _u2, v, _s2, _e2) = first, last
        corner = _meet(c_in, u, c_out, v)
        theta = math.atan2(abs(_cross(u, v)), _dot(u, v))
        if corner is None:
            continue
        piece = _arc(corner, u, v, theta, LINE_ARC_DEFAULT_M)
        keep, resume = i0, i1 + 1                                       # what the wide arc takes off the line
        while keep > 1 and _dot(_sub(out[keep - 1], piece[0]), u) > -0.05:
            keep -= 1
        while resume < len(out) - 1 and _dot(_sub(out[resume], piece[-1]), v) < 0.05:
            resume += 1
        off_u = [abs(_cross(u, _sub(p, c_in))) for p in out[keep:i0] if p is not first[4] and p is not first[5]]
        off_v = [abs(_cross(v, _sub(p, c_out))) for p in out[i1 + 1:resume] if p is not last[4] and p is not last[5]]
        off_u.append(abs(_cross(u, _sub(out[keep - 1], c_in))))         # also where it takes over: else a long straight swings
        off_v.append(abs(_cross(v, _sub(out[resume], c_out))))
        if (max(off_u + off_v) > BEND_STRAIGHT_M or _dot(_sub(piece[0], out[keep - 1]), u) <= 0.0
                or _dot(_sub(out[resume], piece[-1]), v) <= 0.0):
            continue                                                    # not enough straight for it
        old = [piece[0]] + out[keep:resume] + [piece[-1]]
        new_places = getattr(fits, "new_places", None)                  # not one new place off the pavement
        if tightest([out[keep - 1]] + piece + [out[resume]]) < BEND_SMOOTH_M or not fits(piece, old) or (
                new_places and new_places(piece, old)):
            continue
        out[keep:resume] = piece
        found.append(("S-bend at %.0f, %.0f: one smooth transition, radius %.0f m" % (*bend[1], LINE_ARC_DEFAULT_M),
                      piece[0], piece[-1]))


def s_bend_fits(net, corners, wheelbase):
    """fits(new, old) for build(): the new way through an S-bend never takes a wheel off the pavement or comes to a runway
    where the old way did not, stays with the taxiways of the route, passes the same holding points, and has nothing
    standing on it that the old way was free of."""
    LINE_R_M = 3.0                                            # something this close to the line is in the way
    legs = list(zip(corners, corners[1:]))
    paved = getattr(net, "pavement", None)
    paved = paved if paved is not None and getattr(paved, "polys", None) else None
    at = getattr(net, "runway_at", None)
    standing = getattr(net, "tower_map", None)
    beside = min(6.0, 0.35 * wheelbase)                       # the outer main wheels, wider than any airliner has them

    def off_route(p):
        return min(math.dist(p, _closest(leg, p)) for leg in legs)

    def wheels(points):
        """Where a wheel is off the pavement (2 m steps): the main wheels when their middle follows the line, the nose wheel
        when it does, and the nose wheel swinging out in front of the main gear."""
        if paved is None:
            return []
        even, off = resample(points, 2.0), []
        for a, b in zip(even, even[1:]):
            breathe(16)
            u = _unit(_sub(b, a))
            side = (-u[1], u[0])
            off += [q for q in (a, _add(a, side, beside), _add(a, side, -beside), _add(a, u, wheelbase))
                    if not paved.paved(q[0], q[1])]
        return off + [q for q in main_gear_path(even, wheelbase)[1:] if not paved.paved(q[0], q[1])]

    def near_runway(points):
        return sum(at(p[0], p[1], None, 6.0) is not None for p in resample(points, 2.0)) if at is not None else 0

    def gates(points):
        return {id(g) for g in getattr(net, "hold_gates", None) or ()
                for a, b in zip(points, points[1:]) if _crossing(*a, *b, *g.ends()) is not None}

    def in_the_way(points, reach=LINE_R_M):
        return sum(standing.blocked(p[0], p[1], reach) for p in resample(points, 2.0)) if standing else 0

    def fits(new, old):
        return (max(off_route(p) for p in new) <= S_BEND_OFF_ROUTE_M and gates(new) == gates(old)
                and near_runway(new) <= near_runway(old) and in_the_way(new) <= in_the_way(old)
                and bool(in_the_way(new, 1.1 * wheelbase)) <= bool(in_the_way(old, 1.1 * wheelbase))      # the wings
                and len(wheels(new)) <= len(wheels(old)))

    def new_places(new, old):
        """Does a wheel leave the pavement somewhere it did not on the old way?  (fits only counts.)"""
        was = wheels(old)
        return any(all(math.dist(q, o) > BEND_SAME_PLACE_M for o in was) for q in wheels(new))
    fits.new_places = new_places

    def safe(new, old):
        """A stretch of the line (yellowarc.py): the same holding points, no nearer a runway, nothing in its way, not a
        metre more of it or of the wheels in a runway zone or beside the pavement (measured every 0.25 m)."""
        def count(points):
            z = resample(points, 0.25)
            return (sum(at(p[0], p[1], None, 6.0) is not None for p in z) if at is not None else 0,
                    sum(not paved.on_pavement(p[0], p[1]) for p in z) if paved else 0)
        return (gates(new) == gates(old) and in_the_way(new) <= in_the_way(old)
                and all(n <= o + 1 for n, o in zip(count(new), count(old))) and len(wheels(new)) <= len(wheels(old)))
    fits.safe = safe
    return fits


HOOK_MAX_M = 90.0                         # a detour of the network by a point beside the way: its piece is at most this long
HOOK_DEG = 25.0                           # it first turns at least this much the wrong way


def _drop_hooks(lines):
    """The network can reach a crossing by a point beside it: first the wrong way, then back.  Such a piece goes, on any
    airport and with or without a painted line: straight on until the next taxiway, then one bend."""
    k = 1
    while k < len(lines) - 1:
        (p, before, _l, _a, b), (_p, u, length, _c, _d), (q, after, _far, c, end) = lines[k - 1:k + 2]
        t1 = math.atan2(_cross(before, u), _dot(before, u))
        t2 = math.atan2(_cross(u, after), _dot(u, after))
        corner = _meet(p, before, q, after)
        if (t1 * t2 < 0 and length <= HOOK_MAX_M and math.radians(HOOK_DEG) <= abs(t1) < abs(t2) and corner is not None
                and 0.0 < _dot(_sub(corner, b), before) <= HOOK_MAX_M
                and 0.0 <= _dot(_sub(corner, c), after) < _dot(_sub(end, c), after)):
            del lines[k]
        else:
            k += 1


def build(corners, paint, chains, boxes, fits=None, s_bends=None, at_stand=None, hooks=False):
    """The route line through the taxi-network points `corners`.  fits(new, old): may this way through an S-bend replace
    the old one (s_bend_fits).  s_bends: gets (what was done, first point, last point) of each one.  at_stand(line, first
    index, last index): is that part at the route's own stand; a tight bend behind a kink is widened elsewhere.
    hooks: keep the detours of the network (_drop_hooks)."""
    idx = runs_of(corners)
    lines = [_straight(corners[a], corners[b], paint) + (corners[a], corners[b]) for a, b in zip(idx, idx[1:])]
    changed = True
    while changed and len(lines) > 2:
        # a short piece between two turns the same way is part of ONE bend: drop it while its neighbours can meet
        changed = False
        for k in range(1, len(lines) - 1):
            u, length = lines[k][1], lines[k][2]
            before, after = lines[k - 1][1], lines[k + 1][1]
            t1 = math.atan2(_cross(before, u), _dot(before, u))
            t2 = math.atan2(_cross(u, after), _dot(u, after))
            need = LINE_ARC_MIN_M * (math.tan(abs(t1) / 2.0) + math.tan(abs(t2) / 2.0))
            whole = abs(math.atan2(_cross(before, after), _dot(before, after)))
            if t1 * t2 > 0 and length < need and whole < math.radians(135.0) and _meet(lines[k - 1][0], before, lines[k + 1][0], after):
                del lines[k]
                changed = True
                break
    if not hooks:
        _drop_hooks(lines)
    out, used, turns = [corners[0]], 0.0, []
    p0, u0, length0 = lines[0][0], lines[0][1], lines[0][2]       # from the first point gently onto the first straight
    out.append(_add(p0, u0, _dot(_sub(corners[0], p0), u0) + min(END_RAMP_M, 0.4 * length0)))
    for k in range(len(lines) - 1):
        breathe()
        p, u, _len, a_in, b = lines[k]
        q, v, _len2, c, d_out = lines[k + 1]
        theta = math.atan2(abs(_cross(u, v)), _dot(u, v))
        corner = _meet(p, u, q, v)
        if corner is None or theta < math.radians(3.0) or math.dist(corner, b) > 120.0 or theta > math.radians(150.0):
            end_in, start_out = _add(p, u, _dot(_sub(b, p), u)), _add(q, v, _dot(_sub(c, q), v))
            reach = max(20.0, min(60.0, abs(_cross(u, _sub(start_out, end_in))) * 12.0))
            back = min(reach, max(0.0, _dot(_sub(b, a_in), u) - used) * 0.9)
            forth = min(reach, max(0.0, _dot(_sub(d_out, c), v)) * 0.45)
            piece = _ease(end_in, u, start_out, v, back, forth)
            for longer in EASE_LONGER:                         # too tight: a longer way over, as far as there is room
                if tightest(piece) >= 25.0:
                    break
                far_back = min(reach * longer, max(0.0, _dot(_sub(b, a_in), u) - used) * 0.9)
                far_forth = min(reach * longer, max(0.0, _dot(_sub(d_out, c), v)) * 0.45)
                wider = _ease(end_in, u, start_out, v, far_back, far_forth)
                if tightest(wider) > tightest(piece):
                    piece, back, forth = wider, far_back, far_forth
            _join(out, piece, u)
            turns.append(None)
            used = forth
            continue
        room_in = max(1.0, _dot(_sub(corner, a_in), u) - used)
        reach_out = max(1.0, _dot(_sub(d_out, corner), v))
        room_out = reach_out if k + 2 == len(lines) else reach_out * 0.6
        radius, arc = _bend_arc(corner, u, v, theta, min(room_in, room_out), paint)
        _join(out, arc, u)
        turns.append((math.atan2(_cross(u, v), _dot(u, v)), corner, u, v, arc[0], arc[-1]))
        used = radius * math.tan(theta / 2.0)
    pn, un = lines[-1][0], lines[-1][1]                            # the last straight stays on its line to near its end
    near_end = _add(pn, un, _dot(_sub(corners[-1], pn), un) - min(END_RAMP_M, 0.4 * lines[-1][2]))
    if _dot(_sub(near_end, out[-1]), un) > 1.0:
        out.append(near_end)
    _join(out, [corners[-1]], un)
    found = s_bends if s_bends is not None else []
    _open_s_bends(out, turns, paint, fits, found)
    if fits is not None:
        _widen_kinked_bends(out, turns, paint, fits, at_stand, found)
    dense = [out[0]]
    for a, b in zip(out, out[1:]):
        n = max(1, int(math.dist(a, b) / 3.0))
        dense += [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(1, n + 1)]
    return [p for i, p in enumerate(dense) if i == 0 or math.dist(p, dense[i - 1]) > 0.05]


def safe_beside(net, line, base, corners, runway_near_m=6.0):
    """Why the new line may NOT replace the basic one, or None: never closer to a runway, never more beside the
    pavement, never far from the taxiways of the route."""
    legs = list(zip(corners, corners[1:]))

    def far_from_route(p):
        for a, b in legs:
            if min(a[0], b[0]) - LINE_FAR_M > p[0] or max(a[0], b[0]) + LINE_FAR_M < p[0]:
                continue
            if min(a[1], b[1]) - LINE_FAR_M > p[1] or max(a[1], b[1]) + LINE_FAR_M < p[1]:
                continue
            dx, dy = b[0] - a[0], b[1] - a[1]
            t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy or 1.0)))
            if math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy) <= LINE_FAR_M:
                return False
        return True

    paved = getattr(net, "pavement", None)
    paved = paved if paved is not None and getattr(paved, "polys", None) else None
    at = getattr(net, "runway_at", None)

    def count(points):
        runway = off = 0
        for p in resample(list(points), 4.0):
            breathe(16)
            if at is not None and at(p[0], p[1], None, runway_near_m) is not None:
                runway += 1
            if paved is not None and not paved.on_pavement(p[0], p[1]):
                off += 1
        return runway, off

    new, old = count(line), count(base)
    if new[0] > old[0] + 1:
        return "closer to a runway"
    if new[1] > old[1] + 1:
        return "more of it beside the pavement"
    if any(far_from_route(p) for p in resample(list(line), 8.0)):
        return "too far from the taxiways of the route"
    return None


REPAIR_REACH_M, REPAIR_BLEND_M = 25.0, 25.0     # around a refused place: the basic line, then a gradual way back


def _closest(points, p):
    """The nearest place on the polyline `points` to p."""
    best, found = 1e18, points[0]
    for a, b in zip(points, points[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        if min(a[0], b[0]) - best > p[0] or max(a[0], b[0]) + best < p[0]:
            continue
        t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy or 1.0)))
        q = (a[0] + dx * t, a[1] + dy * t)
        d = math.dist(p, q)
        if d < best:
            best, found = d, q
    return found


def repair(net, line, base, runway_near_m=6.0):
    """(line, metres along it that were repaired).  ONLY where the design comes nearer to a runway or goes off the
    pavement where the basic line does not, it runs over the basic line, with a gradual way there and back.  The rest of
    the design stays as it is."""
    paved = getattr(net, "pavement", None)
    paved = paved if paved is not None and getattr(paved, "polys", None) else None
    at = getattr(net, "runway_at", None)
    dense = resample(list(line), 3.0)
    base = list(base)
    bad = []
    for i, p in enumerate(dense):
        breathe(16)
        near_rwy = at is not None and at(p[0], p[1], None, runway_near_m) is not None
        off = paved is not None and not paved.on_pavement(p[0], p[1])
        if not near_rwy and not off:
            continue
        q = _closest(base, p)
        if ((near_rwy and at(q[0], q[1], None, runway_near_m) is None and math.dist(p, q) > 1.0)
                or (off and paved.on_pavement(q[0], q[1]))):
            bad.append(i)
    if not bad:
        return line, []
    along = [0.0]
    for a, b in zip(dense, dense[1:]):
        along.append(along[-1] + math.dist(a, b))
    out = []
    for i, p in enumerate(dense):
        gap = min(abs(along[i] - along[j]) for j in bad)
        share = max(0.0, min(1.0, (REPAIR_REACH_M + REPAIR_BLEND_M - gap) / REPAIR_BLEND_M))
        if share > 0.0:
            q = _closest(base, p)
            share = share * share * (3.0 - 2.0 * share)
            p = (p[0] + (q[0] - p[0]) * share, p[1] + (q[1] - p[1]) * share)
        out.append(p)
    return out, sorted({int(along[j] // 100) * 100 for j in bad})


def on_line_edges(net, path, line, paint, near_m=2.0):
    """How many route edges have painted line under the route line (for the log)."""
    count = 0
    for tr in path:
        t = net.trav(*tr)
        mid = ((t[0] + t[2]) / 2.0, (t[1] + t[3]) / 2.0)
        spot = min(line, key=lambda p: math.dist(p, mid))
        if any(math.dist(spot, q) <= near_m for q, _u in paint.near(spot, near_m)):
            count += 1
    return count

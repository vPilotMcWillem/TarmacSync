# -*- coding: utf-8 -*-
"""A bend of the route follows the yellow curve that is painted from one taxiway of the route onto the next.

Done on the finished route line, one bend at a time: the painted way from the straight before the bend to the straight
behind it replaces that stretch of the line.  The route line must be on the painted line at one of the two ends; the other
end is the paint the curve leads to, close to and along the next taxiway.  No curve, any doubt or anything less safe: the
line stays exactly as it was.  Never tighter than the aircraft can turn.  No X-Plane calls."""
import heapq
import math

from .breathe import breathe
from .centerline import SmoothPath, _at_own_stand
from .config import ARC_STEER_DEG, DELTA_CAP_DEG
from .geo import point_segment
from .paintfollow import _Paint
from .painted import _angle, _blend, _diff, bends, sharpest
from .routeline import resample, s_bend_fits
from .speed import path_physical_screen

OWN_M = 12.0                # paint of a taxiway of the route lies at most this far from the taxi network
CORRIDOR_M = 40.0           # the curve itself never comes farther from it than this
IN_DEG, OUT_DEG = 6.0, 8.0  # the curve starts and ends running this much along its taxiway
LEG_DEG = 12.0              # network pieces that turn less than this belong to the same leg
BEFORE_M = 180.0            # the curve starts at most this far before the corner of the network
ON_M = 0.6                  # the route line is on this painted line
NEAR_M = 3.0                # ... or so close that a short gradual way joins the two
BLEND_M = 25.0
EXT_M = 300.0               # the straight paint behind the curve is followed this far to find the route line again
SWING_DEG = 12.0            # the curve never turns back more than this
SMOOTHEN_M = 8.0            # a place that is too tight is widened over this much to either side
SAME_M = 0.7                # a line that lies this close to the curve everywhere already follows it
KINK_DEG = 6.0              # the new stretch never changes direction more than this over 1.5 m (more only where it did)
CLEAR_M = 3.0
GAIN_M = 10                 # a change that turns more must put this many metres more on the yellow line
ASKEW_DEG = 25.0            # a painted curve that ends this much across the outgoing leg is no curve from leg to leg
START_M = 15.0              # so far from its start the line stays
ON_PAINT_M = 0.8            # this close to a painted line that runs the same way: on it
GAP_M, GAP_ASIDE_M = 6.0, 0.6   # a painted line that stops goes on this far ahead, this much aside
END_M = 15.0                # so much of the line before and behind the new stretch is judged with it


def radius_floor(wheelbase):
    """The tightest curve this aircraft follows: ARC_STEER_DEG of nose wheel."""
    return wheelbase / math.tan(math.radians(ARC_STEER_DEG))


def _length(points):
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


def _off(p, legs):
    return min(point_segment(p[0], p[1], a[0], a[1], b[0], b[1]) for a, b in legs)


def _project(p, line, lo=0, hi=None):
    """(distance, segment, t, point, heading) of the nearest place on the line."""
    best = (1e18, 0, 0.0, line[0], 0.0)
    hi = len(line) - 1 if hi is None else min(hi, len(line) - 1)
    for i in range(max(0, lo), hi):
        a, b = line[i], line[i + 1]
        dx, dy = b[0] - a[0], b[1] - a[1]
        t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy or 1.0)))
        q = (a[0] + dx * t, a[1] + dy * t)
        d = math.dist(p, q)
        if d < best[0]:
            best = (d, i, t, q, _angle(a, b))
    return best


def _steps(paint, state):
    """The states that paint leads to from here: on along its line, or onto a line that leaves it tangentially."""
    li, i, way = state
    line = paint.lines[li]
    here = line[i]
    h = paint.heading(li, i, way)
    if h is None:
        return
    j = i + way
    if 0 <= j < len(line):
        yield math.dist(here, line[j]), (li, j, way)
    if not 0 <= j < len(line):                              # its end: over a small gap onto the same line further on
        ux, uy = math.sin(math.radians(h)), math.cos(math.radians(h))
        for d, lj, k in paint.near(here, GAP_M):
            p = paint.lines[lj][k]
            along = (p[0] - here[0]) * ux + (p[1] - here[1]) * uy
            if d <= 1.2 or along <= 0.0 or abs((p[0] - here[0]) * uy - (p[1] - here[1]) * ux) > GAP_ASIDE_M:
                continue
            for w in (1, -1):
                n = k + w
                if 0 <= n < len(paint.lines[lj]) and abs(_diff(_angle(p, paint.lines[lj][n]), h)) <= 5.0:
                    yield d, (lj, k, w)
    for d, lj, k in paint.near(here, 1.2):
        if lj == li and abs(k - i) <= 2:
            continue
        for w in (1, -1):
            n = k + w
            if 0 <= n < len(paint.lines[lj]):
                ahead = paint.lines[lj][n]
                if math.dist(here, ahead) > 0.1 and abs(_diff(_angle(here, ahead), h)) <= 10.0:
                    yield math.dist(here, ahead), (lj, n, w)


def _straight_on(paint, state, heading, reach, tolerance=10.0):
    """The paint ahead of `state` as long as it runs about along `heading`, up to `reach` metres; at a fork the way that
    changes direction least."""
    out, walked, seen, now = [], 0.0, {state}, None
    while walked < reach:
        breathe(8)
        found = []
        for d, nxt in _steps(paint, state):
            p, q = paint.lines[state[0]][state[1]], paint.lines[nxt[0]][nxt[1]]
            h = _angle(p, q)
            if nxt not in seen and abs(_diff(h, heading)) <= tolerance:
                found.append((abs(_diff(h, heading if now is None else now)), d, nxt, q, h))
        if not found:
            break
        _o, d, state, q, now = min(found)
        seen.add(state)
        out.append(q)
        walked += d
    return out


def _curves(paint, corner, legs_in, legs_out, every, h_in, h_out):
    """[(points, state at its end)] of the painted ways from the incoming onto the outgoing leg, the shortest one for each
    painted line they end on."""
    turn = _diff(h_out, h_in)
    sign = 1.0 if turn > 0 else -1.0
    u_in = (math.sin(math.radians(h_in)), math.cos(math.radians(h_in)))
    u_out = (math.sin(math.radians(h_out)), math.cos(math.radians(h_out)))
    queue, parent, turned, found = [], {}, {}, []
    for li in sorted({li for _d, li, _i in paint.near(corner, BEFORE_M)}):
        line = paint.lines[li]
        for i, p in enumerate(line):
            back = (corner[0] - p[0]) * u_in[0] + (corner[1] - p[1]) * u_in[1]
            if not 0.0 <= back <= BEFORE_M or _off(p, legs_in) > OWN_M:
                continue
            for way in (1, -1):
                h = paint.heading(li, i, way)
                if h is not None and 0 <= i + way < len(line) and abs(_diff(h, h_in)) <= IN_DEG:
                    queue.append((0.0, (li, i, way)))
                    parent[(li, i, way)], turned[(li, i, way)] = None, 0.0
    heapq.heapify(queue)
    cost, done, ends = {s: 0.0 for _c, s in queue}, set(), []
    while queue and len(done) < 6000:
        breathe(8)
        c, state = heapq.heappop(queue)
        if state in done:
            continue
        done.add(state)
        li, i, way = state
        p = paint.lines[li][i]
        h = paint.heading(li, i, way)
        beyond = (p[0] - corner[0]) * u_out[0] + (p[1] - corner[1]) * u_out[1]
        if (beyond > 5.0 and abs(_diff(h, h_out)) <= OUT_DEG and _off(p, legs_out) <= OWN_M
                and abs(_diff(h, h_in)) >= abs(turn) - 2 * OUT_DEG):
            aside = u_out[0] * (p[1] - corner[1]) - u_out[1] * (p[0] - corner[0])
            if all(abs(aside - a) > 2.0 for a, _s in ends) and len(_straight_on(paint, state, h, 20.0)) >= 8:
                ends.append((aside, state))
            continue
        for d, nxt in _steps(paint, state):
            q = paint.lines[nxt[0]][nxt[1]]
            if nxt in done or cost.get(nxt, 1e18) <= c + d or _off(q, every) > CORRIDOR_M:
                continue
            gone = sign * _diff(_angle(p, q), h_in)
            if gone < -8.0 or gone > abs(turn) + 15.0 or gone < turned[state] - SWING_DEG:
                continue
            cost[nxt], parent[nxt], turned[nxt] = c + d, state, max(turned[state], gone)
            heapq.heappush(queue, (c + d, nxt))
    for _aside, state in ends:
        points, s = [], state
        while s is not None:
            points.append(paint.lines[s[0]][s[1]])
            s, first = parent[s], s
        found.append((points[::-1], state, first))
    return found


def _turns(z, n):
    """[change of direction at z[i] between the chords over n points before and behind it] (0 near the ends)."""
    out = [0.0] * len(z)
    for i in range(n, len(z) - n):
        out[i] = abs(_diff(_angle(z[i], z[i + n]), _angle(z[i - n], z[i])))
    return out


def radii(points):
    """(points every 0.5 m, the radius at each over two chords of 6 m): the same whatever the spacing of the line."""
    z = resample(points, 0.5)
    return z, [6.0 / math.radians(t) if t > 0.05 else 1e9 for t in _turns(z, 12)]


def _floor(points, radius):
    """The same way, widened only where it bends tighter than `radius` (the ends stay).  None: that cannot be done."""
    if len(points) < 5:
        return points
    radius = radius * 1.01 + 0.2                            # a little spare: never under the floor by the measure
    most = math.degrees(6.0 / radius)                       # change of direction over 6 m of an arc of this radius
    step = math.degrees(2.0 / radius)                       # ... and over one piece of 2 m: no step between two lines
    wide = int(SMOOTHEN_M / 2.0)
    even = resample(points, 2.0)
    for round_ in range(600):
        breathe()
        if round_ % 25 == 24:
            even = resample(even, 2.0)
        over, one = _turns(even, 3), _turns(even, 1)
        tight = [i for i in range(1, len(even) - 1)
                 if over[i] > most + 0.3 or (one[i] > step + 0.3 and math.dist(even[i], even[i + 1]) > 0.5)]
        if not tight and min(radii(even)[1]) >= radius - 0.3:
            return even
        if not tight:
            z, r = radii(even)
            tight = [min(range(len(even)), key=lambda j: math.dist(even[j], z[i])) for i in range(len(z)) if r[i] < radius - 0.3]
        move = {j for i in tight for j in range(i - wide, i + wide + 1) if 1 < j < len(even) - 2}
        if not move:
            return None
        even = [(((even[j - 1][0] + even[j + 1][0]) / 2.0 + p[0]) / 2.0, ((even[j - 1][1] + even[j + 1][1]) / 2.0 + p[1]) / 2.0)
                if j in move else p for j, p in enumerate(even)]
    return None


def too_tight(new, old, radius):
    """Does `new` bend tighter than `radius` at a place where `old` did not bend as tight?"""
    z, r = radii(new)
    y, q = radii(old)
    tight = [(p, v) for p, v in zip(y, q) if v < radius]
    return any(v < radius and not any(w <= v + 0.5 and math.dist(p, o) <= 12.0 for o, w in tight) for p, v in zip(z, r))


def total_turn(points):
    return sum(_turns(resample(points, 3.0), 1))


def _on(paint, a, b):
    d = paint.distance(a, _angle(a, b), 8.0)
    return d is not None and d <= ON_PAINT_M


def off_paint(paint, points):
    """Metres of the line that are not on a painted line running the same way."""
    z = resample(points, 1.0)
    return sum(not _on(paint, a, b) for a, b in zip(z, z[1:]))


def bends_on_paint(paint, points):
    """[points] of every bend of this line that lies on the paint: it follows that yellow curve already."""
    z = resample(points, 1.0)
    turn = [_diff(_angle(z[i], z[min(len(z) - 1, i + 3)]), _angle(z[max(0, i - 3)], z[i])) if 3 <= i < len(z) - 3 else 0.0
            for i in range(len(z))]
    runs, run = [], []
    for i, t in enumerate(turn):
        if abs(t) > 0.5 and (not run or turn[run[-1]] * t > 0) and (not run or i - run[-1] <= 4):
            run.append(i)
            continue
        if run:
            runs.append(run)
        run = [i] if abs(t) > 0.5 else []
    if run:
        runs.append(run)
    out = []
    for run in runs:
        part = z[run[0]:run[-1] + 1]
        if len(part) < 4 or abs(sum(_diff(_angle(part[i + 1], part[i + 2]), _angle(part[i], part[i + 1]))
                                    for i in range(len(part) - 2))) < 15.0:
            continue
        on = sum(_on(paint, a, b) for a, b in zip(part, part[1:]))
        if on >= 0.8 * (len(part) - 1):
            out.append(part)
    return out


def _join(line, way, start):
    """Where the painted way `way` (running away from the curve) comes onto the route line: (index in way, segment of the
    line, the points from way[index] to the line).  start: the way runs back towards the start of the line."""
    walked, near = 0.0, None
    for k, p in enumerate(way):
        walked += math.dist(way[k - 1], p) if k else 0.0
        d, i, t, q, h = _project(p, line)
        if (i == 0 and t <= 0.0) or (i == len(line) - 2 and t >= 1.0):
            break                                           # abreast of the first or last point of the line
        along = _angle(way[k - 1], p) if k else None
        if along is None:
            continue
        if start:
            along += 180.0
        if abs(_diff(along, h)) <= 6.0:
            if d <= 0.15 and abs(_diff(along, h)) <= 1.5:    # the very same line: no way over needed
                return k, i, []
            if d <= ON_M:
                near = (k, i)
                break
            if d <= NEAR_M and near is None:
                near = (k, i)
    if near is None:
        return None
    k, i = near                                             # not exactly on it: a short gradual way over
    back, at = 0.0, i + (0 if start else 1)
    step = -1 if start else 1
    while 0 < at < len(line) - 1 and back < BLEND_M:
        back += math.dist(line[at], line[at + step])
        at += step
    if back < 0.6 * BLEND_M:
        return (k, i, []) if _project(way[k], line)[0] <= ON_M else None
    u = lambda a, b: ((b[0] - a[0]) / (math.dist(a, b) or 1.0), (b[1] - a[1]) / (math.dist(a, b) or 1.0))
    p, before = way[k], way[max(0, k - 2)]
    if start:
        piece = _blend(line[at], u(line[at], line[at + 1]), p, u(p, before))
    else:
        piece = _blend(p, u(before, p), line[at], u(line[at - 1], line[at]))[::-1]
    return k, at, piece                                     # piece runs from the point on the line to way[k]


def _splice(line, paint, found, h_in, h_out, floor):
    """(new line, first changed index, last changed index of the old line), or None."""
    points, end, first = found
    li, i, way = first
    back = _straight_on(paint, (li, i, -way), h_in + 180.0, EXT_M)
    ahead = _straight_on(paint, end, h_out, EXT_M)
    middle = len(points) // 2
    before = points[:middle + 1][::-1] + back              # from the middle of the curve back
    after = points[middle:] + ahead                        # from the middle of the curve on
    head = _join(line, before, True)
    tail = _join(line, after, False)
    if head is None:
        return None                                        # the start of the line never moves
    k, i0, lead = head
    start = before[:k + 1][::-1]                            # ... way[k] up to the middle of the curve
    if tail is None:                                       # the end of the line never moves
        return None
    k2, i1, trail = tail
    rest = after[:k2 + 1]
    follow = line[i1 + 1:] if not trail else line[i1:]
    if i1 <= i0:
        return None
    body = start + rest[1:]
    keep = line[:i0 + 1] if not lead else line[:i0]
    trail = trail[::-1]                                    # from way[k2] back onto the line
    stretch = (lead[:-1] if lead else []) + body + (trail[1:] if trail else [])
    new = keep + [p for p in stretch] + follow
    # a point of the line right beside one of the paint would make a step: those go
    if not lead:
        while len(keep) > 1 and math.dist(keep[-1], stretch[0]) < CLEAR_M:
            keep = keep[:-1]
    if not trail:
        while len(follow) > 1 and math.dist(follow[0], stretch[-1]) < CLEAR_M:
            follow = follow[1:]
    new = keep + stretch + follow
    # widened where it is too tight, the joins with the line included
    a, b = len(keep), len(new) - len(follow)
    a, b = max(0, a - 6), min(len(new), b + 6)
    wide = _floor(new[a:b], floor)
    if wide is None:
        return None
    new = new[:a] + wide + new[b:]
    out = [new[0]]
    for p in new[1:]:
        if math.dist(p, out[-1]) > 0.05:
            out.append(p)
    return out, i0, i1


def _yellow_paint(net):
    """(the painted yellow lines: apt.dat, the 3D scenery, else Global Airports; what follow() keeps of them).  Never
    green lamps or the middle of the pavement: they are no yellow line."""
    sources = [getattr(net, a, None) for a in ('paint', 'scenery_paint', 'stand_paint')]
    stamp = tuple((id(s), len(getattr(s, 'lines', ()) or ())) for s in sources)
    kept = net.__dict__.get('_yellow')
    if kept is None or kept[0] != stamp:
        kept = net.__dict__['_yellow'] = (stamp, [list(c) for s in sources for c in getattr(s, 'lines', None) or () if len(c) > 1], [])
    return kept[1], kept[2]


def apply(net, path, line, wheelbase):
    """The finished route line over the taxiway pieces `path`, with the painted curves in its bends."""
    chains, kept = _yellow_paint(net)
    pieces = [net.trav(*p) for p in path]
    corners = [tuple(pieces[0][:2])] + [tuple(t[2:4]) for t in pieces]
    drivable = lambda points: path_physical_screen(SmoothPath(list(points), None), wheelbase, DELTA_CAP_DEG)[0]
    return follow(corners, chains, line, wheelbase, s_bend_fits(net, corners, wheelbase).safe, _at_own_stand(net),
                  kept, drivable)


def _with_ends(line, i0, i1):
    """line[i0:i1 + 1] with END_M of the line before and behind it."""
    a, walked = i0, 0.0
    while a > 0 and walked < END_M:
        walked += math.dist(line[a - 1], line[a])
        a -= 1
    b, walked = i1, 0.0
    while b < len(line) - 1 and walked < END_M:
        walked += math.dist(line[b], line[b + 1])
        b += 1
    return line[a:b + 1]


def follow(corners, chains, line, wheelbase, safe=None, at_stand=None, cache=None, drivable=None):
    """The route line `line` with the painted curve in every bend of the network points `corners` that has one.
    safe(new stretch, old stretch): may it replace it.  at_stand(line, i, j): is that at the route's own stand."""
    line = [tuple(p) for p in line]
    if len(corners) < 3 or len(line) < 3 or not chains:
        return line
    paint = None
    for first, last, turn in bends(corners):
        breathe()
        if abs(turn) > 160.0 or first < 1 or last + 1 >= len(corners):
            continue
        h_in = _angle(corners[first - 1], corners[first])
        a, b = first - 1, last + 1
        while a >= 1 and abs(_diff(_angle(corners[a - 1], corners[a]), h_in)) <= LEG_DEG:
            a -= 1
        leg = _angle(corners[last], corners[last + 1])
        while b + 1 < len(corners) and abs(_diff(_angle(corners[b], corners[b + 1]), leg)) <= LEG_DEG:
            b += 1
        legs_in = list(zip(corners[a:first], corners[a + 1:first + 1]))
        legs_out = list(zip(corners[last:b], corners[last + 1:b + 1]))
        every = list(zip(corners[a:b], corners[a + 1:b + 1]))
        h_out = _angle(corners[last], corners[b])
        corner = corners[(first + last) // 2]
        if paint is None:
            if not cache or cache[0] is not chains:
                paint = _Paint(chains, (-1e9, 1e9, -1e9, 1e9))
                if cache is not None:
                    cache[:] = [chains, paint]
            else:
                paint = cache[1]
        options = []
        for found in _curves(paint, corner, legs_in, legs_out, every, h_in, h_out):
            if abs(_diff(_angle(found[0][-2], found[0][-1]), h_out)) > ASKEW_DEG:
                continue                                    # no one painted curve from leg to leg: it ends askew
            made = _splice(line, paint, found, h_in, h_out, radius_floor(wheelbase))
            if made:
                new, i0, i1 = made
                moved = new[i0:len(new) - (len(line) - 1 - i1)]
                end = found[0][-1]
                options.append((round(_off(end, legs_out)), _length(found[0]), new, i0, i1, moved, found[0]))
        for _aside, _len, new, i0, i1, moved, curve in sorted(options, key=lambda o: (o[0], o[1])):
            old = line[i0:i1 + 1]
            if len(moved) < 2 or max(_project(p, old)[0] for p in moved[::2]) <= SAME_M:
                break                                       # it follows this curve already
            # with the metres before and behind it: no kink, and nowhere tighter than the aircraft turns or than now
            was = _with_ends(line, i0, i1)
            now = _with_ends(new, i0, len(new) - (len(line) - i1))
            if sharpest(now) > max(KINK_DEG, sharpest(was) + 1.0):
                continue
            if too_tight(now, was, radius_floor(wheelbase)):
                continue
            gain, more = off_paint(paint, was) - off_paint(paint, now), total_turn(now) - total_turn(was)
            if gain < -1 or more > 15.0 or (more > 4.0 and (gain < GAIN_M or max(_project(p, line)[0] for p in moved[::2]) < 1.0)):
                continue                                    # more beside the yellow line, or a wiggle for little
            if more > 8.0 and any(_project(p, new)[0] > 1.0 for p in curve):
                continue                                    # turns more, and not for a whole painted curve
            if any(_project(p, now)[0] > 1.0 for bend in bends_on_paint(paint, was) for p in bend):
                continue                                    # a yellow curve the line follows stays followed
            if drivable is not None and drivable(line) and not drivable(new):
                continue
            if math.dist(new[0], line[0]) > 0.01 or math.dist(new[-1], line[-1]) > 0.01 or min(
                    math.dist(p, line[0]) for p in moved) < START_M and max(_project(p, old)[0] for p in moved
                                                                           if math.dist(p, line[0]) < START_M) > SAME_M:
                continue                                    # the start at the nose wheel and the end stay
            if at_stand is not None and (at_stand(line, i0, i0) or at_stand(line, i1, i1)):
                continue
            if safe is not None and not safe(moved, old):
                continue
            line = new
            break
    return line

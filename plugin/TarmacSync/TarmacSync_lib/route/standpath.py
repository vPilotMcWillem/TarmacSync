# -*- coding: utf-8 -*-
"""From the taxiway over the painted yellow lines onto the stand.

Only real painted lines are followed (the airport's own, the 3D scenery's, and where the scenery has none, those of
X-Plane's Global Airports).  A line that stops may only go straight on, in its own direction, over a short gap.  The way
ends on the stand's own axis (position and heading from the airport data) and goes straight the last metres.  It is only
used when it passes every check: drivable bends, no kink, on the pavement, clear of every runway, arriving in the
stand's direction.  Otherwise: None, and the caller does what it did before.  No X-Plane calls."""
import heapq
import math

from .breathe import breathe
from .config import (DELTA_CAP_DEG, STAND_PATH_ALIGN_DEG, STAND_PATH_FINAL_M, STAND_PATH_GAP_M, STAND_PATH_OFF_PAVEMENT_M,
                     STAND_PATH_SEARCH_M)
from .painted import KINK_MAX_DEG, sharpest
from .paintfollow import _Paint

STEP, JOIN = 2.0, 2.2
STEP_TURN_DEG = 25.0         # from one painted step to the next: never around a sharp corner
JOIN_DEG = 15.0              # from one painted line onto another: only where they run together
GAP_DEG = 20.0               # ... and across a gap: the next line runs the way this one did
AXIS_BESIDE_M = 2.5          # on the stand's axis: this close beside it
RUNWAY_CLEAR_M = 6.0
REACH_M = 450.0              # only painted lines this close to the stand are looked at
GATE_LINE_MAX_M = 205.0


def _bearing(a, b):
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))


def _turn(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)


def painted_chains(net):
    out = []
    for name in ("paint", "scenery_lines", "stand_paint"):
        out += list(getattr(getattr(net, name, None), "lines", None) or [])
    return out


def _steps(paint, state):
    """Where the paint goes on from here, in driving direction: [(next state, cost)]."""
    li, i, way = state
    line = paint.lines[li]
    here, heading = line[i], paint.heading(li, i, way)
    out = []
    j = i + way
    if 0 <= j < len(line):
        onward = paint.heading(li, j, way)
        if onward is not None and _turn(onward, heading) <= STEP_TURN_DEG:
            out.append(((li, j, way), math.dist(here, line[j])))
    for d, other, k in paint.near(here, JOIN):                        # another line that runs on together with this one
        if other == li:
            continue
        for w in (1, -1):
            h = paint.heading(other, k, w)
            if h is not None and 0 <= k + w < len(paint.lines[other]) and _turn(h, heading) <= JOIN_DEG:
                out.append(((other, k, w), d + 0.5))
    if not 0 <= j < len(line):                                        # the line stops: straight on over a short gap
        rad = math.radians(heading)
        reach = JOIN
        while reach <= STAND_PATH_GAP_M:
            q = (here[0] + math.sin(rad) * reach, here[1] + math.cos(rad) * reach)
            hit = False
            for d, other, k in paint.near(q, JOIN):
                if other == li:
                    continue
                for w in (1, -1):
                    h = paint.heading(other, k, w)
                    if h is not None and 0 <= k + w < len(paint.lines[other]) and _turn(h, heading) <= GAP_DEG:
                        out.append(((other, k, w), 2.0 * math.dist(here, paint.lines[other][k])))
                        hit = True
            if hit:
                break
            reach += 1.0
    return out


def search(paint, line, stand_xy, heading):
    """(distance along the route where the paint is taken up, [painted points], metres straight to the stand) or None."""
    h = math.radians(heading)
    ux, uy = math.sin(h), math.cos(h)
    begin = max(0.0, line.s[-1] - STAND_PATH_SEARCH_M)
    heap, best, back = [], {}, {}
    s = begin
    while s <= line.s[-1]:
        p, hd = line.point_at(s), line.at(s)[0]
        for d, li, i in paint.near(p, JOIN):
            for way in (1, -1):
                got = paint.heading(li, i, way)
                if got is not None and 0 <= i + way < len(paint.lines[li]) and _turn(got, hd) <= 20.0:
                    state, cost = (li, i, way), (s - begin) + 3.0 * d
                    if cost < best.get(state, 1e18):
                        best[state], back[state] = cost, ("start", s)
                        heapq.heappush(heap, (cost, state))
        s += STEP
    winner = None
    while heap:
        breathe()
        cost, state = heapq.heappop(heap)
        if cost > best.get(state, 1e18):
            continue
        if winner is not None and cost >= winner[0]:
            break
        li, i, way = state
        p = paint.lines[li][i]
        arriving = paint.heading(li, i, way)
        along = (stand_xy[0] - p[0]) * ux + (stand_xy[1] - p[1]) * uy      # metres still to go along the stand axis
        beside = abs((p[0] - stand_xy[0]) * uy - (p[1] - stand_xy[1]) * ux)
        if -1.0 <= along <= STAND_PATH_FINAL_M and beside <= AXIS_BESIDE_M and _turn(arriving, heading) <= STAND_PATH_ALIGN_DEG:
            total = cost + 3.0 * max(along, 0.0) + 5.0 * beside           # follow the paint as far as it goes
            if winner is None or total < winner[0]:
                winner = (total, state, max(along, 0.0))
        for nxt, length in _steps(paint, state):
            c = cost + length
            if c < best.get(nxt, 1e18) and c < STAND_PATH_SEARCH_M + 2.0 * REACH_M:
                best[nxt], back[nxt] = c, state
                heapq.heappush(heap, (c, nxt))
    if winner is None:
        return None
    state, points = winner[1], []
    while state[0] != "start":
        points.append(paint.lines[state[0]][state[1]])
        state = back[state]
    return state[1], points[::-1], winner[2]


def gate_line_m(net, stand):
    """How far back from the stand the painted gate line reaches along the stand's axis (0.0 = no gate line).  It may
    begin up to STAND_PATH_FINAL_M before the stand and have gaps up to STAND_PATH_GAP_M."""
    px, py = net.proj(stand[0], stand[1])
    heading = float(stand[2]) % 360.0
    h = math.radians(heading)
    ux, uy = math.sin(h), math.cos(h)
    spans = []
    for chain in painted_chains(net):
        if not chain or all(abs(p[0] - px) > REACH_M or abs(p[1] - py) > REACH_M for p in chain[::8] + chain[-1:]):
            continue
        for a, b in zip(chain, chain[1:]):
            breathe()
            if math.dist(a, b) < 0.2:
                continue
            off = _turn(_bearing(a, b), heading)
            if min(off, 180.0 - off) > STAND_PATH_ALIGN_DEG:
                continue
            ends = []
            for q in (a, b):
                if abs((q[0] - px) * uy - (q[1] - py) * ux) > AXIS_BESIDE_M:
                    break
                ends.append((px - q[0]) * ux + (py - q[1]) * uy)          # metres back from the stand
            if len(ends) == 2 and max(ends) > -1.0:
                spans.append((min(ends), max(ends)))
    reach, allowed = 0.0, STAND_PATH_FINAL_M
    for near, far in sorted(spans):
        if near > reach + allowed:
            break
        if far > reach:
            reach, allowed = far, STAND_PATH_GAP_M
    return min(reach, GATE_LINE_MAX_M)


def _smooth(points, passes=3):
    """Take out the small steps where two painted lines were joined; the ends stay where they are."""
    for _ in range(passes):
        points = [points[0]] + [((a[0] + 2 * b[0] + c[0]) / 4.0, (a[1] + 2 * b[1] + c[1]) / 4.0)
                                for a, b, c in zip(points, points[1:], points[2:])] + [points[-1]]
    return points


def find(net, line, stand, wheelbase):
    """(the route line continued over the paint to the stand, text) or (None, why not)."""
    from .centerline import SmoothPath
    from .speed import path_physical_screen
    px, py = net.proj(stand[0], stand[1])
    heading = float(stand[2]) % 360.0
    chains = painted_chains(net)
    if not chains or line is None or len(line.p) < 2:
        return None, "no painted lines"
    near = [c for c in chains if c and any(abs(p[0] - px) <= REACH_M and abs(p[1] - py) <= REACH_M for p in c[::8] + c[-1:])]
    got = search(_Paint(near, (px - REACH_M, px + REACH_M, py - REACH_M, py + REACH_M)), line, (px, py), heading)
    if got is None:
        return None, "no painted way onto the stand"
    attach, painted, straight = got
    h = math.radians(heading)
    ux, uy = math.sin(h), math.cos(h)
    # the last piece: straight onto the stand along its axis, starting where the paint ends
    entry = painted[-1]
    lead = max(straight, 1.0)
    n = max(1, int(lead // 3.0))
    tail = [(px - ux * lead * (1 - k / float(n)), py - uy * lead * (1 - k / float(n))) for k in range(1, n + 1)]
    while len(tail) > 1 and math.dist(entry, tail[0]) < 1.0:
        tail = tail[1:]
    head = [q for q, s in zip(line.p, line.s) if s < attach - 4.0]
    joined = head + [line.point_at(max(0.0, attach - 3.0))] + painted[1:] + tail
    start = max(0, len(head) - 2)
    new_part = head[start:] + _smooth(joined[len(head):])
    whole = head[:start] + new_part
    piece = SmoothPath(list(new_part), None)
    if sharpest(new_part) > KINK_MAX_DEG + 5.0:
        return None, "painted way has a kink"
    ok, why = path_physical_screen(piece, wheelbase, DELTA_CAP_DEG)
    if not ok:
        return None, "painted way cannot be driven: %s" % why
    if any(net.runway_at(q[0], q[1], None, RUNWAY_CLEAR_M) is not None for q in painted):
        return None, "painted way touches a runway"
    pavement = getattr(net, "pavement", None)
    if pavement is not None and getattr(pavement, "polys", None) and pavement.off_pavement_m(piece) > STAND_PATH_OFF_PAVEMENT_M:
        return None, "painted way leaves the pavement"
    end = whole[-1]
    before = next((q for q in reversed(whole[:-1]) if math.dist(q, end) >= 6.0), whole[0])
    if _turn(_bearing(before, end), heading) > STAND_PATH_ALIGN_DEG or math.dist(end, (px, py)) > 0.5:
        return None, "painted way does not arrive in the stand's direction"
    length = sum(math.dist(a, b) for a, b in zip(painted, painted[1:]))
    return SmoothPath(whole, None), "painted yellow line onto the stand: %.0f m of paint, last %.0f m straight on the stand axis" % (
        length, straight)

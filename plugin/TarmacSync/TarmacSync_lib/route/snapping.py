# -*- coding: utf-8 -*-
"""Where on the ACTIVE route line are we?  A small Viterbi filter over the last positions.

It only ever answers with a place on the line it is given: it never picks another route.  The answer carries the real
distance beside the line, so the caller still sees that the aircraft has left the route.  Pure geometry, no X-Plane."""
import math

REACH_M = 20.0            # pieces of the line farther away than this are no candidates
MAX_CANDIDATES = 6
SIGMA_M, SIGMA_PROGRESS_M, SIGMA_HEADING_DEG = 4.0, 3.0, 45.0
JUMP_RESET_M = 30.0       # moved farther than this in one step: the history says nothing any more


def candidates(line, x, y, heading, first=0, last=None):
    """[(emission cost, segment, cte right, distance along the line)]: the local best places, nearest first."""
    last = len(line.p) - 1 if last is None else min(last, len(line.p) - 1)
    found = []
    for i in range(max(0, first), last):
        (ax, ay), (bx, by) = line.p[i], line.p[i + 1]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        if length < 1e-4:
            continue
        t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (length * length)))
        d = math.hypot(x - (ax + t * dx), y - (ay + t * dy))
        if d > REACH_M:
            continue
        off = 0.0
        if heading is not None:
            off = abs((math.degrees(math.atan2(dx, dy)) - heading + 180.0) % 360.0 - 180.0)
        cost = 0.5 * (d / SIGMA_M) ** 2 + 0.5 * (max(0.0, off - SIGMA_HEADING_DEG) / SIGMA_HEADING_DEG) ** 2
        cte = ((x - ax) * dy - (y - ay) * dx) / length
        found.append((cost, i, cte, line.s[i] + t * length))
    found.sort()
    kept = []
    for c in found:                                    # one candidate per place, not one per tiny segment
        if all(abs(c[3] - k[3]) > 12.0 for k in kept):
            kept.append(c)
        if len(kept) == MAX_CANDIDATES:
            break
    return kept


class RouteSnapper:
    def __init__(self):
        self.reset()

    def reset(self):
        self.line, self.at, self.states = None, None, []

    def locate(self, line, x, y, heading, first=0, last=None):
        """(segment, cte, distance along the line) like SmoothPath.locate, or None when nothing is within REACH_M."""
        found = candidates(line, x, y, heading, first, last)
        moved = None if self.at is None else math.hypot(x - self.at[0], y - self.at[1])
        if line is not self.line or moved is None or moved > JUMP_RESET_M:
            self.states = []
        if not found:
            self.reset()
            return None
        scored = []
        for cost, i, cte, s in found:
            if self.states:
                # progress along the line must fit the distance really moved; going back costs the same again
                prev = min(old + abs(abs(s - old_s) - moved) / SIGMA_PROGRESS_M
                           + max(0.0, old_s - s - 1.0) / SIGMA_PROGRESS_M for old, old_s in self.states)
            else:
                prev = 0.0
            scored.append((prev + cost, i, cte, s))
        base = min(c[0] for c in scored)
        self.states = [(c[0] - base, c[3]) for c in scored]
        self.line, self.at = line, (x, y)
        _total, i, cte, s = min(scored)
        return i, cte, s


def main_gear_path(points, wheelbase):
    """Where the middle of the main gear rolls when the nose wheel follows the points exactly (it cuts inside bends)."""
    if len(points) < 2 or wheelbase <= 0.0:
        return []
    (ax, ay), (bx, by) = points[0], points[1]
    length = math.hypot(bx - ax, by - ay) or 1.0
    rx, ry = ax - (bx - ax) / length * wheelbase, ay - (by - ay) / length * wheelbase
    out = [(rx, ry)]
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        steps = max(1, int(math.ceil(math.hypot(bx - ax, by - ay))))
        for k in range(1, steps + 1):
            nx, ny = ax + (bx - ax) * k / steps, ay + (by - ay) * k / steps
            d = math.hypot(nx - rx, ny - ry)
            if d > 1e-6:
                rx, ry = nx - (nx - rx) / d * wheelbase, ny - (ny - ry) / d * wheelbase
                out.append((rx, ry))
    return out

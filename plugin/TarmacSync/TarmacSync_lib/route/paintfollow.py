# -*- coding: utf-8 -*-
"""Where the route line leaves the paint at a bend, follow the painted curve that joins the SAME two stretches.

Route Authority stays: the route decides where to go.  The piece searched starts and ends on the route line itself,
where that line already lies on the paint.  Between them only connected, tangent paint is followed, close to the line,
turning the same way.  Nothing found, or not drivable: the line stays as it was.  No X-Plane calls."""
import math

from .breathe import breathe
from .painted import _angle, _diff

STEP = 2.0              # sampling of line and paint
BAD_M = 1.0             # farther from the paint than this (measurement noise): the line has left it
CORNER_DEG = 20.0       # a sudden change of direction of the line is no painted curve either
ON_M, ON_DEG = 1.5, 8.0  # an anchor: this close to paint that points the same way
EXTRA_M = 60.0          # the anchors lie up to this much further out: a painted curve starts before the line departs
MERGE_M = 40.0
CORRIDOR_M = 35.0       # the paint followed never gets farther from the old line than this
JOIN_M, JOIN_DEG = 1.2, 10.0    # from one painted line onto another: this close and tangent
VERTEX_KINK_DEG = 15.0
TURN_MATCH_DEG = 15.0   # the painted piece ends in the same direction as the route
SWING_MAX_DEG = 12.0    # the piece may not swing the other way more than this
BLEND_M = 8.0
MAX_SEARCHES, BUDGET_S = 120, 4.0    # per deviating place and for the whole line: planning never hangs on this
CELL = 5.0


def _resample(points, step=STEP):
    out = [points[0]]
    for a, b in zip(points, points[1:]):
        length = math.dist(a, b)
        n = max(1, int(math.ceil(length / step)))
        for k in range(1, n + 1):
            q = (a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)
            if math.dist(q, out[-1]) > 0.05:
                out.append(q)
    return out


class _Paint:
    def __init__(self, chains, box):
        x0, x1, y0, y1 = box
        self.lines, self.grid = [], {}
        for c in chains:
            breathe(4)
            if len(c) < 2:
                continue
            if max(p[0] for p in c) < x0 or min(p[0] for p in c) > x1 or max(p[1] for p in c) < y0 or min(p[1] for p in c) > y1:
                continue
            d = _resample(list(c))
            li = len(self.lines)
            self.lines.append(d)
            for i, p in enumerate(d):
                self.grid.setdefault((int(p[0] // CELL), int(p[1] // CELL)), []).append((li, i))

    def near(self, p, radius):
        cx, cy, k = int(p[0] // CELL), int(p[1] // CELL), int(radius // CELL) + 1
        for ix in range(cx - k, cx + k + 1):
            for iy in range(cy - k, cy + k + 1):
                for li, i in self.grid.get((ix, iy), ()):
                    d = math.dist(self.lines[li][i], p)
                    if d <= radius:
                        yield d, li, i

    def heading(self, li, i, way):
        c = self.lines[li]
        j = i + way
        if 0 <= j < len(c):
            return _angle(c[i], c[j])
        return _angle(c[i - way], c[i]) if 0 <= i - way < len(c) else None

    def distance(self, p, heading, tolerance):
        best = None
        for d, li, i in self.near(p, BAD_M + 2.0):
            h = self.heading(li, i, 1)
            if h is None:
                continue
            off = abs(_diff(h, heading))
            if min(off, 180.0 - off) <= tolerance and (best is None or d < best):
                best = d
        return best

    def states(self, p, heading):
        for d, li, i in self.near(p, ON_M):
            for way in (1, -1):
                h = self.heading(li, i, way)
                if h is not None and 0 <= i + way < len(self.lines[li]) and abs(_diff(h, heading)) <= ON_DEG:
                    yield d, (li, i, way)

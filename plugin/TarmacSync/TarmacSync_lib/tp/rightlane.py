# -*- coding: utf-8 -*-
"""Two taxiways side by side: the RIGHT one in the driving direction is the default.

A piece of taxiway is a "left lane" when another taxiway runs beside it, the same way, on its right.  Driven the other
way round that other one is the left lane.  Geometry of the airport data only.  No X-Plane calls."""
import math

from .config import RIGHT_LANE_ANGLE_DEG, RIGHT_LANE_MAX_M, RIGHT_LANE_MIN_M

CELL_M = 250.0


def left_lanes(net):
    """{(edge index, forward): name of the taxiway that runs to its right}; worked out once per airport."""
    cache = getattr(net, "_left_lanes", None)
    if cache is not None:
        return cache
    pieces, grid = [], {}
    for i, e in enumerate(net.edges):
        name = (e[4] or "").strip()
        if e[3] or not name or e[9] < 1.0:
            continue
        ax, ay, bx, by = e[5], e[6], e[7], e[8]
        pieces.append((i, name, ax, ay, bx, by, e[9]))
        for cx in range(int((min(ax, bx) - RIGHT_LANE_MAX_M) // CELL_M), int((max(ax, bx) + RIGHT_LANE_MAX_M) // CELL_M) + 1):
            for cy in range(int((min(ay, by) - RIGHT_LANE_MAX_M) // CELL_M), int((max(ay, by) + RIGHT_LANE_MAX_M) // CELL_M) + 1):
                grid.setdefault((cx, cy), []).append(len(pieces) - 1)
    out = {}
    for i, name, ax, ay, bx, by, length in pieces:
        mx, my = (ax + bx) / 2.0, (ay + by) / 2.0
        near = grid.get((int(mx // CELL_M), int(my // CELL_M)), ())
        for forward in (True, False):
            sx, sy, ex, ey = (ax, ay, bx, by) if forward else (bx, by, ax, ay)
            ux, uy = (ex - sx) / length, (ey - sy) / length
            for k in near:
                _j, other, cx, cy, dx, dy, olen = pieces[k]
                if other == name:
                    continue
                vx, vy = (dx - cx) / olen, (dy - cy) / olen
                if abs(ux * vx + uy * vy) < math.cos(math.radians(RIGHT_LANE_ANGLE_DEG)):
                    continue
                t = max(0.0, min(olen, (mx - cx) * vx + (my - cy) * vy))
                qx, qy = cx + vx * t - mx, cy + vy * t - my
                if abs(qx * ux + qy * uy) > 15.0:
                    continue                              # not beside us, only ahead or behind
                side = qx * uy - qy * ux                  # + = to the right of the driving direction
                if RIGHT_LANE_MIN_M <= side <= RIGHT_LANE_MAX_M:
                    out[(i, forward)] = other
                    break
    net._left_lanes = out
    return out


def penalty_metres(net, path):
    """Metres of the path that are driven on a left lane."""
    lanes = left_lanes(net)
    return sum(net.trav(*tr)[4] for tr in path or () if tuple(tr) in lanes)

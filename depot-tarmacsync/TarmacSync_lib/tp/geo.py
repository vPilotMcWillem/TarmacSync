# -*- coding: utf-8 -*-
"""Plain geometry that every part shares.  No X-Plane calls."""
import math


def point_segment(px, py, ax, ay, bx, by):
    """Distance from the point to the piece of line a-b."""
    dx, dy = bx - ax, by - ay
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 <= 0.0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length2))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)

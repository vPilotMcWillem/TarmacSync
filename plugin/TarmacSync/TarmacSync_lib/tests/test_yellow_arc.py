"""A bend of the route follows the yellow curve painted from one taxiway onto the next; without one, nothing changes."""
import math
import os
import sys
from types import SimpleNamespace

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))

from TarmacSync.TarmacSync_lib.route import centerline, painted, yellowarc  # noqa: E402

# LOWW, stand 31 to runway 29 (metres): the taxi network of M and A2, and the paint of Global Airports
CORNERS = [(444.0, -541.1), (617.1, -627.1), (785.4, -708.4), (1011.4, -818.1), (990.1, -861.7), (966.8, -895.1),
           (929.6, -969.0), (894.6, -994.4)]
M = [(1060.5, -842.4), (1048.5, -836.4), (978.6, -802.4), (961.9, -794.3), (900.9, -764.5), (825.3, -727.8), (444.0, -541.6)]
CURVE = [(930.1, -966.4), (935.4, -955.5), (940.9, -944.4), (947.2, -931.6), (953.4, -918.8), (958.9, -907.7),
         (963.9, -897.6), (968.7, -887.6), (973.8, -876.8), (977.3, -869.5), (982.6, -858.6), (986.0, -849.4),
         (987.3, -839.7), (986.0, -827.1), (980.7, -813.9), (973.2, -803.8), (966.1, -797.3), (961.9, -794.3)]


def smooth(points, n=8):
    """The curve as the simulator draws it: flowing through these points (Catmull-Rom)."""
    p, out = [points[0]] + points + [points[-1]], []
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
        for k in range(n):
            t = k / n
            out.append(tuple(0.5 * (2 * b[i] + (c[i] - a[i]) * t + (2 * a[i] - 5 * b[i] + 4 * c[i] - d[i]) * t * t
                                    + (3 * b[i] - a[i] - 3 * c[i] + d[i]) * t ** 3) for i in (0, 1)))
    return out + [points[-1]]


CURVE = smooth(CURVE)


def net_of(chains):
    def trav(i, _forward):
        a, b = CORNERS[i], CORNERS[i + 1]
        return (*a, *b, math.dist(a, b), 0, 0, 0, "A2", False)
    paint = SimpleNamespace(lines=[list(c) for c in chains], edge_geometry=lambda t: None)
    return SimpleNamespace(trav=trav, paint=paint, lights=None, scenery_lines=None, pavement=None)


PATH = [(i, True) for i in range(len(CORNERS) - 1)]


def followed(net, monkeypatch):
    """The route line, then the painted curves in it: as the route planner does."""
    monkeypatch.setattr(yellowarc, "_at_own_stand", lambda n: lambda line, first, last: False)
    line, _count = centerline.green_centerline_path(net, PATH, 16.5)
    return yellowarc.apply(net, PATH, [tuple(p) for p in line.p], 16.5)


def drawn(chains, monkeypatch):
    return followed(net_of(chains), monkeypatch)


def distance(p, line):
    out = []
    for a, b in zip(line, line[1:]):
        d = (b[0] - a[0], b[1] - a[1])
        t = max(0.0, min(1.0, ((p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1]) / (d[0] ** 2 + d[1] ** 2 or 1.0)))
        out.append(math.hypot(a[0] + d[0] * t - p[0], a[1] + d[1] * t - p[1]))
    return min(out)


def test_the_bend_follows_the_painted_curve(monkeypatch):
    line = drawn([M, CURVE], monkeypatch)
    assert max(distance(p, line) for p in CURVE) <= 0.6
    assert painted.sharpest(line) <= 12.0


def test_the_start_and_the_end_stay(monkeypatch):
    line, without = drawn([M, CURVE], monkeypatch), drawn([M], monkeypatch)
    assert math.dist(line[0], without[0]) < 0.05 and math.dist(line[-1], without[-1]) <= 3.0


def test_without_a_painted_curve_nothing_changes(monkeypatch):
    chains = [M, CURVE[:64]]                              # the straight of A2 alone, no curve from M
    line, _count = centerline.green_centerline_path(net_of(chains), PATH, 16.5)
    assert drawn(chains, monkeypatch) == [tuple(p) for p in line.p]


def test_a_curve_to_a_line_far_from_the_next_taxiway_is_not_taken(monkeypatch):
    aside = [(x - 30.0 if y < -835.0 else x - 30.0 * max(0.0, (-797.0 - y) / 38.0), y) for x, y in CURVE]
    line = drawn([M, aside], monkeypatch)
    assert distance((948.5, -932.0), line) <= 2.0


def test_a_curve_too_tight_for_the_aircraft_is_widened_only_as_far_as_needed():
    arc = [(10.0 * math.sin(math.radians(a)), 10.0 - 10.0 * math.cos(math.radians(a))) for a in range(0, 91, 6)]
    way = [(-60.0, 0.0)] + arc + [(10.0, 70.0)]
    wide = yellowarc._floor(way, yellowarc.radius_floor(16.5))
    assert wide[0] == way[0] and wide[-1] == way[-1]
    turns = [abs(painted._diff(painted._angle(wide[i], wide[i + 3]), painted._angle(wide[i - 3], wide[i])))
             for i in range(3, len(wide) - 3)]
    assert max(turns) <= math.degrees(6.0 / yellowarc.radius_floor(16.5)) + 0.6
    assert max(distance(p, way) for p in wide) <= 9.0

"""What the check of the yellow curves found: never too tight, a followed curve stays, small gaps, lamps, safety."""
import math
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_yellow_arc import CURVE, M, PATH, distance, drawn, followed, net_of    # noqa: E402

from TarmacSync.TarmacSync_lib.route import centerline, painted, routeline, yellowarc   # noqa: E402


def radius(points):
    """The tightest radius over two 6 m chords back to back, every 0.5 m: whatever the spacing of the points."""
    z = routeline.resample(points, 0.5)
    turns = [abs(painted._diff(painted._angle(z[i], z[i + 12]), painted._angle(z[i - 12], z[i]))) for i in range(12, len(z) - 12)]
    return 6.0 / math.radians(max(turns))


def test_the_radius_holds_for_points_close_together():
    arc = [(23.0 * math.sin(a / 23.0), 23.0 - 23.0 * math.cos(a / 23.0)) for a in (1.2 * i for i in range(31))]
    end, h = arc[-1], 36.0 / 23.0
    way = [(-1.2 * i, 0.0) for i in range(60, 0, -1)] + arc + [(end[0] + 1.2 * i * math.cos(h), end[1] + 1.2 * i * math.sin(h))
                                                               for i in range(1, 60)]
    floor = yellowarc.radius_floor(26.0)
    wide = yellowarc._floor(way, floor)
    assert wide is None or radius(wide) >= floor - 0.5


def test_a_painted_curve_the_line_already_follows_is_kept():
    def arc(r, n=40):                                    # from heading east to heading north, corner at (0, 0)
        return [(-r + r * math.sin(math.radians(a)), r - r * math.cos(math.radians(a))) for a in (90.0 * i / n for i in range(n + 1))]
    west, north = [(-250.0 + 2 * i, 0.0) for i in range(126)], [(0.0, 2.0 * i) for i in range(126)]
    line = [p for p in west if p[0] < -80.0] + arc(80.0) + [p for p in north if p[1] > 80.0]
    out = yellowarc.follow([(-250.0, 0.0), (0.0, 0.0), (0.0, 250.0)], [west, north, arc(80.0), arc(35.0)], line, 16.5)
    assert max(distance(p, out) for p in arc(80.0)) <= 0.5


def test_a_small_gap_in_the_paint_behind_the_curve_is_bridged(monkeypatch):
    k = next(i for i, p in enumerate(CURVE) if p[1] > -866.0)
    line = drawn([M, CURVE[:k], CURVE[k + 1:]], monkeypatch)          # about 3 m of paint missing
    assert max(distance(p, line) for p in CURVE) <= 1.0


def test_green_lamps_alone_are_no_yellow_curve(monkeypatch):
    net = net_of([M, CURVE[:40]])
    net.lights = SimpleNamespace(lines=[list(CURVE)], edge_geometry=lambda t: None)
    line, _count = centerline.green_centerline_path(net, PATH, 16.5)
    assert followed(net, monkeypatch) == [tuple(p) for p in line.p]


def test_not_a_metre_more_in_a_runway_zone_or_beside_the_pavement():
    net = SimpleNamespace(runway_at=lambda x, y, *a: "09" if y > 5.0 and 10.0 <= x <= 90.0 else None)
    safe = routeline.s_bend_fits(net, [(0.0, 0.0), (100.0, 0.0)], 16.5).safe
    old = [(0.0, 0.0), (100.0, 0.0)]
    assert not safe([(0.0, 0.0), (10.0, 0.0), (50.0, 5.02), (51.0, 5.02), (90.0, 0.0), (100.0, 0.0)], old)
    assert safe(old, old)


def quarter(r, n=60):                                    # from heading east to heading north, corner at (0, 0)
    return [(-r + r * math.sin(math.radians(a)), r - r * math.cos(math.radians(a))) for a in (90.0 * i / n for i in range(n + 1))]


def test_no_hop_onto_a_crossing_line_to_make_a_curve():
    west = [(-200.0 + 2 * i, 0.0) for i in range(91)]                        # ... to 20 m before the corner
    east = [(-200.0 + 2 * i, 0.0) for i in range(201)]
    half = [(p[0], p[1]) for p in quarter(80.0, 200) if p[0] <= -80.0 + 80.0 * math.sin(math.radians(65.0)) + 0.01]
    x, y = half[-1]
    slant = [(x + 0.4226 * i, y + 0.9063 * i) for i in range(0, 120)]        # on at 25 degrees from north, across the north leg
    north = [(0.0, -200.0 + 2 * i) for i in range(301)]
    line = [p for p in west if p[0] < -30.0] + quarter(30.0) + [p for p in north if p[1] > 30.0]
    out = yellowarc.follow([(-200.0, 0.0), (0.0, 0.0), (0.0, 400.0)], [east, half + slant[1:], north], line, 16.5)
    assert out == line


def test_more_turning_only_for_a_whole_painted_curve(monkeypatch):
    def path(bulge):
        return ([(-200.0 + i, -bulge * math.sin(math.pi * (i - 10) / 120.0) ** 2 if 10 <= i <= 130 else 0.0)
                 for i in range(170)] + quarter(30.0) + [(0.0, 31.0 + i) for i in range(170)])
    line, new = path(0.0), path(2.0)
    corners, chains = [(-200.0, 0.0), (0.0, 0.0), (0.0, 200.0)], [new]
    monkeypatch.setattr(yellowarc, "_splice", lambda *a: (new, 5, len(line) - 6))

    def found(curve):
        monkeypatch.setattr(yellowarc, "_curves", lambda *a: [(curve, None, None)])
        return yellowarc.follow(corners, chains, line, 16.5)
    assert found([(x, y - 3.0) for x, y in quarter(30.0)]) == line           # its own curve is not followed
    assert found(quarter(30.0)) == new

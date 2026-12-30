"""Standing on a painted taxi line beside the taxiway of the route: the line follows the paint until it meets the route."""
import inspect
import math
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))

from TarmacSync.TarmacSync_lib import crosscheck, ownroute                    # noqa: E402
from TarmacSync.TarmacSync_lib.route.airport import LightLines                  # noqa: E402
from TarmacSync.TarmacSync_lib.route.geo import point_segment                # noqa: E402

# taxiway A runs north, turns east at y = 600 to the holding point; a painted lane lies 27 m east of its first part
AT = {1: (0.0, -200.0), 2: (0.0, 200.0), 3: (0.0, 600.0), 4: (400.0, 600.0), 5: (900.0, 600.0), 8: (-300.0, 1200.0), 9: (900.0, 1200.0)}
PATH = [(1, True), (2, True), (3, True), (4, True)]
LANE = 27.0


def field(paint):
    ll = lambda x, y: (52.0 + y / 111194.9, 4.0 + x / 68459.0)
    edges = [(a, a + 1, False, "taxiway_C", "A") for a in (1, 2, 3, 4)] + [(8, 9, False, "runway", "09/27")]
    net = ownroute.Net("TEST", {n: ll(*p) for n, p in AT.items()}, edges, [(45.0, ll(*AT[8]), ll(*AT[9]), "09", "27")])
    net.stands = {}
    net.paint = LightLines(net, [[ll(*p) for p in line] for line in paint])
    return net


def _at(net, x, y):
    return net.proj(52.0 + y / 111194.9, 4.0 + x / 68459.0)


def build(net, nose, heading):
    known = {"heading": heading} if "heading" in inspect.signature(ownroute.build_line).parameters else {}
    return ownroute.build_line(net, PATH, nose, 14.0, None, **known)[1]


def line(net, beside, heading=0.0):
    nose = _at(net, beside, 0.0)
    return nose, build(net, nose, heading)


def gap(p, pts):
    return min(point_segment(p[0], p[1], a[0], a[1], b[0], b[1]) for a, b in zip(pts, pts[1:]))


@pytest.mark.parametrize("beside", [0.0, 2.0, -2.0])
def test_along_the_painted_lane_until_it_meets_the_route(beside):
    net = field([[(LANE, -150.0), (LANE, 750.0)]])
    plain = ownroute.build_line(net, PATH, _at(net, LANE + beside, 0.0), 14.0, None)[1]
    nose, pts = line(net, LANE + beside)
    assert pts[0] == nose
    lane = net.paint.lines[0]
    walked, a = 0.0, pts[0]
    for b in pts[1:]:
        walked += math.dist(a, b)
        a = b
        if walked < 400.0:
            assert gap(b, lane) <= 2.1
        assert b[1] >= pts[0][1]                                    # never back
    same = 0
    while math.dist(pts[-1 - same], plain[-1 - same]) < 1e-6:
        same += 1
    assert same > 20 and gap(pts[-same], plain) < 0.01             # the rest is the route as it was


@pytest.mark.parametrize("paint, beside, heading", [
    ([], LANE, 0.0),                                               # no paint
    ([[(LANE, -150.0), (LANE, 450.0)]], LANE, 0.0),                # it ends before the route
    ([[(LANE, -150.0), (LANE, 750.0)]], LANE - 12.0, 0.0),         # not on it
    ([[(LANE, -150.0), (LANE, 750.0)]], LANE, 90.0),               # across it
    ([[(LANE, -150.0), (LANE, 1300.0)]], LANE, 180.0),             # the route would be behind
    ([[(0.0, -150.0), (0.0, 750.0)]], 0.0, 0.0),                   # the route's own line
    ([[(150.0, -150.0), (150.0, 750.0)]], 150.0, 0.0),             # too far beside: not a parallel lane
])
def test_otherwise_as_it_was(paint, beside, heading):
    net = field(paint)
    nose = _at(net, beside, 0.0)
    want = ownroute.build_line(net, PATH, nose, 14.0, None)[1]
    assert build(net, nose, heading) == want


def test_never_over_a_runway():
    net = field([[(LANE, -150.0), (LANE, 1300.0)]])
    a, b = _at(net, -100.0, 300.0), _at(net, 100.0, 300.0)         # a runway across both, before the lane meets the route
    net.runways = net.runways + [(*a, *b, 200.0, 22.5, 90.0, "18/36")]
    nose = _at(net, LANE, 0.0)
    want = ownroute.build_line(net, PATH, nose, 14.0, None)[1]
    assert build(net, nose, 0.0) == want


# after the pushback: three parallel lanes beside taxiway A; the middle one is painted, the outer two are lights only
LANES = (27.0, 50.0, 73.0)


def lanes(net, paint, lights):
    ll = lambda x, y: (52.0 + y / 111194.9, 4.0 + x / 68459.0)
    made = lambda xs: LightLines(net, [[ll(x, -150.0), ll(x, 750.0)] for x in xs])
    net.paint, net.lights = made(paint), made(lights)
    return net


@pytest.mark.parametrize("lane", LANES)
@pytest.mark.parametrize("beside", [0.0, 5.0, -5.0])
def test_after_the_pushback_straight_on_over_the_own_line(lane, beside):
    net = lanes(field([]), LANES[1:2], LANES[::2])
    nose = _at(net, lane + beside, 0.0)
    pts = ownroute.build_line(net, PATH, nose, 14.0, None, heading=0.0, lead=True)[1]
    own = _at(net, lane, 0.0)[0]
    assert pts[0] == nose
    walked = 0.0
    for a, b in zip(pts, pts[1:]):
        walked += math.dist(a, b)
        if walked < 400.0:
            assert abs(b[0] - own) <= abs(beside) + 0.5             # never over to the lane beside it
            assert walked < 60.0 or abs(b[0] - own) <= 2.1          # and soon on the own one
    assert walked > 400.0


def test_a_line_of_two_sources_counts_once():
    net = lanes(field([]), LANES[1:2], LANES)
    found = crosscheck.all_lines(net)
    assert sorted(round(c[0][0] - _at(net, 0.0, 0.0)[0]) for c in found) == list(LANES)

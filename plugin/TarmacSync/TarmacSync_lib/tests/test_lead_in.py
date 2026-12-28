"""Without a pushback to come the line starts at the nose wheel, at any distance beside; the rest of it is as it was."""
import math
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))

from TarmacSync.TarmacSync_lib import ownroute                                # noqa: E402

# taxiway A runs north in four pieces to the holding point at runway 09/27
AT = {1: (0.0, -600.0), 2: (0.0, -200.0), 3: (0.0, 200.0), 4: (0.0, 600.0), 5: (0.0, 1000.0), 8: (-300.0, 1000.0), 9: (900.0, 1000.0)}
PATH = [(1, True), (2, True), (3, True)]


def field():
    ll = lambda x, y: (52.0 + y / 111194.9, 4.0 + x / 68459.0)
    edges = [(a, a + 1, False, "taxiway_C", "A") for a in (1, 2, 3, 4)]
    edges += [(8, 5, False, "runway", "09/27"), (5, 9, False, "runway", "09/27")]
    net = ownroute.Net("TEST", {n: ll(*p) for n, p in AT.items()}, edges, [(45.0, ll(*AT[8]), ll(*AT[9]), "09", "27")])
    net.stands = {}
    return net


def nose_at(net, beside):
    x, y = net.proj(52.0 + AT[2][1] / 111194.9, 4.0 + AT[2][0] / 68459.0)
    return x + beside, y + 100.0


BESIDE = [sign * d for d in (5.0, 24.0, 26.0, 60.0, 150.0) for sign in (-1, 1)]


@pytest.mark.parametrize("beside", BESIDE)
def test_the_line_starts_at_the_nose_and_runs_on_as_it_did(beside):
    net = field()
    nose = nose_at(net, beside)
    smooth, pts = ownroute.build_line(net, PATH, nose, 14.0, None)
    assert pts[0] == nose
    whole = list(smooth.p)
    s = ownroute.nearest_on(whole, nose, 0.0, net.trav(*PATH[0])[4] + 5.0)[1]
    assert pts[1:] == ownroute.cut(whole, s, float("inf"))              # from the joining point on: nothing changed


@pytest.mark.parametrize("beside", BESIDE)
def test_stand_push_and_exit_ahead_are_as_they_were(beside):
    net = field()
    nose = nose_at(net, beside)
    for push, from_exit in ((nose, False), (None, True)):
        smooth, pts = ownroute.build_line(net, PATH, nose, 14.0, push, from_exit)
        if abs(beside) >= 25.0:
            assert pts == list(smooth.p)
        elif push:
            assert pts[0] != nose


@pytest.mark.parametrize("beside", BESIDE)
def test_the_whole_plan_and_its_rough_first_line_start_at_the_nose(beside):
    net = field()
    nose = nose_at(net, beside)
    lat, lon = net.lat0 + (nose[1] - 15.0) / net.ky, net.lon0 + nose[0] / net.kx
    q = dict(net=net, kind="departure", hdg=0.0, nose_off=15.0, lat=lat, lon=lon, rwy="09", hp=None, airport=None, pushed=True,
             gs_kt=0.0, stand=None, via=[], exit=None, choice=None, prepared=None, wheelbase=14.0)
    rough = []
    plan = ownroute.make(q, rough.append)
    for got in (plan, rough[0]):
        assert math.dist(got["points"][0], nose) < 0.5

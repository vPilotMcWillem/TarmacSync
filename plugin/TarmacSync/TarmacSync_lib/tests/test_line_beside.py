"""KLAS D53: a taxi line beside a parallel aircraft is not behind it; the first plan after a reload starts at the nose."""
import math
import os
import sys
from types import SimpleNamespace

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))

from TarmacSync.TarmacSync_lib import ownroute                                # noqa: E402

NOSE_OFF = 15.3


def net_with(*edges, stands=None):
    return SimpleNamespace(edges=[("a", "b", False, False, "T", *e) for e in edges], stands=stands or {},
                           proj=lambda lat, lon: (lon, lat))


def start(net, heading):
    """The first plan of a fresh start: reference point at (0, 0), standing still."""
    h = math.radians(heading)
    return ownroute.push_start(net, (NOSE_OFF * math.sin(h), NOSE_OFF * math.cos(h)), heading, 0.0, NOSE_OFF)


@pytest.mark.parametrize("heading", [92.07, 272.07])
@pytest.mark.parametrize("side", [-1, 1])
def test_parallel_line_beside_starts_at_the_nose(heading, side):
    h, a = math.radians(heading), math.radians(heading - 2.0)
    px, py = 25.0 * side * math.cos(h) - math.sin(h), -25.0 * side * math.sin(h) - math.cos(h)
    ux, uy = math.sin(a), math.cos(a)
    assert start(net_with((px - 300 * ux, py - 300 * uy, px + 300 * ux, py + 300 * uy)), heading) is None


def test_line_across_behind_the_tail_at_an_unknown_stand_still_means_pushback():
    end = start(net_with((-100.0, -71.0, 100.0, -71.0)), 0.0)
    assert end == pytest.approx((0.0, -71.0))


def test_nose_in_on_a_known_stand_is_unchanged():
    net = net_with((25.0, -300.0, 25.0, 300.0), (-100.0, -71.0, 100.0, -71.0),
                   stands={"D53": (NOSE_OFF, 0.0, 0.0, "gate")})           # (lat, lon, heading, kind)
    assert start(net, 0.0) == pytest.approx((0.0, -71.0))

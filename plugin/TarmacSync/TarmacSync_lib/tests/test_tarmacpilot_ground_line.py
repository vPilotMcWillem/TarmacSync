"""29-12 (pilot, KLAS): the blue line on the ground lay a few metres beside the route line.  X-Plane's local axes are upright
only at the origin, so the local x, z of a lat/lon depend on the height; ground_y asked for them at height 0."""
import json
import math
import os
import time
from types import SimpleNamespace

import pytest

from TarmacSync.TarmacSync_lib import groundline

R = 6378145.0
KLAS = (36.0840, -115.1537)
GROUND_M = 628.0
ORIGIN = (KLAS[0] + math.degrees(46000.0 / R), KLAS[1] + math.degrees(12000.0 / (R * math.cos(math.radians(KLAS[0])))))


def unit(lat, lon):
    a, o = math.radians(lat), math.radians(lon)
    return math.cos(a) * math.cos(o), math.cos(a) * math.sin(o), math.sin(a)


def axes():
    """East, up, north at the origin."""
    a, o = math.radians(ORIGIN[0]), math.radians(ORIGIN[1])
    return ((-math.sin(o), math.cos(o), 0.0), unit(*ORIGIN),
            (-math.sin(a) * math.cos(o), -math.sin(a) * math.sin(o), math.cos(a)))


class RoundEarth:
    """The part of xp that ground_y uses, on a round earth with flat terrain at GROUND_M."""
    ProbeY, ProbeHitTerrain = 0, 0

    def __init__(self):
        self.probes = 0

    def worldToLocal(self, lat, lon, alt):
        p = [(R + alt) * c for c in unit(lat, lon)]
        east, up, north = (sum(i * j for i, j in zip(p, axis)) for axis in axes())
        return east, up - R, -north

    def localToWorld(self, x, y, z):
        east, up, north = axes()
        p = [x * e + (y + R) * u - z * n for e, u, n in zip(east, up, north)]
        d = math.sqrt(sum(c * c for c in p))
        return math.degrees(math.asin(p[2] / d)), math.degrees(math.atan2(p[1], p[0])), d - R

    def createProbe(self, kind):
        return object()

    def probeTerrainXYZ(self, probe, x, y, z):
        self.probes += 1
        ground = math.sqrt((R + GROUND_M) ** 2 - x * x - z * z) - R          # straight down the local Y axis
        return SimpleNamespace(result=self.ProbeHitTerrain, locationX=x, locationY=ground, locationZ=z)


def part(monkeypatch):
    earth = RoundEarth()
    monkeypatch.setattr(groundline, "xp", earth)
    pi = groundline.GroundLine()
    return pi, earth


def off_m(earth, point, lat, lon):
    """Metres along the ground between a local point and lat/lon."""
    got_lat, got_lon, _ = earth.localToWorld(*point)
    return R * math.hypot(math.radians(got_lat - lat), math.radians(got_lon - lon) * math.cos(math.radians(lat)))


def test_the_strip_lies_on_its_lat_lon_far_from_the_origin(monkeypatch):
    pi, earth = part(monkeypatch)
    point = pi.ground_y(*KLAS)
    assert off_m(earth, point, *KLAS) < 0.1
    assert abs(earth.localToWorld(*point)[2] - GROUND_M) < 0.1


def test_flat_ground_takes_one_probe_from_the_second_point_on(monkeypatch):
    pi, earth = part(monkeypatch)
    pi.ground_y(*KLAS)
    earth.probes = 0
    lat, lon = KLAS[0] + 0.001, KLAS[1] + 0.001
    point = pi.ground_y(lat, lon)
    assert earth.probes == 1
    assert off_m(earth, point, lat, lon) < 0.1


ROUTE = os.path.join(os.path.dirname(os.path.abspath(__file__)), *[os.pardir] * 4, "route_klas.json")


class Sim(RoundEarth):
    """The rest of xp the line uses, on that round earth."""
    Type_Float = 2

    def __init__(self, root):
        super().__init__()
        self.root, self.instances, self.text, self.data = root, [], "", None

    def findDataRef(self, name):
        return name

    def getDataf(self, ref):
        return ORIGIN[0] if ref.endswith("lat_ref") else ORIGIN[1]

    def registerDataAccessor(self, name, dataType, writable, readFloat):
        return name

    def unregisterDataAccessor(self, ref):
        pass

    def destroyProbe(self, probe):
        pass

    def loadObjectAsync(self, path, loaded, refcon):
        with open(os.path.join(self.root, path), encoding="ascii") as f:
            self.text = f.read()
        loaded("obj", refcon)

    def unloadObject(self, obj):
        pass

    def createInstance(self, obj, refs):
        self.instances.append(None)
        return len(self.instances)

    def instanceSetPosition(self, inst, pos, data):
        self.instances[inst - 1], self.data = pos, data

    def destroyInstance(self, inst):
        pass


def off_line(p, line):
    """Metres from point p to the polyline."""
    best = 1e9
    for a, b in zip(line, line[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        size = dx * dx + dy * dy
        f = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / size)) if size else 0.0
        best = min(best, math.hypot(p[0] - a[0] - f * dx, p[1] - a[1] - f * dy))
    return best


def test_the_real_route_is_one_band_on_the_route_line_at_ground_height(monkeypatch, tmp_path, capsys):
    """The KLAS route of 29-12, 628 m high, local origin 35 / -117, round earth."""
    if not os.path.isfile(ROUTE):
        pytest.skip("no route file")
    monkeypatch.setitem(globals(), "ORIGIN", (35.0, -117.0))
    with open(ROUTE, encoding="utf-8") as f:
        line = json.load(f)["line"]
    sim = Sim(str(tmp_path))
    monkeypatch.setattr(groundline, "xp", sim)
    pi = groundline.GroundLine()
    pi.root = str(tmp_path)
    build, probes = [], []
    while not pi.built and len(build) < 100:
        before, t0 = sim.probes, time.perf_counter()
        pi.line_tick(line, line[0])
        build.append((time.perf_counter() - t0) * 1000.0)
        probes.append(sim.probes - before)
    assert pi.built and max(probes) <= 120 and len(sim.instances) == 1
    ordinary = []
    for i in range(1, len(line), 3):
        t0 = time.perf_counter()
        pi.line_tick(line, line[i])
        ordinary.append((time.perf_counter() - t0) * 1000.0)
    assert len(sim.instances) == 1 and sim.probes == sum(probes)

    rows = [r.split() for r in sim.text.split("\n") if r]
    vt = [tuple(float(v) for v in r[1:4]) for r in rows if r[0] == "VT"]
    idx = [int(r[1]) for r in rows if r[0] == "IDX"]
    tris = [(int(r[1]), int(r[2])) for r in rows if r[0] == "TRIS"]
    assert next(r for r in rows if r[0] == "POINT_COUNTS")[1:] == [str(len(vt)), "0", "0", str(len(idx))]
    assert min(idx) == 0 and max(idx) == len(vt) - 1 and len(idx) == 6 * (len(vt) // 2 - 1)
    keys = [r[0] for r in rows]
    assert keys.index("POINT_COUNTS") < keys.index("VT") < keys.index("IDX") < keys.index("ATTR_LOD") < keys.index("TRIS")
    assert [first for first, _c in tris] == [sum(c for _f, c in tris[:n]) for n in range(len(tris))]
    assert sum(c for _f, c in tris) == len(idx)
    for (first, count), (nxt, more) in zip(tris, tris[1:]):     # the far edge of a piece is the near edge of the next
        here, there = set(idx[first:first + count]), set(idx[nxt:nxt + more])
        assert here & there == {max(here) - 1, max(here)} == {min(there), min(there) + 1}
    for n in range(0, len(idx), 3):                             # clockwise seen from above (x east, z south)
        a, b, c = idx[n:n + 3]
        u, v = (vt[b][0] - vt[a][0], vt[b][2] - vt[a][2]), (vt[c][0] - vt[a][0], vt[c][2] - vt[a][2])
        assert u[0] * v[1] - u[1] * v[0] > 0

    anchor = sim.instances[0]
    assert anchor[3:] == (0.0, 0.0, 0.0)
    lat0, lon0 = line[0]
    kx = groundline.M_PER_DEG * math.cos(math.radians(lat0))

    def flat(lat, lon):
        return (lon - lon0) * kx, (lat - lat0) * groundline.M_PER_DEG

    route = [flat(*q) for q in line]
    middle, high, wide = [], [], []
    for left, right in zip(vt[::2], vt[1::2]):
        mid = [(a + b) / 2.0 for a, b in zip(left, right)]
        lat, lon, alt = sim.localToWorld(*[anchor[n] + mid[n] for n in range(3)])
        middle.append(flat(lat, lon))
        high.append(alt - GROUND_M - 0.04)
        wide.append(math.dist(left, right))
    assert max(abs(h) for h in high) < 0.05
    assert min(wide) > 0.357
    worst = max(off_line(q, route) for q in middle)
    for a, b in zip(middle, middle[1:]):                        # also between two cross sections
        worst = max(worst, off_line(((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0), route))
    worst = max(worst, max(off_line(q, middle) for q in route))
    assert worst < 0.05

    hides, stack = [], []
    for r in rows:
        if r[0] == "ANIM_begin":
            stack.append([])
        elif r[0] == "ANIM_hide":
            stack[-1].append((float(r[1]), float(r[2]), r[3]))
        elif r[0] == "ANIM_end":
            stack.pop()
        elif r[0] == "TRIS":
            hides.append([h for level in stack for h in level])
    total = pi.path.s[-1]
    for s in (0.0, total / 2.0, total):
        value = {groundline.DATAREF: s, groundline.DATAREF_END: s + 75.0}
        seen = [k for k, hs in enumerate(hides) if not any(a <= value[r] <= b for a, b, r in hs)]
        assert seen == [k for k in range(len(hides)) if min(5.0 * (k + 1), total) - s > 0.001 and 5.0 * k - s < 74.999]
    with capsys.disabled():
        print("\nroute %.0f m, %d sections, %d pieces, file %.0f kB, worst %.1f cm; build ticks ms %s, probes %s; "
              "ordinary tick ms mean %.3f max %.3f" % (total, len(vt) // 2, len(tris), len(sim.text) / 1024.0,
              worst * 100, [round(v, 1) for v in build], probes, sum(ordinary) / len(ordinary), max(ordinary)))

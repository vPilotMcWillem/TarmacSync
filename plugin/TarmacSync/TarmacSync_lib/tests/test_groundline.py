"""The blue line on the ground is TarmacSync's: it lies on the route line that goes into route.json."""
import json
import math
import os
import time
from types import SimpleNamespace

import pytest

from TarmacSync import main as TS
from TarmacSync.TarmacSync_lib import groundline

LAT, LON = 36.0840, -115.1537
KY = groundline.M_PER_DEG
KX = KY * math.cos(math.radians(LAT))


def ll(x, y):
    return [round(LAT + y / KY, 7), round(LON + x / KX, 7)]


NORTH = [ll(0.0, float(v)) for v in range(0, 601, 2)]
EAST = [ll(float(v), 0.0) for v in range(0, 601, 2)]


class Flat:
    """The part of xp the line uses; the local axes are metres east and south of (LAT, LON).  Flat ground at 0."""
    ProbeY, ProbeHitTerrain, Type_Float = 0, 0, 2

    def __init__(self):
        self.live_inst, self.objects, self.probe, self.engines = {}, {}, None, 1
        self.n, self.probes, self.refs_made = 0, 0, {}
        self.ref = {"sim/flightmodel/position/lat_ref": 36.0, "sim/flightmodel/position/lon_ref": -115.0}
        self.hold, self.waiting, self.unloaded, self.moves, self.loads, self.root = False, [], [], 0, [], ""

    def worldToLocal(self, lat, lon, alt):
        return (lon - LON) * KX, alt, -(lat - LAT) * KY

    def localToWorld(self, x, y, z):
        return LAT - z / KY, LON + x / KX, y

    def createProbe(self, kind):
        self.probe = object()
        return self.probe

    def destroyProbe(self, probe):
        self.probe = None

    def probeTerrainXYZ(self, probe, x, y, z):
        self.probes += 1
        return SimpleNamespace(result=0, locationX=x, locationY=0.0, locationZ=z)

    def findDataRef(self, name):
        return name

    def getDataf(self, ref):
        return self.ref[ref]

    def registerDataAccessor(self, name, dataType, writable, readFloat):
        assert name not in self.refs_made
        self.refs_made[name] = readFloat
        return name

    def unregisterDataAccessor(self, ref):
        del self.refs_made[ref]

    def loadObjectAsync(self, path, loaded, refcon):
        assert not path.startswith("/")                                            # relative; datarefs there first
        assert {groundline.DATAREF, groundline.DATAREF_END} <= set(self.refs_made)
        self.loads.append(path)
        with open(os.path.join(self.root, path), encoding="ascii") as f:
            obj = Obj(path, f.read())
        self.waiting.append((obj, loaded, refcon))
        if not self.hold:
            self.arrive()

    def arrive(self):
        while self.waiting:
            obj, loaded, refcon = self.waiting.pop(0)
            self.objects[obj.path] = obj
            loaded(obj, refcon)

    def unloadObject(self, obj):
        del self.objects[obj.path]
        self.unloaded.append(obj.path)

    def createInstance(self, obj, refs):
        assert refs == [groundline.DATAREF, groundline.DATAREF_END]
        self.n += 1
        self.live_inst[self.n] = [obj, None, None]
        return self.n

    def instanceSetPosition(self, inst, pos, data):
        self.moves += 1
        self.live_inst[inst][1:] = [pos, list(data)]

    def destroyInstance(self, inst):
        del self.live_inst[inst]

    def getDatai(self, ref):
        return 2 if ref == "neng" else 0

    def getDatavi(self, ref, out, offset, count):
        out[0] = self.engines

    def places(self):
        """(metres east, metres north) of every corner of the band that is shown."""
        out = []
        for obj, pos, data in self.live_inst.values():
            out += [(pos[0] + v[0], -(pos[2] + v[2])) for v in obj.shown(*data)]
        return out


class Obj:
    """An OBJ8 file as X-Plane reads it."""

    def __init__(self, path, text):
        self.path = path
        lines = text.split("\n")
        assert lines[:3] == ["I", "800", "OBJ"]
        rows = [r.split() for r in lines[3:] if r.strip()]
        self.keys = [r[0] for r in rows]
        self.vt = [tuple(float(v) for v in r[1:4]) for r in rows if r[0] == "VT"]
        self.idx = [int(r[1]) for r in rows if r[0] == "IDX"]
        counts = next(r for r in rows if r[0] == "POINT_COUNTS")
        assert [int(c) for c in counts[1:]] == [len(self.vt), 0, 0, len(self.idx)]
        self.pieces, stack = [], []              # (first index, count, hide ranges, depth)
        for r in rows:
            if r[0] == "ANIM_begin":
                stack.append([])
            elif r[0] == "ANIM_hide":
                assert r[3] in (groundline.DATAREF, groundline.DATAREF_END)
                stack[-1].append((float(r[1]), float(r[2]), r[3]))
            elif r[0] == "ANIM_end":
                stack.pop()
            elif r[0] == "TRIS":
                self.pieces.append((int(r[1]), int(r[2]), [h for level in stack for h in level], len(stack)))
        assert not stack

    def shown(self, s, end):
        value = {groundline.DATAREF: s, groundline.DATAREF_END: end}
        return [self.vt[i] for first, count, hides, _d in self.pieces if not any(a <= value[r] <= b for a, b, r in hides)
                for i in self.idx[first:first + count]]


@pytest.fixture
def sim(monkeypatch, tmp_path):
    fake = Flat()
    monkeypatch.setattr(groundline, "xp", fake)
    monkeypatch.setattr(TS, "xp", fake)
    fake.root = str(tmp_path)
    return fake


def plugin(tmp_path, line=NORTH, kind="departure"):
    p = TS.PythonInterface()
    p.root = p.state.root = str(tmp_path)
    p.load_cfg()
    p.refs = {"neng": "neng", "running": "running"}
    p.own.nose_off = 0.0
    p.route_given = {"version": 2, "kind": kind, "line": line}
    p.lines = p.ground                  # the long line itself: what is drawn now are the balls of night.py
    return p


def live(x=0.0, y=0.0, gs=0.0, ground=True, hdg=0.0):
    lat, lon = LAT + y / KY, LON + x / KX
    return {"lat": lat, "lon": lon, "gs_kt": gs, "hdg": hdg, "on_ground": ground}


def tick(p, now):
    """One tick, and as many more as preparing a new line takes."""
    for _ in range(100):
        p.ground_next = 0.0
        p.ground_tick(now)
        if not p.ground.points or p.ground.built:
            return
    raise AssertionError("never built")


def norths(sim):
    return [n for _x, n in sim.places()]


def span(sim):
    return min(norths(sim)), max(norths(sim))


def folder(tmp_path):
    return sorted(os.listdir(os.path.join(str(tmp_path), *groundline.FOLDER)))


def test_one_object_on_the_route_line_from_the_nose_wheel_75_m_ahead(sim, tmp_path):
    p = plugin(tmp_path)
    p.settings_act("ball_dist", 75)
    tick(p, live(y=102.0))
    assert len(sim.live_inst) == 1 and len(sim.loads) == 1
    assert all(abs(abs(x) - 0.18) < 0.002 for x, _n in sim.places())
    assert span(sim) == pytest.approx((100.0, 180.0), abs=0.01)
    probes, moves = sim.probes, sim.moves
    tick(p, live(y=102.0))
    assert (sim.probes, sim.moves) == (probes, moves)           # standing still: nothing at all
    tick(p, live(y=203.0))                                      # what is behind goes
    assert span(sim) == pytest.approx((200.0, 280.0), abs=0.01)
    assert (sim.probes, sim.moves, len(sim.loads), sim.n) == (probes, moves + 1, 1, 1)
    assert sim.refs_made[groundline.DATAREF](None) == pytest.approx(203.0, abs=0.01)


def test_the_start_the_middle_and_the_end_on_one_long_straight(sim, tmp_path):
    p = plugin(tmp_path, [ll(0.0, 0.0), ll(0.0, 1500.0)])
    p.settings_act("ball_dist", 75)
    for y, want in ((0.0, (0.0, 75.0)), (752.0, (750.0, 830.0)), (1499.0, (1495.0, 1500.0))):
        tick(p, live(y=y))
        assert span(sim) == pytest.approx(want, abs=0.01)


def test_the_pieces_of_5_m_are_grouped_per_100_m(sim, tmp_path):
    p = plugin(tmp_path)
    tick(p, live())
    obj = next(iter(sim.objects.values()))
    assert len(obj.pieces) == 120 and all(depth == 2 and len(hides) == 4 for _f, _c, hides, depth in obj.pieces)
    assert obj.keys.count("ANIM_begin") == 120 + 6
    assert obj.keys.index("GLOBAL_no_shadow") < obj.keys.index("ATTR_LOD") < obj.keys.index("ATTR_poly_os")
    assert obj.keys.index("ATTR_poly_os") < obj.keys.index("TRIS")


def test_never_more_than_120_probes_in_one_tick(sim, tmp_path):
    p = plugin(tmp_path, [ll(0.0, 0.0), ll(0.0, 3000.0)])
    spent = []
    for _ in range(100):
        before, p.ground_next = sim.probes, 0.0
        p.ground_tick(live())
        spent.append(sim.probes - before)
        if p.ground.built:
            break
        assert not sim.live_inst
    assert p.ground.built and max(spent) <= 120 and sum(spent) >= 601 and len(spent) > 5


def test_a_new_route_replaces_the_old_one_at_once(sim, tmp_path):
    p = plugin(tmp_path)
    p.settings_act("ball_dist", 75)
    tick(p, live())
    first = folder(tmp_path)
    p.route_given = {"version": 2, "kind": "departure", "line": EAST}
    p.ground_next = 0.0
    p.ground_tick(live(hdg=90.0))
    assert not sim.live_inst and not sim.objects                 # the old one is gone before the new one is there
    tick(p, live(hdg=90.0))
    assert all(abs(abs(n) - 0.18) < 0.002 for n in norths(sim))
    assert max(x for x, _n in sim.places()) == pytest.approx(75.0, abs=0.01)
    second = folder(tmp_path)
    assert len(second) == 2 and groundline.TEXTURE in second and second != first


def test_only_our_own_old_files_are_removed(sim, tmp_path):
    there = os.path.join(str(tmp_path), *groundline.FOLDER)
    os.makedirs(there)
    for name in ("mine.obj", "line_1.obj", "line_x.obj"):
        with open(os.path.join(there, name), "w") as f:
            f.write("x")
    tick(plugin(tmp_path), live())
    assert "line_1.obj" not in folder(tmp_path) and {"mine.obj", "line_x.obj"} <= set(folder(tmp_path))


def test_a_moved_local_origin_makes_it_again(sim, tmp_path):
    p = plugin(tmp_path)
    tick(p, live())
    sim.ref["sim/flightmodel/position/lon_ref"] = -116.0
    tick(p, live())
    assert len(sim.loads) == 2 and sim.loads[0] != sim.loads[1] and len(sim.live_inst) == 1 and len(sim.objects) == 1


@pytest.mark.parametrize("then", ["new route", "gone"])
def test_an_object_that_arrives_too_late_is_given_back(sim, tmp_path, then):
    p = plugin(tmp_path)
    sim.hold = True
    tick(p, live())
    assert len(sim.waiting) == 1 and not sim.live_inst
    if then == "gone":
        p.ground.close()
    else:
        p.route_given = {"version": 2, "kind": "departure", "line": EAST}
        tick(p, live(hdg=90.0))
    sim.arrive()
    assert sim.loads[0] in sim.unloaded
    assert list(sim.objects) == ([] if then == "gone" else [sim.loads[1]]) and len(sim.live_inst) == len(sim.objects)


def test_a_failed_load_is_tried_again_after_15_s(sim, tmp_path, monkeypatch):
    p = plugin(tmp_path)
    good = sim.loadObjectAsync
    monkeypatch.setattr(sim, "loadObjectAsync", lambda path, loaded, refcon: loaded(None, refcon))
    p.ground_next = 0.0
    for _ in range(10):
        p.ground_next = 0.0
        p.ground_tick(live())
        if p.ground.gl_failed:
            break
    assert p.ground.gl_failed and not sim.live_inst and not sim.refs_made and sim.probe is None
    monkeypatch.setattr(sim, "loadObjectAsync", good)
    tick(p, live())
    assert not sim.live_inst
    now = time.monotonic()
    monkeypatch.setattr(groundline.time, "monotonic", lambda: now + 16.0)
    tick(p, live())
    assert sim.live_inst


def test_no_route_in_the_air_and_a_new_flight_remove_it(sim, tmp_path):
    p = plugin(tmp_path)
    for gone in (lambda: setattr(p, "route_given", {}), lambda: None):
        p.route_given = {"kind": "departure", "line": NORTH}
        tick(p, live())
        assert sim.live_inst
        gone()
        p.ground_tick(live(ground=False) if p.route_given else live())      # in the air: at once
        if not p.route_given:
            tick(p, live())
        assert not sim.live_inst
    p.route_given = {"kind": "departure", "line": NORTH}
    tick(p, live())
    p.new_flight()
    assert not sim.live_inst and p.route_given is None


def test_stopping_gives_back_instance_object_probe_and_dataref(sim, tmp_path, monkeypatch):
    p = plugin(tmp_path)
    tick(p, live())
    assert sim.live_inst and len(sim.objects) == 1 and sim.probe and sim.refs_made
    p.ground.close()
    assert not sim.live_inst and not sim.objects and sim.probe is None and not sim.refs_made
    import inspect
    assert "self.ground.close()" in inspect.getsource(TS.PythonInterface.XPluginDisable)


def test_engines_off_no_line_unless_the_taxibot_of_tarmacpilot_is_on(sim, tmp_path, monkeypatch):
    p = plugin(tmp_path)
    sim.engines = 0
    tick(p, live())
    assert not sim.live_inst
    monkeypatch.setattr(TS, "read_taxi", lambda root: {"taxibot": "ready"})
    tick(p, live())
    assert sim.live_inst
    monkeypatch.setattr(TS, "read_taxi", lambda root: None)      # a stale file in between: still on
    tick(p, live())
    assert sim.live_inst
    p.bot_seen -= TS.TAXI_FRESH_S + 1.0
    tick(p, live())
    assert not sim.live_inst
    sim.engines = 1
    tick(p, live())
    assert sim.live_inst


def test_an_arrival_shows_at_once_also_with_the_engines_off(sim, tmp_path):
    p = plugin(tmp_path, kind="arrival")
    sim.engines = 0
    tick(p, live())
    assert sim.live_inst


def test_a_departure_waits_for_the_pushback(sim, tmp_path, monkeypatch):
    p = plugin(tmp_path)
    net = SimpleNamespace(proj=lambda lat, lon: ((lon - LON) * KX, (lat - LAT) * KY))
    stand = {"lat": LAT, "lon": LON, "hdg": 0.0, "kind": "gate"}
    monkeypatch.setattr(p, "ready_airport", lambda side, ask=True: {"stands": [stand]})
    p.own.plan = {"given": p.route_given, "from_push": True, "origin": (0.0, 0.0), "net": net}
    tick(p, live())
    assert not sim.live_inst                                     # at the gate
    p.own.push.busy = True
    tick(p, live(y=-30.0, gs=3.0, hdg=90.0))
    assert not sim.live_inst                                     # being pushed
    p.own.push.busy, p.own.pushed = False, True
    tick(p, live(y=-60.0, hdg=90.0))
    assert sim.live_inst                                         # pushback over


def test_leaving_the_gate_forwards_shows_it_off_the_stand(sim, tmp_path, monkeypatch):
    p = plugin(tmp_path)
    monkeypatch.setattr(p, "ready_airport", lambda side, ask=True: {"stands": []})
    net = SimpleNamespace(proj=lambda lat, lon: ((lon - LON) * KX, (lat - LAT) * KY))
    p.own.plan = {"given": p.route_given, "from_push": True, "origin": (0.0, 0.0), "net": net}
    tick(p, live(y=5.0, gs=3.0))
    assert sim.live_inst                                         # engines running: under way
    sim.engines = None
    p.refs = {}
    tick(p, live(y=5.0, gs=3.0))
    assert not sim.live_inst                                     # not known: within 10 m it waits
    tick(p, live(y=20.0, gs=3.0))
    assert sim.live_inst


def test_the_box_switched_off_removes_it_and_is_saved(sim, tmp_path):
    p = plugin(tmp_path)
    tick(p, live())
    p.settings_act("ground_line", False)
    assert not sim.live_inst and TS.SettingsView(p).ground_line is False
    tick(p, live())
    assert not sim.live_inst
    assert plugin(tmp_path).cfg["ground_line"] is False


@pytest.mark.parametrize("own, pilot, on", [(None, None, True), (None, "0", False), (None, "1", True),
                                            ("1", "0", True), ("0", "1", False)])
def test_the_setting_is_taken_over_from_tarmacpilot(sim, tmp_path, own, pilot, on):
    for name, value in (("TarmacSync.prf", own), ("TarmacPilot.prf", pilot)):
        if value is not None:
            TS.write_prefs(os.path.join(str(tmp_path), "Output", "preferences", name), {"ground_line": value})
    assert plugin(tmp_path).cfg["ground_line"] is on


def test_the_route_json_line_is_what_is_drawn(sim, tmp_path, monkeypatch):
    p = plugin(tmp_path)
    given = {"version": 2, "kind": "departure", "line": NORTH}
    p.route_given = None
    monkeypatch.setattr(p.own, "handover", lambda: given)
    p.give_route()
    tick(p, live())
    with open(p.route_path(), encoding="utf-8") as f:
        assert [tuple(x) for x in json.load(f)["line"]] == p.ground.points


# -- how far ahead: the slider
def test_the_slider_changes_the_length_without_a_new_object(sim, tmp_path):
    p = plugin(tmp_path)
    tick(p, live(y=12.0))
    probes = sim.probes
    for metres, want in ((50, 65.0), (100, 115.0), (75, 90.0)):
        moves = sim.moves
        p.settings_act("ball_dist", metres)
        tick(p, live(y=12.0))
        assert span(sim) == pytest.approx((10.0, want), abs=0.01)
        assert (sim.moves, len(sim.loads), sim.n, sim.probes) == (moves + 1, 1, 1, probes)
    tick(p, live(y=12.0))
    assert sim.moves == moves + 1                                # nothing changed: nothing sent
    assert sim.refs_made[groundline.DATAREF_END](None) == pytest.approx(87.0, abs=0.01)



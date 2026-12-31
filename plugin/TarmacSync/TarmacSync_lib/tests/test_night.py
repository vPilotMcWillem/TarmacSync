"""One small wheel crawls ahead of the nose wheel, further the faster you taxi (night.py): blue by day, green at night
unless chosen otherwise, with a white light in it and a wide glow; of it only the flat top shows, 4 cm above the ground.
It is a short piece of line with round ends, five times as long as wide, along the route: an OBJ8 object, as the blue line
was, laid down in pieces of one instance each."""
import colorsys
import json
import math
import os
import re
import struct
import time
import zlib

import pytest

from TarmacSync import main as TS
from TarmacSync.TarmacSync_lib import groundline, night
from TarmacSync.TarmacSync_lib.tests import test_groundline
from TarmacSync.TarmacSync_lib.tests.test_groundline import EAST, KX, KY, LAT, LON, NORTH, Flat, live, ll, tick

SUN, VIS = night.SUN_DATAREF, night.VIS_DATAREF
REFS = ["tarmacxp/tarmacsync/wheel_" + n for n in ("piece", "size", "look", "light")]
PIECES_N = night.INSTANCES


def sun(sim, degrees):
    sim.ref[SUN] = degrees


class Wheel3D:
    """The object file of the wheel as X-Plane reads it."""

    def __init__(self, path, text):
        self.path, self.text = path, text
        rows = [r.split() for r in text.split("\n")[3:] if r.strip()]
        assert text.split("\n")[:3] == ["I", "800", "OBJ"]
        self.rows = rows
        self.vt = [tuple(float(v) for v in r[1:]) for r in rows if r[0] == "VT"]
        self.idx = [int(r[1]) for r in rows if r[0] == "IDX"]
        counts = next(r for r in rows if r[0] == "POINT_COUNTS")
        assert [int(c) for c in counts[1:]] == [len(self.vt), 0, 0, len(self.idx)]
        self.pieces, stack = [], []
        for r in rows:
            if r[0] == "ANIM_begin":
                stack.append([])
            elif r[0] == "ANIM_hide":
                assert r[3] in REFS
                stack[-1].append((float(r[1]), float(r[2]), r[3]))
            elif r[0] == "ANIM_end":
                stack.pop()
            elif r[0] == "TRIS":
                self.pieces.append((int(r[1]), int(r[2]), tuple(h for level in stack for h in level)))
        assert not stack

    def shown(self, data):
        value = dict(zip(REFS, data))
        return [[self.vt[i] for i in self.idx[first:first + count]] for first, count, hides in self.pieces
                if not any(a <= value[r] <= b for a, b, r in hides)]


class Night(Flat):
    """Flat, plus what the wheel uses: flight loops, sim time, ground speed, its object."""
    FlightLoop_Phase_AfterFlightModel = 1

    def __init__(self):
        super().__init__()
        self.ref.update({night.TIME_DATAREF: 100.0, night.SPEED_DATAREF: 0.0})
        self.loops, self.scheduled, self.loop_n, self.running, self.reads = {}, {}, 0, None, []
        self.height = lambda x, z: 0.0
        self.finds, self.wheel, self.sets = [], None, 0

    def probeTerrainXYZ(self, probe, x, y, z):
        hit = super().probeTerrainXYZ(probe, x, y, z)
        hit.locationY = self.height(x, z)
        h = 0.01
        east = (self.height(x + h, z) - self.height(x - h, z)) / (2 * h)
        north = (self.height(x, z - h) - self.height(x, z + h)) / (2 * h)
        size = math.sqrt(east * east + north * north + 1.0)
        hit.normalX, hit.normalY, hit.normalZ = -east / size, 1.0 / size, north / size
        return hit

    def findDataRef(self, name):
        self.finds.append(name)
        return name

    def getDataf(self, ref):
        self.reads.append(ref)
        return super().getDataf(ref)

    def getDatai(self, ref):
        return self.ref[ref]

    def loadObjectAsync(self, path, loaded, refcon):
        assert not path.startswith("/") and set(REFS) <= set(self.refs_made)        # relative; datarefs there first
        self.loads.append(path)
        with open(os.path.join(self.root, path), encoding="ascii") as f:
            obj = Wheel3D(path, f.read())
        self.waiting.append((obj, loaded, refcon))
        if not self.hold:
            self.arrive()

    def createInstance(self, obj, refs):
        assert refs == REFS and obj.path in self.objects
        self.n += 1
        self.live_inst[self.n] = [obj, None, None]
        return self.n

    def instanceSetPosition(self, inst, pos, data):
        self.sets += 1
        self.live_inst[inst][1:] = [tuple(pos), list(data)]

    def createFlightLoop(self, callback, phase):
        self.loop_n += 1
        self.loops[self.loop_n] = callback
        return self.loop_n

    def scheduleFlightLoop(self, loop, interval):
        self.scheduled[loop] = interval

    def destroyFlightLoop(self, loop):
        assert loop != self.running, "destroyed from within itself"
        del self.loops[loop]
        self.scheduled.pop(loop, None)

    def registerDrawCallback(self, *a):
        raise AssertionError("nothing is drawn over the picture")

    def frame(self, dt, speed=None):
        """One frame: sim time goes on by dt, the scheduled loops run."""
        self.ref[night.TIME_DATAREF] += dt
        if speed is not None:
            self.ref[night.SPEED_DATAREF] = speed
        for n, call in list(self.loops.items()):
            if self.scheduled.get(n):
                self.running = n
                self.scheduled[n] = call(dt, dt, 0, None)
                self.running = None


@pytest.fixture
def sim(monkeypatch, tmp_path):
    fake = Night()
    for module in (groundline, TS):
        monkeypatch.setattr(module, "xp", fake, raising=False)
    fake.root = str(tmp_path)
    return fake


def plugin(tmp_path, line=NORTH):
    p = test_groundline.plugin(tmp_path, line)
    p.lines = night.Wheel(p.ground)                     # as PythonInterface makes it
    p.cfg["ball_dist"] = 50.0                           # the slider of these tests
    sim, place_ = groundline.xp, p.lines.place

    def counted(*args):
        sim.moves += 1
        place_(*args)

    p.lines.place, sim.wheel = counted, p.lines
    return p


def go(p, now):
    """Ticks until the ball is ready."""
    for _ in range(100):
        p.ground_next = 0.0
        p.ground_tick(now)
        if not p.lines.points or p.lines.built:
            return
    raise AssertionError("never built")


def one(sim):
    assert len(sim.loops) == 1 and len(sim.live_inst) == PIECES_N and len(sim.objects) == 1 and set(sim.refs_made) == set(REFS)


def nothing(sim):
    """No wheel; the loaded object may wait for the next route."""
    assert not sim.loops and sim.probe is None and not sim.live_inst


def laid(sim):
    """[(object, position, dataref values)] of the pieces, from back to front."""
    return [sim.live_inst[n] for n in sorted(sim.live_inst)]


def instance(sim):
    """(object, top of the middle of the wheel as (x, y, z), its size, look and light)."""
    got = laid(sim)
    shown = [g for g in got if g[2][1] >= 0] or got
    assert len(got) == PIECES_N and len({tuple(data[1:]) for _o, _p, data in shown}) == 1
    return shown[0][0], sim.wheel.at, shown[0][2][1:]


def corner(pos, x, z):
    """(x, y, z) in the world of a point of an instance: leaned (right side down), pitched (front up), then turned."""
    pitch, heading, roll = (math.radians(v) for v in pos[3:])
    x, y = x * math.cos(roll), -x * math.sin(roll)
    y, z = y * math.cos(pitch) - z * math.sin(pitch), y * math.sin(pitch) + z * math.cos(pitch)
    x, z = x * math.cos(heading) - z * math.sin(heading), x * math.sin(heading) + z * math.cos(heading)
    return pos[0] + x, pos[1] + y, pos[2] + z


def shape(sim, wide=1.0):
    """[(piece number, x across, z along, world point)] over every piece shown: a grid from edge to edge, `wide` of its
    width."""
    out = []
    for n, (obj, pos, data) in enumerate(laid(sim)):
        for quad_ in obj.shown(data):
            fl, fr, br, bl = quad_[0], quad_[1], quad_[2], quad_[5]
            for i in range(9):
                u = 0.5 + (i / 8.0 - 0.5) * wide
                for j in range(9):
                    v = j / 8.0
                    x, z = ((1 - u) * ((1 - v) * fl[k] + v * bl[k]) + u * ((1 - v) * fr[k] + v * br[k]) for k in (0, 2))
                    out.append((n, x, z, corner(pos, x, z)))
    return out


def half(p):
    """Metres from the middle of the wheel to its tips."""
    return p.lines.half()


def place(sim):
    """(metres east, up, metres north) of the top of the wheel."""
    x, up, z = instance(sim)[1][:3]
    return x, up, -z


def look_of(sim):
    return night.look_parts(int(instance(sim)[2][1]))


def rolling(sim, tmp_path, dark=True, line=NORTH, dist=50.0, **at):
    p = plugin(tmp_path, line)
    p.cfg["ball_dist"] = dist                           # 100: the same distance at every speed
    sun(sim, -10.0 if dark else 30.0)
    go(p, live(**at))
    return p


@pytest.mark.parametrize("sun_at, colour", [(None, "blue"), (30.0, "blue"), (-10.0, "green")])
def test_blue_by_day_green_at_night_and_no_long_line(sim, tmp_path, sun_at, colour):
    p = plugin(tmp_path)
    if sun_at is not None:                                  # no sun dataref: day
        sun(sim, sun_at)
    go(p, live(y=102.0))
    one(sim)
    assert look_of(sim)[0] == colour and p.ground.points is None
    written = os.listdir(os.path.join(str(tmp_path), *groundline.FOLDER))
    assert len(written) == 3 and all(night.NEW_FILES.match(n) for n in written)     # no long line
    assert place(sim)[2] == pytest.approx(152.0, abs=0.02)


def test_day_night_day_always_one_wheel_and_nothing_left(sim, tmp_path):
    p = plugin(tmp_path)
    for degrees, colour in ((10.0, "blue"), (-10.0, "green"), (10.0, "blue"), (-10.0, "green")):
        sun(sim, degrees)
        for _ in range(30):
            p.ground_next = 0.0
            p.ground_tick(live())
            assert len(sim.live_inst) in (0, PIECES_N)
        one(sim)
        assert look_of(sim)[0] == colour
    assert len(sim.loads) == 1
    p.ground.close()                                    # as in XPluginDisable
    p.lines.close()
    nothing(sim)
    assert not sim.objects and not sim.refs_made


def test_around_sunset_it_does_not_jump_to_and_fro(sim, tmp_path):
    p = plugin(tmp_path)
    for degrees, dark in ((-3.0, False), (-3.9, False), (-4.1, True), (-3.0, True), (-2.1, True), (-1.9, False),
                          (-3.0, False), (float("nan"), False), (-5.0, True), ("broken", False), (-3.0, False)):
        sun(sim, degrees)
        assert p.lines.is_night() is dark, degrees
    sun(sim, -5.0)
    assert p.lines.is_night()
    del sim.ref[SUN]
    assert p.lines.is_night() is False


def test_box_off_in_the_air_new_flight_and_stopping_at_night(sim, tmp_path):
    p = plugin(tmp_path)
    sun(sim, -10.0)
    go(p, live())
    p.settings_act("ground_line", False)
    nothing(sim)
    go(p, live())
    nothing(sim)
    p.settings_act("ground_line", True)
    go(p, live())
    one(sim)
    p.ground_tick(live(ground=False))
    nothing(sim)
    go(p, live())
    p.new_flight()
    nothing(sim)
    p.route_given = {"version": 2, "kind": "departure", "line": EAST}
    go(p, live(hdg=90.0))
    one(sim)
    assert len(sim.loads) == 1                              # one object for all of it
    p.ground.close()                                        # as in XPluginDisable
    p.lines.close()
    nothing(sim)
    assert not sim.objects and not sim.refs_made


@pytest.mark.parametrize("dark", [False, True])
def test_50_m_ahead_of_the_nose_wheel_and_on_the_ground(sim, tmp_path, dark):
    sim.height = lambda x, z: 0.01 * -z                        # rising 1 % to the north
    rolling(sim, tmp_path, dark, y=102.0)
    x, up, north = place(sim)
    assert (x, north) == pytest.approx((0.0, 152.0), abs=0.02)
    assert up == pytest.approx(1.52 + night.Wheel.LINE_LIFT_M, abs=0.01)


def test_50_m_along_the_line_through_a_bend(sim, tmp_path):
    bend = [ll(0.0, float(v)) for v in range(0, 100, 2)]
    bend += [ll(30 - 30 * math.cos(a / 30 * math.pi / 2), 100 + 30 * math.sin(a / 30 * math.pi / 2)) for a in range(31)]
    bend += [ll(float(v), 130.0) for v in range(32, 300, 2)]
    p = rolling(sim, tmp_path, line=bend, y=80.0)
    x, _up, north = place(sim)
    n = p.lines
    found = n.path.locate(*n.proj(LAT + north / KY, LON + x / KX))
    assert abs(found[1]) < 0.03 and found[2] == pytest.approx(n.s_now + 50.0, abs=0.05)
    assert x > 1.0 and north > 100.0                           # round the corner, not straight on


@pytest.mark.parametrize("fps", [20, 30, 60])
def test_rolls_smoothly(sim, tmp_path, fps):
    sim.ref[night.SPEED_DATAREF] = 8.0                         # already rolling when the route appears
    p = rolling(sim, tmp_path, dist=100.0, y=2.0)
    speed, dt, nose, last, steps = 8.0, 1.0 / fps, 2.0, place(sim)[2], []
    due = 0.4
    for _ in range(fps * 12):
        nose += speed * dt
        sim.ref[night.TIME_DATAREF] += dt                      # sim time and aircraft go on together
        sim.ref[night.SPEED_DATAREF] = speed
        due -= dt
        if due <= 0.0:
            due += 0.4
            p.ground_next = 0.0
            p.ground_tick(live(y=nose, gs=speed * 1.944))
        sim.frame(0.0)                                         # the loops of this same frame
        north = place(sim)[2]
        steps.append(north - last)
        last = north
    assert min(steps) >= 0.0                                   # never back
    assert max(steps) < speed * dt * 1.6                       # no jump
    settled = steps[fps * 4:]
    assert settled == pytest.approx([speed * dt] * len(settled), rel=0.05)
    assert last - nose == pytest.approx(100.0, abs=0.3)
    sim.ref[night.SPEED_DATAREF] = 0.0
    for i in range(fps * 5):                                   # stopped: no rolling on
        if i % int(0.4 * fps) == 0:
            p.ground_next = 0.0
            p.ground_tick(live(y=nose))
        sim.frame(dt, 0.0)
    assert place(sim)[2] - nose == pytest.approx(100.0, abs=0.01)
    moves = sim.moves
    for _ in range(fps):
        sim.frame(dt, 0.0)
    assert sim.moves == moves                                  # not moved: not placed


def test_per_frame_time_speed_and_one_probe_when_it_moves_no_files(sim, tmp_path, monkeypatch):
    p = rolling(sim, tmp_path)
    sim.reads.clear()
    monkeypatch.setattr("builtins.open", None)                  # nothing is read or written
    probes, moves, sets = sim.probes, sim.moves, sim.sets
    for _ in range(100):
        sim.frame(1 / 60, 0.0)
    assert (sim.probes, sim.moves, sim.sets) == (probes, moves, sets)          # standing: nothing at all
    assert set(sim.reads) == {night.TIME_DATAREF, night.SPEED_DATAREF} and len(sim.reads) == 200
    p.lines.way = 1
    known = len(p.lines.ground_at)
    for _ in range(100):
        sim.frame(1 / 60, 8.0)
    shown = sum(data[1] >= 0 for _o, _p, data in laid(sim))
    assert sim.moves - moves == 100 and sim.sets - sets <= 100 * shown
    assert sim.probes - probes <= 2 * (len(p.lines.ground_at) - known)           # each grid point probed once
    assert len(sim.loads) == 1


def test_stands_still_in_pause(sim, tmp_path):
    p = rolling(sim, tmp_path)
    for y in (3.0, 6.0):
        p.ground_next = 0.0
        p.ground_tick(live(y=y, gs=15.0))
    sim.frame(0.05, 8.0)
    at, moves = place(sim), sim.moves
    for _ in range(100):
        sim.frame(0.0, 8.0)
    assert place(sim) == at and sim.moves == moves
    sim.frame(0.05, 8.0)
    assert sim.moves == moves + 1


def test_stops_at_the_end_of_the_route(sim, tmp_path):
    p = rolling(sim, tmp_path, y=520.0)
    for y in range(523, 600, 3):
        p.ground_next = 0.0
        p.ground_tick(live(y=float(y), gs=15.0))
        for _ in range(20):
            sim.frame(0.02, 8.0)
            assert place(sim)[2] + half(p) <= 600.01
    assert place(sim)[2] == pytest.approx(600.0 - half(p), abs=0.01)


@pytest.mark.parametrize("dark", [False, True])
def test_a_new_route_has_one_ball(sim, tmp_path, dark):
    p = rolling(sim, tmp_path, dark)
    p.route_given = {"version": 2, "kind": "departure", "line": EAST}
    go(p, live(hdg=90.0))
    one(sim)
    x, _up, north = place(sim)
    assert (x, north) == pytest.approx((50.0, 0.0), abs=0.05)
    sim.frame(0.02, 0.0)
    assert list(sim.scheduled.values()) == [-1.0]


def test_after_a_shift_of_the_local_axes_the_ground_is_probed_again(sim, tmp_path):
    p = rolling(sim, tmp_path, y=2.0)
    probes = sim.probes
    sim.ref["sim/flightmodel/position/lat_ref"] = 37.0
    sim.height = lambda x, z: 3.0
    go(p, live(y=2.0))
    one(sim)
    assert sim.probes > probes
    assert place(sim)[1] == pytest.approx(3.0 + night.Wheel.LINE_LIFT_M, abs=0.01)


@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("how", ["clear_line", "close", "disable"])
def test_everything_given_back(sim, tmp_path, dark, how):
    p = rolling(sim, tmp_path, dark)
    for _ in range(2):                                         # twice is no harm
        if how == "disable":
            p.ground.close()
            p.lines.close()
        else:
            getattr(p.lines, how)()
        nothing(sim)
        assert bool(sim.objects) is bool(sim.refs_made) is (how == "clear_line")


def test_a_failing_route_gives_nothing_and_is_tried_again(sim, tmp_path, monkeypatch):
    p = plugin(tmp_path)

    def broken(*args):
        raise RuntimeError("broken")

    monkeypatch.setattr(p.lines, "attach", broken)
    for _ in range(30):
        p.ground_next = 0.0
        p.ground_tick(live())
    nothing(sim)
    assert p.lines.gl_failed
    monkeypatch.undo()
    for module in (groundline, TS):
        monkeypatch.setattr(module, "xp", sim)
    now = time.monotonic()
    monkeypatch.setattr(groundline.time, "monotonic", lambda: now + 16.0)
    go(p, live())
    one(sim)


@pytest.mark.parametrize("dark", [False, True])
def test_a_failing_frame_releases_at_the_next_tick(sim, tmp_path, monkeypatch, dark):
    p = rolling(sim, tmp_path, dark)
    for y in (3.0, 6.0):
        p.ground_next = 0.0
        p.ground_tick(live(y=y, gs=15.0))

    def broken(*args):
        raise RuntimeError("broken")

    monkeypatch.setattr(p.lines, "place", broken)
    sim.frame(0.05, 8.0)                                       # does not destroy its own loop, and stops
    assert list(sim.scheduled.values()) == [0] and p.lines.at is None and not sim.live_inst
    monkeypatch.undo()
    for module in (groundline, TS):
        monkeypatch.setattr(module, "xp", sim)
    p.ground_next = 0.0
    p.ground_tick(live(y=6.0))
    nothing(sim)


def test_an_object_that_is_still_loading(sim, tmp_path):
    sim.hold = True
    p = rolling(sim, tmp_path)
    for _ in range(3):
        p.ground_next = 0.0
        p.ground_tick(live())
        sim.frame(0.05, 0.0)
    assert len(sim.loads) == 1 and not sim.live_inst
    sim.arrive()
    one(sim)
    assert place(sim)[2] == pytest.approx(50.0, abs=0.05)
    p.lines.close()
    sim.hold = True
    p.lines.gl_failed = False
    ticks(p)
    p.lines.close()                                        # closed before it arrives: given back at once
    sim.arrive()
    nothing(sim)
    assert not sim.objects and not sim.refs_made


def test_time_per_frame(sim, tmp_path):
    p = rolling(sim, tmp_path, y=2.0)
    frames = 20000
    (loop,) = sim.loops.values()
    p.lines.way = 1
    sim.ref[night.SPEED_DATAREF] = 8.0

    class Forget(list):
        def append(self, value):
            pass

    sim.reads = Forget()
    start = time.perf_counter()
    for _ in range(frames):
        sim.ref[night.TIME_DATAREF] += 0.001
        loop(0.001, 0.001, 0, None)
    us = (time.perf_counter() - start) / frames * 1e6
    print("ball: %.2f us per frame" % us)
    assert us < 100.0


# -- the settings: colours, size, distance, brightness


def ticks(p, now=None, n=5):
    for _ in range(n):
        p.ground_next = 0.0
        p.ground_tick(now or live())


def test_the_start_values(sim, tmp_path):
    p = test_groundline.plugin(tmp_path)
    assert [p.cfg[k] for k in ("ball_day", "ball_night", "ball_size", "ball_dist", "ball_bright", "ball_glow")] == [
        "blue", "green", 30, 10.0, 50, 50]


def saved(tmp_path, **values):
    TS.write_prefs(os.path.join(str(tmp_path), "Output", "preferences", "TarmacSync.prf"), values)


def test_the_settings_are_saved_and_read_back_and_old_line_settings_are_ignored(sim, tmp_path):
    saved(tmp_path, ground_len="300", ground_mode="adaptive", ball_mode="adaptive")
    def new():
        q = plugin(tmp_path)
        q.load_cfg()                                            # as at the start: all from the file
        return q

    p = new()
    assert p.cfg["ball_dist"] == 10.0
    for name, value in (("ball_day", "yellow"), ("ball_night", "white")):
        assert p.settings_act(name, value)
    for name, value in (("ball_size", 80), ("ball_dist", 62.37), ("ball_bright", 90), ("ball_glow", 75)):
        was = new().cfg[name]
        p.settings_act(name, value)
        assert new().cfg[name] == was                           # saved when the slider is let go
        assert p.settings_act(name + "_save", None)
    p.settings_act("ball_day", "pink")
    with open(p.prf_path("TarmacSync.prf"), encoding="utf-8") as f:
        assert "ball_dist 62.37\n" in f.read()
    view = TS.SettingsView(new())
    assert (view.ball_day, view.ball_night, view.ball_size, view.ball_dist, view.ball_bright, view.ball_glow) == (
        "yellow", "white", 80, 62.37, 90, 75)
    assert new().lines.glow == 75


@pytest.mark.parametrize("key, bad", [("ball_day", "pink"), ("ball_night", "Blue"), ("ball_dist", "120,5"),
                                      ("ball_size", "9"), ("ball_size", "101"), ("ball_size", "abc"),
                                      ("ball_dist", "9.9"), ("ball_dist", "100.1"), ("ball_dist", "nan"),
                                      ("ball_bright", "9"), ("ball_bright", "101"), ("ball_bright", "inf"),
                                      ("ball_glow", "9"), ("ball_glow", "101"), ("ball_glow", "much")])
def test_a_wrong_value_in_the_file_is_the_start_value(sim, tmp_path, key, bad):
    want = test_groundline.plugin(tmp_path).cfg[key]
    saved(tmp_path, **{key: bad})
    assert test_groundline.plugin(tmp_path).cfg[key] == want


# -- the object and its picture
def unpng(data):
    """(width, height, rows of RGBA bytes) of one of our PNG files."""
    at, chunks = 8, {}
    while at < len(data):
        size, kind = struct.unpack(">I4s", data[at:at + 8])
        chunks[kind] = data[at + 8:at + 8 + size]
        at += 12 + size
    width, height = struct.unpack(">II", chunks[b"IHDR"][:8])
    raw = zlib.decompress(chunks[b"IDAT"])
    stride = width * 4 + 1
    return width, height, [raw[y * stride + 1:(y + 1) * stride] for y in range(height)]


@pytest.fixture(scope="module")
def made():
    name, content = night.files()
    obj = Wheel3D(name, content[name].decode("ascii"))
    day = next(v for k, v in content.items() if k.endswith(".png") and not k.endswith("_lit.png"))
    lit = next(v for k, v in content.items() if k.endswith("_lit.png"))
    return obj, unpng(day), unpng(lit)


def quad(obj, size, look, piece=0):
    (got,) = obj.shown([float(piece), float(size), float(look), 1.0])
    return got


def pixel(picture, obj, look, r):
    """RGBA of a look at r radii east of the middle of the wheel."""
    corners = quad(obj, night.SIZES - 1, look, 1)             # the middle: across the centre of the look
    us, vs = [c[6] for c in corners], [c[7] for c in corners]
    half = max(c[0] for c in corners)
    u = (min(us) + max(us)) / 2 + r * night.size_radius(night.SIZES - 1) / half * (max(us) - min(us)) / 2
    width, height, rows = picture
    x, y = int(u * width), int((1.0 - (min(vs) + max(vs)) / 2) * height)
    return tuple(rows[y][x * 4:x * 4 + 4])


def test_the_object_is_flat_its_top_is_the_instance_and_faces_up(made):
    obj = made[0]
    assert {v[1] for v in obj.vt} == {0.0} and {v[3:6] for v in obj.vt} == {(0.0, 1.0, 0.0)}
    keys = [r[0] for r in obj.rows]
    assert "GLOBAL_no_shadow" in keys and ["ATTR_poly_os", "2"] in obj.rows and "ATTR_draped" not in keys
    assert ["ATTR_light_level", "0", "1", night.LIGHT_REF, "5000"] in obj.rows
    for first, count, _h in obj.pieces:
        for i in range(first, first + count, 3):
            (ax, _a, az), (bx, _b, bz), (cx, _c, cz) = (obj.vt[k][:3] for k in obj.idx[i:i + 3])
            assert (bx - ax) * (cz - az) - (bz - az) * (cx - ax) > 0          # clockwise from above (x east, z south)


def bend(radius):
    """North 100 m, a quarter circle to the east of this radius, then east."""
    out = [ll(0.0, float(v)) for v in range(0, 100, 2)]
    out += [ll(radius * (1 - math.cos(math.pi / 2 * k / 60)), 100 + radius * math.sin(math.pi / 2 * k / 60))
            for k in range(61)]
    return out + [ll(radius + float(v), 100.0 + radius) for v in range(2, 200, 2)]


@pytest.mark.parametrize("look", [0, 17, 45, 63])
def test_one_shape_shown_for_every_piece_size_and_look(made, look):
    obj = made[0]
    for piece in range(len(night.BENDS) + 1):
        widths = []
        for size in range(night.SIZES):
            corners = quad(obj, size, look, piece)
            xs, vs = [c[0] for c in corners], [c[7] for c in corners]
            widths.append(max(xs) - min(xs))
            assert widths[-1] == pytest.approx(2 * night.size_radius(size) * night.GLOW_R * 32 / 30, abs=2e-4)
            assert (min(vs) == max(vs)) is (piece != 0)                 # the middle: one line across the look
        assert all(1.15 < b / a < 1.19 for a, b in zip(widths[8:], widths[9:]))
        assert not obj.shown([float(piece), -1.0, float(look), 1.0])    # too small: nothing
    assert night.GLOW_R == 1.6                                           # narrow beside the wheel


def resize(p, cm):
    p.settings_act("ball_size", cm)
    p.settings_act("ball_size_save", None)                  # taken over when the slider is let go


def straight(sim, tmp_path, dist=100.0, **kw):
    p = rolling(sim, tmp_path, dark=False, dist=dist, **kw)
    resize(p, 70)
    return p


@pytest.mark.parametrize("dist", [10.0, 34.0, 66.0, 100.0])
@pytest.mark.parametrize("cm", [30, 70, 100])
def test_from_the_cockpit_longer_than_wide_growing_with_the_distance(sim, tmp_path, dist, cm):
    p = straight(sim, tmp_path, dist=dist, y=2.0)
    resize(p, cm)
    pts = [w for _n, _x, _z, w in shape(sim)]
    long_ = max(-w[2] for w in pts) - min(-w[2] for w in pts)
    wide = max(w[0] for w in pts) - min(w[0] for w in pts)
    want = max((night.MIDDLE + night.END_R) / night.GLOW_R, dist / night.LOOKS_LONG)
    r = night.size_radius(int(instance(sim)[2][0]))
    wide *= 30 / 32.0                                        # the glow itself, without the margin of its cell
    assert long_ / wide == pytest.approx(want, abs=max(0.45, night.PIECE * r / wide))
    eye = dist + 1.5                                         # an A321: 5.5 m up, 1.5 m ahead of the nose wheel
    if dist >= 34.0:
        assert long_ * 5.46 / eye > 0.9 * wide                # on the screen at least about as high as wide, glow and all


@pytest.mark.parametrize("line", [NORTH, bend(15.0), bend(25.0), bend(60.0)], ids=["straight", "R15", "R25", "R60"])
def test_the_pieces_meet_without_a_chink_or_an_overlap(sim, tmp_path, line):
    p = straight(sim, tmp_path, line=line, y=10.0)
    worst = 0.0
    for cm in (70, 100):
        resize(p, cm)
        for start in range(80, 150, 3):
            p.lines.ball_s = float(start)
            p.lines.send()
            got = [(pos, obj.shown(data)[0]) for obj, pos, data in laid(sim) if data[1] >= 0]
            ends = []                                   # of every piece: its corners on the ground, seen from above
            for pos, q in got:
                ends.append([(w[0], w[2]) for w in (corner(pos, c[0], c[2]) for c in (q[0], q[1], q[2], q[5]))])
            middles_, (first, last) = ends[:-2], ends[-2:]
            edges = []
            for fl, fr, br, bl in middles_:             # (left, right) as driven: a turned piece is swapped back
                edges.append(((fl, fr), (bl, br)))
            def apart(a, b):
                return min(max(math.dist(a[0], b[0]), math.dist(a[1], b[1])),
                           max(math.dist(a[0], b[1]), math.dist(a[1], b[0])))
            for one_, two in zip(edges, edges[1:]):
                worst = max(worst, min(apart(a, b) for a in one_ for b in two))
            for end_, other in ((first, edges[0]), (last, edges[-1])):
                worst = max(worst, min(apart((end_[3], end_[2]), b) for b in other))
    print("MEET %s: the edges of two pieces at most %.1f cm apart" % (len(line), 100 * worst))
    assert worst < 0.025


def ground(kind):
    return {"flat": lambda x, z: 0.0, "uphill 3 %": lambda x, z: 0.03 * -z, "across 3 %": lambda x, z: 0.03 * x,
            "crease 2 %": lambda x, z: 0.02 * max(0.0, -z - 101.3), "crest 4 %": lambda x, z: -0.02 * abs(-z - 101.3),
            "hollow 4 %": lambda x, z: 0.02 * abs(-z - 101.3)}[kind]


@pytest.mark.parametrize("kind", ["flat", "uphill 3 %", "across 3 %", "crease 2 %", "crest 4 %", "hollow 4 %"])
def test_over_its_whole_length_the_top_is_4_cm_above_the_ground(sim, tmp_path, kind):
    sim.height = ground(kind)
    p = straight(sim, tmp_path, y=2.0)
    for cm in (30, 70, 100):
        resize(p, cm)
        heights = [w[1] - sim.height(w[0], w[2]) for _n, _x, _z, w in shape(sim)]
        print("MEET %s, %d cm: %.1f .. %.1f cm above the ground" % (kind, cm, 100 * min(heights), 100 * max(heights)))
        assert 0.02 < min(heights) and max(heights) < 0.06
        if kind in ("flat", "uphill 3 %", "across 3 %"):
            assert min(heights) == pytest.approx(0.04, abs=3e-4) and max(heights) == pytest.approx(0.04, abs=3e-4)


@pytest.mark.parametrize("radius", [15.0, 30.0])
def test_in_a_bend_it_follows_the_line(sim, tmp_path, radius):
    p = straight(sim, tmp_path, line=bend(radius), y=10.0)
    resize(p, 100)
    n, worst = p.lines, 0.0
    for start in range(84, 140, 2):
        n.ball_s = float(start)
        n.send()
        for _k, _x, _z, w in shape(sim, wide=0.0):
            found = n.path.locate(*n.proj(LAT - w[2] / KY, LON + w[0] / KX))
            worst = max(worst, abs(found[1]))
    print("MEET bend of %d m: the middle at most %.1f cm beside the line" % (radius, 100 * worst))
    assert worst < 0.05


def test_4_cm_up_all_along_a_rolling_route(sim, tmp_path):
    sim.height = lambda x, z: 0.5 * math.sin(z / 20.0)
    sim.ref[night.SPEED_DATAREF] = 8.0
    p = rolling(sim, tmp_path, dark=False, dist=10.0, y=2.0)
    nose = 2.0
    for frame in range(2000):
        nose = min(590.0, nose + 0.4)
        sim.ref[night.TIME_DATAREF] += 0.05
        if frame % 8 == 0:
            p.ground_next = 0.0
            p.ground_tick(live(y=nose))
        sim.frame(0.0)
        if frame % 5 == 0:
            heights = [w[1] - sim.height(w[0], w[2]) for _n, _x, _z, w in shape(sim)]
            assert not heights or (0.02 < min(heights) and max(heights) < 0.06), frame
    assert place(sim)[2] == pytest.approx(600.0 - half(p), abs=0.01)


@pytest.mark.parametrize("y", [0.0, 300.0, 590.0, 600.0])
def test_all_of_it_stays_between_the_start_and_the_end_of_the_route(sim, tmp_path, y):
    p = straight(sim, tmp_path, y=y)
    for cm in (10, 100):
        resize(p, cm)
        for metres in (0.0, 1.0, 599.0, 900.0):
            p.lines.ball_s = metres
            p.lines.send()
            norths = [-w[2] for _n, _x, _z, w in shape(sim)] or [p.lines.on_route()]
            assert min(norths) >= -0.005 and max(norths) <= 600.005, (cm, metres)


@pytest.mark.parametrize("colour", list(night.COLOURS))
def test_the_picture_is_a_wheel_with_a_white_light_in_it_and_a_wide_glow(made, colour):
    obj, day, lit = made
    look = night.look_index(colour, 10, 50)
    rgb = night.COLOURS[colour]
    assert pixel(day, obj, look, 0.0) == (255, 255, 255, 178)
    assert pixel(day, obj, look, 0.75) == rgb + (178,)
    alphas = [pixel(day, obj, look, r)[3] for r in (1.05, 1.2, 1.35, 1.5, 1.75)]
    assert 0 < alphas[3] < alphas[2] < alphas[1] < alphas[0] < 178 and alphas[4] == 0
    assert pixel(day, obj, look, 1.2)[:3] == rgb
    r, g, b, a = pixel(lit, obj, look, 1.2)                                     # lit: dimmed by the alpha, no square
    assert a == 255 and pixel(lit, obj, look, 1.75)[:3] == (0, 0, 0)
    assert (r, g, b) == tuple((c * pixel(day, obj, look, 1.2)[3] + 127) // 255 for c in rgb)


@pytest.mark.parametrize("colour", list(night.COLOURS))
@pytest.mark.parametrize("dark", [False, True])
def test_the_chosen_colour_at_once_also_in_pause(sim, tmp_path, dark, colour):
    p = rolling(sim, tmp_path, dark=dark)
    p.settings_act("ball_night" if dark else "ball_day", colour)
    ticks(p, n=1)                                       # one loop, no waiting
    assert look_of(sim)[0] == colour
    p.settings_act("ball_day" if dark else "ball_night", "yellow")       # the other time of day: not now
    ticks(p, n=1)
    assert look_of(sim)[0] == colour


def test_the_glow_slider_changes_only_the_glow(sim, made, tmp_path):
    obj, day, _lit = made
    p = rolling(sim, tmp_path, dark=False)
    p.settings_act("ball_bright", 10)
    p.settings_act("ball_bright_save", None)
    seen = []
    for percent in range(10, 101):
        p.settings_act("ball_glow", percent)
        p.settings_act("ball_glow_save", None)
        ticks(p, n=1)
        size, look, light = instance(sim)[2]
        seen.append((pixel(day, obj, int(look), 1.15)[3], size, light, pixel(day, obj, int(look), 0.5)))
    assert all(a[0] <= b[0] and a[1:] == b[1:] for a, b in zip(seen, seen[1:]))
    assert len({v[0] for v in seen}) >= 5 and seen[0][0] < seen[40][0] < seen[-1][0] and seen[-1][0] > 2 * seen[0][0]


def test_brighter_over_the_whole_slider_and_never_larger(sim, made, tmp_path):
    obj, day, _lit = made
    seen = {}
    for dark in (False, True):
        p = rolling(sim, tmp_path, dark=dark)
        for percent in range(10, 101):
            p.settings_act("ball_bright", percent)
            p.settings_act("ball_bright_save", None)
            ticks(p, n=1)
            size, look, light = instance(sim)[2]
            seen[dark, percent] = size, light, pixel(day, obj, int(look), 0.75)[3], pixel(day, obj, int(look), 1.2)[3]
        p.lines.close()
    for dark in (False, True):
        row = [seen[dark, k] for k in range(10, 101)]
        assert all(a[0] == b[0] and a[1] < b[1] and a[2] <= b[2] and a[3] <= b[3] for a, b in zip(row, row[1:]))
        assert (row[0][2], row[-1][2]) == (178, 255) and row[-1][3] > row[0][3] + 20
    assert seen[False, 100][1] == pytest.approx(1.0) and seen[True, 100][1] == pytest.approx(night.NIGHT_PART)
    assert seen[False, 10][1] == pytest.approx(0.7)


@pytest.mark.parametrize("cm", [10, 70, 100])
def test_the_size_on_the_instance_is_that_of_the_slider(sim, tmp_path, cm):
    for ahead in (10.0, 34.0, 100.0):
        p = rolling(sim, tmp_path, dark=False, dist=ahead)
        p.settings_act("ball_size", cm)
        p.settings_act("ball_size_save", None)
        ticks(p, n=1)
        want = cm / 200.0 * ahead / 100.0                                   # radius
        assert night.size_radius(int(instance(sim)[2][0])) == pytest.approx(want, rel=0.085), ahead
        p.lines.close()


def size_of(p):
    """The diameter of the ball in metres, as it is drawn."""
    return 2.0 * p.lines.radius_m()


@pytest.mark.parametrize("cm", [10, 68, 100])
def test_smaller_the_closer_to_the_nose_wheel_and_the_slider_size_at_100_m(sim, tmp_path, cm):
    for ahead in (10.0, 25.0, 50.0, 100.0):
        p = rolling(sim, tmp_path, dark=False, dist=ahead)
        p.settings_act("ball_size", cm)
        p.settings_act("ball_size_save", None)
        assert size_of(p) == pytest.approx(cm / 100.0 * ahead / 100.0, rel=1e-3), ahead
        p.lines.close()


def test_the_size_has_no_jumps_speeding_up_braking_and_at_the_end_of_the_route(sim, tmp_path):
    p = rolling(sim, tmp_path, dark=False, dist=10.0)
    seen = [size_of(p)]
    north, kt = 0.0, 0.0
    for frame in range(4000):                                       # 20 a second: up to 28 kt, braking, to the end
        kt = min(28.0, kt + 0.2) if frame < 600 else max(6.0, kt - 0.3)
        north = min(530.0, north + kt * KT * 0.05)
        sim.ref[night.SPEED_DATAREF] = kt * KT if north < 530.0 else 0.0
        sim.ref[night.TIME_DATAREF] += 0.05
        if frame % 10 == 0:
            p.ground_next = 0.0
            p.ground_tick(live(y=north, gs=kt))
        sim.frame(0.0)
        seen.append(size_of(p))
    assert max(seen) > 0.25 > seen[-1]                              # grew with the speed, gone small at the end
    assert max(abs(b - a) for a, b in zip(seen, seen[1:])) < 0.01   # less than a centimetre a frame


def light_of(colour):
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in (c / 255.0 for c in colour)]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


@pytest.mark.parametrize("colour", list(night.COLOURS))
def test_the_colour_stays_the_chosen_one_and_the_middle_gets_hot(colour):
    hue = colorsys.rgb_to_hsv(*(c / 255.0 for c in night.COLOURS[colour]))[0]
    for up in (0.0, 0.5, 1.0):
        for r in (0.95, 2.0):                                   # the rim of the wheel and the glow
            h, s, _v = colorsys.rgb_to_hsv(*(x / 255.0 for x in night.texel((colour, up, 1.0), r)[:3]))
            if colour != "white":
                assert abs(h - hue) * 360.0 < 5.0 and s > 0.6
    assert light_of(night.texel((colour, 1.0, 1.0), 0.6)[:3]) > light_of(night.texel((colour, 0.0, 1.0), 0.6)[:3])


@pytest.mark.parametrize("vis_m, want", [(None, 40.0), (float("nan"), 40.0), (-1.0, 40.0), (20000.0, 40.0),
                                         (5000.0, 40.0), (2600.0, 70.0), (200.0, 100.0), (0.0, 100.0),
                                         (float("inf"), 40.0)])
def test_brighter_in_poor_visibility(vis_m, want):
    assert night.bright_for(40, vis_m) == pytest.approx(want)


def test_the_visibility_of_x_plane_reaches_the_wheel(sim, tmp_path):
    p = rolling(sim, tmp_path, dark=False)
    p.settings_act("ball_bright", 10)
    p.settings_act("ball_bright_save", None)

    def light():
        ticks(p, n=1)
        return instance(sim)[2][2]

    assert light() == pytest.approx(0.7)                    # no such dataref: the slider
    seen = []
    for metres in range(6000, 100, -50):
        sim.ref[VIS] = metres / 1609.344
        seen.append(light())
    assert seen[0] == pytest.approx(0.7) and seen[-1] == pytest.approx(1.0) and seen == sorted(seen)
    sim.ref[VIS] = 200.0 / 1609.344
    light()
    p.settings_act("ball_bright", 20)                       # let go: the weather still counts
    p.settings_act("ball_bright_save", None)
    assert instance(sim)[2][2] == pytest.approx(1.0)
    sim.ref[VIS] = float("nan")
    assert light() < 0.8


def test_the_datarefs_answer_what_the_instance_was_given(sim, tmp_path):
    rolling(sim, tmp_path)
    assert [sim.refs_made[r](r) for r in REFS[1:]] == instance(sim)[2]


def test_no_dataref_is_looked_up_per_frame(sim, tmp_path):
    rolling(sim, tmp_path)
    sim.frame(1 / 60, 5.0)
    sim.finds.clear()
    for _ in range(50):
        sim.frame(1 / 60, 5.0)
    assert not sim.finds


def test_the_object_is_written_once_and_kept(sim, tmp_path):
    p = rolling(sim, tmp_path, dark=False)
    folder = tmp_path.joinpath(*groundline.FOLDER)
    before = {n: os.stat(folder / n).st_mtime_ns for n in os.listdir(folder)}
    p.route_given = {"version": 2, "kind": "departure", "line": EAST}
    go(p, live(hdg=90.0))
    one(sim)
    assert len(sim.loads) == 1 and {n: os.stat(folder / n).st_mtime_ns for n in os.listdir(folder)} == before
    stale = folder / "wheel_0123456789ab.obj"
    stale.write_text("x")
    p.lines.close()
    ticks(p)
    assert not stale.exists() and {n: os.stat(folder / n).st_mtime_ns for n in os.listdir(folder)} == before


def test_old_files_of_earlier_versions_go_and_nothing_else(sim, tmp_path):
    folder = tmp_path.joinpath(*groundline.FOLDER)
    folder.mkdir(parents=True)
    ours = ("route_ball.obj", "route_ball_day.obj", "route_night.png", "route_night_lit.png", "route_darkblue_lit.png",
            "ball_1_1.obj", "ball_blue.png", "ball_green_lit.png", "ball_yellow.png", "ball_white_lit.png")
    theirs = ("other.obj", "ball.obj", "ball_red.png", "route_darkblue.png", "line_5.obj", "ball_blue.png.bak")
    for name in ours + theirs:
        (folder / name).write_text("x")
    rolling(sim, tmp_path, dark=False)
    assert sorted(n for n in os.listdir(folder) if not night.NEW_FILES.match(n)) == sorted(theirs)


def test_the_distance_moves_the_ball(sim, tmp_path):
    p = rolling(sim, tmp_path, y=2.0)
    for metres in (100.0, 10.0, 37.5):
        p.settings_act("ball_dist", metres)
        ticks(p, live(y=2.0), 1)
        for _ in range(900):
            sim.frame(1 / 60, 0.0)
        assert place(sim)[2] == pytest.approx(2.0 + metres, abs=0.02)


def drive(p, sim, fps, seconds, speed_at, nose, phase=0.4):
    """Frames with a tick every 0.4 s; speed_at(t) in m/s, below 0 is backwards.  Returns [(ball - (nose + 50), step
    of the ball, speed)] of every frame."""
    dt, due, last, out = 1.0 / fps, phase, place(sim)[2], []
    for i in range(int(fps * seconds)):
        speed = speed_at(i * dt)
        nose += speed * dt
        sim.ref[night.TIME_DATAREF] += dt
        sim.ref[night.SPEED_DATAREF] = abs(speed)
        due -= dt
        if due <= 1e-9:
            due += 0.4
            p.ground_next = 0.0
            p.ground_tick(live(y=nose))
        sim.frame(0.0)
        north = place(sim)[2]
        out.append((north - nose - p.cfg["ball_dist"], north - last, speed))
        last = north
    return out


@pytest.mark.parametrize("phase", [0.1, 0.25, 0.4])
@pytest.mark.parametrize("speed", [0.3, 1.2])
@pytest.mark.parametrize("fps", [20, 30, 60])
def test_backwards_without_first_rolling_forward(sim, tmp_path, fps, speed, phase):
    p = rolling(sim, tmp_path, dist=100.0, y=100.0)
    drive(p, sim, fps, 2.0, lambda t: 0.0, 100.0)               # standing at the gate
    out = drive(p, sim, fps, 6.0, lambda t: -speed, 100.0, phase)
    errors, steps = [e for e, _s, _v in out], [s for _e, s, _v in out]
    print("back %.1f m/s %d fps: %+.3f %+.3f m, fastest %.2f x" %
          (speed, fps, min(errors), max(errors), -min(steps) * fps / speed))
    assert max(steps) <= 0.001                                  # never forward
    assert max(abs(e) for e in errors) <= speed * 0.4 + 0.01
    assert -min(steps) <= speed / fps * 2.0
    assert max(abs(e) for e in errors[-fps:]) < 0.03


@pytest.mark.parametrize("phase", [0.1, 0.2, 0.3, 0.4])
@pytest.mark.parametrize("fps", [20, 30, 60])
def test_pulling_away_and_braking_stay_close(sim, tmp_path, fps, phase):
    p = rolling(sim, tmp_path, dist=100.0, y=2.0)
    drive(p, sim, fps, 2.0, lambda t: 0.0, 2.0)

    def speed(t):                                              # 0.5 m/s2 up to 8 m/s, 1 m/s2 down
        return max(0.0, min(0.5 * t, 8.0, 8.0 - (t - 20.0)))

    errors = [e for e, _s, _v in drive(p, sim, fps, 32.0, speed, 2.0, phase)]
    print("forward %d fps: %+.3f %+.3f m" % (fps, min(errors), max(errors)))
    assert -0.12 < min(errors) and max(errors) < 0.05


@pytest.mark.parametrize("dark", [False, True])
def test_the_tick_holds_the_ball_at_the_end_of_the_route(sim, tmp_path, dark):
    p = rolling(sim, tmp_path, dark, y=580.0)
    assert place(sim)[2] == pytest.approx(600.0 - half(p), abs=0.01)
    for y in (585.0, 590.0):
        p.ground_next = 0.0
        p.ground_tick(live(y=y, gs=10.0))
        sim.frame(0.4, 5.0)
        assert place(sim)[2] == pytest.approx(600.0 - half(p), abs=0.01)


# -- the distance follows the speed: start + (100 - start) * ease(speed / top speed)
KT = 1852.0 / 3600.0                            # m/s of one knot


def test_the_distance_by_the_speed():
    f = night.ahead_m
    for start in (10.0, 50.0, 66.6, 100.0):
        assert f(start, 0.0, 30.0) == start
        assert f(start, 15.0, 30.0) == pytest.approx((start + 100.0) / 2)
        assert f(start, 11.0, 22.0) == pytest.approx((start + 100.0) / 2)
        assert f(start, 30.0, 30.0) == f(start, 45.0, 30.0) == 100.0
        values = [f(start, k / 100.0, 30.0) for k in range(3501)]
        assert all(0.0 <= b - a <= 0.08 for a, b in zip(values, values[1:]))       # no steps
    assert {f(100.0, k / 10.0, 22.0) for k in range(400)} == {100.0}


def run(p, sim, fps, seconds, speed_at, nose=2.0, slider=None):
    """Frames with a tick every 0.4 s, speed_at(t) in m/s.  Returns [(ball - nose, step of the ball)] of every frame."""
    dt, due, last, out = 1.0 / fps, 0.4, place(sim)[2], []
    for i in range(int(round(fps * seconds))):
        speed = speed_at(i * dt)
        nose += speed * dt
        sim.ref[night.TIME_DATAREF] += dt
        sim.ref[night.SPEED_DATAREF] = speed
        due -= dt
        moved = slider is not None and slider(i * dt) != p.cfg["ball_dist"]
        if moved:
            p.settings_act("ball_dist", slider(i * dt))         # it asks for a tick at once
        if due <= 1e-9 or moved:
            due = due + 0.4 if due <= 1e-9 else due
            p.ground_next = 0.0
            p.ground_tick(live(y=nose))
        sim.frame(0.0)
        north = place(sim)[2]
        out.append((north - nose, north - last))
        last = north
    return out


def taxibot(tmp_path, state):
    path = os.path.join(str(tmp_path), TS.TAXI_FILE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"t": time.time(), "taxibot": state}, f)


@pytest.mark.parametrize("state, top", [(None, 30.0), ("ready", 30.0), ("wait", 30.0), ("on", 22.0)])
def test_top_speed_22_behind_the_taxibot_else_30(sim, tmp_path, state, top):
    taxibot(tmp_path, state)
    p = rolling(sim, tmp_path, dark=False, dist=10.0, y=2.0)
    for kt, want in ((0.0, 10.0), (top / 2, 55.0), (top, 100.0), (top + 5, 100.0)):
        ahead, _ = run(p, sim, 30, 10.0, lambda t: kt * KT, nose=2.0)[-1]
        assert ahead == pytest.approx(want, abs=0.3), (state, kt)


def test_the_taxibot_coming_and_going_is_smooth(sim, tmp_path, monkeypatch):
    p = rolling(sim, tmp_path, dark=False, dist=50.0, y=2.0)
    speed, fps = 11.0 * KT, 30
    run(p, sim, fps, 10.0, lambda t: speed)
    before = 50.0 + 50.0 * (11 / 30) ** 2 * (3 - 2 * 11 / 30)
    nose = 2.0 + speed * 10.0
    for state, want in (("on", 75.0), (None, before)):
        if state:
            taxibot(tmp_path, state)
        else:
            os.remove(os.path.join(str(tmp_path), TS.TAXI_FILE))
            p.tug_seen = p.bot_seen = None
        out = run(p, sim, fps, 10.0, lambda t: speed, nose=nose)
        nose += speed * 10.0
        steps = [s for _a, s in out]
        assert out[-1][0] == pytest.approx(want, abs=0.3)
        assert max(abs(b - a) for a, b in zip(steps, steps[1:])) < 1.5      # no jump
        assert max(abs(s) for s in steps) < 2.0


@pytest.mark.parametrize("fps", [20, 30, 60])
@pytest.mark.parametrize("what", ["pulling away", "braking", "hard braking", "unsteady", "slider"])
def test_smooth_while_the_speed_or_the_slider_changes(sim, tmp_path, fps, what):
    p = rolling(sim, tmp_path, dark=False, dist=10.0, y=2.0)
    base = {"pulling away": 0.0, "braking": 8.0, "hard braking": 8.0, "unsteady": 6.0, "slider": 4.0}[what]
    run(p, sim, fps, 10.0, lambda t: base)
    speed = {"pulling away": lambda t: min(1.0 * t, 8.0), "braking": lambda t: max(0.0, 8.0 - 1.0 * t),
             "hard braking": lambda t: max(0.0, 8.0 - 3.0 * t),
             "unsteady": lambda t: 6.0 + 0.5 * math.sin(2 * math.pi * t), "slider": lambda t: 4.0}[what]
    drag = (lambda t: min(100.0, 10.0 + 30.0 * t)) if what == "slider" else None      # to 100 in 3 s
    out = run(p, sim, fps, 16.0, speed, nose=2.0 + base * 10.0, slider=drag)
    steps = [s * fps for _a, s in out]                          # m/s of the ball
    rate = max(abs(b - a) * fps for a, b in zip(steps, steps[1:]))
    print("%s %d fps: ball %.1f .. %.1f m/s, change %.0f m/s2" % (what, fps, min(steps), max(steps), rate))
    assert max(abs(b - a) for a, b in zip(steps, steps[1:])) < 3.0
    assert min(a for a, _s in out) > 9.0 and max(a for a, _s in out) < 101.0
    end = 100.0 if what == "slider" else 10.0
    assert out[-1][0] == pytest.approx(night.ahead_m(end, speed(100.0) / KT, 30.0), abs=2.0 if what == "unsteady" else 0.6)


def test_the_distance_stops_at_the_end_of_the_route(sim, tmp_path):
    p = rolling(sim, tmp_path, dark=False, dist=50.0, y=530.0)
    out = run(p, sim, 30, 4.0, lambda t: min(3.0 * t, 8.0), nose=530.0)
    assert place(sim)[2] == pytest.approx(600.0 - half(p), abs=0.01)
    assert all(a + 530.0 <= 600.0 + 8.0 * 4 + 0.01 and s >= -0.01 for a, s in out)


def test_a_route_that_appears_while_taxiing_has_the_ball_at_its_distance_at_once(sim, tmp_path):
    sim.ref[night.SPEED_DATAREF] = 15.0 * KT
    rolling(sim, tmp_path, dark=False, dist=10.0, y=2.0)
    assert place(sim)[2] == pytest.approx(57.0, abs=0.05)


def test_the_slider_at_100_is_100_at_every_speed_and_10_is_the_start():
    assert {night.ahead_m(100.0, k / 10.0, top) for k in range(400) for top in (22.0, 30.0)} == {100.0}
    assert night.RANGES["ball_dist"] == (10.0, 10.0, 100.0) and night.AHEAD_END_M == 100.0


def test_a_saved_distance_within_the_slider_stays(sim, tmp_path):
    for value, want in (("50.0", 50.0), ("10", 10.0), ("100", 100.0), ("150.0", 10.0), ("5", 10.0)):
        saved(tmp_path, ball_dist=value)
        assert test_groundline.plugin(tmp_path).cfg["ball_dist"] == want, value


@pytest.mark.parametrize("paused", [False, True])
def test_settings_while_the_window_draws_are_sent_by_the_next_tick(sim, tmp_path, monkeypatch, paused):
    p = rolling(sim, tmp_path, dark=False)
    ticks(p)                                            # standing still
    before = {n: list(v[2]) for n, v in sim.live_inst.items()}
    refused, place_ = [], sim.instanceSetPosition

    def drawing(*args):                                 # X-Plane: not allowed during a draw callback
        refused.append(args)

    monkeypatch.setattr(sim, "instanceSetPosition", drawing)
    p.settings_act("ball_day", "yellow")
    for name, value in (("ball_size", 100), ("ball_bright", 100), ("ball_glow", 100)):
        p.settings_act(name, value)
        p.settings_act(name + "_save", None)
    assert not refused
    monkeypatch.setattr(sim, "instanceSetPosition", place_)
    if paused:
        sim.frame(0.0)
    p.ground_tick(live())                               # one loop, no waiting
    shown = [(n, v[2]) for n, v in sim.live_inst.items() if v[2][1] != -1.0]        # data: piece, size, look, light
    assert shown
    for n, data in shown:
        colour, _bright, glow = night.look_parts(int(data[2]))[:3]
        assert colour == "yellow" and data != before[n]
        assert int(data[2]) == night.look_index("yellow", p.lines.bright, 100)
        assert data[3] == pytest.approx(night.opacity(p.lines.bright))
        assert night.size_radius(int(data[1])) == pytest.approx(p.lines.radius_m(), rel=0.085)
    assert p.lines.size_cm == 100 and p.lines.slider == 100 and p.lines.glow == 100


@pytest.mark.parametrize("level, want", [(0.0, night.NIGHT_PART), (1.0, 1.0), (0.5, 0.53), (0.501, 0.53)])
def test_the_part_of_the_light_follows_the_outside_light(level, want):
    assert night.day_part(level) == want


@pytest.mark.parametrize("rgb, want", [((1.0, 0.0, 0.0), 0.2126), ((0.0, 1.0, 0.0), 0.7152), ((0.0, 0.0, 1.0), 0.0722),
                                       ((2.0, 2.0, 2.0), 1.0), ((-1.0, 0.0, 0.0), 0.0), ((float("nan"), 0.0, 0.0), None)])
def test_the_outside_light_level(sim, tmp_path, rgb, want):
    p = plugin(tmp_path)
    assert p.lines.light_level() is None                                    # no such datarefs: not known
    sim.ref.update(zip(night.SKY_DATAREFS, rgb))
    assert p.lines.light_level() == (None if want is None else pytest.approx(want))


def test_no_dataref_of_the_outside_light_counts_as_not_known(sim, tmp_path, monkeypatch):
    p = plugin(tmp_path)
    monkeypatch.setattr(sim, "findDataRef", lambda name: None)
    assert p.lines.light_level() is None and p.lines.sky is None


def test_the_wheel_dims_with_the_outside_light(sim, tmp_path):
    sim.ref.update(dict.fromkeys(night.SKY_DATAREFS, 0.5))
    p = rolling(sim, tmp_path, dark=False)
    assert instance(sim)[2][2] == pytest.approx(night.light(p.lines.bright) * 0.53)

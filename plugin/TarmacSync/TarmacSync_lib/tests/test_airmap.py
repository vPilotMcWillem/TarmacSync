# -*- coding: utf-8 -*-
"""The airport map under the taxi bar: apt.dat -> shapes, the view, and a click on the aircraft through the real plugin."""
import json
import math
import os
import sys
import time
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import test_tarmacsync as T                                        # noqa: E402
from TarmacSync import main as TS                                  # noqa: E402
from TarmacSync.TarmacSync_lib import airmap as A, aptdata, barcanvas         # noqa: E402

# asphalt 0.02 x 0.02 degrees with an unpaved island, a painted taxi line (1), a line that is no taxi line (3), green lights
GROUND = """110 1 0.25 0 apron
111 52.000 3.990
111 52.020 3.990
111 52.020 4.010
113 52.000 4.010
111 52.005 3.995
111 52.010 3.995
111 52.010 4.000
113 52.005 4.000
120 line
111 52.002 3.992 1
115 52.018 3.992
120 other
111 52.002 3.993 3
115 52.018 3.993
120 lights
111 52.002 3.994 0 101
115 52.018 3.994
"""


def read(tmp_path, ground=GROUND):
    folder = tmp_path / "Global Scenery" / "Global Airports" / "Earth nav data"
    folder.mkdir(parents=True)
    (folder / "apt.dat").write_text("I\n1200 test\n\n" + T.APT.replace("99\n", ground + "99\n"), encoding="utf-8")
    return A.read(str(tmp_path), aptdata.load(str(tmp_path), "TEST"))


def corners(squares):
    """The triangles of a layer."""
    return [((f[i], f[i + 1]), (f[i + 2], f[i + 3]), (f[i + 4], f[i + 5])) for q in squares for f in (q[4],) for i in range(0, len(f), 6)]


def area(tris):
    return sum(abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) / 2 for a, b, c in tris)


def test_only_real_airport_data(tmp_path):
    d = read(tmp_path)
    asphalt, unpaved = d["layers"]["fine"]
    w, h = max(q[2] for q in asphalt) - min(q[0] for q in asphalt), max(q[3] for q in asphalt) - min(q[1] for q in asphalt)
    assert abs(area(corners(asphalt)) - w * h * 15.0 / 16.0) / (w * h) < 1e-5      # round the hole
    assert abs(area(corners(unpaved)) - w * h / 16.0) / (w * h) < 1e-5
    assert d["lines"][0.0] and not d["network"][0.0]                 # the painted and green lines, not the other one
    assert len(d["runways"]) == 1 and len(d["stands"]) == 2
    assert sum(len(q[4]) for q in read(tmp_path / "bare", "")["network"][0.0]) == 3 * 4      # nothing painted: the taxiways


def test_triangles_cover_a_ring_that_is_not_convex():
    ring = [(0, 0), (100, 0), (100, 100), (60, 100), (60, 40), (40, 40), (40, 100), (0, 100)]
    assert abs(area(A.fill_rings([ring])) - (100 * 100 - 20 * 60)) < 1e-6
    circle = [(50 * math.cos(k / 20.0), 50 * math.sin(k / 20.0)) for k in range(126)]
    small = A.simplify(circle, 1.5)
    assert len(small) < 40 and abs(area(A.fill_rings([small])) - math.pi * 2500) < 250


def covered(tris, x, y):
    side = lambda a, b: (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])
    return any(min(s) >= -1e-9 or max(s) <= 1e-9 for s in ((side(a, b), side(b, c), side(c, a)) for a, b, c in tris))


def test_a_ring_that_crosses_itself_is_not_filled_beyond_its_edges():
    bow = [(0, 0), (100, 100), (100, 0), (0, 100)]                  # two triangles that meet in the middle
    tris = A.fill_rings([bow])
    assert covered(tris, 10, 50) and covered(tris, 90, 50)
    assert not covered(tris, 50, 10) and not covered(tris, 50, 90)


def test_holes_stay_open_and_nothing_splits_between_the_strips():
    outer = [(0, 0), (100, 0), (100, 100), (0, 100)]
    holes = [[(10, 10), (40, 10), (40, 40), (10, 40)], [(30, 30), (60, 30), (60, 60), (30, 60)]]     # they overlap
    tris = A.fill_rings([outer] + holes)
    for x, y in ((20, 20), (35, 35), (50, 50)):
        assert not covered(tris, x, y)
    for y in (10, 30, 40, 60):                                      # on and beside every place where a new strip starts
        assert all(covered(tris, 80, y + d) for d in (-0.01, 0.0, 0.01))
    grass = A.fill_rings(holes, True)
    assert covered(grass, 35, 35) and covered(grass, 50, 50) and not covered(grass, 80, 80)


def test_the_window_area_in_screen_pixels(monkeypatch):
    mats = {"m": [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1],
            "p": [2 / 1000, 0, 0, 0, 0, 2 / 500, 0, 0, 0, 0, -1, 0, -1, -1, 0, 1], "v": [0, 0, 2000, 1000]}   # window scale 200 %

    def fill(ref, out, *a):
        out[:] = mats[ref]
    monkeypatch.setattr(A, "xp", types.SimpleNamespace(getDatavf=fill, getDatavi=fill))
    assert A.native_box(("m", "p", "v"), (8, 25, 952, 454)) == (16, 50, 1888, 858)


def test_the_map_turns_with_the_nose_and_follows_the_mouse():
    v = A.View((0.0, 0.0), 90.0, 100.0, (0, 0, 200, 200))
    x, y = v.point((50.0, 0.0))                                      # east while heading east: straight up
    assert abs(x - 100) < 1e-9 and abs(y - 150) < 1e-9
    for heading in (0.0, 47.0, 228.0):
        a = A.View((0.0, 0.0), heading, 100.0, (0, 0, 200, 200))
        b = A.View(A.pan(15.0, -8.0, a.scale, heading), heading, 100.0, (0, 0, 200, 200))
        p, q = a.point((30.0, -12.0)), b.point((30.0, -12.0))
        assert abs(q[0] - p[0] - 15.0) < 1e-6 and abs(q[1] - p[1] + 8.0) < 1e-6


def test_far_away_far_fewer_points():
    rows = A.Lines([[(-1000.0 + 2.0 * k, -1000.0 + row * 10.0) for k in range(1001)] for row in range(200)])
    assert len(rows.pieces(0.0)) == 200000 and len(rows.pieces(60.0)) < 10000


def test_as_wide_as_the_bar_below_it_or_above_it_without_room():
    screen = (0, 1440, 2560, 0)
    assert A.window_geo((753, 1233, 1715, 1169), screen) == (753, 1169, 1715, 688)
    assert A.window_geo((400, 157, 1488, 41), screen) == (400, 701, 1488, 157)


class MapXp(T.FakeXp):
    MouseDown, MouseDrag, MouseUp = 1, 2, 3
    CursorArrow = WindowDecorationNone = WindowLayerFlightOverlay = 0

    def __init__(self, geo):
        super().__init__(geo)
        self.wins, self.made = {1: tuple(geo)}, []

    def getWindowGeometry(self, wid): return self.wins[wid]
    def createWindowEx(self, l, t, r, b, *a):
        self.wins[7] = (l, t, r, b)
        self.made.append(7)
        return 7
    def destroyWindow(self, wid): del self.wins[wid]
    def getDatad(self, ref): return {"lat": 52.0105, "lon": 3.998}[ref]
    def getDataf(self, ref): return {"hdg": 90.0}.get(ref, 0.0)
    def findDataRef(self, name): return name
    def getDatavf(self, ref, out, *a): out[:] = [1.0 if i % 5 == 0 else 0.0 for i in range(16)]
    def getDatavi(self, ref, out, *a): out[:] = [0, 0, 2, 2]
    def setWindowGeometry(self, wid, *geo):
        self.wins[wid] = tuple(geo)
        if wid == 1:
            self.geo = tuple(geo)


def rig(tmp_path, monkeypatch, geo=(400, 1157, 1488, 1041)):
    monkeypatch.setattr(T, "APT", T.APT.replace("99\n", GROUND + "99\n"))
    p, _, frame, _ = T.bar_rig(tmp_path, monkeypatch, "bar", geo)
    x = MapXp(geo)
    monkeypatch.setattr(TS, "xp", x)
    monkeypatch.setattr(A, "xp", x)
    p.root, p.bar_shown, p.refs = str(tmp_path), True, {"gs": None, "lat": "lat", "lon": "lon", "hdg": "hdg"}
    p.bar_taxi.update(icao="TEST", source="tarmacpilot", route_id="abc", progress_m=300.0)

    frame((0, 5), False)

    def click():
        h, g = p.plane_hit, x.wins[1]
        pos = g[0] + (h[0] + h[2]) / 2.0, g[1] - (h[1] + h[3]) / 2.0
        frame(pos, True)
        frame(pos, False)
        p.map_tick()
        return pos
    return p, x, frame, click


def ready(p):
    for _ in range(200):
        p.map_tick()
        if p.map_win.data is not None:
            return
        time.sleep(0.02)
    raise AssertionError("no map")


def test_a_click_on_the_aircraft_unfolds_the_map_and_another_click_closes_it(tmp_path, monkeypatch):
    p, x, frame, click = rig(tmp_path, monkeypatch)
    p.map_tick()
    assert p.map_win is None                                         # closed until the pilot asks
    click()
    assert x.wins[7] == (400, 1041, 1488, 497) and x.wins[1] == (400, 1157, 1488, 1041)
    ready(p)
    assert p.map_win.data["icao"] == "TEST"
    click()
    assert p.map_win is None and 7 not in x.wins


def test_every_start_has_the_map_hidden_whatever_the_prf_holds(tmp_path, monkeypatch):
    p, x, frame, click = rig(tmp_path, monkeypatch)
    prf = p.prf_path("TarmacSync.prf")
    TS.write_prefs(prf, {"map_open": "1"})                           # left by an older version

    def start():
        new = TS.PythonInterface()
        new.root = p.root
        new.load_cfg()
        return new.cfg["map_open"]

    assert start() is False
    p.load_cfg()
    p.map_tick()
    assert p.map_win is None
    click()
    assert p.map_win is not None
    assert start() is False                                          # a reload with the map open


def test_the_icon_opens_only_the_bar_and_the_aircraft_the_map(tmp_path, monkeypatch) -> None:
    p, x, frame, click = rig(tmp_path, monkeypatch)

    def press(pos) -> None:
        for down in (True, False):
            frame(pos, down)
        p.map_tick()

    def icon():
        left, top, _right, bottom = x.wins[1]
        if p.cfg["bar_min"]:
            return (left + 20, top - 20)
        at_x, at_y, size = TS.bar_controls(top - bottom)["icon"]
        return (left + at_x + size / 2.0, top - at_y - size / 2.0)

    for _ in range(2):
        click()                                                      # the aircraft: the map
        assert p.map_win is not None and p.cfg["map_open"]
        press(icon())                                                # the icon: only the small square is left
        assert p.cfg["bar_min"] and p.map_win is None and 7 not in x.wins
        press(icon())                                                # the icon again: the bar, not the map
        assert not p.cfg["bar_min"] and p.map_win is None and 7 not in x.wins


def test_the_map_hangs_on_the_bar_and_closes_with_it(tmp_path, monkeypatch):
    p, x, frame, click = rig(tmp_path, monkeypatch)
    pos = click()
    frame(pos, True)
    frame((pos[0] + 50, pos[1] - 30), True)                          # dragging, also from the aircraft
    assert x.wins[1] == (450, 1127, 1538, 1011) and x.wins[7][:3] == (450, 1011, 1538)
    frame((pos[0] + 50, pos[1] - 30), False)
    p.map_tick()
    assert p.map_win is not None                                     # a drag is no click
    p.bar_taxi = None
    p.map_tick()
    assert p.map_win is None


def test_only_the_line_of_the_route_on_the_bar(tmp_path, monkeypatch):
    p, x, frame, click = rig(tmp_path, monkeypatch)
    (tmp_path / "Output" / "TarmacPilot").mkdir(parents=True, exist_ok=True)
    line = {"icao": "TEST", "route_id": "abc", "lines": [[[52.01, 3.998], [52.02, 3.998]]]}
    (tmp_path / A.LINE_FILE).write_text(json.dumps(line), encoding="utf-8")
    click()
    ready(p)
    assert len(p.map_win.route_lines.all) == 1 and 500 < p.map_win.half < 700     # all of it in view: it lies across, the map is wide
    p.bar_taxi["route_id"] = "new"
    p.map_tick()
    assert p.map_win.route_lines.all == []                           # another route: not the old line
    p.bar_taxi.update(route_id="abc", source=None)
    p.map_tick()
    assert p.map_win.route_lines.all == []                           # our own route has no real line


def test_zoom_move_recentre(tmp_path, monkeypatch):
    p, x, frame, click = rig(tmp_path, monkeypatch)
    click()
    m = p.map_win
    m.now = (1.0, 0.0)
    before = m.half
    m.wheel(7, 0, 0, 0, 1, None)
    assert m.half < before and p.cfg["map_zoom"] == int(m.half)
    m.click(7, 800, 700, 1, None)
    m.click(7, 840, 700, 2, None)
    m.click(7, 840, 700, 3, None)
    assert m.moved == (-40.0, 0.0)
    m.click(7, 800, 700, 1, None)
    m.click(7, 800, 700, 3, None)
    assert m.moved == (0.0, 0.0)
    m.click(7, x.wins[7][2] - 15, x.wins[7][1] - 10, 1, None)        # [-]
    assert abs(m.half - before) < 1e-6


def test_c_puts_the_aircraft_low_on_the_map(tmp_path, monkeypatch):
    p, x, frame, click = rig(tmp_path, monkeypatch)
    click()
    ready(p)
    m = p.map_win
    left, top, right, bottom = x.wins[7]
    k = m.grown()
    bounds = (left + A.SIDE_PX, bottom + A.FOOT_PX * k, right - A.SIDE_PX, top - A.HEAD_PX * k)
    got = []
    monkeypatch.setattr(m, "paint_ground", lambda GL, view: got.append(view))
    monkeypatch.setattr(m, "paint_names", lambda *a: None)
    monkeypatch.setattr(A, "native_box", lambda *a: (0, 0, 1, 1))

    class GL:
        def __getattr__(self, name):
            return 0 if name.startswith("GL_") else lambda *a: None
    monkeypatch.setattr(A, "_draw", lambda *a: None)

    def aircraft(heading):
        monkeypatch.setattr(m, "here", lambda: (52.0105, 3.998, heading))
        m.paint_map(GL(), bounds)
        px, py = got[-1].point(m.data["proj"](52.0105, 3.998))
        return (px - bounds[0]) / (bounds[2] - bounds[0]), (py - bounds[1]) / (bounds[3] - bounds[1])

    def near(heading, up):
        across, high = aircraft(heading)
        return abs(across - 0.5) < 1e-6 and abs(high - up) < 1e-6

    assert near(90.0, 0.5)
    m.click(7, right - 45 * k, top - 10, 1, None)                    # [C]
    assert m.moved == (0.0, 0.0) and near(90.0, 0.33) and near(228.0, 0.33)
    m.wheel(7, 0, 0, 0, 2, None)
    assert near(228.0, 0.33)
    m.click(7, right - 15 * k, top - 10, 1, None)                    # [-]
    assert near(47.0, 0.33)
    m.click(7, 800, 700, 1, None)
    m.click(7, 800, 700, 3, None)
    assert near(47.0, 0.5)


def test_drawing_uses_every_layer(tmp_path, monkeypatch):
    p, x, frame, click = rig(tmp_path, monkeypatch)
    click()
    ready(p)
    calls, texts = [], []

    class Bit(str):
        def __or__(self, other):
            return self

    class GLFake(types.ModuleType):
        def __getattr__(self, name):
            if name.startswith("GL_"):
                return Bit(name)
            return lambda *a: calls.append((name, a)) or False
    fake = types.ModuleType("OpenGL")
    fake.GL = GLFake("OpenGL.GL")
    monkeypatch.setitem(sys.modules, "OpenGL", fake)
    x.setGraphicsState = lambda *a: None
    real = A.letters.lines
    monkeypatch.setattr(A.letters, "lines", lambda text, *a: (texts.append(text), real(text, *a))[1])
    p.map_win.draw(7, None)
    assert not p.map_win.failed and texts[-5:] == ["TEST", "[+]", "[C]", "[-]", "%d m" % int(p.map_win.half)]
    assert "A" in texts[:-5] and "36" not in texts                  # the taxiway on the bar; the runway is out of view
    drawn = [a[0] for name, a in calls if name == "glDrawArrays"]
    assert drawn.count("GL_TRIANGLES") >= 2 and drawn.count("GL_LINES") >= 2
    names = [name for name, a in calls]
    assert names.count("glPushMatrix") == names.count("glPopMatrix") and names.count("glPushAttrib") == names.count("glPopAttrib") == 1
    assert "glScissor" in names and names.index("glRotatef") < names.index("glScalef")     # OpenGL turns and scales
    calls.clear()
    monkeypatch.setattr(p.map_win, "here", lambda: (52.0105, 3.998, 91.0))           # turned a little: nothing made again
    monkeypatch.setattr(A, "place_names", lambda *a: 1 / 0)
    p.map_win.draw(7, None)
    assert not p.map_win.failed and ("glRotatef", (91.0, 0.0, 0.0, 1.0)) in calls


def test_names_only_of_the_route_its_side_roads_and_its_runway(tmp_path):
    d = read(tmp_path)
    line = [[(-137.0, y * 10.0) for y in range(-110, 60)]]                       # over taxiway A, from A1 to halfway
    got = A.route_names(d, line, ["A"], "36")
    assert [(n, k) for n, _, k in got] == [("36", "runway"), ("A", "route"), ("A1", "side")]       # A3 is not on this way
    assert ("A3", "side") in [(n, k) for n, _, k in A.route_names(d, line, ["A"], "36", ["A3"])]   # but it was given as a choice
    assert [A.stand_number(n) for n in ("International Ramp 39", "Gate D7", "12")] == ["39", "D7", "12"]


def test_names_never_cover_each_other_or_the_aircraft():
    v = A.View((0.0, 0.0), 0.0, 200.0, (0, 0, 900, 400))                         # 1 pixel = 1 metre
    names = [("A", (100.0, 0.0), "route"), ("B", (104.0, 2.0), "side"), ("A", (150.0, 0.0), "route"), ("C", (0.0, 5.0), "side"),
             ("D", (5000.0, 0.0), "side")]
    got = A.place_names(v, names, [("7", (-100.0, 0.0)), ("8", (-99.0, 0.0))], lambda t: 7.0 * len(t), (450.0, 200.0))
    assert [q[0] for q in got] == ["A", "C", "7"] and got[1][1] - got[1][3] > 470.0      # C lies under the aircraft: beside it
    far = A.place_names(A.View((0.0, 0.0), 0.0, 900.0, (0, 0, 900, 400)), [], [("7", (-100.0, 0.0))], len, (450.0, 200.0))
    assert far == []                                                             # zoomed out: no stand numbers


def test_the_yellow_sign_is_the_yellow_taxiway_of_the_bar_and_moves_on(tmp_path, monkeypatch):
    p, x, frame, click = rig(tmp_path, monkeypatch)
    del p.bar_taxi["here"]                                           # a route of TarmacPilot: by the distance
    p.bar_taxi["segments"] = [{"name": "A", "from_m": 0, "to_m": 500}, {"name": "A1", "from_m": 500, "to_m": 900}]
    click()
    ready(p)
    m = p.map_win
    now = lambda: {n for n, _, kind in m.signs() if kind == "now"}
    assert now() == {"A"} and m.signs()[0][2] == "now" and "A1" in {q[0] for q in m.signs()}
    m.key = "drawn"
    p.map_tick()
    assert m.key == "drawn"                                          # nothing changed: nothing computed again
    p.bar_taxi["progress_m"] = 500.0                                 # past A: the next one
    p.map_tick()
    assert now() == {"A1"} and m.key is None


def test_house_style_no_black():
    grey = A._hex("#343A40")
    assert A.SIGN[:3] == A.UNPAVED[:3] == A.ROUTE_EDGE[:3] == grey and A.SIGN_NOW[:3] == A.YELLOW


def test_the_letters_grow_with_the_bar_its_text_setting_and_zooming_in(tmp_path, monkeypatch):
    p, x, frame, click = rig(tmp_path, monkeypatch, (400, 1157, 1340, 1089))      # 940 x 68: size 1
    click()
    ready(p)
    m = p.map_win
    m.half = 1000.0
    assert abs(m.name_high() - A.LETTER_PX) < 1e-9
    p.cfg["bar_font"] = 195
    assert abs(m.name_high() - 1.5 * A.LETTER_PX) < 1e-9
    p.cfg["bar_font"] = 130
    x.setWindowGeometry(1, 400, 1157, 2280, 1021)                                 # the bar twice as big
    assert abs(m.name_high() - 2.0 * A.LETTER_PX) < 1e-9
    m.half = 150.0
    assert abs(m.name_high() - 2.0 * A.LETTER_PX * 4.0 ** 0.35) < 1e-6            # zoomed in: the names grow too
    before = m.half
    left, top, right, bottom = x.wins[7]
    m.click(7, right - 75 * 2, top - 20 * 2, 1, None)                             # [+] and [-] are found where they are drawn
    assert m.half < before
    m.click(7, right - 15 * 2, top - 20 * 2, 1, None)
    assert abs(m.half - before) < 1e-6


def test_every_letter_exists_and_scales():
    for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-/.+[]m":
        small, big = A.letters.lines(ch, 0.0, 0.0, 10.0), A.letters.lines(ch, 0.0, 0.0, 30.0)
        assert small and len(small) % 2 == 0 and all(0 <= q[0] <= 7 and 0 <= q[1] <= 10 for q in small)
        assert all(abs(3 * a - b) < 1e-9 for p, q in zip(small, big) for a, b in zip(p, q))
    assert A.letters.lines("e", 0, 0, 10) == A.letters.lines("E", 0, 0, 10) and A.letters.lines(" ?", 0, 0, 10) == []


def test_the_aircraft_on_the_map_is_the_one_of_the_bar():
    assert TS.AIRCRAFT is A.AIRCRAFT
    got = A.aircraft_marks(100.0, 100.0, 62.0, (0, 0, 200, 200))
    assert len(got) % 3 == 0 and max(q[1] for q in got) == 162.0 and max(q[0] for q in got) == 162.0       # nose up, wings beside it
    half = A.aircraft_marks(0.0, 100.0, 62.0, (0, 0, 200, 200))
    assert half and all(0 <= q[0] <= 200 for q in half) and A.aircraft_marks(-300.0, 0.0, 62.0, (0, 0, 200, 200)) == []


def test_only_the_stands_of_the_terminal_the_aircraft_is_at():
    names = ["C5", "C6", "C7", "C8", "D2", "D4", "C99"]
    points = [(0.0, 0.0), (60.0, 0.0), (120.0, 0.0), (180.0, 0.0), (200.0, 90.0), (260.0, 90.0), (2000.0, 0.0)]
    stands = [(n, p, A.terminal_key(n)) for n, p in zip(names, points)]
    assert {n for n, _p in A.own_terminal(stands, (170.0, 5.0))} == {"C5", "C6", "C7", "C8"}     # not D beside it, not C99 far away
    assert {n for n, _p in A.own_terminal(stands, (255.0, 95.0))} == {"D2", "D4"}
    assert A.own_terminal(stands, (1000.0, 0.0)) == [] and A.own_terminal([], (0.0, 0.0)) == []
    assert [A.terminal_key(n) for n in ("T4 19", "Gate 512", "39", "International Ramp 39")] == ["T4", "5", "", "INTERNATIONAL"]


def test_the_name_of_a_holding_point_stands_at_its_stripes_near_the_runway(tmp_path):
    d = read(tmp_path)
    line = [[(-137.0, y * 10.0) for y in range(-110, 60)]]
    a1 = next((a, b) for n, a, b in d["edges"] if n == "A1")
    got = A.route_names(d, line, ["A"], "36", ["A1"], {"A1": a1[1]})
    assert [(n, p, k) for n, p, k in got if n == "A1"] == [("A1", a1[1], "hold")]             # once, at the holding point
    ux, uy = A.across(d["edges"], "A1", a1[1])
    dx, dy = a1[1][0] - a1[0][0], a1[1][1] - a1[0][1]
    assert abs(abs(ux * dx + uy * dy) - math.hypot(dx, dy)) < 1e-6                            # along its own taxiway
    v = A.View((0.0, 0.0), 0.0, 200.0, (0, 0, 900, 400))
    put = A.place_names(v, [("S4", (100.0, 50.0), "hold")], (), lambda t: 20.0, (450.0, 200.0), beside={(100.0, 50.0)})
    x, y = v.point((100.0, 50.0))
    assert len(put) == 1 and math.hypot(put[0][1] - x, put[0][2] - y) > A.STRIPE_PX + 10      # next to the stripes, not on them


def test_the_runway_sign_stays_on_the_map_and_is_yellow_on_blue():
    assert [A.other_end(n) for n in ("24", "06", "18L", "36C", "01", "36", "H1")] == ["06", "24", "36R", "18C", "19", "18", ""]
    v = A.View((0.0, 0.0), 0.0, 200.0, (0, 0, 900, 400))                         # 1 pixel = 1 metre: 450 m each way
    x, y = A.along_runway(v, (100.0, 3000.0), (100.0, -300.0))                  # its start is far above the map
    assert x == 100.0 and 100.0 < y < 200.0 and v.inside(v.point((x, y)))
    assert A.along_runway(v, (100.0, 50.0), (100.0, -300.0)) == (100.0, 50.0)     # its start is on the map: there
    assert A.along_runway(v, (9000.0, 3000.0), (9000.0, -300.0)) == (9000.0, 3000.0)      # nowhere on the map
    assert A.SIGN_RUNWAY[:3] == tuple(barcanvas.SIGN_BLUE[:3])


def times(tris, x, y):
    """How many triangles lie on this point: more than one shows as a dark spot or a seam on a see-through map."""
    side = lambda a, b: (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])
    return sum(min(s) > 0 or max(s) < 0 for s in ((side(a, b), side(b, c), side(c, a)) for a, b, c in tris))


# a second apron over the first one and over its unpaved island
OVER = """110 1 0.25 0 second
111 52.008 3.997
111 52.025 3.997
111 52.025 4.015
113 52.008 4.015
"""


def test_no_pavement_lies_twice_on_the_same_spot(tmp_path):
    d = read(tmp_path, GROUND + OVER)
    for detail in ("fine", "coarse"):
        asphalt, unpaved = (corners(part) for part in d["layers"][detail])
        xs, ys = [p[0] for t in asphalt for p in t], [p[1] for t in asphalt for p in t]
        for i in range(97):
            for j in range(89):
                x, y = min(xs) + (i + 0.37) / 97 * (max(xs) - min(xs)), min(ys) + (j + 0.53) / 89 * (max(ys) - min(ys))
                assert times(asphalt + unpaved, x, y) <= 1
        for lat, lon, paved in ((52.006, 3.996, False), (52.009, 3.998, True), (52.022, 4.012, True), (52.003, 3.992, True)):
            x, y = d["proj"](lat, lon)
            assert (times(asphalt, x, y), times(unpaved, x, y)) == ((1, 0) if paved else (0, 1))


def test_the_pavement_follows_the_opacity_slider(tmp_path, monkeypatch):
    p, x, frame, click = rig(tmp_path, monkeypatch)
    click()
    ready(p)
    colours = []

    class GL:
        def __getattr__(self, name):
            if name == "glColor4f":
                return lambda *c: colours.append(c)
            return 0 if name.startswith("GL_") else lambda *a: None
    monkeypatch.setattr(A, "_draw", lambda *a: None)
    view = A.View(p.map_win.data["proj"](52.0105, 3.998), 0.0, 500.0, (0, 0, 800, 600))

    def painted(percent):
        p.cfg["bar_opacity"] = percent
        colours.clear()
        p.map_win.paint_ground(GL(), view)
        return list(colours)

    full = painted(100)
    assert full[:2] == [A.UNPAVED, A.ASPHALT]
    kept = dict(p.map_win.packed)
    for percent in (50, 10):
        got = painted(percent)
        assert got[:2] == [c[:3] + (c[3] * percent / 100.0,) for c in (A.UNPAVED, A.ASPHALT)]
        assert got[2:] == full[2:]                                  # lines, runways, route and stands as they were
    assert all(p.map_win.packed[key] is value for key, value in kept.items())       # nothing made again


def test_the_footer_shows_the_magnetic_heading_live(tmp_path, monkeypatch):
    p, x, frame, click = rig(tmp_path, monkeypatch)
    mag = [273.6]
    p.refs["mag"] = "mag"
    monkeypatch.setattr(x, "getDataf", lambda ref: mag[0] if ref == "mag" else {"hdg": 90.0}.get(ref, 0.0))
    click()
    ready(p)
    m, texts, real = p.map_win, [], A.letters.lines
    monkeypatch.setattr(A.letters, "lines", lambda text, *a: (texts.append(text), real(text, *a))[1])
    high = A.LETTER_PX

    def foot(right=900, weather=("QNH 1015  TEMP 10  WIND 230/15", "WIND 230/15")):
        m.weather, m.foot = weather, (None, None)
        texts.clear()
        m.footer(0, right, 0, 1.0, high)
        return texts[1:]

    assert foot() == ["QNH 1015  TEMP 10  WIND 230/15  HDG 274"]
    assert foot(weather=()) == ["HDG 274"]                            # no weather report: the heading stays
    edge, step, _thick = A.grip_sizes(1.0)                           # the scale stays clear of the yellow stripes
    wide = lambda t: 10 + edge + 3 * step + 4 + 2 * high + A.letters.width(t, high) + A.letters.width(m.scale_text(), high) + 1
    assert foot(wide("WIND 230/15  HDG 274")) == ["WIND 230/15  HDG 274"]
    assert foot(wide("HDG 274")) == ["HDG 274"]                       # the weather gives way first
    assert foot(wide("HDG 274") - 3) == []                            # never over the scale
    for value, shown in ((359.6, "HDG 360"), (0.2, "HDG 360"), (0.6, "HDG 001"), (44.4, "HDG 044")):
        mag[0] = value
        assert foot(weather=()) == [shown]
    texts.clear()
    for value, again in ((44.0, False), (43.6, False), (45.0, True)):  # laid out again only for another whole degree
        mag[0] = value
        texts.clear()
        m.footer(0, 900, 0, 1.0, high)
        assert bool(texts) is again


def test_the_yellow_stripes_resize_the_map_and_the_size_is_kept(tmp_path, monkeypatch):
    p, x, frame, click = rig(tmp_path, monkeypatch)
    prf = p.prf_path("TarmacSync.prf")
    click()
    start, screen = x.wins[7], x.getScreenBoundsGlobal()
    assert start == A.window_geo(x.wins[1], screen) == (400, 1041, 1488, 497)    # no size: as before

    def drag(dx, dy):
        left, top, right, bottom = x.wins[7]
        px, py = right - 10, bottom + 10                              # on the stripes
        p.map_win.click(7, px, py, x.MouseDown, None)
        if dx or dy:
            p.map_win.click(7, px + dx // 2, py + dy // 2, x.MouseDrag, None)
            p.map_win.click(7, px + dx, py + dy, x.MouseDrag, None)
        p.map_win.click(7, px + dx, py + dy, x.MouseUp, None)
        left, top, right, bottom = x.wins[7]
        return right - left, top - bottom

    def saved():
        return TS.read_prefs(prf, ("map_wh",)).get("map_wh")

    p.map_win.moved, half = (5.0, 5.0), p.map_win.half
    assert drag(0, 0) == (1088, 544) and saved() is None              # a click: no centring, nothing kept
    assert p.map_win.moved == (5.0, 5.0)
    assert drag(-300, 200) == (788, 344) and saved() == "788 344" and x.wins[1] == (400, 1157, 1188, 1073)
    assert drag(100, -50) == (888, 394) and saved() == "888 394"
    assert x.wins[7][:2] == (400, x.wins[1][3]) and p.map_win.moved == (5.0, 5.0) and p.map_win.half == half
    assert drag(-5000, 5000) == (100, 120) and saved() == "100 120"
    assert drag(300, -200) == (400, 320)
    p.map_tick()
    assert x.wins[7] == (400, x.wins[1][3], 800, x.wins[1][3] - 320)
    click()
    p.load_cfg()
    click()
    assert x.wins[7] == (400, x.wins[1][3], 800, x.wins[1][3] - 320)    # back after opening again
    TS.write_prefs(prf, {"map_wh": "wide 1e9"})
    click()
    p.load_cfg()
    click()
    assert x.wins[7] == A.window_geo(x.wins[1], screen)              # broken text: as wide as the bar


def test_the_smallest_dragged_map_fits_big_letters(tmp_path, monkeypatch) -> None:
    p, x, frame, click = rig(tmp_path, monkeypatch)
    monkeypatch.setattr(p, "map_size", lambda: 3.0)
    click()
    ready(p)
    left, top, right, bottom = x.wins[7]
    for status, px, py in ((x.MouseDown, right - 10, bottom + 10), (x.MouseDrag, right - 5000, bottom + 5000),
                           (x.MouseUp, right - 5000, bottom + 5000)):
        p.map_win.click(7, px, py, status, None)
    left, top, right, bottom = x.wins[7]
    assert (right - left, top - bottom) == (100, 120) and p.map_win.grown() < 1.0
    assert top - A.HEAD_PX - (bottom + A.FOOT_PX) > 0                               # the map itself keeps a height
    k = p.map_win.grown()
    assert right - 90 * k > left + 10 * k + A.letters.width("TEST", A.LETTER_PX * k)   # [+] clear of the airport


def test_the_outer_stripe_of_big_letters_takes_hold(tmp_path, monkeypatch) -> None:
    p, x, frame, click = rig(tmp_path, monkeypatch)
    monkeypatch.setattr(p, "map_size", lambda: 3.0)
    click()
    ready(p)
    left, top, right, bottom = x.wins[7]
    edge, step, _thick = A.grip_sizes(3.0)
    for px, py in ((right - edge - 3 * step, bottom + edge), (right - edge, bottom + edge + 3 * step)):     # its two ends
        p.map_win.click(7, px, py, x.MouseDown, None)
        assert p.map_win.sizing is not None and p.map_win.drag is None
        p.map_win.click(7, px, py, x.MouseUp, None)


def test_360_stands_on_the_edge_at_the_north_and_turns_with_the_map(tmp_path, monkeypatch) -> None:
    sizes = [(k, z) for k in (1.0, 1.5, 2.0, 2.5, 3.0) for z in (1.0, A.ZOOM_MAX)]     # zoomed out, and zoomed in all the way
    for k, zoom in sizes:                                # the smallest dragged window of each letter size, and a usual one
        high = A.LETTER_PX * k * zoom
        for bounds in ((8, 25 * k, 220 * k - 8, 120 * k - 26 * k), (8, 25 * k, 892, 450 - 26 * k)):
            left, bottom, right, top = bounds
            mx, my = (left + right) / 2.0, (bottom + top) / 2.0
            for heading, side in [(0.0, "top"), (90.0, "left"), (180.0, "bottom"), (270.0, "right")] + [(h + 0.5, "") for h in range(0, 360, 3)]:
                (x, y), arrow, box = A.north_mark(bounds, heading, high)
                gaps = {"left": box[0] - left, "bottom": box[1] - bottom, "right": right - box[2], "top": top - box[3]}
                assert -1e-6 < min(gaps.values()) < 1e-6                    # wholly inside, on the edge
                if side:
                    assert abs(gaps[side]) < 1e-6
                    assert abs(x - mx if side in ("top", "bottom") else y - my) < 1e-6     # in the middle of that side
                view = A.View((100.0, 200.0), heading, 500.0, bounds)
                nx, ny = view.point((100.0, 300.0))                 # a point north of the middle of the map
                ux, uy = (nx - mx) / math.hypot(nx - mx, ny - my), (ny - my) / math.hypot(nx - mx, ny - my)
                along = lambda p: (p[0] - x) * ux + (p[1] - y) * uy
                across = lambda p: (p[1] - y) * ux - (p[0] - x) * uy
                tip = arrow[-1]
                assert abs((x - mx) * uy - (y - my) * ux) < 1e-6 and abs(across(tip)) < 1e-6    # both on the line to north
                assert along(tip) == max(map(along, arrow))                  # the point is the northern end of the arrow
                assert abs(along(tip) - min(map(along, arrow)) - 2 * high) < 1e-6
                words = [(x + s * A.letters.width("360", high) / 2.0, y + t * high / 2.0) for s in (-1, 1) for t in (-1, 1)]
                assert min(map(along, words)) - along(tip) > 0.2 * high      # 360 north of the point, never touching
                for px, py in arrow + words:
                    assert box[0] <= px <= box[2] and box[1] <= py <= box[3]

    p, x, frame, click = rig(tmp_path, monkeypatch)
    click()
    ready(p)
    m, drawn, texts, real = p.map_win, [], [], A.letters.lines
    monkeypatch.setattr(A, "native_box", lambda *a: (0, 0, 1, 1))
    monkeypatch.setattr(A.letters, "lines", lambda text, *a: (texts.append((text, a)), real(text, *a))[1])
    monkeypatch.setattr(A, "_draw", lambda GL, mode, packed: drawn.append(packed))
    monkeypatch.setattr(m, "here", lambda: (52.0105, 3.998, 90.0))

    class GL:
        def __getattr__(self, name):
            return 0 if name.startswith("GL_") else lambda *a: None
    bounds = (8, 25, 892, 424)
    size = m.name_high()
    for mag, north in ((274.0, 274.0), (None, 90.0)):              # magnetic north, without it the heading of the map
        monkeypatch.setattr(m, "mag", lambda: mag)
        m.paint_map(GL(), bounds)
        (cx, cy), arrow, _box = A.north_mark(bounds, north, size)
        at = (cx - A.letters.width("360", size) / 2.0, cy - size / 2.0, size)
        assert texts[-1] == ("360", at)
        assert list(drawn[-2][0]) == list(A._packed(arrow)[0])
        assert list(drawn[-1][0]) == list(A._packed(real("360", *at))[0])      # drawn last, over everything else

    highs = []                                                      # it grows with zooming in, as the names do
    for half in (2 * A.ZOOM_FROM_M, A.ZOOM_FROM_M, 200.0, A.MIN_M):
        m.half = half
        m.paint_map(GL(), bounds)
        highs.append(m.name_high())
        (cx, cy), arrow, _box = A.north_mark(bounds, 90.0, highs[-1])
        assert texts[-1] == ("360", (cx - A.letters.width("360", highs[-1]) / 2.0, cy - highs[-1] / 2.0, highs[-1]))
        assert list(drawn[-2][0]) == list(A._packed(arrow)[0])
    assert highs[0] == highs[1] < highs[2] < highs[3] == A.LETTER_PX * m.grown() * A.ZOOM_MAX


def test_the_letters_grow_with_dragging_as_on_the_bar(tmp_path, monkeypatch) -> None:
    p, x, frame, click = rig(tmp_path, monkeypatch, (400, 1157, 841, 1116))          # a small bar of 441 x 41
    click()
    ready(p)
    m = p.map_win

    def size():
        left, top, right, bottom = x.wins[7]
        return right - left, top - bottom

    def drag(wide, tall):                                       # by the stripes, to this size
        left, top, right, bottom = x.wins[7]
        px, py = right - 8, bottom + 8
        to = px + wide - (right - left), py - (tall - (top - bottom))
        for status, at in ((x.MouseDown, (px, py)), (x.MouseDrag, to), (x.MouseUp, to)):
            m.click(7, *at, status, None)
        assert size() == (wide, tall)
        return m.grown()

    assert size() == (441, 220) and m.grown() == A.LETTER_MIN == m.name_high() / A.LETTER_PX / max(
        1.0, min(A.ZOOM_MAX, (A.ZOOM_FROM_M / m.half) ** 0.35))             # no size of its own: as the bar gives them
    assert abs(drag(446, 240) - A.LETTER_MIN * 240 / min(p.map_plain())) < 1e-9 and size() == (446, 240)
    steps = [drag(446 + 20 * i, 240 + 10 * i) for i in range(12)]
    assert all(a - 0.005 < b for a, b in zip(steps, steps[1:])) and steps[-1] > steps[0]     # bigger; a tiny dip while the bar is at its smallest letters
    assert drag(900, 480) > steps[-1]
    drag(441, 220)
    smaller = [m.grown()]
    for i in range(1, 11):                                      # down to the smallest map, in steps: as on the bar
        smaller.append(drag(441 - round(22.1 * i), 220 - 10 * i))
        left, top, right, bottom = x.wins[7]
        k = smaller[-1]
        bounds = (left + A.SIDE_PX, bottom + A.FOOT_PX * k, right - A.SIDE_PX, top - A.HEAD_PX * k)
        assert bounds[3] > bounds[1]
        assert right - 90 * k > left + 10 + A.letters.width("TEST", A.LETTER_PX * k)
        for heading in (0.0, 90.0, 135.0, 274.0):
            box = A.north_mark(bounds, heading, m.name_high())[2]
            assert box[0] >= bounds[0] - 1e-6 and box[1] >= bounds[1] - 1e-6
            assert box[2] <= bounds[2] + 1e-6 and box[3] <= bounds[3] + 1e-6
    assert size() == (220, 120) and all(a > b for a, b in zip(smaller, smaller[1:]))        # every step smaller
    assert abs(smaller[-1] - A.LETTER_MIN * 120 / min(p.map_plain())) < 1e-9
    assert drag(900, 480) > smaller[0]
    click()
    p.load_cfg()
    click()
    p.map_tick()
    m = p.map_win
    ready(p)
    assert size() == (900, 480) and m.grown() > steps[-1]       # still big after opening again

    for font in (20, TS.BAR_FONT, 650):                         # small and big letters: narrow, wide, smallest, full screen
        p.cfg["bar_font"] = font
        for want in ((220, 900), (2000, 120), (220, 120), (5000, 5000), (900, 480)):
            p.map_resized(*want, True)
            left, top, right, bottom = x.wins[7]
            k, high = m.grown(), m.name_high()
            assert 0.0 < k <= A.LETTER_MAX
            bounds = (left + A.SIDE_PX, bottom + A.FOOT_PX * k, right - A.SIDE_PX, top - A.HEAD_PX * k)
            assert bounds[3] > bounds[1]
            assert right - 90 * k > left + 10 + A.letters.width("TEST", A.LETTER_PX * k)
            for heading in (0.0, 90.0, 135.0, 274.0):
                box = A.north_mark(bounds, heading, high)[2]
                assert box[0] >= bounds[0] - 1e-6 and box[1] >= bounds[1] - 1e-6
                assert box[2] <= bounds[2] + 1e-6 and box[3] <= bounds[3] + 1e-6


def test_above_the_bar_dragging_up_makes_the_map_higher(tmp_path, monkeypatch):
    p, x, frame, click = rig(tmp_path, monkeypatch, (400, 157, 1488, 41))
    click()
    assert x.wins[7] == (400, 701, 1488, 157)
    p.map_win.click(7, 1480, 165, x.MouseDown, None)
    p.map_win.click(7, 1480, 265, x.MouseDrag, None)
    p.map_win.click(7, 1480, 265, x.MouseUp, None)
    assert x.wins[7] == (400, 801, 1488, 157)


def test_the_map_and_the_bar_scale_together(tmp_path, monkeypatch) -> None:
    p, x, frame, click = rig(tmp_path, monkeypatch)
    prf = p.prf_path("TarmacSync.prf")
    click()
    ready(p)

    def size(wid):
        left, top, right, bottom = x.wins[wid]
        return right - left, top - bottom

    def together():
        assert size(7)[0] == size(1)[0] and x.wins[7][0] == x.wins[1][0] and x.wins[7][1] == x.wins[1][3]

    assert x.wins[1] == (400, 1157, 1488, 1041)
    left, top, right, bottom = x.wins[7]                              # the map, by its stripes
    for status, px, py in ((x.MouseDown, right - 10, bottom + 10), (x.MouseDrag, right - 210, bottom + 30),
                           (x.MouseDrag, right - 554, bottom + 110), (x.MouseUp, right - 554, bottom + 110)):
        p.map_win.click(7, px, py, status, None)
        together()
    assert size(1) == (544, 58) and size(7) == (544, 444)             # the bar keeps its shape, the map follows the mouse
    assert TS.read_prefs(prf, ("map_wh", "bar_geo")) == {"map_wh": "544 444", "bar_geo": "400 1157 944 1099"}
    letters = p.map_win.grown()

    x.setWindowGeometry(1, 400, 1157, 1488, 1041)                     # the bar, as its stripes leave it
    p.map_tick()
    together()
    assert size(7) == (1088, min(888, x.wins[7][1] - x.wins[7][3])) and p.map_win.grown() > letters
    x.setWindowGeometry(1, 400, 1157, 944, 1099)
    p.map_tick()
    assert size(7) == (544, 444)

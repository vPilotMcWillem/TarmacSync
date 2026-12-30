# -*- coding: utf-8 -*-
"""TarmacSync 1.2: apt.dat airport data, the stand-alone taxi bar, the times, the settings window and the choice between
TarmacPilot's route and our own - through the real plugin class (PI_TarmacSync.PythonInterface)."""
import json
import os
import sys
import threading
import time
import types
import urllib.request

from pathlib import Path

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGINS = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, PLUGINS)

from TarmacSync import main as TS                     # noqa: E402
from TarmacSync.TarmacSync_lib import airmap, aptdata, barcanvas, settings_ui, standalone    # noqa: E402

# a small airport: runway 18/36 north-south, taxiway A parallel to the west, links A1 (south) and A3 (north) with
# hold-short zones of runway 18/36, one unnamed hold-short piece next to A3, stands "Gate D7" and "12"
APT = """1 100 0 0 TEST Test Field
100 45.00 1 1 0.25 1 3 0 18 52.0200 4.0000 0 0 2 0 0 0 36 52.0000 4.0000 0 0 2 0 0 0
1300 52.0100 3.9960 90 gate jets Gate D7
1300 52.0150 3.9960 90 gate jets 12
1201 52.0000 4.0000 both 1
1201 52.0000 3.9990 both 2
1201 52.0000 3.9980 both 3
1201 52.0200 3.9980 both 4
1201 52.0200 3.9990 both 5
1201 52.0200 3.9995 both 6
1201 52.0200 4.0000 both 7
1202 1 2 twoway runway 18/36
1202 1 7 twoway runway 18/36
1202 6 7 twoway taxiway_C
1202 2 3 twoway taxiway_C A1
1204 departure 18,36
1202 3 4 twoway taxiway_C A
1202 4 5 twoway taxiway_C A3
1204 departure 18,36
1202 5 6 twoway taxiway_C
1204 departure 18,36
99
"""


def write_apt(tmp_path):
    folder = tmp_path / "Global Scenery" / "Global Airports" / "Earth nav data"
    folder.mkdir(parents=True)
    (folder / "apt.dat").write_text("I\n1200 test\n\n" + APT, encoding="utf-8")
    return str(tmp_path)


def test_airport_from_apt_dat_only_real_data(tmp_path):
    root = write_apt(tmp_path)
    a = aptdata.load(root, "TEST")
    assert [s["name"] for s in a["stands"]] == ["12", "Gate D7"]
    assert [r["name"] for r in a["runways"]] == ["18", "36"]
    assert [h["name"] for h in a["holds"]["36"]] == ["A1"]              # each end only the entry at its own threshold
    assert [h["name"] for h in a["holds"]["18"]] == ["A3"]
    a3 = aptdata.item(a["holds"]["18"], "A3")
    assert (a3["lat"], a3["lon"]) == (52.02, 3.998)                      # the zone node farthest from the runway
    assert a["taxiways"] == ["A", "A1", "A3"] and "18/36" not in a["taxiways"]
    assert aptdata.load(root, "NONE") is None
    assert aptdata.load(root, "TEST")["source"] == a["source"]          # second time: from the cache


def test_gate_from_a_remark_matches_the_apt_dat_name(tmp_path):
    a = aptdata.load(write_apt(tmp_path), "TEST")
    assert aptdata.match_stand(a, "D7") == "Gate D7" and aptdata.match_stand(a, "gate d 7") == "Gate D7"
    assert aptdata.match_stand(a, "D8") is None


def test_times_as_the_wayfinder():
    c = standalone.Clock()
    out = c.times("k", 1000.0, 0.0, 3600 * 14 + 60 * 30, now=100.0)
    assert out["chrono"] == "0:00" and out["ttg"] == "2:57" and out["eta"] == "14:32"     # 11 kt when standing
    c.times("k", 1000.0, 10.0, 0, now=100.0)
    assert c.times("k", 500.0, 20.0, 0, now=165.0)["chrono"] == "1:05"
    assert c.times("other", 500.0, 0.0, 0, now=170.0)["chrono"] == "0:00"                  # a new route: new chrono


def live(lat, lon, gs, ground=True):
    return {"lat": lat, "lon": lon, "gs_kt": gs, "on_ground": ground}


def test_standalone_taxi_out_gate_via_hp_rwy(tmp_path):
    a = aptdata.load(write_apt(tmp_path), "TEST")
    sa = standalone.Standalone()
    sel = {"dep": {"gate": "Gate D7", "rwy": "36", "hp": "A1", "via": "A"}, "arr": {}}
    assert sa.update(live(52.0100, 3.9965, 0.0), sel, a, None)["kind"] == "departure"   # also standing at the gate
    t = sa.update(live(52.0100, 3.9975, 8.0), sel, a, None)
    assert t["kind"] == "departure" and t["start"] == {"label": "Gate D7", "sub": "STAND"}
    assert t["end"] == {"label": "RWY 36", "sub": "HOLD A1"}
    assert [g["name"] for g in t["segments"]] == ["A", "A1"] and t["here"] == "A"
    assert t["segments"][0]["from_m"] <= t["progress_m"] < t["segments"][0]["to_m"]     # on A: inside A
    t2 = sa.update(live(52.0030, 3.9980, 12.0), sel, a, None)
    assert t2["progress_m"] > t["progress_m"]
    assert sa.update(live(52.0000, 3.9981, 5.0), sel, a, None) is None                  # at the holding point: done
    assert sa.update(live(52.0050, 3.9980, 8.0), sel, a, None) is None                  # the same choice: not again


def test_standalone_taxi_in_only_after_a_landing(tmp_path):
    a = aptdata.load(write_apt(tmp_path), "TEST")
    sa = standalone.Standalone()
    sel = {"dep": {}, "arr": {"rwy": "36", "exit": "A3", "stand": "12", "via": "A"}}
    assert sa.update(live(52.0190, 3.9985, 20.0), sel, None, a) is None                 # never flew: no taxi in
    sa.update(live(52.0, 4.0, 140.0, ground=False), sel, None, a)
    t = sa.update(live(52.0190, 3.9985, 20.0), sel, None, a)
    assert t["kind"] == "arrival" and t["start"] == {"label": "RWY 36", "sub": "EXIT A3"}
    assert t["end"] == {"label": "12", "sub": "STAND"} and [g["name"] for g in t["segments"]] == ["A3", "A"]
    assert sa.update(live(52.0150, 3.9961, 0.0), sel, None, a) is None                  # parked at the stand


# ---------------------------------------------------------------- the plugin itself
def plugin(tmp_path):
    root = write_apt(tmp_path)
    p = TS.PythonInterface()
    p.root = p.state.root = root
    p.load_cfg()
    return p


def wait_airport(p, icao):
    for _ in range(200):
        a = p.airport(icao)
        if a != "loading":
            return a
        time.sleep(0.02)
    raise AssertionError("airport not read")


def test_settings_are_saved_and_the_route_choice_follows_the_runway(tmp_path, monkeypatch):
    p = plugin(tmp_path)
    monkeypatch.setattr(TS, "xp", None)
    p.settings_act("simbrief_id", "")
    p.settings_act("dep.rwy", "36")
    p.settings_act("dep.hp", "A1")
    p.settings_act("dep.rwy", "18")
    assert p.sel["dep"] == {"rwy": "18"}                                                 # a new runway: choose its HP again
    p.settings_act("tarmacpilot", False)
    prf = open(os.path.join(p.root, "Output", "preferences", "TarmacSync.prf"), encoding="utf-8").read()
    assert "tarmacpilot 0" in prf
    assert json.load(open(p.sel_path(), encoding="utf-8"))["dep"] == {"rwy": "18"}


def test_simbrief_id_of_tarmacpilot_only_when_tarmacpilot_is_on(tmp_path):
    p = plugin(tmp_path)
    TS.write_prefs(p.prf_path("TarmacPilot.prf"), {"simbrief_id": "4812345"})
    p.cfg["tarmacpilot"] = True
    assert p.pilot_id() == "4812345"
    p.cfg["tarmacpilot"] = False
    assert p.pilot_id() == ""
    p.cfg["simbrief_id"] = "111222"
    assert p.pilot_id() == "111222"


def test_the_bar_shows_our_own_route_also_while_tarmacpilot_shows_one(tmp_path):
    p = plugin(tmp_path)
    wait_airport(p, "TEST")
    p.sel = {"key": None, "dep": {"icao": "TEST", "rwy": "36", "hp": "A1"}, "arr": {}, "remarks_done": True}
    tp = {"t": time.time(), "kind": "departure", "icao": "TEST", "total_m": 800.0, "progress_m": 200.0,
          "start": {"label": "12", "sub": "STAND"}, "end": {"label": "RWY 36", "sub": "HOLD A1"},
          "segments": [{"name": "A", "from_m": 0, "to_m": 800}]}
    path = os.path.join(p.root, TS.TAXI_FILE)
    os.makedirs(os.path.dirname(path))
    json.dump(tp, open(path, "w"))
    p.cfg["tarmacpilot"] = True
    t = p.taxi_now(live(52.01, 3.998, 10.0), 50000.0)
    assert t["source"] == "tarmacsync" and t["end"]["sub"] == "HOLD A1" and t["times"]["ttg"] and t["times"]["eta"]
    p.cfg["tarmacpilot"] = False
    t = p.taxi_now(live(52.01, 3.998, 10.0), 50000.0)
    assert t["source"] == "tarmacsync" and t["end"]["sub"] == "HOLD A1"


class FakeImgui:
    """Enough of pyimgui 2.0 for the drawings; records the texts."""
    INPUT_TEXT_CHARS_DECIMAL = INPUT_TEXT_CHARS_UPPERCASE = 0

    def __init__(self):
        self.texts = []

    def __getattr__(self, name):
        return lambda *a, **k: None

    def section(self, ident, title, icon, shown, level=0):
        self.texts.append(title)
        return not shown                            # a click on all that is closed: everything is laid out

    def checkbox(self, label, state):
        return False, state

    def slider_int(self, label, value, *a):
        return False, value

    slider_float = slider_int

    def input_text(self, label, value, *a):
        return False, value

    def button(self, *a):
        return False

    def selectable(self, label, selected=False, *a):
        self.texts.append(label.split("##")[0])
        return False, selected

    def begin_combo(self, label, preview, *a):
        self.texts.append(preview)
        return type("C", (), {"opened": True})()

    def is_item_deactivated(self):
        return False

    def text(self, s):
        self.texts.append(s)

    text_disabled = text

    def text_colored(self, s, *c):
        self.texts.append(s)

    def get_window_draw_list(self):
        return self

    def get_window_position(self):
        return 0.0, 0.0

    def get_window_size(self):
        return 1800.0, 118.0

    def calc_text_size(self, s):
        return 7.0 * len(s), 13.0

    def get_color_u32_rgba(self, *c):
        return 0


def test_units_is_tarmacsyncs_own_row_with_the_bars(tmp_path):
    p = plugin(tmp_path)
    p.cfg["sim_bar"], p.cfg["flight_bar"] = False, True                          # only the flight bar
    im = FakeImgui()
    settings_ui.draw(im, TS.SettingsView(p), lambda *a: None)
    assert im.texts.index("Units (bars and map)") < im.texts.index("TarmacPilot")


def test_taxi_bar_header_shows_chrono_time_to_go_and_arrival():
    im = FakeImgui()
    t = {"kind": "departure", "icao": "TEST", "total_m": 800.0, "progress_m": 200.0, "start": {}, "end": {},
         "segments": [{"name": "A", "from_m": 0, "to_m": 800}], "times": {"chrono": "1:05", "ttg": "2:10", "eta": "14:32"}}
    TS.draw_taxi_bar(im, t, 12)
    assert "CHRONO " in im.texts and "1:05" in im.texts and "2:10" in im.texts and "14:32" in im.texts


def test_new_flight_plan_fills_the_gates_from_the_remarks(tmp_path):
    p = plugin(tmp_path)
    p.state.plan = {"origin": "TEST", "destination": "TEST", "generated": "77", "dep_gate": "D7", "arr_gate": "12"}
    for _ in range(200):
        p.follow_plan()
        if p.sel.get("remarks_done"):
            break
        time.sleep(0.02)
    assert p.sel["key"] == "77" and p.sel["dep"]["gate"] == "Gate D7" and p.sel["arr"]["stand"] == "12"


def test_the_menu_has_only_settings(tmp_path, monkeypatch):
    items = []

    class FakeXp:
        Menu_Checked = Menu_Unchecked = CommandBegin = 0

        def __getattr__(self, name):
            return lambda *a, **k: None

        def getSystemPath(self):
            return write_apt(tmp_path)

        def appendMenuItem(self, menu, name, ref):
            items.append(name)
            return len(items)

        def appendMenuItemWithCommand(self, menu, name, cmd):
            items.append(name)
            return len(items)

        def createMenu(self, *a):
            return "menu"

    monkeypatch.setattr(TS, "xp", FakeXp())
    TS.PythonInterface().XPluginStart()
    assert items == ["TarmacXP", "TarmacSync"]      # one click: the settings window


def test_close_never_deletes_the_window_while_it_is_drawn(tmp_path, monkeypatch):
    """Deleting a window inside its own draw callback crashed X-Plane (imgui core, 14-12): the loop closes it."""
    p = plugin(tmp_path)
    deleted = []
    p.set_win = type("W", (), {"close": lambda self: deleted.append(1), "windowID": 1})()
    p.settings_act("close", None)
    assert deleted == [] and p.set_win is not None
    monkeypatch.setattr(TS, "xp", type("X", (), {"__getattr__": lambda self, n: (lambda *a, **k: 0)})())
    p.refs = {k: None for k in ("lat", "lon", "elev", "gs", "hdg", "ias", "vs", "gnd", "local")}
    p.loop(0.5, 0.5, 1, None)
    assert deleted == [1] and p.set_win is None


def test_a_failing_list_still_pops_what_it_pushed(tmp_path):
    """ImGui crashes on an unbalanced push/pop: a list that fails halfway still pops its item width and ends its combo."""
    pushes, ends = [], []

    class Broken(FakeImgui):
        def push_item_width(self, w):
            pushes.append(1)

        def pop_item_width(self):
            pushes.pop()

        def end_combo(self):
            ends.append(1)

        def selectable(self, *a):
            raise RuntimeError("broken")

    try:
        settings_ui._units(Broken(), "metric", lambda *a: None)
    except RuntimeError:
        pass
    assert pushes == [] and ends == [1]


# ---------------------------------------------------------------- the flight bar
def test_flight_fraction_is_flown_part_clamped():
    assert TS.flight_fraction(250.0, 1000.0) == 0.75
    assert TS.flight_fraction(1000.0, 1000.0) == 0.0 and TS.flight_fraction(0.0, 1000.0) == 1.0
    assert TS.flight_fraction(-5.0, 1000.0) == 1.0 and TS.flight_fraction(1500.0, 1000.0) == 0.0     # clamped
    assert TS.flight_fraction(10.0, 0) == 0.0 and TS.flight_fraction(None, 100.0) == 0.0


def test_flight_bar_data_hides_empty_fields_and_none_without_plan():
    assert TS.flight_bar_data(None, None, None) is None
    plan = {"origin": "EHAM", "destination": "KJFK", "callsign": "KL641", "aircraft": None, "total_nm": 3000.0,
            "dep_gate": "D7", "dep_term": None, "arr_gate": None}
    lv = {"t": time.time(), "alt_ft": 35000, "gs_kt": 480, "on_ground": False}
    d = TS.flight_bar_data(plan, lv, {"togo_nm": 750.0})
    f = dict(d["fields"])
    assert f["ROUTE"] == "EHAM > KJFK" and f["DEP GATE"] == "D7" and f["CALLSIGN"] == "KL641"
    assert "ARR GATE" not in f and "AIRCRAFT" not in f
    assert f["ALT"] == "FL350" and f["GS"] == "480 kt" and f["TO GO"] == "750 nm" and d["frac"] == 0.75
    lv["on_ground"] = True
    assert dict(TS.flight_bar_data(plan, lv, None)["fields"])["ALT"] == "GND"


def test_flight_bar_draws_no_flight_plan_and_the_fields():
    im = FakeImgui()
    TS.draw_flight_bar(im, None)
    assert "No flight plan" in im.texts
    im = FakeImgui()
    plan = {"origin": "EHAM", "destination": "KJFK", "total_nm": 3000.0}
    TS.draw_flight_bar(im, TS.flight_bar_data(plan, None, None))
    assert "EHAM" in im.texts and "KJFK" in im.texts and "ROUTE " in im.texts


def test_bar_geometry_default_and_validation():
    bounds = (0, 1080, 1920, 0)
    l, t, r, b = TS.bar_geo_default(bounds)
    assert t == 1080 - TS.BAR_MARGIN and (l + r) // 2 == 960 and t - b == int(round(TS.BAR_H * TS.BAR_START_SCALE))
    assert TS.bar_geo_parse("%d %d %d %d" % (l, t, r, b), bounds) == (l, t, r, b)
    assert TS.bar_geo_parse("", bounds) is None and TS.bar_geo_parse("a b c d", bounds) is None
    assert TS.bar_geo_parse("100 500 150 480", bounds) is None                                   # below BAR_MIN_W/H
    assert TS.bar_geo_parse("5000 500 5800 300", bounds) is None                                 # off the screen


def test_flight_bar_settings_are_saved_and_loaded(tmp_path, monkeypatch):
    p = plugin(tmp_path)
    assert p.cfg["flight_bar"] is True and p.cfg["fbar_opacity"] == TS.BAR_OPACITY and p.cfg["fbar_font"] == TS.BAR_FONT
    monkeypatch.setattr(TS, "xp", None)
    p.settings_act("flight_bar", True)
    p.settings_act("fbar_opacity", 55)
    p.settings_act("fbar_opacity_save", None)
    p.settings_act("fbar_font", 160)
    p.settings_act("fbar_font_save", None)
    p.save_cfg(fbar_geo="10 300 900 200")
    p.settings_act("bar_opacity", 40)                                                            # the taxi bar keeps its own
    p.settings_act("bar_opacity_save", None)
    q = TS.PythonInterface()
    q.root = p.root
    q.load_cfg()
    assert q.cfg["flight_bar"] is True and q.cfg["fbar_opacity"] == 55 and q.cfg["fbar_font"] == 160
    assert q.cfg["fbar_geo"] == "10 300 900 200" and q.cfg["bar_opacity"] == 40
    v = TS.SettingsView(q)
    assert v.flight_bar is True and v.fbar_opacity == 55 and v.fbar_font == 160
    im = FakeImgui()
    settings_ui.draw(im, v, lambda *a: None)


def test_taxi_bar_rows_and_margins_line_up():
    """The data on one line in one letter size; stand and runway on the same margins as the data above them."""
    class Im(FakeImgui):
        k, size, rows = 1.0, (855.0, 68.0), None

        def get_window_size(self): return self.size
        def set_window_font_scale(self, k): self.k = k
        def calc_text_size(self, s): return 7.0 * len(s) * self.k, 13.0 * self.k
        def set_cursor_screen_pos(self, p): self.p = p
        def text_colored(self, s, *c): self.rows[s.strip()] = (self.p[0], self.p[1], self.p[0] + 7.0 * len(s) * self.k)
        def add_rect_filled(self, *a):
            self.box = a                                    # the last one: the blue sign of the runway
            self.boxes.append(a)

    t = {"icao": "EHAM", "kind": "departure", "start": {"label": "E4", "sub": "STAND"}, "end": {"label": "RWY 24"}, "total_m": 1000.0,
         "segments": [{"name": "A", "from_m": 0.0, "to_m": 1000.0}], "times": {"chrono": "0:00", "ttg": "3:43", "eta": "15:42"}}
    for size, font in (((855.0, 68.0), 122), ((1280.0, 83.0), 130), ((855.0, 68.0), 200), ((480.0, 60.0), 130)):
        im = Im()
        im.size, im.rows, im.boxes = size, {}, []
        TS.draw_taxi_bar(im, t, 12, 0.0, 92, font)
        r = im.rows
        right = next(k for k in r if "TO GO" in k and "km" in k or " m" in k)
        assert len({round(r[k][1], 3) for k in ("TAXI OUT - EHAM", "LIVE", "CHRONO", right)}) == 1
        assert abs(im.boxes[-2][0] - r["TAXI OUT - EHAM"][0]) < 0.01 and abs(r["STAND"][0] - im.boxes[-2][0]) < 0.01     # the sign of the stand
        assert im.boxes[-2][0] < r["E4"][0] and r["E4"][2] < im.boxes[-2][2]
        assert abs(im.box[2] - r[right][2]) < 0.01 and im.box[0] < r["RWY 24"][0] and r["RWY 24"][2] < im.box[2]
        assert abs((r["RWY 24"][0] - im.box[0]) - (im.box[2] - r["RWY 24"][2])) < 0.01 and abs(r["STAND"][1] - r["A"][1]) < 0.01
        assert r["LIVE"][2] < r["CHRONO"][0] and r["RWY 24"][2] <= size[0]


class FakeXp:
    """One window and one mouse (X-Plane coordinates, y up)."""
    def __init__(self, geo):
        self.geo, self.mouse, self.shown = tuple(geo), (0, 0), 1

    def getScreenBoundsGlobal(self): return (0, 1440, 2560, 0)
    def getWindowGeometry(self, wid): return self.geo
    def setWindowGeometry(self, wid, *geo): self.geo = tuple(geo)
    def setWindowIsVisible(self, wid, on): self.shown = on
    def getMouseLocationGlobal(self): return self.mouse
    def getDataf(self, ref): return 0.0

    # a plain window, and what drawing in it asks for
    MouseDown, MouseDrag, MouseUp = 1, 2, 3
    CursorDefault = WindowDecorationNone = WindowLayerFlightOverlay = 0
    def createWindowEx(self, *a): return 1
    def destroyWindow(self, wid): pass
    def bringWindowToFront(self, wid): pass
    def findDataRef(self, name): return name
    def getDatavf(self, ref, out, *a): out[:] = [1.0 if i % 5 == 0 else 0.0 for i in range(16)]
    def getDatavi(self, ref, out, *a): out[:] = [0, 0, 2, 2]
    def setGraphicsState(self, *a): pass


def fake_gl(monkeypatch):
    """OpenGL that only notes what is asked of it: gl.calls = [(name, arguments)]."""
    calls = []

    class GL(types.ModuleType):
        def __getattr__(self, name):
            if name.startswith("GL_"):
                return 1 << (sum(map(ord, name)) % 20)
            return lambda *a: calls.append((name, a)) or False
    fake = types.ModuleType("OpenGL")
    fake.GL = GL("OpenGL.GL")
    fake.GL.calls = calls
    monkeypatch.setitem(sys.modules, "OpenGL", fake)
    monkeypatch.setitem(sys.modules, "OpenGL.GL", fake.GL)
    return fake.GL


def bar_rig(tmp_path, monkeypatch, which, geo):
    """The real window and draw callback of a bar with a mouse: frame(position, button down) gives the texts it shows."""
    x = FakeXp(geo)

    class Im(FakeImgui):
        clicked = down = False
        def get_window_size(self): return float(x.geo[2] - x.geo[0]), float(x.geo[1] - x.geo[3])
        def is_mouse_clicked(self, b): return self.clicked
        def is_mouse_down(self, b): return self.down
        def is_window_hovered(self): return x.geo[0] <= x.mouse[0] <= x.geo[2] and x.geo[3] <= x.mouse[1] <= x.geo[1]

    im = Im()                                       # still ImGui: the list of taxiways
    fake_gl(monkeypatch)
    monkeypatch.setattr(TS, "xp", x)
    monkeypatch.setattr(airmap, "xp", x)
    monkeypatch.setitem(sys.modules, "imgui", im)
    p = plugin(tmp_path)
    p.refs = {"gs": None}
    p.cfg.update({"sim_bar": True, "flight_bar": True, which + "_geo": "%d %d %d %d" % tuple(geo)})
    p.bar_taxi = {"kind": "departure", "icao": "EHAM", "total_m": 1000.0, "t": time.time(), "here": "A",
                  "segments": [{"name": "A", "from_m": 0.0, "to_m": 1000.0}]}
    now = type("Now", (), {"__getattr__": lambda s, n: getattr(TS.xp, n)})()      # a test may bring its own xp later
    win = barcanvas.Window(now, geo, getattr(p, which + "_draw"), which)
    setattr(p, which + "_win", win)
    setattr(p, which + "_geo_now", "%d %d %d %d" % tuple(geo))
    draw = getattr(p, which + "_draw")

    def frame(pos, down):
        x = TS.xp
        im.clicked, im.down, x.mouse = down and not im.down, down, pos
        g = x.getWindowGeometry(1)
        inside = g[0] <= pos[0] <= g[2] and g[3] <= pos[1] <= g[1]
        if im.clicked and inside:                    # as X-Plane: a press reaches only the window under the mouse
            win.click(1, pos[0], pos[1], x.MouseDown, None)
        elif not down and win.down:
            win.click(1, pos[0], pos[1], x.MouseUp, None)
        win.drawn = False
        draw(1, None)
        return list(win.picture.texts) if win.drawn else []

    def at(name):
        q = TS.bar_controls(x.geo[1] - x.geo[3])[name]
        q = (q[0], q[1], q[0] + q[2], q[1] + q[2]) if name == "icon" else q
        return x.geo[0] + (q[0] + q[2]) / 2.0, x.geo[1] - (q[1] + q[3]) / 2.0
    return p, x, frame, at


@pytest.mark.parametrize("size", [(900, 50), (1488, 86), (1700, 118)])
@pytest.mark.parametrize("hovered", [False, True])
def test_the_resize_stripes_are_yellow_and_always_there(size: tuple[int, int], hovered: bool) -> None:
    """Also without the mouse on the bar; every stripe lies where the mouse grabs the corner."""
    canvas = barcanvas.Canvas(*size, hovered=hovered)
    TS.draw_bar_grip(canvas)
    points = list(zip(canvas._v[0::2], canvas._v[1::2]))
    assert points and bytes(canvas._c[0:3]) == barcanvas._bytes(TS.BAR_YELLOW)[:3]
    assert all(TS.on_bar_grip((x, size[1] - y), (0, size[1], size[0], 0)) for x, y in points)


def test_both_bars_are_on_at_the_first_start(tmp_path):
    """No TarmacSync.prf yet: the taxi bar and the flight bar are both on; a bar the pilot switched off stays off."""
    p = plugin(tmp_path)
    assert p.cfg["sim_bar"] is True and p.cfg["flight_bar"] is True
    p.save_cfg(sim_bar="0", flight_bar="0")
    p.load_cfg()
    assert p.cfg["sim_bar"] is False and p.cfg["flight_bar"] is False


BARS = [("bar", "sim_bar", (1399, 157, 2487, 41)), ("fbar", "flight_bar", (1045, 1096, 1629, 1042))]


def test_bar_x_closes_the_bar_and_leaves_it_switched_on(tmp_path, monkeypatch):
    for which, switch, geo in BARS:
        folder = tmp_path / which
        folder.mkdir()
        p, x, frame, at = bar_rig(folder, monkeypatch, which, geo)
        frame(at("close"), True)
        assert p.cfg[switch] is True                                     # only when released on the button
        frame((1500, 700), True)
        assert x.geo == geo                                              # a button never drags the bar
        frame((1500, 700), False)
        assert p.cfg[switch] is True                                     # released elsewhere: nothing happens
        frame(at("close"), True)
        frame(at("close"), False)
        name = "taxi" if which == "bar" else "flight"
        prf = Path(p.prf_path("TarmacSync.prf"))
        assert p.cfg[switch] is True and frame((0, 0), False) == [], name  # switched on, not drawn
        assert switch in p.bar_closed and (not prf.exists() or switch + " 0" not in prf.read_text())
        assert (p.bar_wanted() if which == "bar" else p.fbar_wanted()) is False
        p.load_cfg()
        assert p.cfg[switch] is True and p.cfg[which + "_geo"] in ("", "%d %d %d %d" % geo)


@pytest.mark.parametrize("which, switch, geo", BARS)
@pytest.mark.parametrize("by", ["the settings window", "the file, as TarmacPilot does", "the next start"])
def test_a_closed_bar_comes_back(tmp_path, monkeypatch, which, switch, geo, by):
    p, _, frame, at = bar_rig(tmp_path, monkeypatch, which, geo)
    p.follow_prf()
    frame(at("close"), True)
    frame(at("close"), False)
    assert frame((0, 0), False) == []
    if by == "the next start":
        root, p = p.root, TS.PythonInterface()                             # a new instance, as after a reload
        p.root = root
        p.load_cfg()
    for value in (False, True) if by == "the settings window" else ():
        p.settings_act(switch, value)
    for value in ("0", "1") if by.startswith("the file") else ():
        TS.write_prefs(p.prf_path("TarmacSync.prf"), {switch: value})
        p.follow_prf()
    assert p.cfg[switch] is True and switch not in p.bar_closed


def test_taxi_bar_on_reads_0_while_the_taxi_bar_is_closed(tmp_path, monkeypatch):
    p, _, frame, at = bar_rig(tmp_path, monkeypatch, "bar", BARS[0][2])
    p.enabled, p.cfg["tarmacpilot"] = True, True
    assert p.read_bar_on(None) == 1
    frame(at("close"), True)
    frame(at("close"), False)
    assert p.read_bar_on(None) == 0 and TS.SettingsView(p).sim_bar is True       # the check box stays ticked
    p.settings_act("sim_bar", True)
    assert p.read_bar_on(None) == 1


def test_bar_minimise_move_and_open_keeps_the_size(tmp_path, monkeypatch):
    for which, switch, geo in BARS:
        folder = tmp_path / which
        folder.mkdir()
        p, x, frame, at = bar_rig(folder, monkeypatch, which, geo)
        assert frame((0, 0), False)
        frame(at("icon"), True)
        frame(at("icon"), False)
        l, t, r, b = x.geo
        assert (l, t) == geo[:2] and r - l == t - b == TS.BAR_TILE      # both bars: the same square
        p.bar_remember(which)
        assert frame((0, 0), False) == [] and p.bar_geo_full(which) == geo
        frame((l + 9, t - 9), True)                                      # a click opens it: exactly the old bar
        frame((l + 10, t - 9), False)
        assert x.geo == geo and p.cfg[which + "_min"] is False
        frame(at("icon"), True)
        frame(at("icon"), False)
        frame((l + 9, t - 9), True)                                      # drag the square: it stays a square
        frame((l - 91, t - 9), True)
        frame((l - 91, t - 9), False)
        assert x.geo == (l - 100, t, r - 100, b) and p.cfg[which + "_min"] is True
        p.bar_remember(which)
        q = TS.PythonInterface()                                         # the next start: minimised, at the new place
        q.root = p.root
        q.load_cfg()
        assert q.cfg[which + "_min"] is True and q.bar_geo_show(which) == x.geo
        p.bar_minimise(which, False)
        assert x.geo == (geo[0] - 100, geo[1], geo[2] - 100, geo[3])


@pytest.mark.parametrize("which", ["bar", "fbar"])
def test_a_bar_goes_to_its_place_again_when_the_screen_changes(tmp_path, monkeypatch, which: str) -> None:
    """X-Plane still loading in a small window, then the full screen: the place of the pilot counts, else the top."""
    small, big, mine = (0, 768, 1024, 0), (0, 1440, 2560, 0), (900, 1300, 2100, 1210)
    p, x, frame, at = bar_rig(tmp_path, monkeypatch, which, mine)
    for saved, wanted in ((mine, mine), (None, TS.bar_geo_default(big))):
        p.cfg[which + "_geo"] = "%d %d %d %d" % saved if saved else ""
        x.getScreenBoundsGlobal = lambda: small
        p.bar_place(which)
        assert x.geo[1] <= small[1] and x.geo[2] <= small[2]
        x.getScreenBoundsGlobal = lambda: big
        x.geo = tuple(v + 7 for v in x.geo)                             # X-Plane moved it along: not the pilot
        p.bar_remember(which)
        assert x.geo == wanted and p.cfg[which + "_geo"] == ("%d %d %d %d" % saved if saved else "")
    x.geo = (500, 900, 1700, 810)                                        # now the pilot moves it: kept
    p.bar_remember(which)
    assert p.cfg[which + "_geo"] == "500 900 1700 810"


def test_bar_opens_on_the_screen_and_reset_opens_it(tmp_path, monkeypatch):
    p, x, frame, at = bar_rig(tmp_path, monkeypatch, "bar", (1399, 157, 2487, 41))
    p.bar_minimise("bar", True)
    x.geo = (2490, 60, 2554, 0)                                          # the square in the bottom right corner
    p.bar_minimise("bar", False)
    assert x.geo == (2560 - 1088, 116, 2560, 0)
    p.bar_minimise("bar", True)
    p.settings_act("bar_reset", None)
    assert p.cfg["bar_min"] is False and x.geo == p.bar_geo_default()


def test_bar_still_drags_and_resizes(tmp_path, monkeypatch):
    p, x, frame, at = bar_rig(tmp_path, monkeypatch, "bar", (1000, 500, 1800, 400))
    frame((1400, 450), True)
    frame((1410, 470), True)
    frame((1410, 470), False)
    assert x.geo == (1010, 520, 1810, 420)
    frame((1808, 422), True)
    frame((1858, 402), True)
    frame((1858, 402), False)
    assert x.geo == (1010, 520, 1860, 400)


def test_bar_icon_drags_without_minimising(tmp_path, monkeypatch):
    for which, switch, geo in BARS:
        folder = tmp_path / which
        folder.mkdir()
        p, x, frame, at = bar_rig(folder, monkeypatch, which, geo)
        mx, my = at("icon")
        frame((mx, my), True)
        frame((mx - 50, my + 20), True)
        frame((mx, my), True)                                            # dragged and back again: still no click
        frame((mx - 50, my + 20), True)
        frame((mx - 50, my + 20), False)
        assert x.geo == (geo[0] - 50, geo[1] + 20, geo[2] - 50, geo[3] + 20) and not p.cfg.get(which + "_min")


def test_the_icon_gets_no_border_under_the_mouse_and_still_minimises(tmp_path, monkeypatch) -> None:
    def borders(over: str | None) -> list[tuple]:
        drawn: list[tuple] = []
        im = FakeImgui()
        im.add_rect = lambda *a, **k: drawn.append(a)
        TS.draw_bar_buttons(im, over)
        return drawn

    assert len(borders("icon")) == len(borders(None)) == 1      # only that of the x
    p, _x, frame, at = bar_rig(tmp_path, monkeypatch, "bar", (1399, 157, 2487, 41))
    frame(at("icon"), True)
    frame(at("icon"), False)
    assert p.cfg["bar_min"] is True


def test_bar_buttons_fit_at_every_size():
    for h in (TS.BAR_MIN_H, 40, 54, 83, 118, 300):
        q = TS.bar_controls(float(h))
        ix, iy, size = q["icon"]
        assert "min" not in q and q["close"][2] <= h * 0.89 + 0.01
        assert size > 0 and iy >= q["close"][3] and iy + size <= h and ix >= 0 and ix + size <= h * 0.89 + 0.01


def test_flight_bar_in_the_air_taxi_bar_on_the_ground(tmp_path, monkeypatch):
    """1.2.6: the flight bar shows from take-off to touchdown, the taxi bar on the ground; a bounce does not switch them."""
    p = plugin(tmp_path)
    p.cfg.update(sim_bar=True, flight_bar=True)
    clock = [1000.0]
    ground = [1]
    visible = {}

    class FakeXp:
        def __getattr__(self, name):
            return lambda *a, **k: 0

        def getDatai(self, ref):
            return ground[0] if ref == "gnd" else 0

        def setWindowIsVisible(self, wid, on):
            visible[wid] = bool(on)

    monkeypatch.setattr(TS, "xp", FakeXp())
    monkeypatch.setattr(TS.time, "time", lambda: clock[0])
    p.refs = {k: k for k in ("lat", "lon", "elev", "gs", "hdg", "ias", "vs", "gnd", "local")}
    win = lambda wid: type("W", (), {"windowID": wid})()
    monkeypatch.setattr(p, "bar_make", lambda: setattr(p, "bar_win", win("taxi")))
    monkeypatch.setattr(p, "fbar_make", lambda: setattr(p, "fbar_win", win("flight")))
    monkeypatch.setattr(p, "taxi_now", lambda live, local: {"total_m": 900})
    monkeypatch.setattr(p, "follow_plan", lambda: None)
    monkeypatch.setattr(p, "follow_prf", lambda: None)
    monkeypatch.setattr(p, "bar_remember", lambda which: None)

    def run(seconds, gnd):
        ground[0] = gnd
        for _ in range(seconds):
            clock[0] += 1.0
            p.loop(1, 1, 1, None)

    run(5, 1)                                        # taxiing out
    assert visible.get("taxi") is True and not visible.get("flight")
    run(10, 0)                                       # take-off
    assert visible["flight"] is True and visible["taxi"] is False
    run(1, 1)                                        # one bounce on landing: no switch yet
    run(1, 0)
    assert visible["flight"] is True and visible["taxi"] is False
    run(10, 1)                                       # touchdown and rolling out
    assert visible["taxi"] is True and visible["flight"] is False
    p.cfg["flight_bar"] = False                      # the switch stays the master: off is off, also in the air
    run(10, 0)
    assert visible["flight"] is False


# -- another taxiway, clicked in the taxi bar (ATC gives another way)
def pick_rig(tmp_path, monkeypatch, geo=(400, 157, 1488, 41)):
    p, x, frame, at = bar_rig(tmp_path, monkeypatch, "bar", geo)
    (tmp_path / "Output" / "TarmacPilot").mkdir(parents=True, exist_ok=True)
    p.root, p.bar_shown = str(tmp_path), True
    p.bar_taxi = {"kind": "departure", "icao": "EHAM", "total_m": 1000.0, "t": time.time(), "progress_m": 100.0, "route_id": "abc",
                  "start": {"label": "D7"}, "end": {"label": "RWY 24"}, "segments": [
                      {"name": "A", "from_m": 0.0, "to_m": 400.0, "change": False},
                      {"name": "B", "from_m": 400.0, "to_m": 700.0, "change": True},
                      {"name": "E", "from_m": 700.0, "to_m": 1000.0, "change": True}]}
    wins = {1: x}
    lst = FakeXp((0, 10, 10, 0))
    wins[2] = lst
    monkeypatch.setattr(x, "getWindowGeometry", lambda wid: wins[wid].geo, raising=False)
    monkeypatch.setattr(x, "setWindowGeometry", lambda wid, *g: setattr(wins[wid], "geo", tuple(g)), raising=False)
    monkeypatch.setattr(x, "setWindowIsVisible", lambda wid, on: setattr(wins[wid], "shown", on), raising=False)
    x.bringWindowToFront = lambda wid: None
    x.createWindowEx = lambda *a: 2
    lst.shown = 0
    frame((0, 700), False)

    def click(number):
        h = next(h for h in p.bar_hits if h[4] == number)
        pos = x.geo[0] + (h[0] + h[2]) / 2.0, x.geo[1] - (h[1] + h[3]) / 2.0
        frame(pos, True)
        frame(pos, False)
        return pos

    def asked():
        try:
            return json.loads((tmp_path / TS.ASK_FILE).read_text(encoding="utf-8"))
        except OSError:
            return None

    def answer(**data):
        (tmp_path / TS.ANSWER_FILE).write_text(json.dumps(dict(data, n=p.pick["n"])), encoding="utf-8")
        p.pick_tick()
    return p, x, lst, frame, click, asked, answer


TWO = [{"name": "Q", "extra": "+250 m", "crosses": []}, {"name": "S", "extra": "+1.2 km", "crosses": ["06/24"]}]


def test_taxiway_list_asks_shows_and_picks(tmp_path, monkeypatch):
    p, x, lst, frame, click, asked, answer = pick_rig(tmp_path, monkeypatch)
    assert [h[4] for h in p.bar_hits] == [1, 2]                          # A: we are on it
    click(1)
    q = asked()
    assert (q["route"], q["box"], q["pick"]) == ("abc", 400.0, None) and x.geo == (400, 157, 1488, 41)
    p.pick_tick()
    assert lst.shown == 1
    answer(state="list", options=TWO)
    assert lst.geo[3] >= x.geo[1]                                        # no room below the bar: above it
    p.pick_draw(2, None)
    assert p.pick_win.picture.texts == ["Instead of B:", "Q", "+250 m", "S", "+1.2 km", "crosses 06/24"]
    x.mouse = lst.geo[0] + 20, lst.geo[1] - TS.PICK_PAD - 2.5 * TS.PICK_ROW     # the second row
    p.pick_win.click(2, *x.mouse, x.MouseDown, None)
    p.pick_draw(2, None)
    p.pick_win.click(2, *x.mouse, x.MouseUp, None)
    assert asked()["pick"] == "S" and asked()["n"] > q["n"] and p.pick["state"] == "busy"
    p.pick_tick()
    assert lst.shown == 0                                                # chosen: closed at once
    answer(state="no", text="S not possible, route unchanged")
    assert lst.shown == 1 and p.pick["text"].startswith("S not possible")     # only a refusal is shown
    p.pick["since"] -= 60.0
    p.pick_tick()
    assert p.pick is None and lst.shown == 0
    x.mouse = 0, 700
    click(1)
    answer(state="done", text="Route over S")
    assert p.pick is None and lst.shown == 0


def test_taxiway_list_closes(tmp_path, monkeypatch):
    p, x, lst, frame, click, asked, answer = pick_rig(tmp_path, monkeypatch)
    pos = click(1)
    answer(state="list", options=TWO)
    click(1)
    assert p.pick is None                                                # a second click on the same taxiway
    click(1)
    assert p.pick is not None                                            # and it opens again
    answer(state="list", options=TWO)
    click(2)
    assert p.pick["name"] == "E"                                         # another one: that list
    answer(state="list", options=TWO)
    x.mouse = pos[0], 1200
    p.pick["since"] -= 600.0
    p.pick_tick()
    assert p.pick["name"] == "E" and lst.shown == 1                      # it stays open, wherever the mouse is
    p.bar_taxi["segments"][2]["change"] = False
    p.pick_tick()
    assert p.pick is None and lst.shown == 0                             # too near to turn there now
    p.bar_taxi["segments"][2]["change"] = True
    click(1)
    p.pick["since"] -= 60.0
    p.pick_tick()
    assert p.pick["text"] == "No answer from TarmacPilot"
    p.bar_taxi = None
    p.pick_tick()
    assert p.pick is None


def test_the_bar_still_drags_from_a_taxiway(tmp_path, monkeypatch):
    p, x, lst, frame, click, asked, answer = pick_rig(tmp_path, monkeypatch)
    h = p.bar_hits[0]
    pos = x.geo[0] + (h[0] + h[2]) / 2.0, x.geo[1] - (h[1] + h[3]) / 2.0
    frame(pos, True)
    frame((pos[0] + 40, pos[1] + 30), True)
    frame((pos[0] + 40, pos[1] + 30), False)
    assert x.geo == (440, 187, 1528, 71) and p.pick is None and asked() is None


def test_without_tarmacpilot_nothing_can_be_clicked(tmp_path, monkeypatch):
    p, x, lst, frame, click, asked, answer = pick_rig(tmp_path, monkeypatch)
    for g in p.bar_taxi["segments"]:
        g.pop("change")                                                  # our own route, or an older TarmacPilot
    frame((0, 700), False)
    assert p.bar_hits == []


def test_the_top_row_of_the_taxi_bar_keeps_the_size_of_the_other_rows():
    """A higher bar or bigger letters: the top row grows with them; TAXIED makes room instead of smaller letters."""
    t = {"kind": "departure", "icao": "EHAM", "total_m": 4300.0, "progress_m": 1200.0, "segments": [{"name": "A", "from_m": 0.0, "to_m": 4300.0}],
         "times": {"chrono": "00:12:10", "ttg": "00:04:00", "eta": "12:34Z"}}

    def row(w, h, font):
        class Im(FakeImgui):
            scale = 1.0
            def get_window_size(self): return float(w), float(h)
            def set_window_font_scale(self, k): self.scale = k
            def calc_text_size(self, q): return 7.0 * len(q) * self.scale, 13.0 * self.scale
            def text_colored(self, q, *c): self.texts.append((q, self.scale))
        im = Im()
        TS.draw_taxi_bar(im, t, 12, font=font)
        size = dict(im.texts)
        return size, next(q for q in size if "TO GO" in q and "km" in q)
    for w, h, font in ((1088, 116, 130), (1800, 118, 130), (940, 68, 130), (940, 68, 170)):
        size, right = row(w, h, font)
        assert abs(size[right] - size["A"]) < 1e-9, (w, h, font)
        assert "ARRIVAL " in size
    assert "TAXIED" in row(1800, 118, 130)[1] and "TAXIED" not in row(1088, 116, 130)[1]


# -- the bars in OpenGL: built once, drawn often; OpenGL as it was; a failure never loses the bar
def builds(monkeypatch, name):
    made, real = [], getattr(TS, name)
    monkeypatch.setattr(TS, name, lambda *a, **k: made.append(1) or real(*a, **k))
    return made


def drawn(gl):
    return sum(1 for n, a in gl.calls if n == "glDrawArrays")


def test_the_bar_is_built_once_and_drawn_every_frame(tmp_path, monkeypatch):
    p, x, frame, at = bar_rig(tmp_path, monkeypatch, "bar", (1000, 500, 1800, 400))
    gl = sys.modules["OpenGL.GL"]
    p.bar_taxi["progress_m"] = 100.0
    made = builds(monkeypatch, "draw_taxi_bar")
    frame((0, 0), False)
    once, plane = drawn(gl), p.plane_hit
    for _ in range(20):
        frame((0, 0), False)
    assert len(made) == 1 and drawn(gl) == 21 * once and once > 0
    p.bar_taxi["progress_m"] = 101.0                 # the aircraft moves on, the texts stay as they were
    frame((0, 0), False)
    assert len(made) == 1 and p.plane_hit[0] > plane[0] and p.plane_hit[1] == plane[1]
    frame((1810, 700), False)                        # dragged elsewhere or the mouse outside: the same picture
    x.geo = (900, 600, 1700, 500)
    frame((0, 0), False)
    assert len(made) == 1
    for change in (lambda: p.cfg.update(bar_font=150), lambda: p.cfg.update(bar_opacity=50),
                   lambda: p.bar_taxi.update(progress_m=600.0), lambda: setattr(x, "geo", (900, 600, 1700, 480))):
        n = len(made)
        change()
        frame((0, 0), False)
        frame((0, 0), False)
        assert len(made) == n + 1
    n = len(made)
    frame(at("close"), False)                        # the x lights up: once
    frame(at("close"), False)
    assert len(made) == n + 1
    x.getDatavi = lambda ref, out, *a: out.__setitem__(slice(None), [0, 0, 4, 4])     # another UI scaling
    frame(at("close"), False)
    assert len(made) == n + 2 and p.bar_win.picture.pixel == 0.5


def test_the_flight_bar_moves_on_without_being_built_again(tmp_path, monkeypatch):
    p, x, frame, at = bar_rig(tmp_path, monkeypatch, "fbar", (1045, 1096, 2245, 1013))
    made = builds(monkeypatch, "draw_flight_bar")
    plan = {"origin": "EHAM", "destination": "KJFK", "total_nm": 3000.0}
    p.fbar_data = TS.flight_bar_data(plan, None, None)
    frame((0, 0), False)
    drawn = []
    plane = barcanvas.Window.show
    monkeypatch.setattr(barcanvas.Window, "show", lambda self, geo, key, build, *a: drawn.append(a[0]()) or plane(self, geo, key, build, *a))
    frame((0, 0), False)
    p.fbar_data = dict(TS.flight_bar_data(plan, None, None), frac=0.5)       # a new sample with the same words
    assert "EHAM" in frame((0, 0), False)
    assert len(made) == 1 and drawn[-1] == 0.5 > drawn[0]


def test_opengl_is_left_as_it_was_and_a_failure_never_loses_the_bar(tmp_path, monkeypatch, capsys):
    for which, switch, geo in BARS:
        folder = tmp_path / which
        folder.mkdir()
        p, x, frame, at = bar_rig(folder, monkeypatch, which, geo)
        gl = sys.modules["OpenGL.GL"]

        def balanced():
            count = lambda name: sum(1 for n, a in gl.calls if n == name)
            return count("glDrawArrays") and all(count(a) == count(b) for a, b in (
                ("glPushAttrib", "glPopAttrib"), ("glPushClientAttrib", "glPopClientAttrib"), ("glPushMatrix", "glPopMatrix")))
        assert frame((0, 0), False) and balanced()
        now = [TS.time.time()]
        monkeypatch.setattr(barcanvas.time, "time", lambda: now[0])

        def broken(*a):
            gl.calls.append(("glDrawArrays", a))
            raise RuntimeError("no card")
        gl.glDrawArrays = broken
        capsys.readouterr()
        for _ in range(5):
            assert frame((0, 0), False) == []
            now[0] += 2.0                             # tried again, failing again: no second line in the log
        assert capsys.readouterr().out.count("no card") == 1 and balanced()
        assert p.cfg[switch] is True and getattr(p, which + "_win") is not None and (which != "bar" or p.bar_taxi)
        del gl.glDrawArrays
        now[0] += barcanvas.RETRY_S
        assert frame((0, 0), False)                   # and there it is again


def test_the_bars_window_takes_the_mouse_as_before(tmp_path, monkeypatch):
    made = []
    x = FakeXp((0, 100, 400, 0))
    x.createWindowEx = lambda *a: made.append(a) or 1
    x.CursorDefault, x.WindowDecorationNone, x.WindowLayerFlightOverlay = 5, 6, 7
    win = barcanvas.Window(x, (0, 100, 400, 0), None, "test")
    assert made[0][4] == 0 and made[0][11:13] == (6, 7)          # hidden until the loop shows it, the same layer
    assert win.wheel(1, 0, 0, 0, 1, None) == 1 and win.right_click(1, 0, 0, x.MouseDown, None) == 1
    assert win.cursor(1, 0, 0, None) == 5
    assert win.click(1, 5, 5, x.MouseDown, None) == 1 and win.is_mouse_clicked(0) and win.is_mouse_down(0)
    win.click(1, 5, 5, x.MouseUp, None)
    assert win.is_mouse_clicked(0) and not win.is_mouse_down(0)  # pressed and released between two frames: not lost


def test_every_sign_the_bars_can_show_has_a_shape():
    from TarmacSync.TarmacSync_lib import letters
    for ch in [chr(n) for n in range(33, 127)] + [chr(176)]:
        assert letters.strokes(ch), ch
    assert letters.strokes("a") != letters.strokes("A") and letters.strokes(chr(233)) == letters.strokes("e")
    assert letters.strokes(" ") == () and letters.strokes(chr(0x4e00)) == letters.strokes("?")


STANDS = {"stands": [{"name": "E24", "lat": 52.0, "lon": 4.0, "hdg": 303.0}, {"name": "E24L", "lat": 52.00005, "lon": 4.0, "hdg": 303.0},
                     {"name": "D25", "lat": 52.01, "lon": 4.0, "hdg": 90.0}]}


def test_wrong_stand():
    look = lambda plan, lat=52.0, hdg=303.0: TS.aptdata.wrong_stand(STANDS, plan, lat, 4.0, hdg)
    assert look("Gate D25") == ("E24", "D25")
    assert look("E24") is None and look("E24L") is None                  # the right one, or another name for the same place
    assert look("Z99") is None and look(None) is None                    # not at this airport, or not in the plan: no warning
    assert look("D25", lat=52.005) is None and look("D25", hdg=30.0) is None     # on no stand


def test_no_warning_for_a_planned_stand_the_scenery_does_not_have(tmp_path):
    spot = lambda name, lat: {"name": name, "lat": lat, "lon": 4.0, "hdg": 58.0}
    p = plugin(tmp_path)
    p.airports["EHAM"] = {"stands": [spot("C8", 52.0), spot("D7", 52.01), spot("D88", 52.02)]}
    live = {"lat": 52.0, "lon": 4.0, "hdg": 58, "gs_kt": 0, "on_ground": True}

    def warning(gate):
        p.state.plan = {"origin": "EHAM", "destination": "EGLL", "generated": "1", "dep_gate": gate}
        return p.stand_check(live)
    assert warning("D84") is None                                    # there is no D84 here: nowhere to park, no warning
    assert warning("D88") == ("C8", "D88")


def test_warning_icon_while_parked_on_another_stand_than_simbrief(tmp_path, monkeypatch):
    p = plugin(tmp_path)
    p.airports["EHAM"] = STANDS
    p.state.plan = {"origin": "EHAM", "destination": "EGLL", "generated": "1", "dep_gate": "D25"}
    route = {"kind": "departure", "icao": "EHAM", "total_m": 900.0, "progress_m": 0.0, "start": {"label": "E24", "sub": "STAND"},
             "end": {"label": "RWY 18L", "sub": "HOLD E6"}, "segments": [{"name": "A", "from_m": 0.0, "to_m": 900.0}]}
    monkeypatch.setattr(p, "own_route", lambda live: dict(route, source="tarmacsync"))
    live = {"lat": 52.0, "lon": 4.0, "hdg": 303, "gs_kt": 0, "on_ground": True}
    icons = []
    monkeypatch.setattr(TS, "draw_warning_icon", lambda *a: icons.append("warning"))
    monkeypatch.setattr(TS, "draw_sync_icon", lambda *a, **k: icons.append("sync"))

    def bar(now):
        im, t = FakeImgui(), p.taxi_now(now, 0.0)
        icons.clear()
        TS.draw_taxi_bar(im, t, 0)
        TS.draw_bar_tile(im, bool(t.get("wrong_stand")))
        return list(icons), [str(q) for q in im.texts]

    seen, texts = bar(live)
    assert seen == ["warning", "warning"] and any("PLAN D25" in q for q in texts) and p.on_stand
    assert bar(dict(live, gs_kt=5))[0] == ["sync", "sync"]               # taxiing: no longer parked
    p.state.plan["dep_gate"] = "E24"
    assert bar(live)[0] == ["sync", "sync"]
    p.state.plan["dep_gate"] = "D25"
    p.stand_check(dict(live, on_ground=False))
    assert bar(live)[0] == ["sync", "sync"]                              # this plan has been flown


def test_new_airport_or_aircraft_reads_the_simbrief_plan(tmp_path, monkeypatch):
    p, got = plugin(tmp_path), []
    monkeypatch.setattr(TS, "xp", type("Xp", (), {"MSG_AIRPORT_LOADED": 104, "MSG_PLANE_LOADED": 102}))
    monkeypatch.setattr(p, "start_fetch", lambda: got.append(1))
    p.XPluginReceiveMessage(0, 104, 0)
    p.XPluginReceiveMessage(0, 102, 3)                                   # an AI aircraft: not ours
    assert len(got) == 1
    p.XPluginReceiveMessage(0, 102, 0)
    assert len(got) == 2


STAND_ROWS = [q.split() for q in """1300 52.0 4.0 90 gate heavy|jets A1
1301 C airline klm klc
1300 52.0 4.0 90 gate heavy|jets A2
1301 C airline baw
1300 52.0 4.0 90 gate heavy|jets A3
1301 E airline
1300 52.0 4.0 90 tie_down heavy|jets R1
1301 C airline
1300 52.0 4.0 90 gate heavy|jets K1
1301 F cargo
1300 52.0 4.0 90 gate jets G7/8
1301 C airline klm
1300 52.0 4.0 90 tie_down props GA1
1301 A general_aviation""".splitlines()]


def test_a_stand_that_fits_the_aircraft_and_the_airline():
    a = aptdata.parse(STAND_ROWS)
    pick = lambda kind, airline=None: aptdata.pick_stand(a, kind, airline, 1)
    assert pick("A21N", "KLM") == "A1" and pick("a320", "BAW") == "A2"
    assert pick("A21N", "EZY") == "A3"                                   # open to all goes before the stand of another airline
    assert pick("B772", "KLM") == "A3"                                   # too big for A1
    assert pick("A388") is None and pick("XXXX") is None and pick(None) is None      # nothing fits, or a type we do not know
    assert aptdata.pick_stand(None, "A21N") is None


def test_every_type_has_one_size():
    names = [t for q in aptdata.TYPES.values() for t in q.split()]
    assert len(names) == len(set(names)) and aptdata.PROPS <= set(names)


def test_picked_gates_give_no_warning(tmp_path):
    rmk = "DEPGATE: D25  DEPTERM: 2  ARRTERM: 4  STATUS:\nSCHEDULED\nPICKED_GATES=DEP D25,ARR B 7;\nARRIVAL_STAND=B 7;"
    assert TS.picked_gates(rmk) == {"DEP": "D25", "ARR": "B 7"} and TS.picked_gates("ARRIVAL_STAND=1;") == {}
    assert TS.remark(rmk, "DEPGATE") == "D25" and TS.remark(rmk, "ARRTERM") == "4" and TS.remark(rmk, "ARRIVAL_STAND") == "B 7"
    p = plugin(tmp_path)
    p.airports["EHAM"] = STANDS
    p.state.plan = {"origin": "EHAM", "destination": "EGLL", "generated": "1", "dep_gate": "D25", "dep_picked": True}
    now = {"lat": 52.0, "lon": 4.0, "hdg": 303, "gs_kt": 0, "on_ground": True}
    assert p.stand_check(now) is None
    p.state.plan["dep_picked"] = False
    assert p.stand_check(now) == ("E24", "D25")


def test_the_script_gets_a_stand_from_the_scenery(tmp_path):
    from http.server import ThreadingHTTPServer
    p = plugin(tmp_path)
    p.state.aircraft = "B738"
    server = ThreadingHTTPServer(("127.0.0.1", 0), type("H", (TS.Handler,), {"state": p.state}))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        ask = lambda q: json.loads(urllib.request.urlopen("http://127.0.0.1:%d/stand.json?%s" % (server.server_port, q), timeout=5).read())
        assert ask("icao=TEST&type=A21N")["stand"] in ("12", "Gate D7")
        assert ask("icao=test&type=")["stand"] in ("12", "Gate D7")      # no type on the page: the aircraft in X-Plane
        assert ask("icao=TEST&type=A388")["stand"] is None and ask("icao=../x&type=A21N")["stand"] is None and ask("")["stand"] is None
    finally:
        server.shutdown()
        server.server_close()


def test_without_a_real_gate_the_taxi_bar_gets_a_fitting_stand(tmp_path):
    p = plugin(tmp_path)
    p.airports.update(EHAM=STANDS, TEST=aptdata.parse(STAND_ROWS))
    p.state.plan = {"origin": "EHAM", "destination": "TEST", "generated": "5", "aircraft": "A21N", "airline": "KLM", "arr_gate": "999", "arr_picked": True}
    p.follow_plan()
    assert p.sel["arr"]["stand"] == "A1"
    p.state.plan = dict(p.state.plan, generated="6", arr_picked=False)    # a real gate this scenery does not have: nothing made up
    p.follow_plan()
    assert not p.sel["arr"].get("stand")


def lists(taxiways, length=0.02, runway_extra=()):
    """aptdata.parse of runway 36/18 (threshold 36 at lat 52, `length` degrees long) with side taxiways:
    (name, lat of the entry, metres off the centre line of the hold point, zone runways; "" = no zone)."""
    rows = ["100 45.00 1 1 0.25 1 3 0 36 52.0000 4.0000 0 0 2 0 0 0 18 %.4f 4.0000 0 0 2 0 0 0" % (52.0 + length)]
    lats = sorted({52.0, 52.0 + length} | {t[1] for t in taxiways})
    node = {lat: n for n, lat in enumerate(lats, 1)}
    rows += ["1201 %.5f 4.0000 both %d" % (lat, n) for lat, n in node.items()]
    rows += ["1202 %d %d twoway runway 36/18" % (node[a], node[b]) for a, b in zip(lats, lats[1:])]
    for i, (name, lat, off, zone) in enumerate(taxiways):
        n = 100 + 2 * i
        deg = 1.0 / 68535.0                                             # one metre of longitude at 52 N
        rows += ["1201 %.5f %.6f both %d" % (lat, 4.0 - off * deg, n), "1201 %.5f %.6f both %d" % (lat, 4.0 - (off + 80) * deg, n + 1),
                 "1202 %d %d twoway taxiway_C %s" % (n + 1, n, name)] + (["1204 departure %s" % zone] if zone else [])
        rows.append("1202 %d %d twoway taxiway_C" % (n, node[lat]))      # the unnamed last piece onto the runway
    return aptdata.parse([r.split() for r in rows + list(runway_extra)])


def names(a, end):
    return [h["name"] for h in a["holds"].get(end, [])]


def test_holding_points_only_those_of_this_runway_and_direction():
    a = lists([("S7", 52.0005, 80, "36,18"), ("S", 52.0007, 80, "36,18"), ("S4", 52.0080, 80, "36,18"),
               ("S1", 52.0195, 80, "36,18"), ("N", 52.0060, 80, "36,18")])
    assert names(a, "36") == ["S7", "N", "S4"]          # S is where S7 is; N is a place of its own
    assert names(a, "18") == ["S1"]
    assert abs(aptdata.item(a["holds"]["36"], "S4")["left"] - 1320) <= 10
    far = lists([("V2", 52.0005, 80, "36,18")], runway_extra=[   # a zone naming this runway, but far from it
        "1201 52.0010 3.9300 both 900", "1201 52.0012 3.9300 both 901", "1202 900 901 twoway taxiway_C E1", "1204 departure 36"])
    assert names(far, "36") == ["V2"]


def test_holding_points_of_a_field_with_one_entry_stay_for_both_ends():
    a = lists([("A", 52.0090, 80, "36,18")])
    assert names(a, "36") == ["A"] and names(a, "18") == ["A"]


def test_exits_in_landing_direction_and_a_saved_choice_that_is_gone():
    a = lists([("B1", 52.0030, 80, ""), ("B2", 52.0120, 80, ""), ("B3", 52.0170, 80, "36,18")])
    assert a["exits"]["36"] == ["B2", "B3"] and a["exits"]["18"] == ["B2", "B1"]       # B1 / B3: too soon after the threshold
    assert aptdata.saved_choice(a, {"rwy": "36", "hp": "B9"}, "departure")["hp"] == ""
    assert aptdata.saved_choice(a, {"rwy": "18", "hp": "B3"}, "departure")["hp"] == "B3"
    assert aptdata.saved_choice(a, {"rwy": "36", "exit": "B1"}, "arrival")["exit"] == ""
    assert aptdata.saved_choice("loading", {"rwy": "36", "hp": "B3"}, "departure")["hp"] == "B3"


def test_the_sign_of_the_holding_point_stands_at_the_runway():
    def sign(sub):
        boxes = []
        im = FakeImgui()
        t = {"kind": "departure", "icao": "TEST", "total_m": 1000.0, "progress_m": 0.0, "start": {"label": "C8", "sub": "STAND"},
             "end": {"label": "RWY 24", "sub": sub},
             "segments": [{"name": "A", "from_m": 0.0, "to_m": 500.0}, {"name": "S4", "from_m": 500.0, "to_m": 1000.0}]}
        im.add_rect_filled = lambda *a, **k: boxes.append(a[:4])
        TS.draw_taxi_bar(im, t, 0)
        return boxes[-3], boxes[-4]                         # the last two are the blue signs of the stand and the runway
    (x0, _y0, x1, _y1), other = sign("HOLD S4")
    (m0, _y0, m1, _y1), other2 = sign("HOLD S5")
    assert abs((x1 - x0) - (m1 - m0)) < 0.01 and x0 > m0 + 20              # at the end of its piece instead of halfway
    assert other == other2                                  # the other signs stay where they were


def test_a_short_last_piece_keeps_its_holding_point_sign_to_click() -> None:
    boxes, texts = [], []
    im = FakeImgui()
    im.add_rect_filled = lambda *a, **k: boxes.append(a[:4])
    t = {"kind": "departure", "icao": "TEST", "total_m": 1000.0, "progress_m": 0.0, "start": {"label": "C8", "sub": "STAND"},
         "end": {"label": "RWY 24", "sub": "HOLD S4"},
         "segments": [{"name": "A", "from_m": 0.0, "to_m": 500.0, "change": False}, {"name": "B", "from_m": 500.0, "to_m": 995.0, "change": True},
                      {"name": "S4", "from_m": 995.0, "to_m": 1000.0, "change": True}]}
    hits = TS.draw_taxi_bar(im, t, 0)
    b, s4 = boxes[-4], boxes[-3]                            # the last two are the blue signs of the stand and the runway
    assert s4[2] - s4[0] > 10 and b[2] <= s4[0]             # its own sign, and the one before it stays clear of it
    middle = ((s4[0] + s4[2]) / 2, (s4[1] + s4[3]) / 2)
    assert next(h[4] for h in hits if h[0] <= middle[0] <= h[2] and h[1] <= middle[1] <= h[3]) == 2


@pytest.mark.parametrize("size", [(1600.0, 170.0), (700.0, 100.0)])
@pytest.mark.parametrize("label", ["", "C8"])
def test_every_route_has_a_go_label_below_its_start(label: str, size: tuple[float, float]) -> None:
    def draw(**extra):
        texts, boxes, dots = {}, [], []

        class Im(FakeImgui):
            at = (0.0, 0.0)
            def get_window_size(self): return size
            def set_cursor_screen_pos(self, p): self.at = p
            def text_colored(self, s, *c): texts.setdefault(s, []).append((self.at[0], self.at[1], c))

        im = Im()
        im.get_color_u32_rgba = lambda *c: c
        im.add_rect_filled = lambda *a, **k: boxes.append(a[:5])
        im.add_circle_filled = lambda *a, **k: dots.append(a[:3])
        t = {"kind": "departure", "icao": "TEST", "total_m": 1000.0, "progress_m": 0.0, "choose": True,
             "start": {"label": label, "sub": "STAND" if label else "START"}, "end": {"label": "RWY 24"},
             "segments": [{"name": "A1", "from_m": 0.0, "to_m": 20.0, "change": True},
                          {"name": "B", "from_m": 20.0, "to_m": 1000.0, "change": True}], **extra}
        before = json.dumps(t)
        hits = TS.draw_taxi_bar(im, t, 0)
        assert json.dumps(t) == before                      # only the drawing
        return texts, boxes, dots, hits

    def box_of(boxes, texts, name):
        x, y, _c = texts[name][0]
        return min((b for b in boxes if b[0] < x < b[2] and b[1] <= y < b[3]), key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))

    texts, boxes, dots, hits = draw()
    assert len(texts["GO"]) == 1 and "START" not in texts
    go, a1, b = (box_of(boxes, texts, n) for n in ("GO", "A1", "B"))
    start_x, line_y, _r = min(d for d in dots if abs(d[2] - 9.0 * size[1] / 118.0) < 0.01)      # the yellow dot where the route starts
    assert abs(go[0] - start_x) < 0.01 and go[1] > line_y        # from the very start of the line
    assert (go[1], go[3]) == (a1[1], a1[3]) and go[2] <= a1[0] and a1[2] <= b[0]      # one row, in order, apart
    assert go[4] == TS.BAR_DARK and texts["GO"][0][2] == TS.BAR_GREY       # a plain label, no sign
    x, y = (go[0] + go[2]) / 2.0, (go[1] + go[3]) / 2.0
    assert TS.on_taxiway((x, -y), (0.0, 0.0), hits) is None                # no button
    if label:
        assert label in texts and "STAND" in texts
        sx, _y, _c = texts["STAND"][0]
        assert sx + 7.0 * len("STAND") <= go[0]             # clear of the text on the left
    for none in ({"waiting": "Choose a runway"}, {"bare": True, "start": {}, "end": {}, "clearance": "needed"}):
        assert "GO" not in draw(**none)[0]


def test_the_hold_text_under_the_runway_goes_when_the_last_sign_says_the_same() -> None:
    def draw(kind: str, sign: str) -> tuple[list[str], list[int]]:
        im = FakeImgui()
        t = {"kind": kind, "icao": "TEST", "total_m": 1000.0, "progress_m": 0.0, "start": {"label": "C8", "sub": "STAND"},
             "end": {"label": "RWY 24", "sub": "HOLD S7"},
             "segments": [{"name": "A", "from_m": 0.0, "to_m": 990.0}, {"name": sign, "from_m": 990.0, "to_m": 1000.0, "change": True}]}
        hits = TS.draw_taxi_bar(im, t, 0)
        assert t["end"]["sub"] == "HOLD S7"                 # the data stays, the map needs it
        return im.texts, [h[4] for h in hits]

    texts, hits = draw("departure", "S7")
    assert "HOLD S7" not in texts and "S7" in texts and 1 in hits
    texts, hits = draw("departure", "S")
    assert "HOLD S7" in texts and "S" in texts and 1 in hits
    assert "HOLD S7" in draw("arrival", "S7")[0]


def test_a_click_beside_the_signs_never_eats_the_next_click_on_a_sign(tmp_path, monkeypatch) -> None:
    geo = [100, 300, 1100, 182]
    p, _x, frame, _at = bar_rig(tmp_path, monkeypatch, "bar", geo)
    p.pick = {"route": "r", "box": 0.0, "name": "A", "hit": (0, 0, 1, 1, 0), "since": time.time(), "state": "list", "own": True}
    frame((600, 290), False)
    frame((600, 290), True)                                 # a press on the bar closes the list
    assert p.pick is None and p.pick_was == ("r", 0.0)
    frame((600, 290), False)                                # released beside every sign
    assert p.pick_was is None


def test_after_every_choice_the_sign_opens_its_list_again(tmp_path, monkeypatch) -> None:
    """Through the real drawing and mouse: click the sign, choose, a route with a very short last piece, click again."""
    geo = [100, 300, 1100, 182]
    p, x, frame, _at = bar_rig(tmp_path, monkeypatch, "bar", geo)
    windows = {2: (0, 0, 0, 0)}                             # the list has a window of its own, beside that of the bar
    bar_get, bar_set = x.getWindowGeometry, x.setWindowGeometry
    x.getWindowGeometry = lambda wid: windows[wid] if wid in windows else bar_get(wid)
    x.setWindowGeometry = lambda wid, *g: windows.update({wid: g}) if wid in windows else bar_set(wid, *g)
    p.pick_win, p.bar_shown = type("Win", (), {"windowID": 2})(), True
    monkeypatch.setattr(p.own, "ask", lambda *a: None)
    monkeypatch.setattr(p.own, "answer", lambda n: {"n": n, "state": "list", "hold": True, "options": [{"name": "S5"}]})
    chosen = []
    monkeypatch.setattr(p, "settings_act", lambda name, value: chosen.append((name, value)))

    def route(number: int, hold: str) -> None:
        p.bar_taxi = {"kind": "departure", "icao": "EHAM", "total_m": 1000.0, "t": time.time(), "here": "A", "source": "tarmacsync",
                      "route_id": "r%d" % number, "end": {"label": "RWY 24", "sub": "HOLD " + hold},
                      "segments": [{"name": "A", "from_m": 0.0, "to_m": 995.0, "change": True},
                                   {"name": hold, "from_m": 995.0, "to_m": 1000.0, "change": True}]}

    def click_sign() -> None:
        frame((0, 0), False)
        h = next(h for h in p.bar_hits if h[4] == 1)
        assert h[2] - h[0] >= 30                            # room for its sign, however short the piece is
        pos = geo[0] + (h[0] + h[2]) / 2, geo[1] - (h[3] - 4)
        frame(pos, True)
        frame(pos, False)

    for number, hold in enumerate(("S4", "S5", "S3", "S6")):
        route(number, hold)
        click_sign()
        assert p.pick is not None and p.pick["name"] == hold
        p.pick_tick()
        assert p.pick["state"] == "list" and p.pick_shown
        p.pick_choose("S5")
        p.pick_tick()
        assert p.pick is None and not p.pick_shown
    assert chosen == [("dep.hp", "S5")] * 4
    route(9, "S7")
    for is_open in (True, False, True):                     # a second click closes the list, a third opens it again
        click_sign()
        assert (p.pick is not None) is is_open
    monkeypatch.setattr(p, "map_toggle", lambda: None)      # the aircraft closes the list too, and costs no click after it
    h = p.plane_hit
    plane = geo[0] + (h[0] + h[2]) / 2, geo[1] - (h[1] + h[3]) / 2
    frame(plane, True)
    frame(plane, False)
    assert p.pick is None
    click_sign()
    assert p.pick is not None


def test_a_click_while_the_new_route_is_made_is_not_taken_for_closing_the_list(tmp_path) -> None:
    p = plugin(tmp_path)
    for state, was in (("list", ("r", 5.0)), ("busy", None)):
        p.pick, p.pick_was = {"route": "r", "box": 5.0, "state": state}, None
        p.pick_press()
        assert p.pick is None and p.pick_was == was


def test_only_our_own_line_moves_the_stripes_of_the_holding_point_to_its_end(tmp_path):
    p = plugin(tmp_path)
    wait_airport(p, "TEST")
    t = {"kind": "departure", "icao": "TEST", "end": {"label": "RWY 36", "sub": "HOLD A1"}}
    holds, chosen = p.map_holds(dict(t, source="tarmacsync"), "TEST", "36")
    assert [h[0] for h in holds] == ["A1"] and chosen == "A1"
    assert p.map_holds(dict(t, source="tarmacpilot"), "TEST", "36") == (holds, "")      # its line runs on to the runway
    assert p.map_holds(dict(t, kind="arrival"), "TEST", "36") == ((), "")


@pytest.mark.parametrize("which, switch, geo", BARS)
def test_a_bar_without_a_window_is_not_saved_as_switched_off(tmp_path, monkeypatch, which, switch, geo):
    p = plugin(tmp_path)

    def no_window():
        raise RuntimeError("no window")

    p.save_cfg(**{switch: "1"})
    p.follow_prf()
    monkeypatch.setattr(p, which + "_make", no_window)
    monkeypatch.setattr(TS.PythonInterface, "flight_phase", property(lambda self: True))
    if which == "fbar":
        p.fbar_next = 0.0
        p.fbar_tick(None)
    else:
        monkeypatch.setattr(p, "waiting_bar", lambda live: {"waiting": "x", "icao": "", "stand": ""})
        monkeypatch.setattr(p, "taxi_now", lambda live, local_s: None)
        p.bar_next = 0.0
        p.bar_tick({"lat": 52.0, "lon": 4.0, "gs_kt": 0, "on_ground": True, "t": 0})
    assert p.cfg[switch] is False
    assert TS.read_prefs(p.prf_path("TarmacSync.prf"), (switch,))[switch] == "1"

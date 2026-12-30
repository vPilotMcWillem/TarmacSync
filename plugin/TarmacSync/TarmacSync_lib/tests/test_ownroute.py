# -*- coding: utf-8 -*-
"""TarmacSync 1.2.12: its own taxi route without TarmacPilot - through the real plugin class."""
import json
import os
import sys
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))

from TarmacSync import main as TS                                             # noqa: E402
from TarmacSync.TarmacSync_lib import aptdata, ownroute                       # noqa: E402
from TarmacSync.TarmacSync_lib.tests.test_tarmacsync import FakeImgui, bar_rig    # noqa: E402

# runway 06/24 south-north, taxiway A west of it (A1 south, A3 north onto the runway, both with hold-short zones),
# taxiway B a second way north, stand C8 west of A with its tail to A, stand 12 further north
APT = """1 100 0 0 EHAM Test Schiphol
100 45.00 1 1 0.25 1 3 0 06 52.0000 4.0000 0 0 2 0 0 0 24 52.0200 4.0000 0 0 2 0 0 0
1300 52.0050 3.9970 270 gate jets C8
1300 52.0150 3.9970 270 gate jets 12
1201 52.0000 4.0000 both 1
1201 52.0100 4.0000 both 2
1201 52.0200 4.0000 both 3
1201 52.0000 3.9980 both 11
1201 52.0050 3.9980 both 12
1201 52.0100 3.9980 both 13
1201 52.0200 3.9980 both 14
1201 52.0200 3.9990 both 15
1201 52.0100 3.9950 both 21
1201 52.0200 3.9950 both 22
1202 1 2 twoway runway 06/24
1202 2 3 twoway runway 06/24
1202 11 1 twoway taxiway_C A1
1204 departure 06,24
1202 11 12 twoway taxiway_C A
1202 12 13 twoway taxiway_C A
1202 13 14 twoway taxiway_C A
1202 14 15 twoway taxiway_C A3
1202 15 3 twoway taxiway_C A3
1204 departure 06,24
1202 13 21 twoway taxiway_C B
1202 21 22 twoway taxiway_C B
1202 22 14 twoway taxiway_C B
99
"""


def ofp(origin="EHAM", dest="EKCH", dep_rwy="24", arr_rwy="22L", gate="C8", stamp="1", arr_gate=""):
    remarks = "DEPGATE: %s;" % gate + (" ARRIVAL_STAND=%s;" % arr_gate if arr_gate else "")
    side = lambda tag, icao, rwy, lat: "<%s><icao_code>%s</icao_code><pos_lat>%s</pos_lat><pos_long>4</pos_long><plan_rwy>%s</plan_rwy></%s>" % (tag, icao, lat, rwy, tag)
    return TS.parse_ofp("<OFP><params><time_generated>%s</time_generated></params>%s%s<general><dx_rmk>%s</dx_rmk></general></OFP>" % (
        stamp, side("origin", origin, dep_rwy, 52), side("destination", dest, arr_rwy, 55), remarks))


def plugin(tmp_path, monkeypatch, plan=None):
    monkeypatch.setattr(ownroute, "_NETS", {})           # every test reads its own apt.dat
    monkeypatch.setattr(ownroute, "_PREPARED", {})
    folder = tmp_path / "Global Scenery" / "Global Airports" / "Earth nav data"
    folder.mkdir(parents=True, exist_ok=True)
    if not (folder / "apt.dat").exists():            # a second start: the same, unchanged file
        (folder / "apt.dat").write_text("I\n1200 test\n\n" + APT, encoding="utf-8")
    monkeypatch.setattr(TS, "TP_PLUGIN", str(tmp_path / "no" / "PI_TarmacPilot.py"))       # no TarmacPilot
    p = TS.PythonInterface()
    p.root = p.state.root = str(tmp_path)
    p.load_cfg()
    p.state.plan = plan or ofp()
    return p


def at(lat, lon, gs=0.0, hdg=270.0, ground=True):
    return {"lat": lat, "lon": lon, "gs_kt": gs, "hdg": hdg, "on_ground": ground, "track": hdg}


def in_process(p):
    """The work done here, not in a separate Python: what a test replaces in the planner counts on every machine."""
    p.own.backend.find_exe = lambda root: None


def taxi(p, live):
    """Once a second in the flight loop, until the background work is done."""
    for _ in range(6):
        p.follow_plan()
        for name in ("EHAM", "EKCH"):
            while p.airport(name) == "loading":
                time.sleep(0.01)
        t = p.taxi_now(live, None)
        if not p.own.busy():
            if t and t.get("source") == "tarmacsync" and p.own.plan:
                return t
        else:
            p.own.wait()
    return t


GATE = at(52.0050, 3.9970)
names = lambda t: [g["name"] for g in t["segments"]]


def test_at_the_gate_the_bar_shows_real_taxiways_and_a_blue_line(tmp_path, monkeypatch):
    p = plugin(tmp_path, monkeypatch)
    t = taxi(p, GATE)
    assert p.sel["dep"] == {"gate": "C8", "rwy": "24"}
    assert t["source"] == "tarmacsync" and t["kind"] == "departure" and t["progress_m"] == 0
    assert names(t) == ["A", "A3"]
    assert t["start"] == {"label": "C8", "sub": "STAND"} and t["end"] == {"label": "RWY 24", "sub": "HOLD A3"}
    assert "wrong_stand" not in t and "clearance" not in t
    line = p.map_route(t)["lines"][0]
    assert abs(line[0][1] - 3.9980) < 0.0003 and abs(line[0][0] - 52.0050) < 0.0005     # behind the stand, on A
    assert 3.9984 < line[-1][1] < 3.99995 and line[-1][0] > 52.019                      # stops before the runway
    assert not os.path.isdir(os.path.join(p.root, "Output", "TarmacPilot"))              # nothing written there


def test_runway_from_simbrief_never_over_the_pilots_choice(tmp_path, monkeypatch):
    p = plugin(tmp_path, monkeypatch)
    p.sel = TS.empty_selection("1")
    p.sel.update(dep={"rwy": "06", "gate": "C8"}, remarks_done=False)
    taxi(p, GATE)
    assert p.sel["dep"]["rwy"] == "06"
    q = plugin(tmp_path, monkeypatch)
    q.sel = dict(TS.empty_selection("1"), dep={"gate": "C8"}, remarks_done=True)       # saved before 1.2.12
    taxi(q, GATE)
    assert q.sel["dep"]["rwy"] == "24"
    r = plugin(tmp_path, monkeypatch, ofp(dep_rwy="33", stamp="2"))                    # not in the airport data
    assert taxi(r, GATE) is None and "rwy" not in r.sel["dep"]                         # no runway: no bar


def test_warning_for_another_stand_already_at_the_gate(tmp_path, monkeypatch):
    p = plugin(tmp_path, monkeypatch, ofp(gate="12"))
    t = taxi(p, GATE)
    assert t["wrong_stand"] == ("C8", "12") and t["start"]["label"] == "C8"


def test_pushback_progress_off_route_and_holding_point(tmp_path, monkeypatch):
    p = plugin(tmp_path, monkeypatch)
    first = taxi(p, GATE)
    push = dict(at(52.0049, 3.9978, 2.0, hdg=0.0), track=180.0)                        # tail first
    for _ in range(3):
        p.own.push.update(time.monotonic() - 5, 2.0, 180.0, 0.0)
    taxi(p, push)
    p.own.next_at = 0.0
    after = at(52.0048, 3.9980, 6.0, hdg=0.0)
    t = taxi(p, after)
    assert p.own.pushed and not p.own.plan["from_push"] and names(t) == ["A", "A3"]
    further = taxi(p, at(52.0120, 3.9980, 12.0, hdg=0.0))
    assert further["progress_m"] > t["progress_m"] + 500
    old, p.own.next_at = p.own.plan, 0.0
    off = taxi(p, at(52.0150, 3.9950, 12.0, hdg=0.0))                                   # on B: clearly off the route
    assert p.own.plan is not old and "B" in names(off)
    assert taxi(p, at(52.0200, 3.9990, 3.0, hdg=90.0)) is None                        # at the holding point: done
    assert first["total_m"] > 1000


def list_answer(p):
    for _ in range(5):
        got = p.own.answer(p.pick["n"])
        if got and got.get("state") != p.pick["state"]:
            return got
        p.own.wait()


def click_box(p, t, number):
    p.bar_taxi, p.bar_hits = t, [(0, 0, 10, 10, number)]
    p.pick_open(number)
    return list_answer(p)


# a second way onto runway 24, halfway: taxiway C from A / B to the runway
TWO_HOLDS = APT.replace("1202 13 21 twoway taxiway_C B\n", "1202 13 2 twoway taxiway_C C\n1204 departure 06,24\n1202 13 21 twoway taxiway_C B\n")


def test_the_last_box_gives_only_the_other_holding_points_and_one_sets_the_hp_setting(tmp_path, monkeypatch):
    monkeypatch.setattr(sys.modules[__name__], "APT", TWO_HOLDS)
    p = plugin(tmp_path, monkeypatch)
    t = taxi(p, GATE)
    listed = [h["name"] for h in p.airport("EHAM")["holds"]["24"]]
    assert sorted(listed) == ["A3", "C"]
    now = t["end"]["sub"].split()[1]
    last = len(t["segments"]) - 1
    assert t["segments"][last]["change"]
    got = click_box(p, t, last)
    other = [n for n in listed if n != now]
    assert got["state"] == "list" and got["hold"] and got["title"] == "Holding point RWY 24:"
    assert [o["name"] for o in got["options"]] == other and all(o["left"] > 0 for o in got["options"])
    p.pick.update(state="list", title=got["title"], hold=True, options=got["options"])
    assert TS.pick_head(p.pick) == "Holding point RWY 24:"
    assert TS.pick_rows(p.pick)[0][:2] == (other[0], TS.units.runway_left(got["options"][0]["left"]))
    p.pick_choose(other[0])
    assert p.pick is None and p.sel["dep"]["hp"] == other[0]                     # the same as HP in the settings
    with open(p.sel_path(), encoding="utf-8") as f:
        assert json.load(f)["dep"]["hp"] == other[0]
    t = taxi(p, GATE)
    assert t["end"] == {"label": "RWY 24", "sub": "HOLD " + other[0]} and names(t)[-1] == other[0]
    assert not os.path.exists(os.path.join(p.root, TS.ASK_FILE))


def test_the_holding_points_of_the_other_direction_never_show(tmp_path, monkeypatch):
    monkeypatch.setattr(sys.modules[__name__], "APT", TWO_HOLDS)
    p = plugin(tmp_path, monkeypatch)
    p.settings_act("dep.rwy", "06")
    t = taxi(p, GATE)
    got = click_box(p, t, len(t["segments"]) - 1)
    listed = [h["name"] for h in p.airport("EHAM")["holds"]["06"]]
    assert "A3" not in listed
    assert all(o["name"] in listed for o in got.get("options") or ())


def test_on_the_runway_the_first_box_gives_only_the_exits_ahead():
    net, q = rollout_net()
    airport = {"exits": {"36": ["E", "F"]}}
    plan = ownroute.make(q(500))
    got = ownroute.choose(dict(q(500), airport=airport, path=plan["path"], s0=plan["s0"], s=plan["s0"], box=0.0, pick=None,
                               list="exit"))[0]
    assert got["state"] == "list" and got["title"] == "Exit RWY 36:"
    assert [o["name"] for o in got["options"]] == ["F"] and got["options"][0]["ahead"] > 0
    got = ownroute.choose(dict(q(2500), airport=airport, path=plan["path"], s0=plan["s0"], s=plan["s0"], box=0.0, pick=None,
                               list="exit"))[0]
    assert got["state"] == "no"                                     # nothing ahead any more


def test_tarmacpilots_holding_point_answer_brings_its_own_title(tmp_path):
    pick = {"state": "list", "name": "S7", "title": "Holding point RWY 24:",
            "options": [{"name": "S5", "extra": "3080 m", "crosses": []}]}
    assert TS.pick_head(pick) == "Holding point RWY 24:" and TS.pick_rows(pick) == [("S5", "3080 m", "")]
    assert TS.pick_head({"state": "list", "name": "S7"}) == "Instead of S7:"


def test_changed_choice_plans_again_and_another_taxiway_can_be_clicked(tmp_path, monkeypatch):
    monkeypatch.setattr(sys.modules[__name__], "APT", APT.replace("1202 13 14 twoway taxiway_C A", "1202 13 14 twoway taxiway_C K"))
    p = plugin(tmp_path, monkeypatch)
    taxi(p, GATE)
    p.settings_act("dep.rwy", "06")
    assert names(taxi(p, GATE)) == ["A", "A1"]
    p.settings_act("dep.rwy", "24")
    t = taxi(p, GATE)
    number = next(i for i, g in enumerate(t["segments"]) if g.get("change"))
    assert names(t) == ["A", "K", "A3"] and t["segments"][number]["name"] == "K"
    got = click_box(p, t, number)
    assert got["state"] == "list" and [o["name"] for o in got["options"]] == ["B"]
    p.pick.update(state="busy")
    p.pick_send("B")
    assert list_answer(p)["state"] == "done"
    assert names(taxi(p, GATE)) == ["A", "B", "A3"]
    assert not os.path.exists(os.path.join(p.root, TS.ASK_FILE))


def test_arrival_is_prepared_in_the_air_and_there_at_touchdown(tmp_path, monkeypatch):
    p = plugin(tmp_path, monkeypatch, ofp("EKCH", "EHAM", arr_rwy="24", gate="", arr_gate="12"))
    for _ in range(5):
        taxi(p, at(52.05, 4.0, 140.0, hdg=180.0, ground=False))
    assert p.own.prepared[:4] == ("EHAM", "24", "12", ()) and p.sel["arr"] == {"stand": "12", "rwy": "24"}
    t = taxi(p, at(52.0185, 4.0000, 40.0, hdg=180.0))                                   # rolling out on the runway
    assert t["kind"] == "arrival" and t["start"]["label"] == "RWY 24" and t["end"] == {"label": "12", "sub": "STAND"}
    assert p.own.plan["on_runway"] and p.map_route(t)["lines"]
    p.own.next_at = 0.0
    t = taxi(p, at(52.0140, 3.9980, 10.0, hdg=0.0))
    assert not p.own.plan["on_runway"] and names(t) == ["A"]
    assert taxi(p, at(52.0150, 3.9970, 0.0, hdg=270.0)) is None                        # parked


def tp_route(p, **more):
    path = os.path.join(p.root, TS.TAXI_FILE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(dict({"t": time.time(), "kind": "departure", "total_m": 900, "progress_m": 0, "icao": "EHAM",
                        "segments": [{"name": "Z", "from_m": 0, "to_m": 900}]}, **more), f)


def test_a_tarmacpilot_route_file_never_takes_the_place_of_ours(tmp_path, monkeypatch):
    p = plugin(tmp_path, monkeypatch)
    taxi(p, GATE)
    tp_route(p)                                                          # left behind by a removed TarmacPilot
    assert names(p.taxi_now(GATE, None)) == ["A", "A3"]
    p.cfg["tarmacpilot"] = True
    assert names(p.taxi_now(GATE, None)) == ["A", "A3"]
    tp_route(p, t=time.time() - 60)
    assert names(p.taxi_now(GATE, None)) == ["A", "A3"]


def test_dataref_says_whether_the_taxi_bar_is_on(tmp_path, monkeypatch):
    made, gone = {}, []

    class FakeXp:
        Type_Int = 1

        def __getattr__(self, name):
            return lambda *a, **k: 0

        def getSystemPath(self):
            return str(tmp_path)

        def registerDataAccessor(self, name, dataType=0, writable=-1, readInt=None):
            made[name] = (dataType, writable, readInt)
            return "ref"

        def unregisterDataAccessor(self, ref):
            gone.append(ref)

    monkeypatch.setattr(TS, "xp", FakeXp())
    p = TS.PythonInterface()
    p.XPluginStart()
    kind, writable, read = made["tarmacsync/taxi_bar_on"]
    assert (kind, writable) == (1, 0) and read(None) == 0               # not enabled yet
    p.enabled = True
    p.cfg["tarmacpilot"] = True
    assert read(None) == 1
    p.cfg["tarmacpilot"] = False                # switched off under Connections: TarmacPilot keeps its wayfinder
    assert read(None) == 0
    p.cfg["tarmacpilot"] = True                 # at once with the switch
    assert read(None) == 1
    p.cfg["bar_min"] = True
    p.in_air = True
    assert read(None) == 1
    p.settings_act("sim_bar", False)
    assert read(None) == 0
    p.XPluginStop()
    assert gone == ["ref"]


def test_clearance_button_calls_tarmacpilots_command(tmp_path, monkeypatch):
    geo = (400, 157, 1488, 41)
    p, x, frame, _ = bar_rig(tmp_path, monkeypatch, "bar", geo)
    done = []
    x.findCommand = lambda name: name
    x.commandOnce = done.append
    base = dict(p.bar_taxi, total_m=1000.0, progress_m=100.0)
    places = {}
    for value in ("", "needed", "given"):
        p.bar_taxi = dict(base, clearance=value)
        texts = frame((0, 700), False)
        places[value] = (len(texts), "CLEARANCE" in texts, "CLEARED" in texts, [h for h in p.bar_hits if h[4] == TS.CLEARANCE])
    assert places[""][1:] == (False, False, []) and places["given"][1:] == (False, True, [])
    assert places["needed"][1] and len(places["needed"][3]) == 1
    p.bar_taxi = dict(base, clearance="needed")
    frame((0, 700), False)
    h = next(h for h in p.bar_hits if h[4] == TS.CLEARANCE)
    pos = geo[0] + (h[0] + h[2]) / 2.0, geo[1] - (h[1] + h[3]) / 2.0
    assert not done
    frame(pos, True)
    frame(pos, False)
    assert done == ["tarmacpilot/clearance"]
    p.bar_taxi = base                                                    # an older TarmacPilot: no field, no button
    frame((0, 700), False)
    assert not [h for h in p.bar_hits if h[4] == TS.CLEARANCE]


def test_minimised_square_never_gets_a_border():
    """Only the icon, also when the ATC clearance can be confirmed: nothing is drawn right around it."""
    class Lines:
        def __init__(self):
            self.rects = []

        def add_rect(self, *a):
            self.rects.append(a)

        def __getattr__(self, name):
            return lambda *a, **k: None

    lines = Lines()

    class Gl:
        get_window_draw_list = staticmethod(lambda: lines)
        get_color_u32_rgba = staticmethod(lambda *a: a)
        get_window_position = staticmethod(lambda: (0, 0))
        get_window_size = staticmethod(lambda: (TS.BAR_TILE, TS.BAR_TILE))

        def __getattr__(self, name):
            return lambda *a, **k: None

    TS.draw_bar_tile(Gl())
    assert not [r for r in lines.rects if r[2] - r[0] >= TS.BAR_TILE]


def tp_only(p, clearance, t=None):
    """What TarmacPilot writes while it waits at a holding point without a route."""
    from TarmacSync.TarmacSync_lib.route import taxiexport                              # TarmacPilot's own writer
    taxiexport.write(p.root, {"version": 1, "t": time.time() if t is None else t, "icao": "EHAM", "clearance": clearance})


def test_clearance_from_a_file_without_a_route(tmp_path, monkeypatch):
    p = plugin(tmp_path, monkeypatch)
    p.cfg["tarmacpilot"] = True
    tp_only(p, "needed")
    own = taxi(p, GATE)
    assert names(own) == ["A", "A3"] and own["clearance"] == "needed" and p.map_route(own)       # our route, its clearance
    p.state.plan, p.sel = None, TS.empty_selection()                                    # nothing of our own to show
    p.own.reset()
    bare = p.taxi_now(GATE, None)
    assert bare["bare"] and bare["clearance"] == "needed" and bare["segments"] == []
    hits = TS.draw_taxi_bar(FakeImgui(), bare, 0)
    assert [h[4] for h in hits] == [TS.CLEARANCE, TS.PLANE]
    tp_only(p, "")
    assert p.taxi_now(GATE, None) is None
    tp_only(p, "needed", t=0.0)                                                         # the route ended: stale at once
    assert TS.read_taxi(p.root) is None and p.taxi_now(GATE, None) is None
    tp_only(p, "given")
    p.cfg["tarmacpilot"] = False
    assert p.taxi_now(GATE, None) is None


def test_a_route_file_with_missing_fields_never_breaks_the_bar(tmp_path, monkeypatch):
    p = plugin(tmp_path, monkeypatch)
    p.cfg["tarmacpilot"], p.state.plan = True, None
    path = os.path.join(p.root, TS.TAXI_FILE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    for data in ({}, {"t": time.time()}, {"t": time.time(), "total_m": 500}, {"t": time.time(), "clearance": "needed"}):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        t = p.taxi_now(GATE, None)
        if t:
            TS.draw_taxi_bar(FakeImgui(), t, 0)


def test_the_bar_is_there_at_the_gate_while_the_route_is_not(tmp_path, monkeypatch):
    p = plugin(tmp_path, monkeypatch, ofp(gate="12"))
    send = p.own.backend.send                                                          # no plan is ever answered
    p.own.backend.send = lambda job, callback: job["do"] != "plan" and send(job, callback)
    t = taxi(p, GATE)
    assert t["source"] == "tarmacsync" and t["end"]["label"] == "RWY 24"
    assert t["start"]["label"] == "C8" and t["wrong_stand"] == ("C8", "12")


def test_planned_in_a_separate_process_that_ends_with_the_plugin(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ownroute.netcache, "python_exe", lambda root: sys.executable)
    p = plugin(tmp_path, monkeypatch)
    t = taxi(p, GATE)
    proc = p.own.backend.proc
    assert names(t) == ["A", "A3"] and p.own.backend.thread is None and proc.poll() is None
    p.settings_act("dep.rwy", "06")
    assert names(taxi(p, GATE)) == ["A", "A1"] and p.own.backend.proc is proc          # the same process
    said = capsys.readouterr().out
    assert said.count("airport EHAM read for the route") == 1 and "departure C8 RWY 24 ready in" in said
    proc.kill()                                                                        # it dies: a new one next time
    proc.wait()
    p.settings_act("dep.rwy", "24")
    assert names(taxi(p, GATE)) == ["A", "A3"] and p.own.backend.proc is not proc
    proc = p.own.backend.proc
    p.own.stop()
    assert proc.poll() is not None and p.own.backend.proc is None


def test_the_process_ends_by_itself_when_the_pipe_closes(tmp_path, monkeypatch):
    monkeypatch.setattr(ownroute.netcache, "python_exe", lambda root: sys.executable)
    p = plugin(tmp_path, monkeypatch)
    taxi(p, GATE)
    proc = p.own.backend.proc
    proc.stdin.close()                                                                 # X-Plane gone
    proc.wait(timeout=10)
    assert proc.returncode == 0
    p.own.stop()


def test_the_saved_plan_and_the_airports_go_to_the_worker_at_once(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ownroute.netcache, "python_exe", lambda root: sys.executable)
    monkeypatch.setitem(ownroute.findpython._found, str(tmp_path), sys.executable)    # on a Mac: already looked for, no search thread
    p = plugin(tmp_path, monkeypatch)
    p.airports.clear()
    threads = []
    monkeypatch.setattr(TS.threading, "Thread", lambda *a, **k: threads.append(k.get("name")) or 1 / 0)
    assert p.airport("EHAM") == "loading" and p.airport("EKCH") == "loading"
    for _ in range(500):
        if "loading" not in (p.airport("EHAM"), p.airport("EKCH")):
            break
        time.sleep(0.02)
    assert p.airports["EHAM"]["runways"] and not threads and p.own.backend.thread is None       # no thread in X-Plane
    assert p.airport_map("EHAM") == "loading"
    for _ in range(500):
        if p.airport_map("EHAM") != "loading":
            break
        time.sleep(0.02)
    assert p.maps["EHAM"]["layers"]["fine"] and p.maps["EHAM"]["proj"](52.0, 4.0)
    said = capsys.readouterr().out
    assert "stands and runways of EHAM read in" in said and "map of EHAM read in" in said
    p.stop_worker()
    assert p.own.backend.proc is None


def rollout_net():
    """Runway 36/18, 2400 m; exit E at 1100 m to taxiway P or the longer way Q to the stand; exit F at 1900 m."""
    lat, lon = lambda north: 52.0 + north / 111194.9, lambda west: 4.0 - west / 68459.0
    at_m = {1: (0, 0), 2: (1100, 0), 3: (1900, 0), 4: (2400, 0), 10: (1160, 120), 11: (1180, 250), 12: (900, 260),
            13: (900, 420), 21: (1420, 260), 22: (1420, 420), 30: (1960, 130), 31: (1900, 250)}
    edges = [(1, 2, False, "runway", "36/18"), (2, 3, False, "runway", "36/18"), (3, 4, False, "runway", "36/18")]
    edges += [(a, b, False, "taxiway_C", n) for a, b, n in ((2, 10, "E"), (10, 11, "E"), (11, 12, "P"), (12, 13, "S"),
              (11, 21, "Q"), (21, 22, "Q"), (22, 12, "Q"), (3, 30, "F"), (30, 31, "F"), (31, 21, "F"))]
    net = ownroute.Net("TEST", {n: (lat(a), lon(b)) for n, (a, b) in at_m.items()}, edges,
                       [(45.0, (lat(0), lon(0)), (lat(2400), lon(0)), "36", "18")])
    net.stands = {"1": (lat(900), lon(470), 270.0, "gate")}
    return net, lambda north: dict(net=net, airport=None, prepared=None, kind="arrival", rwy="36", hp=None, exit=None,
                                   stand="1", via=(), hdg=0.0, nose_off=0.0, lat=lat(north), lon=lon(0), gs_kt=20.0,
                                   pushed=False, wheelbase=12.6, choice=None)


def test_another_taxiway_on_the_runway_counts_from_the_exit_ahead():
    net, q = rollout_net()
    boxes = lambda plan: [b[0] for b in ownroute.taxichoice.boxes(net, plan["path"])]
    plan = ownroute.make(q(500))
    assert boxes(plan) == ["E", "P", "S"]
    ask = dict(q(500), path=plan["path"], s0=plan["s0"], s=plan["s0"], pick=None,
               box=ownroute.taxichoice.boxes(net, plan["path"])[1][2])
    assert [o["name"] for o in ownroute.choose(ask)[0]["options"]] == ["Q"]
    reply, new = ownroute.choose(dict(ask, pick="Q"))
    assert reply["state"] == "done" and new["path"][0] == plan["path"][0] and new["path"][-1] == plan["path"][-1]
    assert new["s0"] == 0.0
    later = ownroute.make(dict(q(900), choice=new["path"]))          # the replan a few seconds later, still before E
    assert later["path"] == new["path"]
    past = ownroute.make(dict(q(1500), choice=new["path"]))          # E is behind us: a normal route over the next exit
    assert boxes(past)[0] == "F"


def test_the_last_route_is_there_at_once_the_next_time(tmp_path, monkeypatch):
    first = plugin(tmp_path, monkeypatch)
    taxi(first, GATE)
    first.own.wait()
    again = plugin(tmp_path, monkeypatch)
    again.load_sel()                                                # as XPluginStart does
    again.follow_plan()
    again.follow_plan()
    t = again.taxi_now(GATE, None)                                  # no waiting for the planner
    assert t and t["source"] == "tarmacsync" and t["segments"] == first.taxi_now(GATE, None)["segments"]
    assert again.own.line(t["route_id"])
    again.own.wait()


def test_a_chosen_taxiway_gives_the_rough_route_first():
    net, q = rollout_net()
    plan = ownroute.make(q(500))
    ask = dict(q(500), path=plan["path"], s0=plan["s0"], s=plan["s0"], pick="Q",
               box=ownroute.taxichoice.boxes(net, plan["path"])[1][2])
    early = []
    reply, new = ownroute.choose(ask, early.append)
    assert reply["state"] == "done" and early[0][0] == reply and early[0][1]["path"] == new["path"]


def test_automatic_departure_never_goes_to_an_entry_of_the_far_end():
    class Net:
        def trav(self, edge, _forward):
            return (0.0, 50.0, edge, 0.0)

    class Fake:
        net, names = Net(), [("A", (100, True)), ("B", (1400, True)), ("C", (2900, True))]

        def runway_ends(self):
            return ["09"]

        def holds(self, _rwy, near_threshold=False):
            return self.names

        def runway_axis(self, _rwy):
            return (0.0, 0.0), (1.0, 0.0), 3000.0

        def departure_goals(self, _rwy, entries):
            return {tr: 0.0 for tr in entries}
    fake = Fake()
    assert set(ownroute.departure_goals(fake, "09", None, None)) == {(100, True), (1400, True)}
    fake.names = [("C", (2900, True))]
    assert set(ownroute.departure_goals(fake, "09", None, None)) == {(2900, True)}


def test_a_chosen_holding_point_is_reached_over_its_own_taxiway():
    """EHAM 24, S6: its last piece to the runway has no name; the route went to the named entry nearby (S7) instead."""
    from types import SimpleNamespace
    from TarmacSync.TarmacSync_lib import ownroute
    router = SimpleNamespace(runway_ends=lambda: ["24"], departure_entries=lambda rwy: [("S7", (1, True)), ("S6", (2, False)), ("S6 (2)", (3, True))],
                             holds=lambda rwy, near_threshold: [("S7", (1, True)), ("S", (4, True))])
    assert ownroute.departure_goals(router, "24", "S6", None) == {(2, False), (3, True)}
    assert ownroute.departure_goals(router, "24", "S7", None) == {(1, True)}


def test_a_holding_point_whose_last_piece_has_another_name_is_found_by_its_place():
    """EKCH 12: K and F end where the entry K1 begins; another F enters the runway 900 m further on."""
    from types import SimpleNamespace
    pieces = {(1, True): (0.0, 0.0, 250.0, 0.0), (2, True): (900.0, 0.0, 950.0, 0.0)}
    net = SimpleNamespace(proj=lambda lat, lon: (lat, lon), trav=lambda e, fwd: pieces[(e, fwd)] + (90.0,))
    router = SimpleNamespace(net=net, runway_ends=lambda: ["12"], holds=lambda rwy, near_threshold: [("K1", (1, True)), ("F", (2, True))],
                             departure_entries=lambda rwy: [("K1", (1, True)), ("F", (2, True))])
    airport = {"holds": {"12": [{"name": "K", "lat": -90.0, "lon": 0.0}, {"name": "F", "lat": 0.0, "lon": 0.0}]}}
    assert ownroute.departure_goals(router, "12", "K", airport) == {(1, True)}
    assert ownroute.departure_goals(router, "12", "F", airport) == {(1, True)}
    assert ownroute.departure_goals(router, "12", "F", None) == {(2, True)}


@pytest.mark.parametrize("system, place", [
    ("win32", ("win_x64", "python.exe")),
    ("darwin", ("mac_x64", "python3.12", "bin", "python3.12")),
    ("darwin", ("mac_arm64", "python3.13", "bin", "python3.13")),
    ("linux", ("lin_x64", "python3.12", "bin", "python3.12")),
    ("linux", ("lin_x64", "bin", "python3")),
])
def test_the_python_of_xppython3_is_found_on_every_system(monkeypatch, tmp_path, system, place):
    netcache = ownroute.netcache
    monkeypatch.setattr(netcache.sys, "platform", system)
    assert netcache.python_exe(str(tmp_path)) is None
    exe = tmp_path.joinpath("Resources", "plugins", "XPPython3", *place)
    exe.parent.mkdir(parents=True)
    exe.with_name(exe.name + "-config").write_text("")
    assert netcache.python_exe(str(tmp_path)) is None
    exe.write_text("")
    assert netcache.python_exe(str(tmp_path)) == str(exe)


class Strip:
    """One runway from west to east, 2 km long and 90 m wide with its edges, and the stands of the planner."""
    hold_gates: list = []

    def __init__(self) -> None:
        self.stands = {"11": (9.0, 9.0, 0.0, "gate"), "12": (1.0, 1.0, 5.0, "gate")}

    def runway_at(self, x, y, heading=None, side=None):
        return "09/27" if 0.0 <= x <= 2000.0 and abs(y) <= 45.0 else None


@pytest.mark.parametrize(("line", "end"), [
    ([(1000.0, 500.0), (1000.0, 0.0), (0.0, 0.0)], (1000.0, 95.0)),              # along the runway to its begin: stops before it
    ([(500.0, 500.0), (500.0, -200.0), (0.0, -200.0)], (0.0, -200.0)),           # only crossed: the line goes on
    ([(1000.0, 0.0), (0.0, 0.0)], (0.0, 0.0)),                                   # it already stands on the runway
])
def test_the_line_never_goes_along_the_departure_runway(line, end) -> None:
    got = ownroute.gate_cut(Strip(), line, "09")[-1]
    assert got == pytest.approx(end, abs=5.1)


def test_a_stand_name_that_is_there_twice_is_the_stand_of_the_bar() -> None:
    """Sydney has two stands 11, 669 m apart."""
    net = ownroute.same_stands(Strip(), {"stands": [{"name": "11", "lat": 2.0, "lon": 3.0, "hdg": 7.0, "kind": "gate"}]})
    assert net.stands == {"11": (2.0, 3.0, 7.0, "gate"), "12": (1.0, 1.0, 5.0, "gate")}


def test_the_line_given_away_is_the_line_on_the_map_and_our_own(tmp_path, monkeypatch):
    def no_other_generator(*a, **k):
        raise AssertionError("our own line can be driven: no other one is made")
    monkeypatch.setattr(ownroute.driveline, "make", no_other_generator)
    p = plugin(tmp_path, monkeypatch)
    in_process(p)
    taxi(p, GATE)
    plan = p.own.plan
    assert plan["drive"]["how"] == "own"
    assert plan["drive"]["points"] == [tuple(pt) for pt in plan["points"]]           # one line, one end: the holding position


def test_the_route_is_given_away_without_and_with_a_chosen_line(tmp_path, monkeypatch):
    p = plugin(tmp_path, monkeypatch)
    in_process(p)
    taxi(p, GATE)
    given = p.own.handover()
    assert given["pieces"] and given["line"]
    p.sel["dep"]["line"] = {"icao": "EHAM", "stand": "C8", "at": [52.0050, 3.9980]}
    taxi(p, GATE)
    assert p.own.key[-1] == (52.0050, 3.9980)
    given = p.own.handover()
    assert given["pieces"] and given["line"]


@pytest.mark.parametrize("onto_it", [True, False])
def test_after_landing_the_prepared_route_stays_unless_we_cannot_get_onto_it(tmp_path, monkeypatch, onto_it):
    p = plugin(tmp_path, monkeypatch, ofp("EKCH", "EHAM", arr_rwy="24", gate="", arr_gate="12"))
    in_process(p)
    for _ in range(5):
        taxi(p, at(52.05, 4.0, 140.0, hdg=180.0, ground=False))
    searched, real = [], ownroute.candidates._bg_route_candidates
    monkeypatch.setattr(ownroute.candidates, "_bg_route_candidates", lambda *a: searched.append(a) or real(*a))
    if not onto_it:                                  # it begins far from the nose and its exit is behind us
        monkeypatch.setattr(ownroute, "AT_NOSE_M", -1.0)
        monkeypatch.setattr(ownroute, "exit_ahead", lambda *a: False)
    assert taxi(p, at(52.0185, 4.0000, 40.0, hdg=180.0))["kind"] == "arrival"
    assert bool(searched) != onto_it


def test_a_route_that_cannot_be_saved_keeps_the_last_one(tmp_path, monkeypatch):
    p = plugin(tmp_path, monkeypatch)
    taxi(p, GATE)
    p.give_route()
    read = lambda: json.load(open(p.route_path(), encoding="utf-8"))
    last = read()
    assert last.get("line")

    def locked(*a):
        raise PermissionError("in use")
    with monkeypatch.context() as m:
        m.setattr(TS.os, "replace", locked)
        m.setattr(p.own, "handover", lambda: dict(last, route_id="next"))
        p.give_route()
        m.setattr(p.own, "handover", lambda: None)          # a new one is being made
        p.give_route()
    assert read() == last

    def broken():
        raise KeyError("x")
    monkeypatch.setattr(p.own, "handover", broken)
    p.give_route()                                          # nothing leaves the flight loop
    assert read() == last


def test_an_own_line_that_starts_backwards_is_not_taken(tmp_path, monkeypatch):
    real = ownroute.build_line

    def behind(net, path, nose, *a, **k):
        smooth, pts = real(net, path, nose, *a, **k)
        return smooth, pts and [nose, (nose[0], nose[1] - 40.0)] + list(pts)       # heading north: south first
    monkeypatch.setattr(ownroute, "build_line", behind)
    p = plugin(tmp_path, monkeypatch)
    in_process(p)
    taxi(p, at(52.0050, 3.9980, hdg=0.0))                                           # on taxiway A, facing north
    pts = p.own.plan["drive"]["points"]
    assert p.own.plan["drive"]["how"] != "own" and pts[1][1] >= pts[0][1] - 1.0


def test_after_landing_the_line_starts_at_the_nose_wheel(tmp_path, monkeypatch):
    p = plugin(tmp_path, monkeypatch, ofp("EKCH", "EHAM", arr_rwy="24", gate="", arr_gate="12"))
    for _ in range(5):
        taxi(p, at(52.05, 4.0, 140.0, hdg=180.0, ground=False))
    t = taxi(p, at(52.0185, 4.0000, 40.0, hdg=180.0))
    plan = p.own.plan
    nose = plan["net"].proj(52.0185, 4.0000)
    first = plan["drive"]["points"][0]
    assert t["kind"] == "arrival" and abs(first[0] - nose[0]) < 3.0 and abs(first[1] - nose[1]) < 30.0
    assert plan["total"] >= ownroute.length_of(plan["drive"]["points"]) - 60.0      # the bar counts the same way


# gate D1 lies 205 m from taxiway A, too far for a pushback onto the network; a yellow line runs 137 m behind it, north
# and then north-east onto A
PAINTED_GATE = APT.replace("1300 52.0150", "1300 52.0050 3.9950 270 gate jets D1\n1300 52.0150").replace("\n99\n", """
120 behind D1
111 52.0030 3.9970 1
111 52.0080 3.9970 1
111 52.0100 3.9980 1
115 52.0115 3.9980
99
""")


def painted(tmp_path, monkeypatch):
    monkeypatch.setattr(sys.modules[__name__], "APT", PAINTED_GATE)
    p = plugin(tmp_path, monkeypatch, ofp(gate="D1"))
    in_process(p)
    return p


def line_of(p):
    """The route line as [(lat, lon)]."""
    net = p.own.plan["net"]
    return [(net.lat0 + y / net.ky, net.lon0 + x / net.kx) for x, y in p.own.plan["drive"]["points"]]


def push_back(p, start, end, crept=0.0):
    """Tail first from `start` to `end`, then standing there.  crept: metres the bar counted on the old route."""
    taxi(p, start)
    p.own.plan["s"] += crept
    for ago in (20.0, 15.0):
        p.own.push.update(time.monotonic() - ago, 2.0, (end["hdg"] + 180.0) % 360.0, end["hdg"])
    assert p.own.push.busy
    p.own.push.update(time.monotonic() - 10, 0.0, end["hdg"], end["hdg"])
    p.own.next_at = 0.0
    return taxi(p, end)


D1 = at(52.0050, 3.9950)


def test_nose_in_far_from_the_taxiway_the_route_starts_on_the_yellow_line_behind(tmp_path, monkeypatch):
    p = painted(tmp_path, monkeypatch)
    t = taxi(p, D1)
    line = line_of(p)
    assert t["start"]["label"] == "D1" and min(lon for _lat, lon in line) > 3.99595          # never ahead, into the building
    assert abs(line[0][1] - 3.9970) < 0.0001 and abs(line[0][0] - 52.0050) < 0.0002          # where the pushback ends


@pytest.mark.parametrize("beside", [0.0, 0.00018])
def test_after_the_pushback_from_the_nose_wheel_onto_the_yellow_line(tmp_path, monkeypatch, beside):
    p = painted(tmp_path, monkeypatch)
    there = at(52.0052, 3.9970 - beside, hdg=0.0)                                           # nose north, beside: 12 m
    t = push_back(p, D1, there, crept=40.0)
    net, line = p.own.plan["net"], p.own.plan["drive"]["points"]
    x, y = net.proj(there["lat"], there["lon"])
    nose = (x, y + p.own.nose_off)
    assert ownroute._metres(nose, line[0]) < 1.0 and ownroute.cut(line, 0.0, 6.0)[-1][1] > nose[1] + 3.0
    assert all(abs(lon - 3.9970) < 0.00003 for lat, lon in line_of(p) if 52.0062 < lat < 52.0078)    # on the paint
    assert t["progress_m"] == 0


def test_the_stand_number_stays_after_the_pushback(tmp_path, monkeypatch):
    p = plugin(tmp_path, monkeypatch)
    in_process(p)
    t = push_back(p, GATE, at(52.0048, 3.9980, hdg=0.0))
    assert p.own.pushed and t["start"] == {"label": "C8", "sub": "STAND"} and t["progress_m"] == 0


def test_reload_after_a_straight_push_guesses_no_second_pushback(tmp_path, monkeypatch):
    p = plugin(tmp_path, monkeypatch)
    in_process(p)
    there = at(52.0050, 3.9977, hdg=270.0)                                  # 48 m behind C8, nose to it, A behind the tail
    push_back(p, GATE, there)
    p = plugin(tmp_path, monkeypatch)                                       # the Python scripts reloaded
    in_process(p)
    taxi(p, there)
    net = p.own.plan["net"]
    x, y = net.proj(there["lat"], there["lon"])
    assert not p.own.plan["from_push"] and ownroute._metres(p.own.plan["drive"]["points"][0], (x - p.own.nose_off, y)) < 1.0


def test_plain_taxiing_on_a_taxiway_never_steers_over_to_a_painted_line(tmp_path, monkeypatch):
    p = painted(tmp_path, monkeypatch)
    taxi(p, at(52.0040, 3.9980, 10.0, hdg=0.0))                             # on A, the paint 68 m to the left
    assert all(abs(lon - 3.9980) < 0.0001 for lat, lon in line_of(p) if 52.0045 < lat < 52.0095)

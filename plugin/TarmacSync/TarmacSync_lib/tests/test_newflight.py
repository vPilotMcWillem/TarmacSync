# -*- coding: utf-8 -*-
"""A new flight (X-Plane started again, a flight loaded, or the aircraft moved elsewhere) starts clean, also with the same
SimBrief plan; reloading only the Python scripts keeps every choice (andere-route.md, E8)."""
import json
import os
import time

import pytest

from TarmacSync import main as TS
from TarmacSync.TarmacSync_lib.tests.test_tarmacsync import write_apt

PLAN = {"origin": "TEST", "destination": "TEST", "generated": "77", "dep_gate": "D7", "arr_gate": "12",
        "dep_rwy": "36", "arr_rwy": "36"}
CHOSEN = {"dep": {"rwy": "18", "hp": "V3", "via": "A B", "gate": "Gate X", "gate_chosen": True},
          "arr": {"rwy": "18", "exit": "A3", "via": "A", "stand": "99"}}


class Sim:
    """X-Plane as far as these tests need it: its process, its running time and its messages."""
    MSG_AIRPORT_LOADED, MSG_PLANE_LOADED = 103, 102

    def __init__(self, root: str, monkeypatch: pytest.MonkeyPatch) -> None:
        self.root, self.up, self.pid = root, 30.0, 1000
        monkeypatch.setattr(TS, "xp", self)
        monkeypatch.setattr(os, "getpid", lambda: self.pid)

    def __getattr__(self, name):
        return lambda *a, **k: None

    def getSystemPath(self) -> str:
        return self.root

    def findDataRef(self, name: str) -> str:
        return name

    def getDataf(self, ref: str) -> float:
        return self.up if ref == "sim/time/total_running_time_sec" else 0.0

    def start(self) -> "TS.PythonInterface":
        """The plugin starts: with X-Plane, or again after a reload of the scripts."""
        p = TS.PythonInterface()
        p.start_fetch = lambda: None
        p.XPluginStart()
        p.state.plan = dict(PLAN)
        p.adopt_plan()
        return p

    def restart(self) -> "TS.PythonInterface":
        self.pid, self.up = self.pid + 1, 20.0
        return self.start()


@pytest.fixture
def sim(tmp_path, monkeypatch) -> Sim:
    return Sim(write_apt(tmp_path), monkeypatch)


def fill(p) -> None:
    for _ in range(300):
        p.follow_plan()
        if p.sel.get("remarks_done") and {"dep", "arr"} <= set(p.sel.get("rwy_filled") or ()):
            return
        time.sleep(0.02)
    raise AssertionError("plan not filled in")


def choose(sim: Sim, p) -> None:
    fill(p)
    sim.up += 600.0
    for side, values in CHOSEN.items():
        p.sel[side].update(values)
    p.save_sel()


def on_disk(p) -> dict:
    with open(p.sel_path(), encoding="utf-8") as f:
        return json.load(f)


def assert_clean(p) -> None:
    """Nothing of the pilot's left, in memory and in the file TarmacPilot reads; the plan is filled in again."""
    for data in (p.sel, on_disk(p)):
        for side, values in CHOSEN.items():
            assert not {k for k, v in values.items() if data[side].get(k) == v}
    fill(p)
    assert p.sel["dep"] == {"gate": "Gate D7", "rwy": "36"} and p.sel["arr"] == {"stand": "12", "rwy": "36"}


def assert_kept(p) -> None:
    fill(p)
    for data in (p.sel, on_disk(p)):
        for side, values in CHOSEN.items():
            assert {k: data[side].get(k) for k in values} == values


def test_the_same_plan_after_a_restart_of_x_plane_starts_clean(sim) -> None:
    choose(sim, sim.start())
    assert_clean(sim.restart())


def test_a_restart_with_the_same_process_number_starts_clean(sim) -> None:
    choose(sim, sim.start())
    sim.up = 20.0
    assert_clean(sim.start())


def test_the_old_choices_leave_the_file_at_once_also_without_a_plan(sim) -> None:
    choose(sim, sim.start())
    sim.pid += 1
    p = TS.PythonInterface()
    p.XPluginStart()
    assert on_disk(p)["dep"] == {} and on_disk(p)["arr"] == {}


def test_the_same_plan_after_a_newly_loaded_flight_starts_clean(sim) -> None:
    p = sim.start()
    choose(sim, p)
    p.XPluginReceiveMessage(0, sim.MSG_AIRPORT_LOADED, 0)
    assert_clean(p)


def test_the_message_that_comes_after_the_start_of_x_plane(sim) -> None:
    choose(sim, sim.start())
    p = sim.restart()
    p.XPluginReceiveMessage(0, sim.MSG_AIRPORT_LOADED, 0)
    assert_clean(p)


def test_another_aircraft_alone_is_no_new_flight(sim) -> None:
    p = sim.start()
    choose(sim, p)
    p.XPluginReceiveMessage(0, sim.MSG_PLANE_LOADED, 0)
    assert_kept(p)


@pytest.mark.parametrize("where", ["gate", "taxiing", "in the air", "after the landing"])
def test_reloading_the_scripts_keeps_every_choice(sim, where: str) -> None:
    p = sim.start()
    choose(sim, p)
    if where == "after the landing":                # landing and taxiing in is the same flight
        sim.up += 3600.0
        p.alone.airborne_seen = True
    for _ in range(3):                              # the owner reloads often
        sim.up += 1.0
        p = sim.start()
        assert_kept(p)


def test_reloading_the_scripts_keeps_the_runway_of_now(sim) -> None:
    """Also while taxiing, when it is not looked up again."""
    p = sim.start()
    fill(p)
    p.sel["dep"].update(rwy="18", rwy_now=1)
    p.save_sel()
    assert sim.start().sel["dep"]["rwy"] == "18"


@pytest.mark.parametrize("mark", [None, "?", {"pid": 1000}, {"pid": 1000, "up_s": "x"}])
def test_a_file_without_a_good_mark_is_of_an_old_flight(sim, mark) -> None:
    p = TS.PythonInterface()
    p.root = sim.root
    os.makedirs(os.path.dirname(p.sel_path()), exist_ok=True)
    old = {"key": "77", "remarks_done": True, **CHOSEN}
    if mark is not None:
        old["run"] = mark
    with open(p.sel_path(), "w", encoding="utf-8") as f:
        json.dump(old, f)
    assert_clean(sim.start())


def test_the_file_keeps_its_fields_for_tarmacpilot(sim) -> None:
    p = sim.start()
    choose(sim, p)
    data = on_disk(p)
    assert data["key"] == "77" and data["dep"]["hp"] == "V3" and data["arr"]["exit"] == "A3"
    assert data["run"] == {"pid": 1000, "up_s": sim.up}


# -- moved elsewhere without a message (a saved situation loaded)
STAND = (52.3000, 4.7600)
M = 1.0 / 111195.0                                  # one metre north, in degrees


def reading(t: float, north_m: float = 0.0, gs_kt: int = 0, on_ground: bool = True) -> dict:
    return {"t": 1000.0 + t, "lat": STAND[0] + north_m * M, "lon": STAND[1], "gs_kt": gs_kt, "on_ground": on_ground}


def flown_to(sim: Sim, readings: list) -> "tuple[TS.PythonInterface, int]":
    """The choices made, then these readings; with the number of new flights they gave."""
    p = sim.start()
    choose(sim, p)
    count, new_flight = [0], p.new_flight

    def counted() -> None:
        count[0] += 1
        new_flight()

    p.new_flight = counted
    for live in readings:
        p.follow_move(live)
    return p, count[0]


def steady(gs_kt: int, step_s: float, sim_speed: int = 1, on_ground: bool = True, n: int = 40) -> list:
    step = gs_kt * TS.NM / 3600 * step_s * sim_speed
    return [reading(i * step_s, i * step, gs_kt, on_ground) for i in range(n)]


def test_put_back_at_the_stand_by_a_saved_situation_starts_clean(sim) -> None:
    p, count = flown_to(sim, [reading(0), reading(0.5), reading(40, 4564), reading(40.5, 4564)])
    assert count == 1
    assert_clean(p)


def test_moved_while_taxiing_after_a_long_load_starts_clean(sim) -> None:
    assert flown_to(sim, [reading(0, gs_kt=10), reading(60, 4564)])[1] == 1


def test_wheels_that_touch_just_after_the_load(sim) -> None:
    there = [reading(0), reading(1, 4564, on_ground=False), reading(1.5, 4564), reading(2, 4564)]
    assert flown_to(sim, there)[1] == 1


@pytest.mark.parametrize("readings", [
    pytest.param(steady(30, 0.5), id="taxiing"),
    pytest.param(steady(160, 0.5), id="take-off and landing roll"),
    pytest.param(steady(480, 0.5, on_ground=False), id="flying"),
    pytest.param(steady(30, 8.0), id="slow frames"),
    pytest.param([reading(0, gs_kt=20), reading(30, 100, 20)], id="stutter"),
    pytest.param([reading(0, gs_kt=20), reading(600, 0, 20), reading(600.5, 5, 20)], id="pause"),
    *[pytest.param(steady(30, 0.5, n), id="simulation speed %dx" % n) for n in (2, 4, 8, 16)],
    pytest.param(steady(160, 0.5, 16), id="take-off at 16x"),
    pytest.param([reading(0, 4564)], id="first reading"),
    pytest.param([reading(i * 0.5, -i * 1.0, 2) for i in range(90)], id="pushback"),
    pytest.param([reading(0), reading(1, 4564, 250, False)]
                 + [reading(1 + i, 4564 + i * 128, 250, False) for i in range(1, 9)], id="jump into the air"),
])
def test_no_new_flight(sim, readings: list) -> None:
    p, count = flown_to(sim, readings)
    assert count == 0
    assert_kept(p)


def test_winding_a_replay_is_no_new_flight(sim, monkeypatch) -> None:
    p, _ = flown_to(sim, [reading(0)])
    p.refs["replay"] = "replay"
    monkeypatch.setattr(sim, "getDatai", lambda ref: 1, raising=False)
    p.follow_move(reading(0.5, 4564))
    monkeypatch.setattr(sim, "getDatai", lambda ref: 0, raising=False)
    p.follow_move(reading(1))
    assert_kept(p)


def test_a_flight_loaded_with_its_message_is_one_new_flight(sim) -> None:
    p, _ = flown_to(sim, [reading(0)])
    p.XPluginReceiveMessage(0, sim.MSG_AIRPORT_LOADED, 0)
    choose(sim, p)
    p.follow_move(reading(5, 4564))
    assert_kept(p)


def test_the_first_reading_after_switching_on_again(sim, monkeypatch) -> None:
    p, _ = flown_to(sim, [reading(0)])

    def no_server(*args):
        raise OSError("no server here")

    monkeypatch.setattr(TS, "ThreadingHTTPServer", no_server)
    p.load_newest_plan = p.airport = lambda *a, **k: None      # only what switching on forgets counts here
    p.set_label = lambda: None
    p.XPluginEnable()
    del p.airport
    p.follow_move(reading(600, 4564))
    assert_kept(p)


def test_the_flight_loop_sees_the_aircraft_put_elsewhere(sim, monkeypatch) -> None:
    p = sim.start()
    choose(sim, p)
    at = {"sim/flightmodel/position/latitude": STAND[0]}
    monkeypatch.setattr(sim, "getDatad", lambda ref: at.get(ref, 0.0), raising=False)
    monkeypatch.setattr(sim, "getDatai", lambda ref: int(ref == "sim/flightmodel/failures/onground_any"), raising=False)
    p.follow_phase = p.bar_tick = p.fbar_tick = p.map_tick = p.web_map_tick = p.pick_tick = lambda *a: None
    p.simbrief_id_tick = lambda: None
    p.loop(0.5, 0.5, 1, None)
    at["sim/flightmodel/position/latitude"] += 4564 * M
    p.loop(0.5, 0.5, 2, None)
    assert_clean(p)


def test_the_plan_is_back_in_the_file_in_the_same_pass_of_the_flight_loop(sim, monkeypatch) -> None:
    """The real bar_tick, half a second after its last run: it is due at once, so the choice file is not left empty."""
    now = [5000.0]
    monkeypatch.setattr(TS.time, "time", lambda: now[0])
    p = sim.start()
    choose(sim, p)
    at = {"sim/flightmodel/position/latitude": STAND[0]}
    monkeypatch.setattr(sim, "getDatad", lambda ref: at.get(ref, 0.0), raising=False)
    monkeypatch.setattr(sim, "getDatai", lambda ref: int(ref == "sim/flightmodel/failures/onground_any"), raising=False)
    p.fbar_tick = p.map_tick = p.web_map_tick = p.pick_tick = lambda *a: None
    p.simbrief_id_tick = lambda: None
    p.loop(0.5, 0.5, 1, None)
    now[0] += 0.5
    at["sim/flightmodel/position/latitude"] += 4564 * M
    p.loop(0.5, 0.5, 2, None)
    data = on_disk(p)
    assert data["dep"] == {"gate": "Gate D7", "rwy": "36"} and data["arr"] == {"stand": "12", "rwy": "36"}


# -- the check boxes of the settings: all on when X-Plane starts, left alone by a reload of the scripts
BOXES = ("sim_bar", "flight_bar", "real_traffic", "tarmacpilot")


def switch_off(p) -> None:
    for name in BOXES:
        p.settings_act(name, False)
    p.save_cfg(bar_min="1", fbar_min="1")


def prf(sim: Sim) -> dict:
    return TS.read_prefs(os.path.join(sim.root, "Output", "preferences", "TarmacSync.prf"), TS.OWN_KEYS)


def assert_all_on(p, sim: Sim, tarmacpilot: bool) -> None:
    on = BOXES[:3] + (("tarmacpilot",) if tarmacpilot else ())
    assert all(p.cfg[n] is True and prf(sim).get(n) == "1" for n in on)
    assert p.cfg["tarmacpilot"] is tarmacpilot
    assert not p.cfg["bar_min"] and not p.cfg["fbar_min"]
    assert prf(sim).get("bar_min") == "0" and prf(sim).get("fbar_min") == "0"


@pytest.fixture(params=[True, False], ids=["with TarmacPilot", "without TarmacPilot"])
def installed(request, tmp_path, monkeypatch) -> bool:
    path = tmp_path / "PI_TarmacPilot.py"
    if request.param:
        path.write_text("", encoding="utf-8")
    monkeypatch.setattr(TS, "TP_PLUGIN", str(path))
    return request.param


def test_all_check_boxes_are_on_again_when_x_plane_starts(sim, installed: bool) -> None:
    switch_off(sim.start())
    p = sim.restart()
    assert_all_on(p, sim, installed)
    p.follow_prf()
    p.follow_prf()
    assert p.cfg["sim_bar"] and p.cfg["flight_bar"]


def test_all_on_at_a_start_without_any_earlier_session_file(sim, installed: bool) -> None:
    path = os.path.join(sim.root, "Output", "preferences", "TarmacSync.prf")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("sim_bar 0\nflight_bar 0\nreal_traffic 0\nbar_min 1\nunits imperial\n")
    assert_all_on(sim.start(), sim, installed)
    assert prf(sim)["units"] == "imperial"


@pytest.mark.parametrize("first", [True, False], ids=["first session", "later session"])
def test_reloading_the_scripts_leaves_the_check_boxes(sim, installed: bool, first: bool) -> None:
    p = sim.start()
    if not first:
        p = sim.restart()
    switch_off(p)
    for _ in range(2):
        sim.up += 60.0
        p = sim.start()
        assert not any(p.cfg[n] for n in BOXES) and p.cfg["bar_min"] and p.cfg["fbar_min"]
        assert prf(sim)["sim_bar"] == "0" and prf(sim)["real_traffic"] == "0"


def test_the_switch_in_the_settings_file_still_works_after_the_start(sim) -> None:
    """TarmacPilot switches the bars by writing them in TarmacSync.prf."""
    switch_off(sim.start())
    p = sim.restart()
    p.follow_prf()
    for value in ("0", "1", "0"):
        TS.write_prefs(p.prf_path("TarmacSync.prf"), {"sim_bar": value, "flight_bar": value})
        p.follow_prf()
        assert p.cfg["sim_bar"] is p.cfg["flight_bar"] is (value == "1")

# -*- coding: utf-8 -*-
"""The spoken call-outs: what matters now, once per flight, also with TarmacPilot there."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import test_lineup as L                                            # noqa: E402
import test_ownroute as O                                          # noqa: E402
from TarmacSync import main as TS                                  # noqa: E402
from TarmacSync.TarmacSync_lib import callouts as C               # noqa: E402
from TarmacSync.TarmacSync_lib import ownroute as O2            # noqa: E402
from TarmacSync.TarmacSync_lib.route import taxiexport           # noqa: E402

TAXI = {"kind": "departure", "segments": [1], "end": {"label": "RWY 24", "sub": "HOLD S7"}, "total_m": 1433.0, "progress_m": 0.0}


def words(*a):
    return [text for _, text in C.wanted(*a)]


def test_only_what_matters_at_that_moment():
    arr = {"stand": "155", "rwy": "26L"}
    assert words(TAXI, arr, False, None) == ["Taxi route ready, runway two four"]        # nothing about the arrival yet
    assert words(dict(TAXI, progress_m=1380.0), arr, False, None)[1:] == ["Holding point Sierra seven ahead"]
    assert words(None, arr, True, 300.0) == [] == words(None, arr, True, None)
    assert words(None, arr, True, 60.0)[0] == "Arrival runway two six left, stand one five five"
    assert words(dict(TAXI, segments=[]), arr, False, None) == []                         # no route yet


def test_once_per_flight_also_after_a_reload(tmp_path):
    path = str(tmp_path / "x" / "said.json")
    assert C.Once(path).new("7", "route 24")
    again = C.Once(path)
    assert not again.new("7", "route 24") and again.new("7", "route 18L") and again.new("8", "route 24")


def test_said_in_the_flight_loop_also_beside_tarmacpilot(tmp_path, monkeypatch, silent_voice):
    p, _ = L.field(tmp_path, monkeypatch)
    L.drive(p, O.GATE)
    assert silent_voice == ["Taxi route ready, runway two four"] and not p.voice_err       # once, however long we stand
    os.remove(p.once.path)
    p.once = None
    monkeypatch.setattr(TS.xp, "findCommand", lambda name: 1, raising=False)
    monkeypatch.setattr(TS, "TP_PLUGIN", str(tmp_path / "PI_TarmacPilot.py"))
    (tmp_path / "PI_TarmacPilot.py").write_text("")
    L.drive(p, O.GATE)
    assert len(silent_voice) == 2                                                           # the route is ours to tell
    os.remove(p.once.path)
    p.once = None
    p.cfg["callouts"] = False
    L.drive(p, O.GATE)
    assert len(silent_voice) == 2 and not p.voice_err                                       # switched off by the pilot
    p.cfg["callouts"] = True
    L.drive(p, O.GATE)
    assert len(silent_voice) == 3


@pytest.mark.parametrize("tarmacpilot", [False, True])
def test_the_list_of_sync_on_a_departure_and_an_arrival(tmp_path, monkeypatch, silent_voice, tarmacpilot):
    once = C.Once(str(tmp_path / "said.json"))
    said = []
    arr = {"stand": "D4", "rwy": "18R"}
    for progress in (0.0, 500.0, 1380.0, 1400.0, 1433.0):
        said += [t for name, t in C.wanted(dict(TAXI, progress_m=progress), arr, False, None) if once.new("1", name)]
    for togo in (300.0, 70.0, 40.0):
        said += [t for name, t in C.wanted(None, arr, True, togo) if once.new("1", name)]
    assert said == ["Taxi route ready, runway two four", "Holding point Sierra seven ahead",
                    "Arrival runway one eight right, stand Delta four"]


# ---- the route guidance ------------------------------------------------------------------------------------------
def route(turns, names, progress):
    """A taxi route as our own planner draws it: segments are (metres, name), turns are [metres, degrees, place]."""
    return {"kind": "departure", "progress_m": progress, "total_m": 900.0, "turns": turns,
            "segments": [{"from_m": m, "name": n} for m, n in names]}


def drive(turns, names, gs=10.0, step=10.0, to=600.0, seconds=2.0):
    told, said, last, out = set(), [], {}, []
    new = lambda name: name not in told and not told.add(name)
    for k in range(int(to / step)):
        out += C.guidance(route(turns, names, k * step), gs, k * seconds, new, last)
    return out


def test_a_taxiway_is_named_when_we_are_on_it_and_a_turn_before_it():
    out = drive([[300.0, -90, "a"], [500.0, 40, "b"]], [(0.0, "A3"), (300.0, "B"), (500.0, "")])
    assert out == ["Taxiway Alpha three", "Turn left ahead, taxiway Bravo", "Turn right ahead"]      # B: once
    assert drive([[100.0, 170, "a"]], [(0.0, "")]) == ["Turn around ahead"]


def test_the_turn_is_told_within_80_metres_once():
    told, new = set(), None
    new = lambda name: name not in told and not told.add(name)
    taxi = lambda p: route([[300.0, 90, "a"]], [(0.0, "")], p)
    assert C.guidance(taxi(220.0), 10.0, 0.0, new, {}) == []
    assert C.guidance(taxi(221.0), 10.0, 5.0, new, {}) == ["Turn right ahead"]
    assert C.guidance(taxi(260.0), 10.0, 50.0, new, {}) == []


def test_standing_still_and_off_the_route_say_nothing():
    names = [(0.0, "A")]
    assert drive([[50.0, 90, "a"]], names, gs=0.0) == []
    assert drive(None, names) == []
    assert C.guidance(None, 10.0, 0.0, lambda n: True, {}) == []


def test_no_name_soon_after_the_last_one_and_it_is_not_said_later():
    assert drive([], [(0.0, "A"), (20.0, "B"), (400.0, "C")]) == ["Taxiway Alpha", "Taxiway Charlie"]


class Flat:
    lat0 = lon0 = 0.0
    kx = ky = 100000.0

    def trav(self, edge, forward):
        return (0.0,) * 8 + (["A3", "A", "A3"][edge],)


def plan(chain, s=10.0):
    return {"net": Flat(), "chain": chain, "s0": 0.0, "s": s}


def test_a_crossed_taxiway_gives_no_call():
    """A3 - 20 m over A - A3: the bar merges it (taxiexport.segments) and there is no bend."""
    chain = [(0.0, 0.0), (0.0, 100.0), (0.0, 120.0), (0.0, 400.0)]
    path = [(0, True), (1, True), (2, True)]
    segments = taxiexport.segments(["A3", "A", "A3"], [0.0, 100.0, 120.0], 400.0)
    turns = O2.turns_ahead(plan(chain), 0.0, 10.0, 0.0)
    assert turns == [] and len(path) == 3
    taxi = {"kind": "departure", "turns": turns, "segments": segments, "progress_m": 0.0}
    told, last, out = set(), {}, []
    new = lambda name: name not in told and not told.add(name)
    for p in range(0, 400, 5):
        out += C.guidance(dict(taxi, progress_m=float(p)), 10.0, p * 1.0, new, last)
    assert out == ["Taxiway Alpha three"]


def test_bends_and_being_off_the_route_in_the_planner():
    chain = [(0.0, 0.0), (0.0, 100.0), (50.0, 186.6), (150.0, 186.6)]          # 30 degrees right, 60 degrees right
    turns = O2.turns_ahead(plan(chain), 0.0, 10.0, 0.0)
    assert [(t[0], t[1]) for t in turns] == [(100.0, 30), (200.0, 60)]          # a bend of one taxiway counts, as before
    assert O2.turns_ahead(plan(chain), 60.0, 10.0, 0.0) is None                  # beside the route
    assert O2.turns_ahead(plan(chain), 0.0, 10.0, 180.0) is None                 # pointing back


# ---- every holding point of the route ------------------------------------------------------------------------------
def holds(kind, hard, end, total=1000.0, on=True, step=10.0):
    """Drive the whole route of our own planner: what is said about holding points, each once."""
    told, out = set(), []
    for k in range(int(total / step) + 1):
        taxi = {"kind": kind, "segments": [{"from_m": 0.0, "name": "A"}, {"from_m": 600.0, "name": "B"}], "end": end,
                "total_m": total, "progress_m": k * step, "hard": hard,
                "hard_map": [(52.0 + m / 1e5, 4.0) for m in hard], "turns": [] if on else None}
        out += [t for name, t in C.wanted(taxi, {}, False, None) if name.startswith("hold") and not (
            name in told or told.add(name))]
    return out


DEPARTURE = {"label": "RWY 24", "sub": "HOLD S7"}


def test_a_departure_crossing_one_runway_gives_two_holding_calls():
    assert holds("departure", [400.0, 995.0], DEPARTURE) == ["Holding point Alpha ahead", "Holding point Sierra seven ahead"]


def test_an_arrival_crossing_one_runway_gives_one():
    assert holds("arrival", [700.0], {"label": "D4", "sub": "STAND"}) == ["Holding point Bravo ahead"]


def test_no_holding_call_off_the_route_or_past_it():
    assert holds("arrival", [700.0], {"label": "D4", "sub": "STAND"}, on=False) == []
    taxi = {"kind": "arrival", "segments": [{"from_m": 0.0, "name": ""}], "total_m": 900.0, "hard": [300.0], "turns": []}
    assert C.wanted(dict(taxi, progress_m=301.0), {}, False, None) == []
    assert [t for _n, t in C.wanted(dict(taxi, progress_m=250.0), {}, False, None)] == ["Holding point ahead"]


# ---- the arrival, the route after landing, off and on ----------------------------------------------------------------
def heard(once, *a):
    return [t for name, t in C.wanted(*a) if once.new("1", name)]


def test_the_arrival_runway_alone_then_the_stand_never_twice(tmp_path):
    once = C.Once(str(tmp_path / "said.json"))
    assert heard(once, None, {"rwy": "18R"}, True, 70.0) == ["Arrival runway one eight right"]
    assert heard(once, None, {"rwy": "18R", "stand": "D4"}, True, 60.0) == ["Arrival stand Delta four"]
    assert heard(once, None, {"rwy": "18R", "stand": "D4"}, True, 50.0) == []
    other = C.Once(str(tmp_path / "other.json"))
    assert heard(other, None, {"stand": "D4"}, True, 70.0) == ["Arrival, stand Delta four"]
    assert heard(other, None, {"rwy": "18R", "stand": "D4"}, True, 60.0) == ["Arrival runway one eight right"]


def test_after_landing_the_route_to_the_stand_once(tmp_path):
    once = C.Once(str(tmp_path / "said.json"))
    taxi = {"kind": "arrival", "segments": [{"from_m": 0.0, "name": "A"}], "end": {"label": "D4", "sub": "STAND"},
            "total_m": 900.0, "progress_m": 0.0}
    assert heard(once, taxi, {}, False, None) == ["Taxi route ready, stand Delta four"]
    assert heard(once, taxi, {}, False, None) == []


def test_switching_the_callouts_off_hushes_at_once():
    done = []
    p = object.__new__(TS.PythonInterface)
    p.cfg, p.save_cfg = {}, lambda **kw: None
    p.voice = type("V", (), {"hush": lambda self: done.append("hush")})()
    p.settings_act("callouts", False)
    p.settings_act("callouts", True)
    assert done == ["hush"]


def test_a_turn_held_back_by_the_gap_is_told_while_still_ahead():
    told = set()
    new = lambda name: name not in told and not told.add(name)
    taxi = lambda p: route([[300.0, 90, "a"]], [(0.0, "")], p)
    assert C.guidance(taxi(240.0), 10.0, 10.0, new, {"any": 9.5}) == []
    assert C.guidance(taxi(250.0), 10.0, 12.0, new, {"any": 9.5}) == ["Turn right ahead"]

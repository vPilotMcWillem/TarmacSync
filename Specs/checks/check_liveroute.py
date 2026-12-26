# -*- coding: utf-8 -*-
"""Testgroep LIVE ROUTE: de eigen route op de taxibalk tijdens het rijden, door de echte vluchtlus."""
import os

import rig
from TarmacSync import main as TS


def gate(sim, **kw):
    s = sim(**kw)
    s.step(3)
    return s


def test_route_at_the_gate_without_tarmacpilot(sim):
    s = gate(sim)
    t = s.p.bar_taxi
    assert t["source"] == "tarmacsync" and [g["name"] for g in t["segments"]] == ["A", "A3"]
    assert t["start"]["label"] == "C8" and t["end"] == {"label": "RWY 24", "sub": "HOLD A3"}
    assert not os.path.isdir(os.path.join(s.p.root, "Output", "TarmacPilot"))


def test_progress_goes_up_while_rolling(sim):
    s = gate(sim)
    s.at(52.0060, 3.9980, 10.0, 0.0).step(3, wait=2)
    first = s.p.bar_taxi["progress_m"]
    s.at(52.0120, 3.9980, 12.0, 0.0).step(3, wait=2)
    assert s.p.bar_taxi["progress_m"] > first + 500


def test_off_the_route_a_new_one_is_made(sim):
    s = gate(sim)
    s.at(52.0120, 3.9980, 12.0, 0.0).step(3, wait=2)
    old = s.p.own.plan["path"]
    s.at(52.0150, 3.9950, 12.0, 0.0).step(4, wait=3)
    assert s.p.own.plan["path"] != old and "B" in [g["name"] for g in s.p.bar_taxi["segments"]]


def test_at_the_holding_point_the_route_is_done(sim):
    s = gate(sim)
    s.at(52.0200, 3.9990, 3.0, 90.0).step(4, wait=2)
    assert s.p.bar_taxi["waiting"] == "At the holding point of RWY 24"


def test_after_touchdown_the_route_to_the_stand(sim):
    s = sim(plan=rig.O.ofp("EKCH", "EHAM", arr_rwy="24", gate="", arr_gate="12"))
    s.at(52.05, 4.0, 140.0, 180.0, ground=False).step(3, wait=2)
    s.at(52.0185, 4.0000, 30.0, 180.0).step(4, wait=2)
    t = s.p.bar_taxi
    assert t["kind"] == "arrival" and t["start"]["label"] == "RWY 24" and t["end"] == {"label": "12", "sub": "STAND"}


def test_wrong_stand_is_flagged(sim):
    s = gate(sim, plan=rig.O.ofp(gate="12"))
    assert s.p.bar_taxi["wrong_stand"] == ("C8", "12")


def test_times_on_the_route(sim):
    s = gate(sim)
    assert set(s.p.bar_taxi["times"]) >= {"chrono", "ttg", "eta"}


def test_choices_are_saved_and_read_again(sim):
    s = gate(sim)
    s.p.settings_act("dep.rwy", "06")
    q = TS.PythonInterface()
    q.root = s.p.root
    q.load_sel()
    assert q.sel["dep"]["rwy"] == "06"


def test_taxi_in_ends_standing_still_at_the_stand(sim):
    s = sim(plan=rig.O.ofp("EKCH", "EHAM", arr_rwy="24", gate="", arr_gate="12"))
    s.at(52.05, 4.0, 140.0, 180.0, ground=False).step(3, wait=2)
    arrival = lambda: (s.p.bar_taxi or {}).get("kind") == "arrival" and "segments" in s.p.bar_taxi
    s.at(52.0185, 4.0, 30.0, 180.0).step(4, wait=2)
    assert arrival()
    stand = [x for x in s.p.airport("EHAM")["stands"] if x["name"] == "12"][0]
    s.at(stand["lat"] + 0.0004, stand["lon"], 0.0, 0.0).step(3, wait=2)      # 44 m ervoor: nog niet klaar
    assert arrival()
    s.at(stand["lat"] + 0.0001, stand["lon"], 0.0, 0.0).step(3, wait=2)      # 11 m: klaar
    assert not arrival()

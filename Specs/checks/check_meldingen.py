# -*- coding: utf-8 -*-
"""Testgroep MELDINGEN: de gesproken meldingen, door de echte vluchtlus."""
import os

import pytest

import rig
from conftest import SAID
from TarmacSync.TarmacSync_lib import callouts


def test_route_ready_once(sim):
    s = sim()
    s.step(5)
    assert SAID == ["Taxi route ready, runway two four"]
    assert os.path.isfile(os.path.join(s.p.root, "Output", "TarmacSync", "said.json"))


def test_holding_point_ahead(sim):
    s = sim()
    s.step(3)
    s.at(52.0120, 3.9980, 12.0, 0.0).step(2, wait=2)
    net, pts = s.p.own.plan["net"], s.p.own.plan["points"]
    (x0, y0), (x1, y1) = pts[-2][:2], pts[-1][:2]                              # 55 m voor het eind van de lijn
    long = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
    x, y = x1 - (x1 - x0) / long * 55.0, y1 - (y1 - y0) / long * 55.0
    s.at(net.lat0 + y / net.ky, net.lon0 + x / net.kx, 8.0, 90.0).step(2, wait=2)
    assert SAID[1:] == ["Holding point Alpha three ahead"]


def test_arrival_is_told_within_80_miles(sim):
    s = sim(plan=rig.O.ofp("EKCH", "EHAM", arr_rwy="24", gate="", arr_gate="12"))
    s.p.state.plan["points"][0].update(lat=57.0, nm=0.0)
    s.p.state.plan["points"][-1].update(lat=52.0, nm=300.0)
    s.p.state.plan["total_nm"] = 300.0
    s.at(55.0, 4.0, 420.0, 180.0, ground=False).step(5, wait=2)
    assert SAID == []
    s.at(53.0, 4.0, 300.0, 180.0, ground=False).step(3, wait=2)
    assert SAID == ["Arrival runway two four, stand one two"]


def test_switched_off_is_silent(sim):
    s = sim(cfg={"callouts": False})
    s.step(5)
    assert SAID == []


def test_silent_with_tarmacpilot(sim):
    s = sim(pilot_there=True)
    s.step(5)
    assert SAID == []


@pytest.mark.parametrize("name,words", [("S7", "Sierra seven"), ("B12", "Bravo one two")])
def test_names_are_spelled(name, words):
    assert callouts.spell(name) == words
    assert callouts.runway("26L") == "two six left" and callouts.runway("18C") == "one eight center"


REAL_VOICE = callouts.Voice                       # de echte stem, voor de testhulp hem vervangt


def test_own_english_voice_on_windows_and_x_plane_speech_elsewhere(monkeypatch):
    said, started, written = [], [], []

    class Pipe:
        def write(self, b):
            written.append(b)

        def flush(self):
            pass

        def close(self):
            pass

    def popen(command, **kw):
        started.append(command)
        return type("P", (), {"stdin": Pipe()})()
    monkeypatch.setattr(callouts.subprocess, "Popen", popen)
    voice = REAL_VOICE(said.append)
    monkeypatch.setattr(callouts.os, "name", "posix")
    voice.say("Holding point ahead")
    assert said == ["Holding point ahead"] and started == []
    monkeypatch.setattr(callouts.os, "name", "nt")
    voice.say("Holding point ahead")
    thread = voice.thread
    voice.stop()
    thread.join(10)
    monkeypatch.undo()
    assert written == [b"Holding point ahead\n"] and "System.Speech" in started[0][-1] and "-notlike 'en*'" in started[0][-1]
    assert said == ["Holding point ahead"]

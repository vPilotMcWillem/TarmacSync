# -*- coding: utf-8 -*-
"""The spoken call-outs: what matters now, once per flight, silent beside TarmacPilot."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import test_lineup as L                                            # noqa: E402
import test_ownroute as O                                          # noqa: E402
from TarmacSync import main as TS                                  # noqa: E402
from TarmacSync.TarmacSync_lib import callouts as C               # noqa: E402

TAXI = {"kind": "departure", "segments": [1], "end": {"label": "RWY 24", "sub": "HOLD S7"}, "total_m": 1433.0, "progress_m": 0.0}


def words(*a):
    return [text for _, text in C.wanted(*a)]


def test_only_what_matters_at_that_moment():
    arr = {"stand": "155", "rwy": "26L"}
    assert words(TAXI, arr, False, None) == ["Taxi route ready, runway two four"]        # nothing about the arrival yet
    assert words(dict(TAXI, progress_m=1380.0), arr, False, None)[1:] == ["Holding point Sierra seven ahead"]
    assert words(None, arr, True, 300.0) == [] == words(None, arr, True, None)
    assert words(None, arr, True, 60.0) == ["Arrival runway two six left, stand one five five"]
    assert words(dict(TAXI, segments=[]), arr, False, None) == []                         # no route yet


def test_once_per_flight_also_after_a_reload(tmp_path):
    path = str(tmp_path / "x" / "said.json")
    assert C.Once(path).new("7", "route 24")
    again = C.Once(path)
    assert not again.new("7", "route 24") and again.new("7", "route 18L") and again.new("8", "route 24")


def test_said_in_the_flight_loop_and_silent_beside_tarmacpilot(tmp_path, monkeypatch, silent_voice):
    p, _ = L.field(tmp_path, monkeypatch)
    L.drive(p, O.GATE)
    assert silent_voice == ["Taxi route ready, runway two four"] and not p.voice_err       # once, however long we stand
    os.remove(p.once.path)
    p.once = None
    monkeypatch.setattr(TS.xp, "findCommand", lambda name: 1, raising=False)
    monkeypatch.setattr(TS, "TP_PLUGIN", str(tmp_path / "PI_TarmacPilot.py"))
    (tmp_path / "PI_TarmacPilot.py").write_text("")
    L.drive(p, O.GATE)
    assert len(silent_voice) == 1                                                           # TarmacPilot says it
    os.remove(TS.TP_PLUGIN)
    p.cfg["callouts"] = False
    L.drive(p, O.GATE)
    assert len(silent_voice) == 1 and not p.voice_err                                       # switched off by the pilot
    p.cfg["callouts"] = True
    L.drive(p, O.GATE)
    assert len(silent_voice) == 2

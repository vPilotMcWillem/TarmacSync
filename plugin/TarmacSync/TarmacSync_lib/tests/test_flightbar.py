# -*- coding: utf-8 -*-
"""The flight bar: every live sample, an aircraft that moves on smoothly, and no map (the aircraft's own ND shows the flight)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import test_tarmacsync as T                                        # noqa: E402
from TarmacSync import main as TS                                  # noqa: E402

GEO = (400, 1157, 1488, 1041)
POINTS = [{"ident": n, "lat": a, "lon": o, "kind": k, "label": True, "nm": d} for n, a, o, k, d in
          (("EHAM", 52.31, 4.76, "dep", 0.0), ("EKCH", 55.62, 12.65, "arr", 340.0))]
PLAN = {"points": POINTS, "origin": "EHAM", "destination": "EKCH", "total_nm": 340.0, "generated": "1"}


def test_the_flight_bar_takes_every_live_sample(tmp_path, monkeypatch):
    p = T.bar_rig(tmp_path, monkeypatch, "fbar", GEO)[0]
    clock, made = [1000.0], []
    monkeypatch.setattr(TS.time, "time", lambda: clock[0])
    monkeypatch.setattr(p, "bar_remember", lambda which: None)
    monkeypatch.setattr(TS, "flight_bar_data", lambda plan, live, prog, arr: made.append(clock[0]) or {"frac": 0.5})
    p.cfg["flight_bar"], p.flown, p.fbar_shown, p.in_air, p.state.plan = True, "1", True, True, PLAN
    for _ in range(6):
        p.fbar_tick({"t": clock[0], "lat": 52.44, "lon": 4.91, "gs_kt": 250, "on_ground": False})
        clock[0] += TS.LOOP_S - 0.01                                 # the loop comes a little early now and then
    assert len(made) == 6 and p.fbar_data["gs_kt"] == 250 and p.fbar_data["total_nm"] == 340.0


def test_the_aircraft_on_the_line_moves_on_between_two_samples():
    d = {"frac": 0.5, "t": 1000.0, "gs_kt": 360, "total_nm": 100.0}
    assert TS.flight_ahead(d, 1000.0, False) == 0.5
    assert abs(TS.flight_ahead(d, 1000.5, False) - 0.5005) < 1e-12           # 0.05 nm of 100
    assert abs(TS.flight_ahead(d, 1009.0, False) - 0.502) < 1e-12            # never longer than two seconds
    assert TS.flight_ahead(d, 1000.5, True) == 0.5                           # paused
    assert TS.flight_ahead(dict(d, frac=0.9999), 1002.0, False) == 1.0       # never past the destination
    assert TS.flight_ahead({"frac": 0.0}, 5.0, False) == 0.0 and TS.flight_ahead(None, 5.0, False) == 0.0


def test_a_click_on_the_aircraft_of_the_flight_bar_opens_no_map(tmp_path, monkeypatch):
    p, _, frame, _ = T.bar_rig(tmp_path, monkeypatch, "fbar", GEO)
    p.fbar_shown, p.in_air, p.state.plan, p.bar_shown = True, True, PLAN, False
    p.fbar_data = {"origin": "EHAM", "destination": "EKCH", "fields": [("GS", "250 kt")], "frac": 0.5, "t": 0.0}
    frame((0, 5), False)
    h = p.fbar_win.picture.plane_at(0.5)
    pos = GEO[0] + (h[0] + h[2]) / 2.0, GEO[1] - (h[1] + h[3]) / 2.0
    frame(pos, True)
    frame(pos, False)
    p.map_tick()
    assert p.map_win is None and not p.cfg.get("map_open") and p.cfg["flight_bar"] and not p.cfg["fbar_min"]

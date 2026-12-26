# -*- coding: utf-8 -*-
"""Testgroep TAXI BAR: de echte vensters van de plugin, getekend, geklikt en gesleept."""
import json
import os
import time

import pytest

import rig
from TarmacSync import main as TS
from TarmacSync.TarmacSync_lib import airmap

# een tweede weg naar baan 24 (taxibaan C), zodat er meer dan een holding point is
TWO_HOLDS = rig.O.APT.replace("1202 13 21 twoway taxiway_C B\n",
                              "1202 13 2 twoway taxiway_C C\n1204 departure 06,24\n1202 13 21 twoway taxiway_C B\n")


def gate(sim, **kw):
    s = sim(**kw)
    s.step(3)
    return s


def arrival(sim, **kw):
    """Geland op EHAM en aan het uitrollen; aankomststand 12 uit SimBrief."""
    s = sim(plan=rig.O.ofp("EKCH", "EHAM", arr_rwy="24", gate="", arr_gate="12"), **kw)
    s.at(52.05, 4.0, 140.0, 180.0, ground=False).step(3, wait=2)
    s.at(52.0185, 4.0000, 30.0, 180.0).step(4, wait=2)
    return s


# -- wat er op de rijen staat
def test_row_texts_on_departure(sim):
    s = gate(sim)
    t = s.texts()
    assert "TAXI OUT - EHAM" in t and "LIVE" in t
    assert any(x.startswith("TAXIED 0 m - TO GO 1.7 km - 0 kt") for x in t)
    assert [t[i] for i, x in enumerate(t) if x in ("CHRONO ", "TO GO ", "ARRIVAL ")] == ["CHRONO ", "TO GO ", "ARRIVAL "]
    assert t[t.index("CHRONO ") + 1] == "0:00" and t[t.index("ARRIVAL ") + 1].count(":") == 1
    assert "A" in t and "A3" in t                                    # de taxibanen van de route
    assert "C8" in t and "STAND" in t and "RWY 24" in t
    assert "HOLD A3" not in t                                        # het vakje A3 zegt het al


def test_head_on_arrival(sim):
    s = arrival(sim)
    t = s.texts()
    assert "TAXI IN - EHAM" in t and "RWY 24" in t and "12" in t and "STAND" in t


def test_units_metric_and_imperial(sim):
    s = gate(sim)
    assert any("TO GO 1.7 km" in x for x in s.texts())
    s.p.settings_act("units", "imperial")
    s.step()
    assert not any(" km" in x for x in s.texts()) and any("NM" in x or "nm" in x or "ft" in x for x in s.texts())
    s.p.settings_act("units", "metric")


def test_speed_and_taxied_grow_while_rolling(sim):
    s = gate(sim)
    s.at(52.0120, 3.9980, 12.0, 0.0).step(3, wait=1)
    assert any(x.endswith("- 12 kt") and x.startswith("TAXIED ") and not x.startswith("TAXIED 0 ") for x in s.texts())


def test_waiting_line_without_runway(sim):
    s = sim(plan=rig.O.ofp(dep_rwy="33"))                            # baan 33 bestaat hier niet
    s.step(3)
    t = s.texts()
    assert "Choose a runway" in t and "TAXI - EHAM" in t
    s.press("bar", TS.RUNWAY)                                        # een klik op de regel opent de banenlijst
    assert s.rows() == ["06", "24"] and s.shown("pick")
    s.choose("24")
    s.step(2)
    assert "TAXI OUT - EHAM" in s.texts()


def test_waiting_line_at_holding_point(sim):
    s = gate(sim)
    s.at(52.0200, 3.9990, 3.0, 90.0).step(3, wait=1)
    assert "At the holding point of RWY 24" in s.texts()


def test_waiting_line_without_any_plan(sim):
    s = sim(plan=rig.O.ofp("EKCH", "EKCH", dep_rwy="", arr_rwy="", gate=""))
    s.p.state.plan = None
    s.step(3)
    assert "Waiting for X-Plane..." in s.texts()


def test_waiting_line_away_from_airport(sim):
    s = sim()
    s.at(50.0, 3.0, 0.0).step(3)
    assert "No airport here" in s.texts()


def test_wrong_stand_warning_on_the_bar(sim):
    s = sim(plan=rig.O.ofp(gate="12"))
    s.step(3)
    t = s.texts()
    assert "C8" in t and "PLAN 12" in t


# -- lijsten: openen, kiezen, sluiten
def test_runway_list_opens_chooses_and_closes(sim):
    s = gate(sim)
    assert not s.shown("pick")
    s.press("bar", TS.RUNWAY)
    assert s.shown("pick") and s.rows() == ["06", "24"] and s.texts("pick")[0].startswith("RWY EHAM - ")
    s.choose("06")
    assert s.p.pick is None and not s.shown("pick") and s.p.sel["dep"]["rwy"] == "06"
    s.step(2)
    assert "RWY 06" in s.texts()
    with open(s.p.sel_path(), encoding="utf-8") as f:
        assert json.load(f)["dep"]["rwy"] == "06"


def test_stand_list_opens_chooses_and_closes(sim):
    s = gate(sim)
    s.press("bar", TS.STAND)
    assert s.shown("pick") and sorted(s.rows()) == ["12", "C8"] and s.texts("pick")[0] == "Stand EHAM:"
    s.choose("12")
    assert s.p.pick is None and not s.shown("pick") and s.p.sel["dep"]["gate"] == "12"
    s.step()
    assert "PLAN 12" in s.texts()                                    # je staat nog op C8


def test_holding_point_list_opens_chooses_and_closes(sim):
    s = gate(sim, apt=TWO_HOLDS)
    last = max(n for n in s.numbers() if n >= 0)
    now = s.p.bar_taxi["end"]["sub"].split()[1]
    s.press("bar", last)
    s.wait_list()
    assert s.shown("pick") and s.texts("pick")[0] == "Holding point RWY 24:"
    other = [h["name"] for h in s.p.airport("EHAM")["holds"]["24"] if h["name"] != now]
    assert s.rows() == other
    s.choose(other[0])
    assert s.p.pick is None and not s.shown("pick") and s.p.sel["dep"]["hp"] == other[0]
    s.step(3)
    assert s.p.bar_taxi["end"]["sub"] == "HOLD " + other[0]


# een stukje van A heet hier K; B is de andere weg eromheen
WITH_K = rig.O.APT.replace("1202 13 14 twoway taxiway_C A", "1202 13 14 twoway taxiway_C K")


def test_taxiway_list_opens_chooses_and_closes(sim):
    s = gate(sim, apt=WITH_K)
    blue = next(i for i, g in enumerate(s.p.bar_taxi["segments"]) if g.get("change"))
    assert s.p.bar_taxi["segments"][blue]["name"] == "K"
    s.press("bar", blue)
    s.wait_list()
    assert s.shown("pick") and s.rows() == ["B"]
    s.choose("B")
    assert not s.shown("pick")                                       # meteen dicht
    s.wait_list()
    s.step(3)
    assert s.p.pick is None and [g["name"] for g in s.p.bar_taxi["segments"]] == ["A", "B", "A3"]


@pytest.mark.parametrize("number", [TS.RUNWAY, TS.STAND])
def test_second_click_closes_the_list(sim, number):
    s = gate(sim)
    s.press("bar", number)
    assert s.shown("pick")
    s.press("bar", number)
    assert s.p.pick is None and not s.shown("pick")
    s.press("bar", number)
    assert s.shown("pick")


def test_click_elsewhere_on_the_bar_closes_the_list(sim):
    s = gate(sim)
    s.press("bar", TS.RUNWAY)
    l, t, _r, _b = s.geo()
    s.click("bar", (l + 200, t - 5))
    assert s.p.pick is None and not s.shown("pick")


def test_list_stays_open_when_the_mouse_leaves(sim):
    s = gate(sim)
    s.press("bar", TS.RUNWAY)
    s.xp.mouse = (5, 5)
    s.step(3, wait=60)
    assert s.p.pick is not None and s.shown("pick")


def test_minimising_the_bar_closes_the_list(sim):
    s = gate(sim)
    s.press("bar", TS.RUNWAY)
    s.click("bar", s.button("bar", "icon"))
    assert s.p.pick is None and not s.shown("pick")


# -- doorzichtigheid
@pytest.mark.parametrize("percent", [30, 92])
def test_lists_have_the_opacity_of_the_bar(sim, percent):
    s = gate(sim, apt=TWO_HOLDS)
    s.p.settings_act("bar_opacity", percent)
    s.step()
    bar = s.background("bar")
    assert bar[3] == pytest.approx(percent / 100.0)
    last = max(n for n in s.numbers() if n >= 0)
    for number in (TS.RUNWAY, TS.STAND, last):
        s.press("bar", number)
        s.wait_list()
        assert s.background("pick") == bar, number
        s.press("bar", number)
        assert s.p.pick is None


def test_opacity_stays_between_10_and_100(sim):
    s = gate(sim)
    for given, kept in ((1, 10), (500, 100), (55, 55)):
        s.p.settings_act("bar_opacity", given)
        assert s.p.cfg["bar_opacity"] == kept


# -- slepen, formaat, kleinmaken, kruisje, heropenen, plek op het scherm
def test_first_place_on_screen(sim):
    s = gate(sim)
    l, t, r, b = s.geo()
    assert (r - l, t - b) == (1244, 83) and t == 1440 - 36 and l == (2560 - 1244) // 2


def test_drag_moves_and_is_remembered(sim):
    s = gate(sim)
    l, t, r, b = s.geo()
    start = (l + 300, t - 4)
    s.drag("bar", start, (start[0] + 40, start[1] - 300))
    assert s.geo() == (l + 40, t - 300, r + 40, b - 300)
    s.step()
    assert s.p.cfg["bar_geo"] == "%d %d %d %d" % s.geo()


def test_resize_at_the_bottom_right_corner(sim):
    s = gate(sim)
    l, t, r, b = s.geo()
    s.drag("bar", (r - 5, b + 5), (r - 305, b - 45))
    assert s.geo() == (l, t, r - 300, b - 50)
    s.drag("bar", (r - 305, b - 45), (l - 500, t + 500))
    assert s.geo()[2] - l == TS.BAR_MIN_W and t - s.geo()[3] == TS.BAR_MIN_H


def test_minimise_and_open_again(sim):
    s = gate(sim)
    before = s.geo()
    s.click("bar", s.button("bar", "icon"))
    s.step()
    l, t, r, b = s.geo()
    assert (r - l, t - b) == (60, 60) and (l, t) == before[:2] and s.p.cfg["bar_min"] is True
    s.click("bar", (l + 30, t - 30))
    s.step()
    assert s.geo() == before and s.p.cfg["bar_min"] is False and "TAXI OUT - EHAM" in s.texts()


def test_close_button_and_reopen_in_settings(sim):
    s = gate(sim)
    s.drag("bar", (s.geo()[0] + 300, s.geo()[1] - 4), (s.geo()[0] + 340, s.geo()[1] - 200))
    s.step()
    kept = s.geo()
    s.click("bar", s.button("bar", "close"))
    s.step()
    assert s.p.cfg["sim_bar"] is False and not s.shown("bar")
    s.p.settings_act("sim_bar", True)
    s.step()
    assert s.shown("bar") and s.geo() == kept


def test_switched_on_again_from_the_settings_file(sim):
    s = gate(sim)
    s.click("bar", s.button("bar", "close"))
    s.step(2)
    TS.write_prefs(s.p.prf_path("TarmacSync.prf"), {"sim_bar": "1"})          # zo doet TarmacPilot het
    s.step()
    assert s.shown("bar")


def test_bar_dragged_off_screen_opens_at_its_first_place(sim):
    s = sim(cfg={"bar_geo": "9000 9000 9500 8900"})
    s.step(3)
    assert s.geo() == TS.bar_geo_default(rig.SCREEN)


def test_reset_puts_the_bar_back(sim):
    s = gate(sim)
    first = s.geo()
    s.drag("bar", (first[0] + 300, first[1] - 4), (first[0] + 100, first[1] - 500))
    s.click("bar", s.button("bar", "icon"))
    s.p.settings_act("bar_reset", None)
    assert s.geo() == first and s.p.cfg["bar_min"] is False


# -- grond en lucht
def test_taxi_bar_on_the_ground_flight_bar_in_the_air(sim):
    s = gate(sim)
    assert s.shown("bar") and not s.shown("fbar")
    s.at(52.05, 4.0, 150.0, 240.0, ground=False).step(1)
    assert s.shown("bar") and not s.shown("fbar")                    # pas na 3 seconden
    s.step(2, wait=2)
    assert s.shown("fbar") and not s.shown("bar")
    s.at(52.0185, 4.0, 30.0, 180.0).step(3, wait=2)
    assert s.shown("bar") and not s.shown("fbar")


def test_past_the_holding_point_the_flight_bar_takes_over(sim):
    s = gate(sim)
    s.at(52.0200, 3.9990, 3.0, 90.0).step(3, wait=1)
    assert s.shown("bar")
    s.at(52.0200, 4.0, 3.0, 180.0).step(2, wait=1)                   # opgelijnd op baan 24
    assert s.shown("fbar") and not s.shown("bar")


def test_past_the_holding_point_without_flight_bar_the_taxi_bar_stays(sim):
    s = sim(cfg={"flight_bar": False})
    s.step(3)
    s.at(52.0200, 3.9990, 3.0, 90.0).step(3, wait=1)
    s.at(52.0200, 4.0, 3.0, 180.0).step(2, wait=1)
    assert s.shown("bar")


# -- CLEARANCE (via het bestand van TarmacPilot)
def tp_file(s, **data):
    os.makedirs(os.path.join(s.p.root, "Output", "TarmacPilot"), exist_ok=True)
    with open(os.path.join(s.p.root, TS.TAXI_FILE), "w", encoding="utf-8") as f:
        json.dump(dict({"version": 1, "t": time.time(), "icao": "EHAM"}, **data), f)


def test_clearance_asked_then_given(sim):
    s = gate(sim, pilot_there=True)
    assert "CLEARANCE" not in s.texts()
    s.clock.ahead = 0.0
    tp_file(s, clearance="needed")
    s.step()
    t = s.texts()
    assert "CLEARANCE" in t and "RWY 24" in t                        # naast de eigen route van TarmacSync
    s.press("bar", TS.CLEARANCE)
    assert s.xp.ran == ["tarmacpilot/clearance"]
    tp_file(s, clearance="given")
    s.step()
    assert "CLEARED" in s.texts() and "CLEARANCE" not in s.texts()
    assert TS.CLEARANCE not in s.numbers()


def test_clearance_without_any_route_gives_a_bare_bar(sim):
    s = sim(plan=rig.O.ofp(dep_rwy="33"), pilot_there=True)
    s.step(3)
    tp_file(s, clearance="needed")
    s.step()
    assert "CLEARANCE" in s.texts() and not any("TO GO" in x for x in s.texts())


def test_old_clearance_file_is_ignored(sim):
    s = gate(sim, pilot_there=True)
    tp_file(s, clearance="needed")
    with open(os.path.join(s.p.root, TS.TAXI_FILE), encoding="utf-8") as f:
        data = json.load(f)
    tp_file(s, **dict(data, t=time.time() - 6))
    s.step()
    assert "CLEARANCE" not in s.texts()


# -- zonder TarmacPilot
def test_without_tarmacpilot_own_route_and_no_clearance(sim):
    s = gate(sim)
    tp_file(s, clearance="needed", total_m=900.0, segments=[])
    s.step()
    t = s.texts()
    assert s.p.bar_taxi["source"] == "tarmacsync" and "CLEARANCE" not in t and "A3" in t
    assert not s.p.read_bar_on(None)


def test_stand_and_runway_stay_choosable_also_with_a_route_of_pilot(sim):
    """Besluit: geen slot op stand en RWY, ook als TarmacPilot een route naar de balk stuurt."""
    s = gate(sim, pilot_there=True)
    tp_file(s, kind="departure", total_m=900.0, progress_m=0.0, start={"label": "C8", "sub": "STAND"},
            end={"label": "RWY 24", "sub": "HOLD A3"}, segments=[{"name": "A", "from_m": 0, "to_m": 900, "change": False}])
    s.step()
    assert s.p.bar_taxi["source"] == "tarmacpilot"
    assert TS.RUNWAY in s.numbers() and TS.STAND in s.numbers()


def test_the_warning_goes_away_when_you_start_taxiing(sim):
    s = sim(plan=rig.O.ofp(gate="12"))
    s.step(3)
    assert "PLAN 12" in s.texts()
    s.at(52.0120, 3.9980, 12.0, 0.0).step(3, wait=2)
    assert "PLAN 12" not in s.texts()


def test_blue_is_still_to_go_and_yellow_dashes_are_taxied(sim, monkeypatch):
    from TarmacSync.TarmacSync_lib import barcanvas
    real, lines = barcanvas.Canvas.add_line, []

    def add_line(canvas, x0, y0, x1, y1, colour, thickness=1.0):
        lines.append((x0, x1, colour))
        return real(canvas, x0, y0, x1, y1, colour, thickness)
    monkeypatch.setattr(barcanvas.Canvas, "add_line", add_line)
    s = gate(sim)

    blue = lambda: [x0 for x0, _x1, c in lines if c == barcanvas.BLUE][-1]
    first = blue()
    lines.clear()
    s.at(52.0150, 3.9980, 12.0, 0.0).step(3, wait=2)
    assert blue() > first                                            # het blauwe deel wordt korter
    assert any(c == barcanvas.YELLOW and x1 - x0 > 0 for x0, x1, c in lines)

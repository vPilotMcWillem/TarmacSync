# -*- coding: utf-8 -*-
"""Testgroep VLUCHTBALK: het echte venster van de vluchtbalk in de lucht, getekend, geklikt en gesleept."""
import pytest

import rig
from TarmacSync import main as TS


def flying(sim, plan=None, **kw):
    """Onderweg van EKCH naar EHAM, ver van huis: na 3 seconden is de vluchtbalk er."""
    s = sim(plan=plan or rig.O.ofp("EKCH", "EHAM", arr_rwy="24", gate="", arr_gate="12"), **kw)
    s.alt_ft = 35000
    s.at(52.30, 4.0, 420.0, 180.0, ground=False).step(5, wait=2)
    return s


def test_bar_shows_route_height_speed_and_distance(sim):
    s = flying(sim)
    t = s.texts("fbar")
    assert s.shown("fbar") and not s.shown("bar")
    assert t[t.index("ROUTE ") + 1] == "EKCH > EHAM"
    assert t[t.index("ALT ") + 1] == "FL350" and t[t.index("GS ") + 1] == "420 kt"
    assert t[t.index("TO GO ") + 1].endswith(" nm")
    assert t[t.index("ARR RWY ") + 1] == "24" and t[t.index("EXIT ") + 1] == "auto" and t[t.index("STAND ") + 1] == "12"
    assert "EKCH" in t and "EHAM" in t


def test_height_below_18000_feet_is_in_feet(sim):
    s = flying(sim)
    s.alt_ft = 12004
    s.step(2, wait=1)
    t = s.texts("fbar")
    assert t[t.index("ALT ") + 1] == "12000 ft"


def test_without_a_plan(sim):
    s = sim()
    s.p.state.plan = None
    s.at(52.30, 4.0, 420.0, 180.0, ground=False).step(5, wait=2)
    assert "No flight plan" in s.texts("fbar")


def test_narrow_bar_drops_fields_and_keeps_the_signs(sim):
    s = flying(sim)
    wide = s.texts("fbar")
    l, t, r, b = s.geo("fbar")
    s.xp.windows[s.wid("fbar")]["geo"] = (l, t, l + 420, b)
    narrow = s.texts("fbar")
    assert "AIRCRAFT " not in narrow and "ALT " not in narrow and "ARR RWY " in narrow and "STAND " in narrow
    assert len(narrow) < len(wide)


@pytest.mark.parametrize("number,name,side,field", [(TS.RUNWAY, "06", "arr", "rwy"), (TS.STAND, "12", "arr", "stand")])
def test_sign_opens_list_choice_is_saved_and_list_closes(sim, number, name, side, field):
    s = flying(sim)
    assert s.press("fbar", number) and s.shown("pick")
    s.choose(name)
    assert s.p.sel[side][field] == name and not s.p.pick and not s.shown("pick")


def test_exit_list(sim):
    s = flying(sim)
    pick = s.press("fbar", TS.EXIT)
    assert pick["title"] == "Exit RWY 24:" and s.rows()[0] == "auto"
    s.choose("auto")
    assert not s.shown("pick") and not s.p.sel["arr"].get("exit")


def test_second_click_closes(sim):
    s = flying(sim)
    s.press("fbar", TS.RUNWAY)
    s.press("fbar", TS.RUNWAY)
    assert not s.p.pick and not s.shown("pick")


@pytest.mark.parametrize("percent", [30, 92])
def test_list_as_opaque_as_the_flight_bar(sim, percent):
    s = flying(sim, cfg={"fbar_opacity": percent, "bar_opacity": 55})
    s.press("fbar", TS.RUNWAY)
    assert round(s.background("fbar")[3] * 100) == percent == round(s.background("pick")[3] * 100)


def test_same_first_place_as_the_taxi_bar(sim):
    s = flying(sim)
    assert s.geo("fbar") == TS.bar_geo_default(rig.SCREEN)


def test_drag_resize_and_remember(sim):
    s = flying(sim)
    l, t, r, b = s.geo("fbar")
    s.drag("fbar", (l + 500, b + 10), (l + 600, b - 40))
    assert s.geo("fbar") == (l + 100, t - 50, r + 100, b - 50)
    l, t, r, b = s.geo("fbar")
    s.drag("fbar", (r - 3, b + 3), (r + 97, b - 27))
    assert s.geo("fbar") == (l, t, r + 100, b - 30)
    s.clock.ahead += 2
    s.step()
    assert s.p.cfg["fbar_geo"] == "%d %d %d %d" % (l, t, r + 100, b - 30)


def test_minimise_and_open(sim):
    s = flying(sim)
    full = s.geo("fbar")
    s.click("fbar", s.button("fbar", "icon"))
    l, t, r, b = s.geo("fbar")
    assert (r - l, t - b) == (TS.BAR_TILE, TS.BAR_TILE) and s.p.cfg["fbar_min"]
    s.click("fbar", (l + 20, t - 20))
    assert s.geo("fbar") == full and not s.p.cfg["fbar_min"]


def test_x_closes_and_settings_bring_it_back(sim):
    s = flying(sim)
    s.click("fbar", s.button("fbar", "close"))
    s.step()
    assert not s.shown("fbar") and s.p.cfg["flight_bar"] is False
    s.p.settings_act("flight_bar", True)
    s.step()
    assert s.shown("fbar")


def test_reset(sim):
    s = flying(sim)
    l, t, _r, b = s.geo("fbar")
    s.drag("fbar", (l + 500, b + 10), (l + 700, b - 100))
    s.p.settings_act("fbar_reset", None)
    assert s.geo("fbar") == TS.bar_geo_default(rig.SCREEN)


def test_touchdown_brings_the_taxi_bar_after_three_seconds(sim):
    s = flying(sim)
    s.at(52.0185, 4.0, 130.0, 180.0).step(1, wait=1)
    assert s.shown("fbar") and not s.shown("bar")            # nog geen 3 seconden
    s.step(3, wait=2)
    assert s.shown("bar") and not s.shown("fbar")


def test_the_aircraft_is_not_at_the_end_while_still_flying(sim):
    """De lijn loopt over de hele vlucht tot de landing: boven het veld, nog in de lucht, ben je er nog niet."""
    s = flying(sim)
    s.alt_ft = 4000
    s.at(55.02, 4.0, 220.0, 60.0, ground=False).step(3, wait=2)        # boven de bestemming van dit plan, downwind
    t = s.texts("fbar")
    assert t[t.index("TO GO ") + 1] != "0.0 nm"


def test_a_bounce_on_landing_does_not_switch_the_bars(sim):
    s = flying(sim)
    for _ in range(3):
        s.at(52.0185, 4.0, 130.0, 180.0).step(1, wait=1)
        assert s.shown("fbar") and not s.shown("bar")
        s.at(52.0180, 4.0, 130.0, 180.0, ground=False).step(1, wait=1)
        assert s.shown("fbar") and not s.shown("bar")

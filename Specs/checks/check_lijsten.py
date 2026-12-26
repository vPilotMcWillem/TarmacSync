# -*- coding: utf-8 -*-
"""Testgroep LIJSTEN: wat er in de keuzelijsten van de balken staat, via de echte klikken op de echte vensters."""
import datetime

import pytest

import rig
from TarmacSync import main as TS


def gate(sim, wind=None, **kw):
    s = sim(**kw)
    if wind:
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%d%H%MZ")
        s.xp.getMETARForAirport = lambda icao: "%s %s %s 10/08 Q1015" % (icao, stamp, wind)
    s.step(3)
    return s


def test_runways_sorted_by_headwind_and_tailwind_greyed(sim):
    s = gate(sim, wind="24012KT")
    pick = s.press("bar", TS.RUNWAY)
    rows = TS.pick_rows(pick)
    assert [r[0] for r in rows] == ["24", "06"]
    assert rows[0][1].startswith("headwind ") and rows[1][1].startswith("tailwind ") and rows[0][1].endswith(" kt")
    s.draw(("pick",))
    assert pick["title"] == "RWY EHAM - wind 240/12:"
    s.choose("06")                                          # met rugwind is nog wel te kiezen
    assert s.p.sel["dep"]["rwy"] == "06"


def test_runway_list_without_wind_makes_nothing_up(sim):
    s = gate(sim)
    s.press("bar", TS.RUNWAY)
    assert not any("wind" in str(r[1]) for r in TS.pick_rows(s.p.pick))


def test_stand_grid_has_title_and_chosen_stand(sim):
    s = gate(sim)
    pick = s.press("bar", TS.STAND)
    assert pick["title"] == "Stand EHAM:" and pick["grid"].columns <= 10
    assert set(s.rows()) == {"C8", "12"} and "Stand EHAM:" in s.texts("pick")


def test_holding_point_list_shows_metres_of_runway_left(sim, monkeypatch):
    two = rig.O.APT.replace("1202 13 21 twoway taxiway_C B\n",
                            "1202 13 2 twoway taxiway_C C\n1204 departure 06,24\n1202 13 21 twoway taxiway_C B\n")
    s = gate(sim, apt=two)
    s.press("bar", len(s.p.bar_taxi["segments"]) - 1)
    s.wait_list()
    assert s.p.pick["title"] == "Holding point RWY 24:"
    rows = TS.pick_rows(s.p.pick)
    assert len(rows) == 1 and rows[0][1].endswith(" m")


def test_taxiway_list_says_instead_of(sim, monkeypatch):
    with_k = rig.O.APT.replace("1202 13 14 twoway taxiway_C A", "1202 13 14 twoway taxiway_C K")
    s = gate(sim, apt=with_k)
    number = next(i for i, g in enumerate(s.p.bar_taxi["segments"]) if g.get("change"))
    name = s.p.bar_taxi["segments"][number]["name"]
    s.press("bar", number)
    s.wait_list()
    assert TS.pick_head(s.p.pick) == "Instead of %s:" % name
    assert s.rows() == ["B"] and "Instead of %s:" % name in s.texts("pick")


def test_no_airport_yet_text_disappears_after_four_seconds(sim):
    s = gate(sim)
    s.p.state.plan = {"origin": "ZZZZ", "destination": "EHAM", "generated": "9"}
    s.p.sel = TS.empty_selection("9")
    s.p.airports["ZZZZ"] = None
    s.p.bar_taxi, s.p.at = {"kind": "departure", "waiting": "x", "icao": "ZZZZ"}, "ZZZZ"
    s.p.bar_hits = [(0, 0, 10, 10, TS.RUNWAY)]
    s.p.choice_open(TS.RUNWAY, "bar")
    assert s.p.pick["state"] == "no" and s.p.pick["text"] == "Reading ZZZZ..."
    s.p.pick["since"] -= TS.PICK_TEXT_S + 0.1
    s.p.pick_tick()
    assert s.p.pick is None


def test_list_stays_on_screen_below_or_above_the_bar(sim):
    s = gate(sim)
    s.press("bar", TS.RUNWAY)
    l, t, r, b = s.geo("pick")
    bar = s.geo("bar")
    assert t <= bar[3] and b >= 0 and l >= 0 and r <= 2560          # balk bovenaan: lijst eronder
    s.press("bar", TS.RUNWAY)
    wl, wt, wr, wb = s.geo("bar")
    s.drag("bar", (wl + 400, wb + 8), (wl + 400, wb + 8 - wb + 20))
    s.press("bar", TS.RUNWAY)
    l, t, r, b = s.geo("pick")
    assert b >= s.geo("bar")[1] and t <= 1440                       # balk onderaan: lijst erboven


def test_row_under_the_mouse_is_what_you_choose(sim):
    s = gate(sim)
    s.press("bar", TS.RUNWAY)
    names = s.rows()
    s.choose(names[-1])
    assert s.p.sel["dep"]["rwy"] == names[-1]


# -- bestaande testen van de bron: die vinden hun hulpbestand alleen via het zoekpad van conftest.py
import test_choices as C                                          # noqa: E402


def test_runways_with_tailwind_are_greyed_out():
    C.test_runways_with_tailwind_are_greyed_out()


def test_only_stands_that_suit_the_aircraft(kind, names):
    C.test_only_stands_that_suit_the_aircraft(kind, names)


test_only_stands_that_suit_the_aircraft.pytestmark = C.test_only_stands_that_suit_the_aircraft.pytestmark


def test_the_list_holds_the_suited_stands_and_the_chosen_one(tmp_path, monkeypatch):
    C.test_the_list_holds_the_suited_stands_and_the_chosen_one(tmp_path, monkeypatch)


def test_never_an_empty_list_when_nothing_suits():
    C.test_never_an_empty_list_when_nothing_suits()


def test_a_cessna_is_never_sent_to_an_airline_gate():
    C.test_a_cessna_is_never_sent_to_an_airline_gate()


def test_another_gate_at_the_departure_is_the_planned_one_from_then_on(tmp_path, monkeypatch):
    C.test_another_gate_at_the_departure_is_the_planned_one_from_then_on(tmp_path, monkeypatch)

# -*- coding: utf-8 -*-
"""Testgroep INSTELLINGEN: het echte instellingenvenster van TarmacSync, met echte klikken."""
import pytest

import test_glui as G
from TarmacSync import main as TS


@pytest.fixture
def r(tmp_path, monkeypatch):
    G.settings_ui._draft.clear()
    yield G.Rig(tmp_path, monkeypatch)
    G.settings_ui._draft.clear()
    G.units.use("metric")


def test_window_size_and_opening_from_the_menu(r):
    assert r.win.size == (560, 620)
    r.p.close_settings()
    r.p.menu_cb(None, 4)
    assert r.p.set_win is not None


@pytest.mark.parametrize("box,key", [("##sim_bar", "sim_bar"), ("##flight_bar", "flight_bar"), ("##callouts", "callouts")])
def test_switches_are_saved(r, box, key):
    assert r.p.cfg[key] is True
    r.click(box)
    assert r.p.cfg[key] is False and "%s 0" % key in r.prf()
    r.p.load_cfg()
    assert r.p.cfg[key] is False


@pytest.mark.parametrize("name,low,high", [("bar_opacity", 10, 100), ("fbar_opacity", 10, 100),
                                           ("bar_font", 50, 200), ("fbar_font", 50, 200)])
def test_sliders_go_from_low_to_high(r, name, low, high):
    ident = "##" + name
    x, y = r.centre(ident)
    box = r.win.ui.hits[ident].rect
    for end, want in ((box[0] - 400, low), (box[2] + 400, high)):
        r.now[0] += 1.0
        r.mouse(r.x.MouseDown, x, y)
        r.draw()
        r.mouse(r.x.MouseDrag, end, y)
        r.draw()
        r.mouse(r.x.MouseUp, end, y)
        r.draw()
        assert r.p.cfg[name] == want and "%s %d" % (name, want) in r.prf()


def test_units_list(r):
    r.click("##units")
    r.row("Imperial##units")
    assert r.p.cfg["units"] == "imperial" and "units imperial" in r.prf()


def test_without_tarmacpilot_it_says_not_installed(r):
    assert "not installed" in r.win.ui.canvas.texts and "##tarmacpilot" not in r.win.ui.hits


def test_with_tarmacpilot_the_switch_works(tmp_path, monkeypatch):
    G.settings_ui._draft.clear()
    there = tmp_path / "PI_TarmacPilot.py"
    there.write_text("")
    r = G.Rig(tmp_path, monkeypatch)
    monkeypatch.setattr(TS, "TP_PLUGIN", str(there))
    r.p.cfg["tarmacpilot"] = True
    r.draw(1.0)
    r.click("##tarmacpilot")
    assert r.p.cfg["tarmacpilot"] is False and "tarmacpilot 0" in r.prf()


def test_no_runway_or_stand_choice_in_the_settings(r):
    assert not [h for h in r.win.ui.hits if h.startswith(("##dep.", "##arr."))]


def test_fetch_button_and_pilot_id_field(r, monkeypatch):
    got = []
    monkeypatch.setattr(r.p, "start_fetch", lambda: got.append(1))
    r.click("Fetch##fetch")
    r.click("##simbrief_id")
    r.type("4812345")
    r.key(r.x.VK_RETURN)
    assert r.p.cfg["simbrief_id"] == "4812345" and len(got) == 2


def test_close_button_closes_in_the_loop(r, monkeypatch):
    r.click("Close")
    assert r.p.set_closing and r.p.set_win is not None
    r.p.refs = {k: None for k in ("lat", "lon", "elev", "gs", "hdg", "ias", "vs", "gnd", "local")}
    r.p.loop(0.5, 0.5, 1, None)
    assert r.p.set_win is None

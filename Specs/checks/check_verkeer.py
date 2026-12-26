# -*- coding: utf-8 -*-
"""Testgroep VERKEER: de schakelaar Real traffic en de pilot-nummers, via het echte instellingenvenster."""
import test_glui as G


def rig(tmp_path, monkeypatch):
    G.settings_ui._draft.clear()
    return G.Rig(tmp_path, monkeypatch)


def test_switch_and_ids_in_the_settings_window(tmp_path, monkeypatch):
    r = rig(tmp_path, monkeypatch)
    assert r.p.cfg["real_traffic"] is True and "##vatsim_id" in r.win.ui.hits and "##ivao_id" in r.win.ui.hits
    r.click("##real_traffic")
    assert r.p.cfg["real_traffic"] is False and "real_traffic 0" in r.prf()
    assert "##vatsim_id" not in r.win.ui.hits and "off: airport data only" in r.win.ui.canvas.texts


def test_only_digits_in_a_pilot_id(tmp_path, monkeypatch):
    r = rig(tmp_path, monkeypatch)
    r.click("##vatsim_id")
    r.type("12ab34567")
    r.key(r.x.VK_RETURN)
    assert r.p.cfg["vatsim_id"] == "1234567" and "vatsim_id 1234567" in r.prf()

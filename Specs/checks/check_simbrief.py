# -*- coding: utf-8 -*-
"""Testgroep SIMBRIEF: het vluchtplan ophalen en lezen door de echte plugin (zonder internet)."""
import io
import os
import time

import pytest

from TarmacSync import main as TS

OFP = ("<OFP><params><time_generated>%s</time_generated></params><origin><icao_code>EHAM</icao_code><pos_lat>52</pos_lat>"
       "<pos_long>4</pos_long><plan_rwy>24</plan_rwy></origin><destination><icao_code>EKCH</icao_code><pos_lat>55</pos_lat>"
       "<pos_long>12</pos_long><plan_rwy>22L</plan_rwy></destination><general><dx_rmk>DEPGATE: C8; ARRIVAL_STAND=B4;</dx_rmk>"
       "</general></OFP>")


class Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def web(monkeypatch, *answers):
    """SimBrief geeft deze antwoorden na elkaar; geeft de lijst van gevraagde adressen terug."""
    asked, todo = [], list(answers)

    def urlopen(req, timeout=None):
        asked.append((req.full_url, req.get_header("User-agent"), timeout))
        got = todo.pop(0)
        if isinstance(got, Exception):
            raise got
        return Answer(got)
    monkeypatch.setattr(TS.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(TS, "RETRY_S", 0.0)
    return asked


def plugin(sim, pid="123456"):
    s = sim()
    s.p.state.plan = None
    s.p.cfg["simbrief_id"] = pid
    return s


def test_download_is_saved_and_used(sim, monkeypatch):
    s = plugin(sim)
    asked = web(monkeypatch, (OFP % 1).encode())
    s.p.fetch()
    assert asked == [("https://www.simbrief.com/api/xml.fetcher.php?userid=123456", "TarmacSync/" + TS.VERSION, 20)]
    assert os.path.isfile(s.p.own_file()) and s.p.state.plan["destination"] == "EKCH"
    assert s.p.state.status == "plan EHAM-EKCH" and not s.p.fetching


def test_broken_download_is_tried_once_more_then_the_disk_counts(sim, monkeypatch):
    s = plugin(sim)
    asked = web(monkeypatch, OSError("weg"), OSError("weg"))
    s.p.fetch()
    assert len(asked) == 2 and s.p.state.status.startswith("SimBrief download failed")


def test_simbrief_error_message_is_shown(sim, monkeypatch):
    s = plugin(sim)
    web(monkeypatch, b"<OFP><fetch><status>Error: Unknown UserID</status></fetch></OFP>")
    s.p.fetch()
    assert s.p.state.status == "SimBrief: Error: Unknown UserID"


def test_without_a_pilot_id_nothing_is_asked(sim, monkeypatch):
    s = plugin(sim, pid="")
    asked = web(monkeypatch)
    s.p.fetch()
    assert asked == [] and s.p.state.status.startswith("no SimBrief Pilot ID")


def test_newest_file_in_fms_plans_counts(sim):
    s = plugin(sim)
    folder = os.path.join(s.p.root, "Output", "FMS plans")
    os.makedirs(folder, exist_ok=True)
    for name, stamp, age in (("oud.xml", 1, 500), ("nieuw.xml", 2, 10)):
        path = os.path.join(folder, name)
        with open(path, "w") as f:
            f.write(OFP % stamp)
        os.utime(path, (time.time() - age,) * 2)
    assert s.p.load_newest_plan() and s.p.state.plan["generated"] == "2"
    s.p.cfg["simbrief_id"] = ""
    assert not s.p.load_newest_plan() and s.p.state.plan is None


def test_runway_stand_and_gates_from_the_plan(sim, monkeypatch):
    s = plugin(sim)
    web(monkeypatch, (OFP % 5).encode())
    s.p.fetch()
    s.step(3)
    assert s.p.sel["dep"]["rwy"] == "24" and s.p.sel["dep"]["gate"] == "C8"
    t = s.texts("bar")
    assert "C8" in t and "RWY 24" in t


@pytest.mark.parametrize("on_stand,wait,again", [(True, 100, False), (True, 130, True), (False, 130, False), (False, 610, True)])
def test_fetched_again_on_the_ground(sim, monkeypatch, on_stand, wait, again):
    s = sim()
    s.step(2)
    got = []
    monkeypatch.setattr(s.p, "start_fetch", lambda: got.append(1))
    monkeypatch.setattr(s.p, "stand_check", lambda live: setattr(s.p, "on_stand", on_stand))
    s.p.on_stand, s.p.last_fetch = on_stand, s.clock.time()
    s.clock.ahead += wait
    s.p.loop(1.0, 1.0, 1, None)
    assert bool(got) is again


def test_plan_read_again_on_airport_and_aircraft_load(sim, monkeypatch):
    s = sim()
    got = []
    monkeypatch.setattr(s.p, "start_fetch", lambda: got.append(1))
    s.xp.MSG_AIRPORT_LOADED, s.xp.MSG_PLANE_LOADED = 104, 102
    s.p.XPluginReceiveMessage(0, 104, 0)
    s.p.XPluginReceiveMessage(0, 102, 0)
    s.p.XPluginReceiveMessage(0, 102, 3)
    assert len(got) == 2
    s.p.last_fetch = s.clock.time()
    s.p.XPluginReceiveMessage(0, 104, 0)
    assert len(got) == 2

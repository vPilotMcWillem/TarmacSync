# -*- coding: utf-8 -*-
"""Testgroep WEBPAGINA'S: de echte webserver van de plugin (XPluginEnable) op deze computer."""
import json
import urllib.error
import urllib.request

import pytest

import rig
from TarmacSync import main as TS


@pytest.fixture
def web(sim):
    s = sim()
    s.xp.registerFlightLoopCallback = lambda *a: None
    s.xp.unregisterFlightLoopCallback = lambda *a: None
    s.p.cfg["port"], s.p.cfg["host"] = "0", ""
    s.step(3)
    s.p.load_newest_plan = lambda: True
    s.p.start_fetch = lambda: None
    s.p.XPluginEnable()
    s.url = "http://127.0.0.1:%d" % s.p.server.server_port
    s.get = lambda path: urllib.request.urlopen(s.url + path, timeout=5)
    yield s
    s.p.XPluginDisable()


@pytest.mark.parametrize("path,title", [("/bar", "bar"), ("/taxi", "taxi bar"), ("/route", "taxi bar"), ("/flight", "flight bar"), ("/", "OBS")])
def test_pages(web, path, title):
    got = web.get(path)
    assert got.status == 200 and got.headers["Cache-Control"] == "no-store" and title in got.read().decode()


def test_state_has_the_plan_and_the_route(web):
    got = json.loads(web.get("/state.json").read())
    assert got["plan"]["origin"] == "EHAM" and got["show"] == "taxi" and got["taxi"]["total_m"] > 1000


def test_old_route_is_not_given(web):
    web.p.state.taxi = dict(web.p.state.taxi, t=web.p.state.taxi["t"] - 6)
    assert json.loads(web.get("/state.json").read())["taxi"] is None


def test_stand_for_the_simbrief_script(web):
    got = json.loads(web.get("/stand.json?icao=eham&type=B738&airline=KLM").read())
    assert got["icao"] == "EHAM" and got["stand"] in ("C8", "12")


@pytest.mark.parametrize("path", ["/main.py", "/../main.py", "/..%2fmain.py", "/nietbestaand.html"])
def test_only_the_web_files(web, path):
    with pytest.raises(urllib.error.HTTPError) as fault:
        web.get(path)
    assert fault.value.code == 404


def test_only_this_computer_unless_set(web):
    assert web.p.server.server_address[0] == "127.0.0.1" and web.p.host() == "127.0.0.1" and TS.PORT == 8737


def test_map_only_while_asked(web):
    assert json.loads(web.get("/map.json").read()) == {"key": None}
    for _ in range(20):
        web.step()
        got = json.loads(web.get("/map.json").read())
        if got["key"] is not None:
            break
    assert got["ground"]["icao"] == "EHAM" and got["opacity"] == 92

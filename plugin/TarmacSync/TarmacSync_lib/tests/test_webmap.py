# -*- coding: utf-8 -*-
"""The map on the /bar page (/map.json): the data of the map in X-Plane, through the real plugin."""
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Tuple

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import test_airmap as M                                             # noqa: E402
from TarmacSync import main as TS                                   # noqa: E402
from TarmacSync.TarmacSync_lib import webmap                        # noqa: E402

LIVE: Dict[str, Any] = {"lat": 52.0105, "lon": 3.998, "hdg": 90, "on_ground": True, "gs_kt": 0}


def rig(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Tuple[Any, Any]:
    p, x, _frame, _click = M.rig(tmp_path, monkeypatch)
    p.state.live, p.state.taxi = dict(LIVE), dict(p.bar_taxi, t=time.time())
    return p, x


def ask(p: Any, have: str = "", route: str = "") -> Dict[str, Any]:
    return dict(json.loads(p.state.map.answer(p.state.live, have, route)))


def ready(p: Any) -> Dict[str, Any]:
    """Ask as the page does until the map is there."""
    for _ in range(200):
        ask(p)
        p.web_map_next = 0.0
        p.web_map_tick(p.state.live)
        got = ask(p)
        if got["key"] is not None:
            return got
        time.sleep(0.02)
    raise AssertionError("no map")


def test_no_work_without_a_request(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    p, _x = rig(tmp_path, monkeypatch)
    monkeypatch.setattr(p, "airport_map", lambda icao: pytest.fail("work without a request"))
    p.web_map_tick(p.state.live)
    assert p.state.map.snap is None


def test_the_map_comes_without_a_window_in_x_plane(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    p, _x = rig(tmp_path, monkeypatch)
    p.bar_taxi = None                                               # the bar in X-Plane switched off
    got = ready(p)
    assert p.map_win is None and got["ground"]["icao"] == "TEST"
    assert got["ground"]["fine"][0] and got["ground"]["runways"] and len(got["ground"]["stands"]) == 2
    assert got["live"]["hdg"] == 90 and "route" in got


def test_without_an_airport_or_in_the_air_there_is_no_map(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    p, _x = rig(tmp_path, monkeypatch)
    ready(p)
    p.state.show, p.web_map_next = "flight", 0.0
    p.web_map_tick(p.state.live)
    assert ask(p) == {"key": None}
    p.state.show, p.web_map_next = "taxi", 0.0
    p.state.taxi = dict(p.state.taxi, icao="NONE")
    p.web_map_tick(p.state.live)
    assert ask(p) == {"key": None}


def test_the_keys_change_only_with_another_airport_or_route(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    p, _x = rig(tmp_path, monkeypatch)
    first = ready(p)
    have, route = str(first["key"]), str(first["route_key"])

    def again() -> Dict[str, Any]:
        p.web_map_next = 0.0
        p.web_map_tick(p.state.live)
        return ask(p, have, route)
    p.state.live = dict(LIVE, lat=52.011)
    got = again()
    assert "ground" not in got and "route" not in got
    assert (str(got["key"]), str(got["route_key"])) == (have, route) and got["live"]["y"] != first["live"]["y"]
    p.state.taxi = dict(p.state.taxi, segments=[{"name": "A3", "from_m": 0, "to_m": 900}])
    got = again()
    assert "route" in got and "ground" not in got and str(got["key"]) == have and str(got["route_key"]) != route
    p.maps = {"TEST": dict(p.maps["TEST"])}                         # the airport read anew
    got = again()
    assert "ground" in got and "route" in got and str(got["key"]) != have


def test_a_fault_in_the_map_leaves_the_bar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    p, x = rig(tmp_path, monkeypatch)
    ready(p)
    p.state.map.ground = (None, 0, "")

    def broken(*a: Any) -> None:
        raise ValueError("broken map")
    monkeypatch.setattr(webmap, "ground", broken)
    server = ThreadingHTTPServer(("127.0.0.1", 0), type("H", (TS.Handler,), {"state": p.state}))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = "http://127.0.0.1:%d" % server.server_port
        with pytest.raises(urllib.error.HTTPError) as fault:
            urllib.request.urlopen(url + "/map.json", timeout=5)
        assert fault.value.code == 500
        assert "taxi" in json.loads(urllib.request.urlopen(url + "/state.json", timeout=5).read())
    finally:
        server.shutdown()
        server.server_close()
    done = []                                                       # and in the flight loop
    for name in ("follow_phase", "bar_tick", "fbar_tick", "map_tick"):
        monkeypatch.setattr(p, name, lambda *a: None)
    monkeypatch.setattr(p, "web_map_tick", broken)
    monkeypatch.setattr(p, "pick_tick", lambda: done.append(1))
    x.getDatad = x.getDataf = x.getDatai = lambda ref: 0.0
    p.refs = {k: k for k in ("lat", "lon", "elev", "gs", "ias", "hdg", "vs", "gnd", "track")}
    p.set_closing, p.set_wanted, p.set_win, p.label_dirty, p.last_fetch = False, False, None, False, time.time()
    p.loop(0, 0, 0, None)
    assert done and p.state.map.snap is None

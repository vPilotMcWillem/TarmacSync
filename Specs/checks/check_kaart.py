# -*- coding: utf-8 -*-
"""Testgroep KAART: de kaart onder de taxibalk, via klikken op het vliegtuigje en op het kaartvenster zelf."""
import datetime

import rig
from TarmacSync import main as TS
from TarmacSync.TarmacSync_lib import airmap


def opened(sim, **kw):
    s = sim(**kw)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%d%H%MZ")
    s.xp.getMETARForAirport = lambda icao: "%s %s 23015KT 10/08 Q1015" % (icao, stamp)
    s.xp.findDataRef = lambda name: name
    s.step(3)
    s.click("bar", s.hit_pos("bar", TS.PLANE))
    s.step(3)
    return s


def mclick(s, x, y):
    wid = s.wid("map")
    for status in (s.xp.MouseDown, s.xp.MouseUp):
        s.xp.windows[wid]["click"](wid, int(x), int(y), status, None)


def test_click_on_the_aircraft_opens_and_closes(sim):
    s = opened(sim)
    assert s.p.map_win is not None and s.p.map_win.data["icao"] == "EHAM" and s.p.cfg["map_open"]
    bar, m = s.geo("bar"), s.geo("map")
    assert (m[0], m[2], m[1]) == (bar[0], bar[2], bar[3])                 # even breed, er direct onder
    s.click("bar", s.hit_pos("bar", TS.PLANE))
    s.step()
    assert s.p.map_win is None and not s.p.cfg["map_open"]


def test_zoom_with_buttons_and_wheel_is_remembered(sim):
    s = opened(sim)
    m, wid = s.p.map_win, s.wid("map")
    l, t, r, b = s.geo("map")
    first = m.half
    mclick(s, r - 50, t - 10)                                           # [+]
    assert m.half < first
    mclick(s, r - 15, t - 10)                                           # [-]
    assert abs(m.half - first) < 1e-6
    s.xp.windows[wid]["wheel"](wid, 0, 0, 0, 3, None)
    assert m.half < first
    s.click("bar", s.hit_pos("bar", TS.PLANE))
    s.step()
    assert s.p.cfg["map_zoom"] == int(m.half) and "map_zoom %d" % int(m.half) in open(s.p.prf_path("TarmacSync.prf")).read()


def test_drag_moves_and_click_centres_again(sim):
    s = opened(sim)
    m, wid = s.p.map_win, s.wid("map")
    m.now = (1.0, 0.0)
    l, t, r, b = s.geo("map")
    x, y = l + 100, b + 100
    for status, dx in ((s.xp.MouseDown, 0), (s.xp.MouseDrag, 40), (s.xp.MouseUp, 40)):
        s.xp.windows[wid]["click"](wid, x + dx, y, status, None)
    assert m.moved != (0.0, 0.0)
    mclick(s, x, y)
    assert m.moved == (0.0, 0.0)


def test_map_is_as_opaque_as_the_bar(sim):
    s = opened(sim, cfg={"bar_opacity": 40})
    assert s.p.map_win.opacity() == 40


def test_weather_of_the_airport_on_the_map(sim):
    s = opened(sim)
    assert s.p.map_win.weather[0] == "QNH 1015  TEMP 10  WIND 230/15"


def test_minimise_closes_and_reopening_the_bar_keeps_the_map_closed(sim):
    s = opened(sim)
    s.click("bar", s.button("bar", "icon"))
    s.step()
    assert s.p.map_win is None
    l, t, r, b = s.geo("bar")
    s.click("bar", (l + 20, t - 20))
    s.step()
    assert s.p.map_win is None and s.p.bar_shown


def test_no_map_in_the_air(sim):
    s = opened(sim)
    s.at(52.3, 4.0, 300.0, 180.0, ground=False).step(5, wait=2)
    assert s.p.map_win is None


def test_room_below_or_above():
    assert airmap.window_geo((500, 1400, 1500, 1300), rig.SCREEN) == (500, 1300, 1500, 800)
    assert airmap.window_geo((500, 120, 1500, 20), rig.SCREEN) == (500, 620, 1500, 120)


def test_zoom_stays_between_20_m_and_12000_m(sim):
    s = opened(sim)
    m, wid = s.p.map_win, s.wid("map")
    for _ in range(80):
        m.wheel(wid, 0, 0, 0, 1, None)
    assert m.half == airmap.MIN_M == 20.0
    for _ in range(80):
        m.wheel(wid, 0, 0, 0, -1, None)
    assert m.half == airmap.MAX_M == 12000.0

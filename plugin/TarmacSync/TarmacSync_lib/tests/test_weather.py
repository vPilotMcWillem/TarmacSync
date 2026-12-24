# -*- coding: utf-8 -*-
"""The weather under the map and the two unit systems."""
import datetime
import glob
import os
import re
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))

from TarmacSync.TarmacSync_lib import airmap, letters, units, weather       # noqa: E402

NOW = datetime.datetime(2026, 12, 23, 17, 20, tzinfo=datetime.timezone.utc)


@pytest.fixture(autouse=True)
def metric():
    units.use("metric")
    yield
    units.use("metric")


def line(metar):
    found = weather.texts(weather.parse(metar))
    return found[0] if found else ""


@pytest.mark.parametrize("metar,shown", [
    ("EHAM 231655Z 23015KT 9999 FEW010 10/08 Q1015 NOSIG", "QNH 1015  TEMP 10  WIND 230/15"),
    ("EHAM 231655Z AUTO 15019G30KT 120V180 M05/M09 Q0998", "QNH 998  TEMP -5  WIND 150/19G30"),
    ("METAR COR EHAM 231655Z VRB03KT 240V300 M00/M01 A3026", "QNH 1024  TEMP 0  WIND VRB/3"),
    ("EHAM 231655Z 00000KT CAVOK 12/// Q1015=", "QNH 1015  TEMP 12  WIND CALM"),
    ("EHAM 231655Z 14005MPS 01/00 Q1015", "QNH 1015  TEMP 1  WIND 140/10"),
    ("EHAM 231655Z 14020KMH Q1015", "QNH 1015  WIND 140/11"),
    ("EHAM 231655Z /////KT ///// Q//// RMK 23015KT 10/08 Q1015", ""),
    ("EHAM 231655Z 14005KT TEMPO 27030KT BECMG Q0990", "WIND 140/5"),
])
def test_report(metar, shown):
    assert line(metar) == shown


def test_imperial_units():
    units.use("imperial")
    assert line("EHAM 231655Z 23015KT 10/08 Q1015") == "QNH 29.97  TEMP 50  WIND 230/15"
    assert line("KJFK 231651Z 23015KT M05/M09 A3026") == "QNH 30.26  TEMP 23  WIND 230/15"
    assert units.distance(430) == "1410 ft" and units.distance(1609.4) == "1.0 mi" and units.runway_left(1000) == "3280 ft"
    assert units.extra("+170 m") == "+560 ft" and units.extra("-2.0 km") == "-1.2 mi" and units.extra("same length") == "same length"
    units.use("metric")
    assert units.distance(434) == "430 m" and units.distance(1240) == "1.2 km" and units.extra("+170 m") == "+170 m"
    assert units.use("nonsense") == "metric"


def test_older_than_two_hours_is_not_used(tmp_path):
    assert weather.fresh("EHAM 231655Z", NOW) and not weather.fresh("EHAM 231500Z", NOW)
    assert weather.fresh("EHAM 302330Z", datetime.datetime(2026, 12, 1, 0, 30, tzinfo=datetime.timezone.utc))
    assert not weather.fresh("EHAM", NOW) and not weather.fresh("", NOW)
    folder = tmp_path / "Output" / "real weather"
    folder.mkdir(parents=True)
    (folder / "metar-2026-12-23-16.15.txt").write_text("2026/12/23 16:00\nEHAM 231555Z 20010KT Q1010\n")
    (folder / "metar-2026-12-23-17.15.txt").write_text("2026/12/23 17:00\nEHAM 231655Z 23015KT Q1015\n")
    assert weather.from_files(str(tmp_path), "EHAM", NOW) == "EHAM 231655Z 23015KT Q1015"
    assert weather.from_files(str(tmp_path), "EKCH", NOW) == ""


def test_the_real_weather_files_of_this_computer():
    files = sorted(glob.glob(os.path.join(glob.escape(os.path.expanduser("~")), "X-Plane 12", "Output", "real weather", "metar-*.txt")))
    if not files:
        pytest.skip("no X-Plane real weather here")
    with open(files[-1], encoding="utf-8", errors="replace") as f:
        reports = [row for row in f if re.match(r"^[A-Z0-9]{4} \d{6}Z ", row)]
    found = [weather.parse(row) for row in reports]
    assert len(reports) > 100 and sum("wind" in f for f in found) > 0.8 * len(found)
    for items in found:
        for text in weather.texts(items):
            assert re.match(r"^WIND |^\S*$|^\d|^-|^TEMP|^QNH", text)


class GL:
    GL_LINES = 1


def test_footer_never_over_the_scale_and_laid_out_only_on_change(monkeypatch):
    win = airmap.MapWindow.__new__(airmap.MapWindow)
    win.half, win.foot = 351.0, (None, None)
    win.weather = weather.texts(weather.parse("EHAM 231655Z 23015KT 10/08 Q1015"))
    drawn, real = [], letters.lines
    monkeypatch.setattr(airmap.letters, "lines", lambda text, x, y, h: drawn.append((text, x)) or real(text, x, y, h))
    high = airmap.LETTER_PX
    for right, shown in ((600, win.weather[0]), (300, "1015  10  WIND 230/15"), (185, "WIND 230/15"), (90, None)):
        del drawn[:]
        win.footer(0, right, 0, 1.0, high)
        texts = [t for t, _x in drawn]
        assert texts == (["351 m", shown] if shown else ["351 m"])
        assert not shown or 10 + letters.width(shown, high) < drawn[0][1]
        win.footer(0, right, 0, 1.0, high)
        assert len(drawn) == len(texts)                                 # the second frame lays out nothing


class FlightImgui:
    def __init__(self, w):
        self.w, self.texts, self.at = w, [], (0, 0)

    def get_window_size(self):
        return self.w, 118.0

    def get_window_position(self):
        return 0.0, 0.0

    def get_window_draw_list(self):
        return self

    def set_cursor_screen_pos(self, at):
        self.at = at

    def text_colored(self, s, *c):
        self.texts.append((s, self.at[0]))

    def calc_text_size(self, s):
        return 7.0 * len(s), 13.0

    def __getattr__(self, name):
        return lambda *a: 0


def test_no_weather_on_the_flight_bar_itself():
    from TarmacSync import main as TS
    data = {"origin": "EHAM", "destination": "EKCH", "fields": [], "frac": 0.5}
    im = FlightImgui(960)
    hits = TS.draw_flight_bar(im, dict(data, weather=("EKCH QNH 1011  TEMP 5  WIND 210/9",)), 92, 100)
    assert not any("QNH" in t or "WIND" in t for t, _ in im.texts)
    x = dict(im.texts)
    assert x["EHAM"] < (hits[0][0] + hits[0][2]) / 2.0 < x["EKCH"]                # origin, aircraft, destination


def test_the_map_really_gets_the_weather_of_its_airport(tmp_path, monkeypatch):
    from TarmacSync import main as TS
    import types
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%d%H%MZ")
    p = TS.PythonInterface()
    p.cfg.update(map_open=True, bar_min=False)
    p.bar_shown, p.bar_taxi = True, {"icao": "EHAM", "route_id": "x", "segments": []}
    p.map_win = types.SimpleNamespace(place=lambda geo: None, show=lambda *a: None, weather=())
    p.map_geo, p.airport_map, p.map_route = lambda p="bar": None, lambda icao: "loading", lambda t: None
    monkeypatch.setattr(TS, "xp", types.SimpleNamespace(getMETARForAirport=lambda icao: "%s %s 14005KT 10/08 Q1015" % (icao, stamp)))
    p.map_tick()
    assert p.map_win.weather[0] == "QNH 1015  TEMP 10  WIND 140/5"
    # X-Plane still has yesterday's report: its newest file is used, never the old values
    p.weather, sent = {}, []
    p.root = str(tmp_path)
    p.own.backend.send = lambda job, got: (sent.append(job["do"]), got({"answer": "EHAM %s 23016KT 10/08 Q1015" % stamp}))
    monkeypatch.setattr(TS, "xp", types.SimpleNamespace(getMETARForAirport=lambda icao: "EHAM 010000Z 99099KT M40/M50 Q0900"))
    monkeypatch.setattr(TS.weather, "fresh", lambda m, now=None: "010000Z" not in m)
    p.map_tick()
    p.map_tick()
    assert sent == ["metar"] and p.map_win.weather[0].endswith("WIND 230/16")

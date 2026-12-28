# -*- coding: utf-8 -*-
"""From the holding point of the departure runway on: the flight bar instead of the taxi bar, and /bar follows."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import test_ownroute as O                                          # noqa: E402
import test_traffic as W                                           # noqa: E402
from TarmacSync import main as TS                                  # noqa: E402
from TarmacSync.TarmacSync_lib import aptdata, standalone         # noqa: E402

# runway 24 of the test field: threshold 52.02, take-off to the south along longitude 4.0 (0.001 degrees = 68.6 m)
RWY = standalone.Runway((52.02, 4.0), (52.0, 4.0), 22.5)
HOLD_M = 68.6
at = O.at


def see(was, live, reached=False, flown=False, hold=HOLD_M):
    return standalone.lined_up(was, live, flown, RWY, hold, reached)


def test_the_other_end_of_the_runway_is_the_reciprocal_name():
    apt = {"runways": [{"name": n, "lat": i, "lon": 0.0, "width": 60.0} for i, n in enumerate(("18L", "36R", "06", "24"))]}
    assert standalone.departure_runway(apt, "18L") == ((0, 0.0), (1, 0.0), 30.0)
    assert standalone.departure_runway(apt, "24").other == (2, 0.0)
    assert standalone.departure_runway(apt, "18R") is None and standalone.departure_runway(apt, "") is None
    assert aptdata.parse([line.split() for line in O.APT.splitlines() if line])["runways"][0]["width"] == 45.0


def test_waiting_at_the_holding_point_is_taxi_and_past_it_is_flight():
    wait = at(52.0195, 3.9990, hdg=90.0)
    assert not see(False, wait, reached=True)
    assert see(False, at(52.0195, 3.9993, hdg=90.0), reached=True)             # 48 m: past the holding point
    assert not see(False, at(52.0195, 3.9993, hdg=90.0))                       # not reached: only the runway counts
    assert see(False, at(52.0195, 4.0, hdg=90.0), reached=True)


def test_crossing_is_taxi_and_lined_up_without_our_route_is_flight():
    assert not see(False, at(52.01, 4.0, 10.0, hdg=90.0))                      # crossing it
    assert not see(False, at(52.01, 4.0, 10.0, hdg=0.0))                       # backtracking
    assert not see(False, at(52.01, 3.9990, 10.0, hdg=180.0))                  # the taxiway beside it
    assert not see(False, at(52.03, 4.0, hdg=180.0))                           # beyond the end
    assert see(False, at(52.0199, 4.0001, hdg=195.0))


def test_back_off_the_runway_behind_the_holding_point_is_taxi_again():
    assert see(True, at(52.01, 4.0, 20.0, hdg=250.0))                          # vacating
    assert see(True, at(52.01, 3.9990, 10.0, hdg=270.0))                       # at the holding distance: no flicker
    assert not see(True, at(52.01, 3.9988, 10.0, hdg=270.0))


def test_take_off_and_landing():
    air = at(52.01, 4.0, 150.0, hdg=180.0, ground=False)
    assert see(True, air, flown=True) and not see(False, air, flown=True)
    assert see(True, at(52.005, 4.0, 140.0, hdg=180.0), flown=True)            # a bounce
    assert not see(False, at(52.01, 4.0, 130.0, hdg=180.0), flown=True)        # touchdown: the taxi bar


def drive(p, live):
    for _ in range(3):
        p.state.live = live
        p.follow_phase(live)
        p.bar_next = 0.0
        p.bar_tick(live)
        p.own.wait()
    return p.state.show, p.bar_taxi is not None


def field(tmp_path, monkeypatch):
    p = W.bar_plugin(tmp_path, monkeypatch)
    O.taxi(p, O.GATE)
    drive(p, O.GATE)
    net, (x, y) = p.own.plan["net"], p.own.plan["points"][-1][:2]
    return p, (net.lat0 + y / net.ky, net.lon0 + x / net.kx)


def test_a_departure_with_our_own_route(tmp_path, monkeypatch):
    p, (lat, lon) = field(tmp_path, monkeypatch)
    assert drive(p, at(lat, lon, hdg=90.0)) == ("taxi", True)                  # waiting at the holding point
    assert p.own.key in p.own.done and p.state.snapshot()["show"] == "taxi"
    assert drive(p, at(lat, lon + 0.0002, 5.0, hdg=90.0)) == ("flight", False)
    assert p.state.snapshot()["show"] == "flight"
    assert drive(p, at(52.0199, 4.0, hdg=180.0)) == ("flight", False)
    assert drive(p, at(52.01, 3.9980, 10.0, hdg=0.0)) == ("taxi", True)        # rejected take-off, off the runway


def test_tarmacpilot_leads_and_flight_bar_switched_off(tmp_path, monkeypatch):
    p = W.bar_plugin(tmp_path, monkeypatch)
    O.taxi(p, O.GATE)
    lead = {"kind": "departure", "icao": "EHAM", "total_m": 900.0, "progress_m": 800.0, "segments": [], "t": 0.0}
    monkeypatch.setattr(TS, "read_taxi", lambda root: dict(lead))
    p.cfg["tarmacpilot"] = True
    p.own.reset()
    assert drive(p, at(52.01, 4.0, 10.0, hdg=90.0)) == ("taxi", True)          # crossing its own runway
    p.cfg["flight_bar"] = False
    assert drive(p, at(52.0199, 4.0, hdg=180.0)) == ("flight", True)           # no flight bar: the taxi bar stays
    p.cfg["flight_bar"] = True
    assert drive(p, at(52.0199, 4.0, hdg=180.0)) == ("flight", False)


def test_an_error_leaves_the_bars_as_they_were_before(tmp_path, monkeypatch):
    p = W.bar_plugin(tmp_path, monkeypatch)
    monkeypatch.setattr(p, "line_up", lambda live: 1 / 0)
    assert drive(p, O.GATE) == ("taxi", True)


def test_one_address_for_both_bars():
    assert TS.Handler.PAGES["/bar"] == "bar.html"
    assert {"/flight", "/taxi", "/route"} <= set(TS.Handler.PAGES)
    assert os.path.isfile(os.path.join(TS.WEB, "bar.html"))


def test_the_settings_show_that_one_address(tmp_path, monkeypatch):
    p = W.bar_plugin(tmp_path, monkeypatch)
    assert TS.SettingsView(p).obs_urls == (("Bar", "http://127.0.0.1:8737/bar"),)


def test_flight_bar_closed_with_its_x_keeps_the_taxi_bar_when_lined_up(tmp_path, monkeypatch):
    """Never no bar at all: a flight bar that is switched on but closed does not take the taxi bar's place."""
    p, _ = field(tmp_path, monkeypatch)
    p.cfg["flight_bar"] = True
    p.lined_up = True
    p.bar_closed.add("flight_bar")
    p.bar_next = 0.0
    p.bar_tick(O.GATE)
    assert p.bar_taxi is not None

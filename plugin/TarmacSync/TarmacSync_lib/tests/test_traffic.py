# -*- coding: utf-8 -*-
"""Real traffic in the choice of our own route, and the taxi bar while there is no route yet.  The answers of the services
are written here in their own format; nothing goes to the network."""
import json
import os
import sys
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))

from TarmacSync import main as TS                                                     # noqa: E402
from TarmacSync.TarmacSync_lib import aptdata, ownroute, settings_ui, traffic         # noqa: E402
from TarmacSync.TarmacSync_lib.route import ivao, livemap, localtraffic, vatsim       # noqa: E402
from TarmacSync.TarmacSync_lib.tests.test_ownroute import GATE, at, names, plugin, taxi, tp_route    # noqa: E402
from TarmacSync.TarmacSync_lib.tests.test_tarmacsync import FakeImgui, bar_rig        # noqa: E402

# aircraft driving north over taxiway B (the second way from A back to A): latitude, longitude, heading
ON_B = [(52.0101, 3.99800, 270.0), (52.0100, 3.99650, 270.0), (52.0130, 3.99500, 0.0), (52.0170, 3.99500, 0.0),
        (52.02000, 3.99650, 90.0)]


def adsb(places=ON_B, kt=15.0):
    return {"ac": [{"hex": "a%d" % i, "lat": lat, "lon": lon, "track": hdg, "gs": kt, "alt_baro": "ground", "seen_pos": 1.0}
                   for i, (lat, lon, hdg) in enumerate(places)]}


def vatsim_feed(places=ON_B, cid=0):
    return {"pilots": [{"cid": cid + i, "callsign": "TST%d" % i, "latitude": lat, "longitude": lon, "heading": hdg,
                        "groundspeed": 15} for i, (lat, lon, hdg) in enumerate(places)]}


def offline(*_a, **_k):
    raise OSError("no internet")


class Sim:
    """What the plugin reads of the simulator."""
    xpilot, installed, found = False, False, []

    def vatsim_connected(self): return self.xpilot
    def livetraffic_installed(self): return self.installed
    def local_taxi_traffic(self, net, airborne=False): return list(self.found)


@pytest.fixture
def feeds(monkeypatch):
    """No network: what each service answers; calls = who was asked."""
    traffic.reset()
    answers, calls = {"real": offline, "vatsim": offline, "ivao": offline}, []

    def service(name):
        def fetch(*_a, **_k):
            calls.append(name)
            got = answers[name]
            return got() if callable(got) else got
        return fetch
    monkeypatch.setattr(livemap, "fetch", service("real"))
    monkeypatch.setattr(vatsim, "fetch", service("vatsim"))
    monkeypatch.setattr(ivao, "fetch", service("ivao"))
    yield answers, calls
    traffic.reset()


def rig(tmp_path, monkeypatch):
    p = plugin(tmp_path, monkeypatch)
    p.sim_traffic = Sim()
    p.own.traffic_env = p.traffic_env
    return p


def settle():
    """The looks run in threads of their own, as in the planner's process."""
    for looks in list(traffic._WATCHERS.values()):
        if looks.watcher.thread:
            looks.watcher.thread.join(5.0)
    for who in traffic._PRESENCE:
        if who.thread:
            who.thread.join(5.0)


def drive(p, live=GATE, turns=3):
    t = None
    for _ in range(turns):
        p.own.traffic_next = 0.0
        t = taxi(p, live)
        p.own.wait()
        settle()
        p.own.wait()
    return taxi(p, live)


def test_without_traffic_the_airport_data_decides(tmp_path, monkeypatch, feeds):
    p = rig(tmp_path, monkeypatch)
    assert names(drive(p)) == ["A", "A3"]                       # offline: the route is there all the same
    assert p.own.seen["source"] is None and p.traffic_text() == "airport data only (no traffic)"
    assert feeds[1] == ["real"]                                 # asked once, then left alone for a while


def test_the_real_traffic_of_now_changes_the_route_while_standing(tmp_path, monkeypatch, feeds):
    feeds[0]["real"] = adsb()
    p = rig(tmp_path, monkeypatch)
    assert names(drive(p)) == ["A", "B", "A3"]                  # their way, not the shortest one
    assert p.own.seen["source"] == "real" and p.traffic_text().startswith("in use: REAL TRAFFIC")
    assert feeds[1] == ["real"]                                 # TarmacPilot's interval: not asked again at once


def test_traffic_never_replaces_the_route_while_rolling(tmp_path, monkeypatch, feeds):
    p = rig(tmp_path, monkeypatch)
    drive(p)
    feeds[0]["real"] = adsb()
    traffic.reset()
    before = p.own.plan["path"]
    t = drive(p, at(52.0060, 3.9980, 8.0, hdg=0.0))
    assert p.own.plan["path"] == before and names(t)[-1] == "A3"
    assert names(drive(p, at(52.0060, 3.9980, 0.0, hdg=0.0))) == ["A", "B", "A3"]       # standing: now it counts


@pytest.mark.parametrize("field, value", [("dep.via", "A"), ("dep.hp", "A3")])
def test_the_pilots_own_way_is_never_overruled_by_traffic(tmp_path, monkeypatch, feeds, field, value):
    feeds[0]["real"] = adsb()
    p = rig(tmp_path, monkeypatch)
    p.sel = dict(TS.empty_selection("1"), remarks_done=True, dep={"rwy": "24", "gate": "C8"})
    p.settings_act(field, value)
    drive(p)
    assert p.own.traffic_planned is None


def test_a_taxiway_chosen_by_hand_stays(tmp_path, monkeypatch, feeds):
    p = rig(tmp_path, monkeypatch)
    drive(p)
    p.own.choice = list(p.own.plan["path"])
    before = p.own.plan["path"]
    feeds[0]["real"] = adsb()
    traffic.reset()
    drive(p)
    assert p.own.plan["path"] == before and p.own.traffic_planned is None


def test_switched_off_only_the_airport_data_and_nothing_is_asked(tmp_path, monkeypatch, feeds):
    feeds[0]["real"] = adsb()
    p = rig(tmp_path, monkeypatch)
    drive(p)
    del feeds[1][:]
    p.settings_act("real_traffic", False)
    assert names(drive(p)) == ["A", "A3"] and feeds[1] == []
    assert p.traffic_text() == "off: airport data only"
    q = plugin(tmp_path, monkeypatch)
    assert q.cfg["real_traffic"] is False
    p.settings_act("real_traffic", True)
    traffic.reset()
    assert names(drive(p)) == ["A", "B", "A3"]


def test_on_by_default_and_ids_are_digits_only(tmp_path, monkeypatch, feeds):
    p = plugin(tmp_path, monkeypatch)
    assert p.cfg["real_traffic"] is True
    p.settings_act("vatsim_id", "12ab")
    assert p.cfg["vatsim_id"] == ""
    p.settings_act("vatsim_id", "1234567")
    p.settings_act("ivao_id", "765432")
    assert plugin(tmp_path, monkeypatch).network_ids() == {"vatsim": "1234567", "ivao": "765432"}
    prf = tmp_path / "Output" / "preferences" / "TarmacPilot.prf"
    prf.write_text("vatsim_id 555555\n", encoding="utf-8")
    p.settings_act("vatsim_id", "")
    p.cfg["tarmacpilot"] = False
    assert p.network_ids()["vatsim"] == ""
    p.cfg["tarmacpilot"] = True
    assert p.network_ids()["vatsim"] == "555555"


def test_the_network_you_fly_on_goes_first(tmp_path, monkeypatch, feeds):
    feeds[0].update(real=adsb(), vatsim=vatsim_feed([ON_B[0]], cid=1234567))
    p = rig(tmp_path, monkeypatch)
    p.settings_act("vatsim_id", "1234567")
    drive(p)
    assert p.own.seen["source"] == "vatsim" and "in use: VATSIM" in p.traffic_text()
    traffic.reset()
    p.settings_act("vatsim_id", "")
    feeds[0]["ivao"] = {"clients": {"pilots": [{"userId": 765432, "lastTrack": {}}], "atcs": []}}
    p.settings_act("ivao_id", "765432")
    drive(p)
    assert p.own.seen["source"] == "ivao"


def test_xpilot_connected_is_vatsim_without_an_id(tmp_path, monkeypatch, feeds):
    feeds[0].update(real=adsb(), vatsim=vatsim_feed())
    p = rig(tmp_path, monkeypatch)
    p.sim_traffic.xpilot = True
    assert names(drive(p)) == ["A", "B", "A3"] and p.own.seen["source"] == "vatsim" and "real" not in feeds[1]


def test_without_the_live_map_livetraffic_is_used(tmp_path, monkeypatch, feeds):
    p = rig(tmp_path, monkeypatch)
    p.sim_traffic.installed = True
    p.sim_traffic.found = [("lt%d" % i, lat, lon, hdg) for i, (lat, lon, hdg) in enumerate(ON_B)]
    assert names(drive(p, turns=4)) == ["A", "B", "A3"]
    assert p.own.seen["source"] == "local" and "LIVETRAFFIC" in p.traffic_text()


def test_tarmacpilot_leading_means_no_traffic_of_our_own(tmp_path, monkeypatch, feeds):
    p = rig(tmp_path, monkeypatch)
    p.cfg["tarmacpilot"] = True
    for _ in range(3):
        tp_route(p)
        p.taxi_now(GATE, None)
        p.own.wait()
    assert feeds[1] == [] and p.traffic_text() == "TarmacPilot's while it leads"


def test_requests_carry_a_neutral_name_and_only_the_place(monkeypatch):
    seen = []

    def urlopen(request, timeout=None):
        seen.append((request.full_url, request.get_header("User-agent"), timeout))
        raise OSError("offline")
    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    for feed in (lambda: livemap.fetch((52.0, 52.02, 3.99, 4.0)), vatsim.fetch, ivao.fetch):
        with pytest.raises(OSError):
            feed()
    assert {agent for _u, agent, _t in seen} == {"taxi-route-client"}
    assert [t for _u, _a, t in seen] == [8.0, 8.0, 20.0, 20.0]
    assert seen[0][0] == "https://opendata.adsb.fi/api/v3/lat/52.010/lon/3.995/dist/2" and "api.adsb.lol" in seen[1][0]


def test_the_simulators_traffic_is_read_with_tarmacpilots_code(tmp_path, monkeypatch):
    refs = {}

    class Xp:
        def findDataRef(self, name):
            refs[name] = name
            return name

        def getDatad(self, ref):
            return {"lat": 52.01, "lon": 3.998}.get(ref, {"sim/multiplayer/position/plane1_x": 10.0,
                                                          "sim/multiplayer/position/plane1_z": 10.0}.get(ref, 0.0))

        def getDataf(self, ref):
            return -6.0 if ref.endswith("plane1_v_z") else 0.0

        def getDatai(self, ref):
            return 2 if ref == "xpilot/login/status" else 0
    monkeypatch.setattr(localtraffic, "xp", Xp())
    sim = TS.SimTraffic(str(tmp_path), {"lat": "lat", "lon": "lon"})
    frame = traffic.Frame(("EHAM", 52.0, 4.0, 68000.0, 111000.0, (-2000.0, -500.0, 2000.0, 3000.0)))
    assert sim.vatsim_connected() and not sim.livetraffic_installed()
    found = sim.local_taxi_traffic(frame)
    assert len(found) == 1 and found[0][0] == "slot1" and abs(found[0][3]) < 1.0        # driving north at 6 m/s


# -- the bar while there is nothing to show yet
def tick(p, live):
    p.bar_next = 0.0
    p.state.live = live
    for _ in range(4):
        p.bar_next = 0.0
        p.bar_tick(live)
        p.own.wait()
    return p.bar_taxi


def bar_plugin(tmp_path, monkeypatch, plan=None):
    p = plugin(tmp_path, monkeypatch, plan)
    if plan == "none":
        p.state.plan = None
    p.bar_win, p.bar_shown = type("W", (), {"windowID": 1})(), True
    monkeypatch.setattr(TS, "xp", type("X", (), {"setWindowIsVisible": staticmethod(lambda *a: None)})())
    p.bar_remember = lambda name: None
    p.follow_prf = p.read_gear = lambda: None
    return p


def ready(p, live=GATE):
    for _ in range(50):
        t = tick(p, live)
        if p.airports.get("EHAM") not in (None, "loading") or not p.side_icao("dep"):
            return tick(p, live)
        time.sleep(0.01)
    return t


def test_the_bar_is_always_there_on_the_ground_and_says_what_is_missing(tmp_path, monkeypatch):
    p = bar_plugin(tmp_path, monkeypatch, "none")
    p.state.plan = None
    assert ready(p) == {"waiting": "Waiting for X-Plane...", "icao": "", "stand": "", "kind": "departure", "ask": None, "rwy": ""}
    assert p.state.taxi is None                                         # nothing made up for OBS
    p.sel["dep"] = {"icao": "EHAM"}
    p.state.plan = TS.parse_ofp("<OFP><params><time_generated>7</time_generated></params><origin><icao_code>EHAM</icao_code>"
                                "<pos_lat>52</pos_lat><pos_long>4</pos_long></origin><destination><icao_code>EKCH</icao_code>"
                                "<pos_lat>55</pos_lat><pos_long>12</pos_long></destination></OFP>")
    t = ready(p)
    assert (t["waiting"], t["icao"], t["stand"]) == ("Choose a runway", "EHAM", "C8") and t["ask"] == TS.RUNWAY
    p.settings_act("dep.rwy", "24")
    assert ready(p)["segments"]                                         # the route: the normal bar
    tick(p, at(52.0200, 3.9990, 3.0, hdg=90.0))
    assert p.bar_taxi["waiting"] == "At the holding point of RWY 24"
    p.in_air = True
    assert tick(p, at(52.05, 4.0, 140.0, ground=False)) is None
    p.in_air = False
    p.settings_act("sim_bar", False)
    assert tick(p, GATE) is None


class Paint(FakeImgui):
    def get_window_size(self): return 1088.0, 116.0


def test_the_waiting_bar_draws_one_line_the_aircraft_and_two_things_to_click():
    im = Paint()
    im.texts = []
    hits = TS.draw_taxi_bar(im, {"waiting": "No flight plan yet", "icao": "EHAM", "stand": "C8"}, 0)
    assert [h[4] for h in hits] == [TS.STAND, TS.SETTINGS, TS.PLANE]
    assert [t for t in im.texts if t != "byTarmacXP"] == ["TAXI - EHAM", "  STAND ", "C8", "No flight plan yet"]


def test_a_click_on_the_line_opens_the_settings_and_on_the_aircraft_the_map(tmp_path, monkeypatch):
    geo = (400, 157, 1488, 41)
    p, x, frame, _ = bar_rig(tmp_path, monkeypatch, "bar", geo)
    p.bar_taxi = {"waiting": "No flight plan yet", "icao": "EHAM", "stand": ""}
    frame((0, 700), False)

    def click(number):
        h = next(h for h in [p.plane_hit] + p.bar_hits if h[4] == number)
        pos = x.geo[0] + (h[0] + h[2]) / 2.0, x.geo[1] - (h[1] + h[3]) / 2.0
        frame(pos, True)
        frame(pos, False)
    opened, mapped = [], []
    p.open_settings = lambda: opened.append(1)
    p.map_toggle = lambda p="bar": mapped.append(1)
    click(TS.SETTINGS)
    assert p.set_wanted and not opened                      # never a window made inside a draw callback
    click(TS.PLANE)
    assert mapped == [1]


def test_settings_window_shows_real_traffic_and_the_source(tmp_path, monkeypatch):
    p = plugin(tmp_path, monkeypatch)
    im = FakeImgui()
    im.texts = []
    settings_ui.draw(im, TS.SettingsView(p), p.settings_act)
    assert "Real traffic" in im.texts and "looked at when you are at an airport" in im.texts

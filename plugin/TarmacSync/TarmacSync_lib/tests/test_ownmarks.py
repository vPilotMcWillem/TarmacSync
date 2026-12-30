"""Own route: crossed runways and hard holding points come from our own line and airport data, never from TarmacPilot's file."""
import math
from types import SimpleNamespace

import TarmacSync.main as TS
from TarmacSync.TarmacSync_lib import ownroute
from TarmacSync.TarmacSync_lib.route import holding
from TarmacSync.TarmacSync_lib.tests.test_tarmacsync import plugin

# runway 09/27 runs north-south at x=300 (crossed), 18/36 west-east at y=600 (departure); the route: east, then north
NET = SimpleNamespace(lat0=0.0, lon0=0.0, kx=111320.0, ky=110540.0,
                      runways=[(300.0, -200.0, 300.0, 200.0, 400.0, 22.0, 0.0, "09/27"),
                               (400.0, 600.0, 900.0, 600.0, 500.0, 22.0, 90.0, "18/36")],
                      hold_gates=[holding.Gate(150.0, 0.0, 1.0, 0.0, "09/27", "t", 150.0),
                                  holding.Gate(220.0, 0.0, 1.0, 0.0, "09/27", "t", 80.0),
                                  holding.Gate(380.0, 0.0, -1.0, 0.0, "09/27", "t", 80.0),   # the far side: not ours
                                  holding.Gate(600.0, 510.0, 0.0, 1.0, "18/36", "t", 90.0)])
CHAIN = [(0.0, 0.0), (100.0, 0.0), (600.0, 0.0), (600.0, 590.0)]


def near(found, want):
    assert len(found) == len(want) and all(abs(a - b) < 1.0 for a, b in zip(found, want)), found


def test_crossing_and_hard_points_of_our_own_line():
    got = ownroute.marks(NET, CHAIN, 40.0, 1065.0, "departure", "36")
    assert [r for r, _m in got["xrwy"]] == ["09/27"]
    near([m for _r, m in got["xrwy"]], [260.0])
    near(got["hard"], [180.0, 1065.0])          # 220 - 40; the departure gate lies past the end of the line: at the end
    assert len(got["hard_map"]) == 2 and abs(got["hard_map"][0][1] * NET.kx - 220.0) < 1.0


def test_no_holding_position_in_the_data_keeps_the_sign_without_a_stripe():
    bare = SimpleNamespace(**dict(vars(NET), hold_gates=[]))
    got = ownroute.marks(bare, CHAIN, 0.0, 1100.0, "departure", "36")
    assert got["xrwy"] and "hard" not in got and "hard_map" not in got


def test_zone_of_that_runway_where_there_is_no_holding_position():
    bare = SimpleNamespace(**dict(vars(NET), hold_gates=[], hot_edges={1: {"09", "27"}}))
    path = [(0, True), (1, True), (2, True)]
    got = ownroute.marks(bare, CHAIN, 0.0, 1100.0, "departure", "36", path)
    near(got["hard"], [100.0])
    bare.hot_edges = {1: {"18", "36"}}                  # another runway's zone: nothing
    assert "hard" not in ownroute.marks(bare, CHAIN, 0.0, 1100.0, "departure", "36", path)


def test_runway_only_entered_or_left_is_no_crossing():
    assert "xrwy" not in ownroute.marks(NET, [(0.0, 0.0), (300.0, 0.0)], 0.0, 300.0, "departure", "09")
    assert "xrwy" not in ownroute.marks(NET, [(300.0, 0.0), (500.0, 0.0)], 0.0, 200.0, "arrival", "09")
    assert "xrwy" not in ownroute.marks(NET, [(297.0, 0.0), (500.0, 0.0)], 0.0, 203.0, "arrival", "09")
    assert ownroute.marks(NET, CHAIN, 0.0, 1100.0, "arrival", "36")["xrwy"][0][0] == "09/27"


def test_bad_airport_data_never_raises():
    assert ownroute.marks(SimpleNamespace(), CHAIN, 0.0, 1100.0, "departure", "36") == {}


def test_own_route_never_takes_marks_from_tarmacpilots_file(tmp_path, monkeypatch):
    p = plugin(tmp_path)
    p.cfg["tarmacpilot"] = True
    own = {"source": "tarmacsync", "icao": "TEST", "total_m": 800.0, "kind": "departure", "bare": True, "xrwy": [["09/27", 300.0]]}
    file = {"icao": "TEST", "clearance": "given", "hard": [{"at": [0.0, 0.0], "to": [0.0, 0.001]}], "crossings": [{"rwy": "1/19", "at": [0.0, 0.0]}]}
    called = []
    monkeypatch.setattr(p, "route_marks", lambda t, tp: called.append(t["source"]))
    monkeypatch.setattr(p, "stand_check", lambda live: None)
    for tp in (file, None, dict(file, total_m=500.0)):
        monkeypatch.setattr(TS, "read_taxi", lambda root, tp=tp: tp)
        monkeypatch.setattr(p, "own_route", lambda live: dict(own))
        assert p.taxi_now(None, 0.0)
    assert called == []                                  # the bar is always our own route


def test_marks_are_computed_once_per_route(monkeypatch):
    calls = []
    monkeypatch.setattr(ownroute, "marks", lambda *a: calls.append(a) or {"xrwy": [["09/27", 260.0]]})
    net = SimpleNamespace(**vars(NET))
    net.trav = lambda i, fwd: (*CHAIN[i], *CHAIN[i + 1], math.dist(CHAIN[i], CHAIN[i + 1]), 0, 0, i, "A", False)
    monkeypatch.setattr(ownroute, "build_instructions", lambda n, p: ([100.0, 600.0, 1105.0],))
    monkeypatch.setattr(ownroute.taxiexport, "line_data", lambda n, s, i: {"route_id": i, "lines": []})
    monkeypatch.setattr(ownroute.taxiexport, "route_id", lambda path: "r")
    monkeypatch.setattr(ownroute.taxiexport, "model", lambda *a, **k: {"total_m": 1105.0, "progress_m": 0.0, "segments": []})
    monkeypatch.setattr(ownroute.taxiexport, "add_choices", lambda *a: None)
    path = [(0, True), (1, True), (2, True)]
    plan = ownroute.assemble(net, "arrival", "36", path, list(CHAIN), None, None, (999.0, 999.0), False, True, (0.0, 0.0))
    planner = ownroute.Planner()
    for _tick in range(3):
        data = planner._model(plan, {}, {"gs_kt": 5.0}, 10.0, 0.0)
        assert data["xrwy"] == [["09/27", 260.0]]
    assert len(calls) == 1


def test_a_holding_position_exactly_at_the_end_of_the_line_is_not_lost_by_rounding():
    """Real: EHAM D22 -> 24 via S6; the gate lies on the last node of the route."""
    chain = [(805.3095721842162, -521.8727231270333), (821.4312894544896, -549.2122131900929), (819.4305213881232, -579.1736789948218)]
    net = SimpleNamespace(**dict(vars(NET), runways=[], hold_gates=[holding.Gate(*chain[-1], -0.44898503418647356,
                                                                                -0.8935392767397363, "06/24", "t", 102.0)]))
    total = ownroute.length_of(chain)
    near(ownroute.marks(net, chain, 0.0, total, "departure", "24")["hard"], [total])


def test_departure_without_a_gate_takes_the_start_of_the_zone_of_its_runway():
    bare = SimpleNamespace(**dict(vars(NET), hold_gates=[], hot_edges={2: {"36"}}))
    got = ownroute.marks(bare, CHAIN, 0.0, 1100.0, "departure", "36", [(0, True), (1, True), (2, True)])
    near(got["hard"], [600.0])

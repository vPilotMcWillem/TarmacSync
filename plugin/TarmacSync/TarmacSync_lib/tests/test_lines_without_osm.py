# -*- coding: utf-8 -*-
"""OpenStreetMap not there: the list under GO comes from the scenery (the shown one, then Global Airports)."""
import time
from types import SimpleNamespace

from TarmacSync import main as TS
from TarmacSync.TarmacSync_lib import store
from TarmacSync.TarmacSync_lib.route.airport import LightLines, Net

STAND = (52.0, 4.0)     # the nose to the north: what lies behind the stand is to the south


def apt(*taxiways, paint=()):
    rows = ["I", "1200 test", "", "1 0 0 0 TEST Test", "1300 52.0 4.0 0.0 gate jets 12"]
    for n, (name, north) in enumerate(taxiways):
        rows += ["1201 %.5f 3.99800 both %d" % (north, 2 * n), "1201 %.5f 4.00200 both %d" % (north, 2 * n + 1),
                 "1202 %d %d twoway taxiway_E %s" % (2 * n, 2 * n + 1, name)]
    for north in paint:
        rows += ["120 line", "111 %.5f 3.99800 1" % north, "115 %.5f 4.00200" % north]
    return "\n".join(rows) + "\n99\n"


def rows_of(tmp_path, monkeypatch, shown, fallback=None, osm=None):
    root = tmp_path
    for folder, text in (("Global Scenery/Global Airports", fallback or shown), ("Custom Scenery/own", shown)):
        (root / folder / "Earth nav data").mkdir(parents=True)
        (root / folder / "Earth nav data" / "apt.dat").write_text(text, encoding="utf-8")
    source = root / ("Custom Scenery/own" if fallback else "Global Scenery/Global Airports") / "Earth nav data" / "apt.dat"
    airport = {"icao": "TEST", "source": str(source), "stands": [{"name": "12", "lat": 52.0, "lon": 4.0, "hdg": 0.0, "kind": "gate"}]}
    monkeypatch.setattr(TS.osm, "load_in_background", lambda root, a, into, log: into.__setitem__(a["icao"], osm))
    p = SimpleNamespace(root=str(root), sel={}, osm={}, scenery={}, behind=None, save_sel=lambda: None,
                        own=SimpleNamespace(stand="12", pushed=False, plan=None, push=SimpleNamespace(busy=False),
                                            heads=lambda points: [90.0] * len(points)),
                        alone=SimpleNamespace(airborne_seen=False))
    cls = next(c for c in vars(TS).values() if isinstance(c, type) and "line_choices" in vars(c))
    p.scenery_behind = lambda *a: cls.scenery_behind(p, *a)
    t = {}
    for _ in range(200):
        t = {"kind": "departure"}
        cls.line_choices(p, t, {"lat": 52.0, "lon": 4.0, "hdg": 0.0}, airport)
        if "lines" in t:
            break
        time.sleep(0.01)
    return t.get("lines", [])


def names(rows):
    return sorted(row.split(",")[0] for row in rows)


def test_without_osm_the_taxiways_of_the_scenery_fill_the_list(tmp_path, monkeypatch):
    rows = rows_of(tmp_path, monkeypatch, apt(("A", 51.9990), ("B", 51.9980), paint=(51.99899,)))
    assert names(rows) == ["A", "B"] and all(",east," in row for row in rows)     # the paint on A is no third line


def test_global_airports_add_what_the_shown_scenery_has_not(tmp_path, monkeypatch):
    rows = rows_of(tmp_path, monkeypatch, apt(("A", 51.9990)), fallback=apt(("Z", 51.9990), ("B", 51.9980)))
    assert names(rows) == ["A", "B"]                        # of the line both know, the name of the shown scenery


def test_with_osm_only_its_lines(tmp_path, monkeypatch):
    lines = [(name, [(north, 3.998), (north, 4.002)]) for name, north in (("P", 51.9990), ("Q", 51.9980))]
    rows = rows_of(tmp_path, monkeypatch, apt(("A", 51.9990), ("B", 51.9980), ("C", 51.9975)), osm=lines)
    assert names(rows) == ["P", "Q"]


def test_the_lines_of_the_planner_join_the_list_also_when_saved_later(tmp_path, monkeypatch):
    monkeypatch.setattr(TS.crosscheck, "NET_WAIT_S", 0.01, raising=False)
    path = tmp_path / "apt.dat"
    path.write_text(apt(("A", 51.9990)), encoding="utf-8")
    airport = {"icao": "TEST", "source": str(path), "signature": store.file_signature(str(path))}
    net = Net.__new__(Net)
    net.lat0, net.lon0, net.kx, net.ky = 52.0, 4.0, 68000.0, 111000.0
    lit = [(51.9980, 3.998), (51.9980, 4.002)]
    stop = [(51.9972, 3.9999), (51.9972, 4.0001)]                           # 14 m: a stop line
    net.paint, net.lights, net.stand_paint = None, None, None
    into = {}
    TS.crosscheck.load_in_background(str(tmp_path), airport, into, print)

    def count(wanted):
        for _ in range(200):
            found = TS.crosscheck.behind(into["TEST"], (52.0, 4.0, 0.0))[1] if into.get("TEST") else []
            if len(found) == wanted:
                break
            time.sleep(0.01)
        return len(found)

    assert count(1) == 1
    net.lights = LightLines(net, [lit, stop])
    assert store.save(str(tmp_path), "TEST", "net", [airport["signature"], None, "x"], net)
    assert count(2) == 2

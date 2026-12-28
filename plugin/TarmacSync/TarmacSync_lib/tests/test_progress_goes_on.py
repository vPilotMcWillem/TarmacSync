"""Another holding point while taxiing out: the progress in the taxi bar goes on, the bar does not start over.
EHAM, stand B24 to runway 36L: a small excerpt of the airport data, only the pieces of the routes to V4 and V3, and of the way round."""
import math
from types import SimpleNamespace

import pytest

from TarmacSync.TarmacSync_lib import aptdata, ownroute

APT = """1    -11 0 0 EHAM Schiphol
100 45.00 1 2 0.00 1 3 0 18C 52.3313937 4.7400410 0 0 3 2 1 2 36C 52.3017758 4.7373208 450 36 3 2 1 2
100 60.00 1 1 0.00 1 3 0 18R 52.3626664 4.7119554 270 0 3 2 1 2 36L 52.3285744 4.7088498 0 29 2 12 0 3
1300 52.303691 4.761971 57.3 tie_down jets B24
1201 52.311137 4.776312 both 8
1201 52.305199 4.773658 both 24
1201 52.306108 4.775648 both 25
1201 52.320916 4.733551 both 64
1201 52.305847 4.775272 both 91
1201 52.304512 4.771862 both 92
1201 52.304068 4.770705 both 93
1201 52.302897 4.767650 both 94
1201 52.301162 4.763131 both 95
1201 52.306893 4.775912 both 97
1201 52.306480 4.775850 both 98
1201 52.313508 4.776527 both 99
1201 52.312790 4.776465 both 100
1201 52.311499 4.776345 both 101
1201 52.310266 4.776224 both 102
1201 52.308299 4.776037 both 103
1201 52.315247 4.775388 both 104
1201 52.315614 4.774685 both 105
1201 52.314789 4.776136 both 106
1201 52.315786 4.773725 both 107
1201 52.314761 4.742885 both 108
1201 52.314863 4.746669 both 109
1201 52.319820 4.743316 both 110
1201 52.315123 4.754318 both 116
1201 52.315245 4.757924 both 117
1201 52.315291 4.759135 both 118
1201 52.315339 4.760503 both 119
1201 52.315404 4.762522 both 120
1201 52.315520 4.765413 both 121
1201 52.315550 4.766702 both 122
1201 52.315564 4.767332 both 123
1201 52.315738 4.771948 both 125
1201 52.315752 4.772725 both 127
1201 52.301990 4.762710 both 137
1201 52.301860 4.762397 both 138
1201 52.320325 4.741944 both 153
1201 52.329026 4.708889 both 213
1201 52.334530 4.709395 both 214
1201 52.320412 4.739029 both 222
1201 52.321828 4.732194 both 233
1201 52.320304 4.742664 both 264
1201 52.320148 4.743157 both 265
1201 52.320515 4.736768 both 281
1201 52.320618 4.734312 both 282
1201 52.320346 4.741235 both 283
1201 52.328416 4.722134 both 302
1201 52.329872 4.719454 both 303
1201 52.329907 4.717722 both 304
1201 52.330943 4.717536 both 305
1201 52.328825 4.711294 both 307
1201 52.331093 4.714679 both 308
1201 52.329922 4.716829 both 309
1201 52.328633 4.710772 both 311
1201 52.328790 4.709053 both 313
1201 52.328647 4.709371 both 314
1201 52.328633 4.710216 both 315
1201 52.333721 4.709823 both 316
1201 52.333189 4.710763 both 317
1201 52.332435 4.712151 both 325
1201 52.331367 4.715080 both 326
1201 52.331491 4.715893 both 327
1201 52.331293 4.716835 both 328
1201 52.326641 4.725368 both 329
1201 52.303922 4.760701 both 349
1201 52.314039 4.776568 both 476
1202 281 282 twoway taxiway_F W13
1202 282 64 twoway taxiway_F W13
1202 64 233 twoway taxiway_F Z
1202 108 110 oneway taxiway_F C
1202 137 138 oneway taxiway_F A
1202 213 214 twoway runway 18R/36L
1204 departure 18R,36L
1204 arrival 18R,36L
1204 ils 18R,36L
1202 153 283 twoway taxiway_F W5
1202 264 153 twoway taxiway_F C3
1202 265 264 twoway taxiway_F C3
1202 110 265 twoway taxiway_F C3
1202 222 281 twoway taxiway_F W13
1204 departure 18C,36C
1204 arrival 18C,36C
1202 283 222 twoway taxiway_F W5
1204 departure 18C,36C
1204 arrival 18C,36C
1202 308 309 twoway taxiway_F VS
1202 307 308 twoway taxiway_F V4
1202 308 326 twoway taxiway_F V
1202 311 307 twoway taxiway_F V4
1204 ils 18L
1202 315 311 twoway taxiway_F V4
1204 ils 36L
1202 317 325 twoway taxiway_F V3
1202 313 213 twoway taxiway_F V4
1204 departure 18L,36L
1204 arrival 18R,36L
1202 314 313 twoway taxiway_F V4
1204 departure 18L,36L
1204 arrival 18R,36L
1202 315 314 twoway taxiway_F V4
1204 departure 18L,36L
1204 arrival 18R,36L
1202 316 214 twoway taxiway_F V3
1204 departure 18L,36L
1204 arrival 18R,36L
1202 317 316 twoway taxiway_F V3
1204 departure 18L,36L
1204 arrival 18R,36L
1202 308 325 twoway taxiway_F V
1202 327 326 twoway taxiway_F V
1202 328 327 twoway taxiway_F V
1202 329 302 twoway taxiway_F V
1202 302 303 twoway taxiway_F V
1202 303 305 twoway taxiway_F V
1202 305 328 twoway taxiway_F V
1202 233 329 twoway taxiway_F V
1202 137 349 twoway taxiway_C A3
1202 109 108 oneway taxiway_F B
1202 116 109 oneway taxiway_F B
1202 117 116 oneway taxiway_F B
1202 118 117 oneway taxiway_F B
1202 119 118 oneway taxiway_F B
1202 120 119 oneway taxiway_F B
1202 121 120 oneway taxiway_F B
1202 122 121 oneway taxiway_F B
1202 123 122 oneway taxiway_F B
1202 125 123 oneway taxiway_F B
1202 127 125 oneway taxiway_F B
1202 107 127 oneway taxiway_F B
1202 104 105 oneway taxiway_F B
1202 105 107 oneway taxiway_F B
1202 106 104 oneway taxiway_F B
1202 476 106 oneway taxiway_F B
1202 99 476 oneway taxiway_F B
1202 100 99 oneway taxiway_F B
1202 101 100 oneway taxiway_F B
1202 102 8 oneway taxiway_F B
1202 8 101 oneway taxiway_F B
1202 103 102 oneway taxiway_F B
1202 97 103 oneway taxiway_F B
1202 98 97 oneway taxiway_F B
1202 91 25 oneway taxiway_F B
1202 25 98 oneway taxiway_F B
1202 24 91 oneway taxiway_F B
1202 92 24 oneway taxiway_F B
1202 93 92 oneway taxiway_F B
1202 94 93 oneway taxiway_F B
1202 95 94 oneway taxiway_F B
1202 138 95 twoway taxiway_E A3
1202 305 304 twoway taxiway_F VN
1202 303 304 twoway taxiway_F VE
1202 304 309 twoway taxiway_F VE
99
"""


def live(net, q, hdg, gs=15.0):
    return {"lat": net.lat0 + q[1] / net.ky, "lon": net.lon0 + q[0] / net.kx, "hdg": hdg, "track": hdg, "gs_kt": gs,
            "on_ground": True}


class Taxi:
    """The planner of the plugin, with the aircraft driving along the line of its route."""

    def __init__(self, root):
        self.apt = aptdata.load(root, "EHAM")
        self.net = ownroute.load_net(root, "EHAM")
        self.planner = ownroute.Planner()
        self.planner.root = root
        self.rwy, self.hp = "36L", "V4"
        stand = self.net.stands["B24"]
        self.here = live(self.net, self.net.proj(stand[0], stand[1]), stand[2], 0.0)

    def update(self):
        return self.planner.update(self.here, {"dep": {"rwy": self.rwy, "hp": self.hp}}, self.apt, None, False)

    def settle(self):
        for _ in range(4):
            self.update()
            self.planner.wait()
        return self.update()

    def drive(self, to_go):
        """Along the line until so many metres of the bar are left."""
        points = list(self.planner.plan["points"])
        for m in range(0, int(ownroute.length_of(points)), 30):
            a, b = ownroute.cut(points, m, m + 5.0)[:2]
            self.here = live(self.net, a, math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360.0)
            bar = self.update()
            if bar["total_m"] - bar["progress_m"] <= to_go:
                return bar
        raise AssertionError("end of the line")


@pytest.fixture
def taxi(tmp_path, monkeypatch):
    monkeypatch.setattr(ownroute, "_NETS", {})
    folder = tmp_path / "Global Scenery" / "Global Airports" / "Earth nav data"
    folder.mkdir(parents=True)
    (folder / "apt.dat").write_text("I\n1200 test\n\n" + APT, encoding="utf-8")
    t = Taxi(str(tmp_path))
    bar = t.settle()
    assert bar["progress_m"] == 0 and bar["segments"][-1]["name"] == "V4" and bar["xrwy"]
    yield t
    t.planner.stop()


def names(bar):
    return [s["name"] for s in bar["segments"]]


def fresh_plan(t):
    """The plan a planner without any history makes here."""
    other = ownroute.Planner()
    other.root = t.planner.root
    try:
        for _ in range(4):
            other.update(t.here, {"dep": {"rwy": t.rwy, "hp": t.hp}}, t.apt, None, False)
            other.wait()
        return other.plan
    finally:
        other.stop()


def test_another_holding_point_keeps_the_progress_and_the_driven_part(taxi):
    before = taxi.drive(900.0)
    taxi.hp = "V3"
    after = taxi.settle()
    assert before["progress_m"] > 7000.0
    assert after["progress_m"] == pytest.approx(before["progress_m"], abs=5.0)
    assert names(after)[:-1] == names(before)[:-1] and names(after)[-1] == "V3"
    assert after["xrwy"] == before["xrwy"]                          # the crossed runway stays where it was
    assert after["hard"][0] == before["hard"][0] and after["hard"][-1] == pytest.approx(after["total_m"], abs=50.0)
    assert len(after["hard_map"]) == len(after["hard"])
    plan, new = taxi.planner.plan, fresh_plan(taxi)
    assert plan["points"] == new["points"] and plan["line"]["lines"] == new["line"]["lines"]     # the route itself: as ever
    assert plan["path"][-len(new["path"]):] == new["path"]
    assert after["total_m"] == pytest.approx(before["progress_m"] + new["total"], abs=50.0)
    assert taxi.planner.line(after["route_id"]) is plan["line"]
    taxi.drive(400.0)                                               # and it goes on from there
    assert taxi.update()["progress_m"] > after["progress_m"] + 200.0


def test_first_the_rough_route_then_the_finished_one(taxi):
    before = taxi.drive(900.0)
    seen, take = [], taxi.planner._take
    taxi.planner._take = lambda plan: (take(plan), seen.append(taxi.update()))
    taxi.hp = "V3"
    taxi.settle()
    assert len(seen) == 2
    for bar in seen:
        assert bar["progress_m"] == pytest.approx(before["progress_m"], abs=5.0) and bar["xrwy"] == before["xrwy"]


@pytest.mark.parametrize("answered", [True, False])
def test_the_holding_point_changed_twice(taxi, answered):
    before = taxi.drive(900.0)
    taxi.hp = "V3"
    taxi.settle() if answered else taxi.update()
    taxi.hp = "V4"
    after = taxi.settle()
    assert after["progress_m"] == pytest.approx(before["progress_m"], abs=5.0)
    assert after["total_m"] == pytest.approx(before["total_m"], abs=5.0)
    assert names(after) == names(before) and after["xrwy"] == before["xrwy"]


def test_another_runway_starts_as_before(taxi):
    taxi.drive(3000.0)
    taxi.rwy, taxi.hp = "18R", None
    bar = taxi.settle()
    new = fresh_plan(taxi)
    assert bar["progress_m"] < 100.0 and taxi.planner.plan["path"] == new["path"]
    assert bar["total_m"] == pytest.approx(new["total"], abs=1.0)


def sound(t, bar):
    """What the bar and the map draw from."""
    segs = bar["segments"]
    assert segs[0]["from_m"] == 0.0 and all(a["to_m"] == b["from_m"] for a, b in zip(segs, segs[1:]))
    assert all(s["to_m"] > s["from_m"] for s in segs)
    assert sum(s["to_m"] - s["from_m"] for s in segs) == pytest.approx(bar["total_m"], abs=0.2)
    assert all(0.0 <= m <= bar["total_m"] for m in [m for _r, m in bar.get("xrwy", [])] + bar.get("hard", []))
    assert len(bar.get("hard", [])) == len(bar.get("hard_map", []))


def roll_on(t, points, start):
    """Along a line of the old route from start metres on, whatever the route is now: every bar on the way."""
    bars = []
    for m in range(int(start), int(ownroute.length_of(points)), 15):
        a, b = ownroute.cut(points, m, m + 5.0)[:2]
        t.here = live(t.net, a, math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360.0)
        t.planner.next_at = 0.0                                     # seconds apart in the sim
        t.update()
        t.planner.wait()                                            # a new plan, if one was asked
        bars.append(t.update())
        if isinstance(bars[-1], dict):                              # the line on the map belongs to this route
            assert t.planner.line(bars[-1]["route_id"])["route_id"] == bars[-1]["route_id"]
    return bars


@pytest.mark.parametrize("hp", ["V3", None])
def test_rolling_past_the_new_holding_point_to_the_old_one(taxi, hp):
    old_line = list(taxi.planner.plan["points"])
    before = taxi.drive(900.0)
    here = ownroute.nearest_on(old_line, taxi.net.proj(taxi.here["lat"], taxi.here["lon"]))[1]
    taxi.hp = "V3"
    changed = taxi.settle()
    ids, bars = {changed["route_id"]}, [before, changed]
    for bar in roll_on(taxi, old_line, here):
        if not isinstance(bar, dict):
            break
        ids.add(bar["route_id"])
        bars.append(bar)
    assert len(ids) > 1                                             # it was planned again, off the V3 route
    for a, b in zip(bars, bars[1:]):
        assert b["progress_m"] >= a["progress_m"] - 5.0
        sound(taxi, b)
    last = bars[-1]
    assert last["progress_m"] > before["progress_m"] + 700.0
    assert names(last)[:len(names(before)) - 1] == names(before)[:-1]    # the driven taxiways stay, V4 ahead does not
    assert last["xrwy"] == before["xrwy"] and last["hard"][0] == before["hard"][0]


def test_a_box_ahead_still_answers_after_the_change(taxi):
    taxi.drive(3000.0)
    taxi.hp = "V3"
    bar = taxi.settle()
    boxes = [s for s in bar["segments"] if s.get("change")]
    assert boxes
    for n, box in enumerate(boxes, 1):
        taxi.planner.ask(n, bar["route_id"], box["from_m"], "")
        for _ in range(3):
            answer = taxi.planner.answer(n)
            taxi.planner.wait()
        assert answer["state"] in ("list", "no") and answer.get("text") != "The route has changed", (box, answer)
    assert answer["state"] == "list" and answer["hold"] and [o["name"] for o in answer["options"]] == ["V4"]


def test_off_the_route_without_another_holding_point_starts_as_before(taxi):
    old_line = list(taxi.planner.plan["points"])                    # to V4
    start = taxi.net.stands["B24"]
    taxi.hp, taxi.here = "V3", live(taxi.net, taxi.net.proj(start[0], start[1]), start[2], 0.0)
    taxi.settle()                                                   # V3 chosen at the stand, nothing driven yet
    bars = [b for b in roll_on(taxi, old_line, 0.0) if isinstance(b, dict)]
    assert any(a["route_id"] != b["route_id"] and b["progress_m"] < 200.0 < a["progress_m"] - 7000.0
               for a, b in zip(bars, bars[1:]))


def hand_plan(points, s0=0.0, marks=None):
    """A plan along straight pieces, in metres, as far as the join and the bar need it."""
    n = len(points) - 1
    cum = [ownroute.length_of(points[:i + 1]) for i in range(n)]
    pieces = {(int(points[0][0]) * 100 + i, True): (0.0, 0.0, "A") for i in range(n)}
    return {"net": SimpleNamespace(pieces=pieces), "path": list(pieces), "chain": list(points), "points": list(points),
            "s0": s0, "s": s0, "total": ownroute.length_of(points) - s0, "cum": cum, "marks": marks or {}, "line": {}}


def roll(planner, plan, places):
    return [planner.progress(plan, *p) for p in places]


def test_a_new_route_back_over_the_driven_taxiway_never_steps_back():
    planner, old = ownroute.Planner(), hand_plan([(0.0, 0.0), (1000.0, 0.0)])
    roll(planner, old, [(x, 0.0) for x in range(0, 601, 10)])
    new = hand_plan([(600.0, 0.0), (700.0, 0.0), (300.0, 0.0), (300.0, 300.0)])     # out, back over the driven part, off
    plan = ownroute.keep_driven(old, new)
    places = [(x, 0.3) for x in range(580, 701, 8)] + [(x, -0.3) for x in range(700, 299, -8)]
    bar = roll(planner, plan, places)
    assert all(a <= b <= a + 25.0 for a, b in zip(bar, bar[1:])), bar
    assert bar[0] == pytest.approx(600.0, abs=1.0)
    assert bar[-1] == pytest.approx(600.0 + 100.0 + 400.0, abs=10.0)


def test_off_the_route_and_back_the_progress_does_not_step_back():
    planner, old = ownroute.Planner(), hand_plan([(0.0, 0.0), (1000.0, 0.0)])
    roll(planner, old, [(x, 0.0) for x in range(0, 601, 10)] + [(600.0, y) for y in (10.0, 40.0)])
    roll(planner, old, [(650.0, 40.0)])                                             # further than the last place on it
    plan = ownroute.keep_driven(old, hand_plan([(590.0, 20.0), (590.0, 400.0)]))    # it turned back
    assert planner.progress(plan, 590.0, 20.0) >= 650.0
    assert plan["total"] == pytest.approx(planner.progress(plan, 590.0, 20.0) + 380.0, abs=1.0)


def test_a_mark_at_the_end_is_never_beyond_the_total():
    planner, old = ownroute.Planner(), hand_plan([(0.0, 0.0), (1000.0, 0.0)])
    roll(planner, old, [(x, 0.0) for x in range(0, 601, 10)])
    for tenth in range(10):
        new = hand_plan([(600.0 + tenth * 0.013, 0.0), (900.0 + tenth * 0.029, 0.0)])
        new["marks"] = {"hard": [round(new["total"], 1)], "hard_map": [(0, 0, 0, 0)]}
        plan = ownroute.keep_driven(old, new)
        assert plan["marks"]["hard"][-1] <= round(plan["total"], 1)

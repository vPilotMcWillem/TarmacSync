"""Hard holding points and crossed runways that come with the route file: taxi bar and map."""
import math
import time

import TarmacSync.main as TS
from TarmacSync.TarmacSync_lib import airmap
from TarmacSync.TarmacSync_lib.tests.test_tarmacsync import FakeImgui, plugin

KY = 111320.0


def taxi(**more):
    return dict({"kind": "departure", "icao": "TEST", "total_m": 800.0, "progress_m": 100.0, "start": {}, "end": {},
                 "segments": [{"name": "A", "from_m": 0, "to_m": 400}, {"name": "B", "from_m": 400, "to_m": 800}]}, **more)


def test_the_bar_shows_a_sign_at_each_crossed_runway():
    plain, im = FakeImgui(), FakeImgui()
    TS.draw_taxi_bar(plain, taxi(), 10)
    TS.draw_taxi_bar(im, taxi(xrwy=[["18C/36C", 300.0]]), 10)
    assert "xRWY 18C/36C" in im.texts and "A" in im.texts and "B" in im.texts
    assert [w for w in im.texts if w != "xRWY 18C/36C"] == plain.texts
    assert TS.taxi_shown(taxi(), 0, 10)[0] != TS.taxi_shown(taxi(xrwy=[["18C/36C", 300.0]]), 0, 10)[0]


def test_marks_come_from_the_route_file_only_for_this_airport_and_on_our_line(tmp_path):
    p = plugin(tmp_path)
    east = lambda m: (0.0, m / KY)
    p.map_route = lambda t: {"lines": [[east(0), east(800)]]}
    file = {"icao": "TEST", "hard": [{"rwy": "09/27", "at": list(east(250)), "to": list(east(260))}],
            "crossings": [{"rwy": "09/27", "at": list(east(300))}, {"rwy": "18/36", "at": [0.01, 0.001]}]}
    t = taxi()
    p.route_marks(t, file)
    assert len(t["hard"]) == 1 and abs(t["hard"][0] - 250.0) < 1.0
    assert t["hard_map"] == [(*east(250), *east(260))]
    assert t["xrwy"][0][0] == "09/27" and abs(t["xrwy"][0][1] - 300.0) < 1.0 and len(t["xrwy"]) == 1
    t = taxi()                                      # hard points alone; one far from our line is left out
    p.route_marks(t, {"icao": "TEST", "hard": file["hard"] + [{"rwy": "18/36", "at": [0.01, 0.001], "to": [0.01, 0.002]}]})
    assert len(t["hard"]) == 1 and abs(t["hard"][0] - 250.0) < 1.0 and "xrwy" not in t
    for other in ({}, dict(file, icao="ELSE"), {"icao": "TEST", "clearance": "needed"}):
        t = taxi()
        p.route_marks(t, other)
        assert t == taxi()


def test_the_map_has_yellow_stripes_at_hard_points_and_red_ones_elsewhere():
    data = {"proj": airmap.projection((0.0, 0.0))}
    marks = airmap.hard_marks(data, [(0.0, 100 / KY, 0.0, 110 / KY)])
    (p, (ux, uy)), = marks
    assert math.dist(p, (100.0, 0.0)) < 1.0 and abs(ux - 1.0) < 1e-6 and abs(uy) < 1e-6
    red = [((105.0, 0.0), (1.0, 0.0)), ((300.0, 0.0), (1.0, 0.0))]
    found = airmap.all_stripes(red, marks)
    assert [(q[0], c) for q, _u, c, _w in found] == [(300.0, airmap.STRIPES), (p[0], airmap.HARD_STRIPES)] and found[1][3] < 2.0
    assert airmap.all_stripes(red, []) == [(q, u, airmap.STRIPES, 2.0) for q, u in red]


def test_no_name_covers_a_hard_stripe_and_no_name_is_lost_for_it():
    view = airmap.View((0.0, 0.0), 0.0, 100.0, (0.0, 0.0, 400.0, 400.0))
    at, width = view.point((0.0, 0.0)), lambda text: 20.0
    found = airmap.place_names(view, [("W5", (0.0, 0.0), "route")], (), width, (-100.0, -100.0, 5.0), keep=[(0.0, 0.0)])
    (_t, x, y, w, _k, _p), = found
    assert abs(x - at[0]) - w >= airmap.STRIPE_PX or abs(y - at[1]) - airmap.sign_half(airmap.LETTER_PX) >= airmap.STRIPE_PX


def test_the_crossing_sign_takes_no_taxiway_name_away():
    plain, im = FakeImgui(), FakeImgui()
    pieces = [{"name": "A", "from_m": 0, "to_m": 500}, {"name": "W5", "from_m": 500, "to_m": 560},
              {"name": "B", "from_m": 560, "to_m": 800}]
    TS.draw_taxi_bar(plain, taxi(segments=pieces), 10)
    TS.draw_taxi_bar(im, taxi(segments=pieces, xrwy=[["18C/36C", 530.0]]), 10)
    assert "W5" in plain.texts and [w for w in im.texts if w != "xRWY 18C/36C"] == plain.texts


class Recorder(FakeImgui):
    """Keeps every line of the bar and every filled box (the signs)."""
    def __init__(self):
        super().__init__()
        self.lines, self.rects = [], []

    def get_color_u32_rgba(self, *c):
        return c

    def add_line(self, *a):
        self.lines.append(a)

    def add_rect_filled(self, *a):
        self.rects.append(a)


def drawn(**more):
    im = Recorder()
    TS.draw_taxi_bar(im, taxi(**more), 10)
    return im


def bar_line(im):
    """Left and right end of the progress bar: the longest level line."""
    return max(((a[0], a[2]) for a in im.lines if a[1] == a[3]), key=lambda e: e[1] - e[0])


def stripes(im, plain):
    """x of the lines that are there only because of the hard points."""
    return sorted(a[0] for a in im.lines if a not in plain.lines)


def test_a_hard_point_is_a_double_yellow_stripe_at_its_place():
    plain, im = drawn(), drawn(hard=[200.0])
    left, right = stripes(im, plain)
    grey, = [a for a in plain.lines if a[0] == a[2]]              # the mark between A and B, at 400 m
    start, end = bar_line(plain)
    assert abs((left + right) / 2.0 - (start + (end - start) * 0.25)) < 0.01 and 0 < right - left < 12
    new = [a for a in im.lines if a not in plain.lines]
    assert all(a[0] == a[2] and (a[1], a[3]) == (grey[1], grey[3]) and a[4] == TS.BAR_YELLOW and grey[4] == TS.BAR_GREY for a in new)
    assert [a for a in im.lines if a in plain.lines] == plain.lines      # grey marks and line unchanged
    assert im.texts == plain.texts and im.rects == plain.rects
    assert drawn(hard=[]).lines == plain.lines
    assert TS.taxi_shown(taxi(), 0, 10)[0] != TS.taxi_shown(taxi(hard=[200.0]), 0, 10)[0]


def test_a_stripe_is_never_under_a_sign_or_the_end_dot():
    cross = [["18C/36C", 330.0]]
    plain, im = drawn(xrwy=cross), drawn(xrwy=cross, hard=[300.0])
    sign, = [r for r in im.rects if r not in drawn().rects]
    assert max(stripes(im, plain)) + 2 < sign[0]
    end = bar_line(drawn())[1]
    assert max(stripes(drawn(hard=[800.0]), drawn())) + 1 < end - 9

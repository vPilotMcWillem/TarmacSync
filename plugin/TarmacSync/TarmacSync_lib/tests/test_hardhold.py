"""Hard holding points and crossed runways that come with the route file: taxi bar and map."""
import math
import time

import pytest

import TarmacSync.main as TS
from TarmacSync.TarmacSync_lib import airmap, barcanvas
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
    # W5 is not the taxiway of now and its short piece has no room beside the runway's name: it is left out (E13), no other
    assert "W5" in plain.texts and [w for w in im.texts if w != "xRWY 18C/36C"] == [w for w in plain.texts if w != "W5"]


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
    ly = next(a[1] for a in plain.lines if a[1] == a[3])
    start, end = bar_line(plain)
    assert abs((left + right) / 2.0 - (start + (end - start) * 0.25)) < 0.01 and 0 < right - left < 12
    new = [a for a in im.lines if a not in plain.lines]
    assert all(a[0] == a[2] and (a[1] + a[3]) / 2.0 == ly and a[3] - a[1] == 24 and a[4] == TS.BAR_YELLOW for a in new)
    assert [a for a in im.lines if a in plain.lines] == plain.lines      # the line itself unchanged
    assert im.texts == plain.texts and im.rects == plain.rects
    assert drawn(hard=[]).lines == plain.lines
    assert TS.taxi_shown(taxi(), 0, 10)[0] != TS.taxi_shown(taxi(hard=[200.0]), 0, 10)[0]


class Dots(Recorder):
    def __init__(self):
        super().__init__()
        self.circles = []

    def add_circle_filled(self, *a):
        self.circles.append(a)


def test_a_change_of_taxiway_is_a_small_grey_dot_and_no_stripe():
    pieces = [{"name": "A", "from_m": 0, "to_m": 300}, {"name": "B", "from_m": 300, "to_m": 500}, {"name": "C", "from_m": 500, "to_m": 800}]

    def dots(**more):
        im = Dots()
        TS.draw_taxi_bar(im, taxi(segments=pieces, **more), 10)
        return im, sorted(c[0] for c in im.circles if c[3] == TS.BAR_GREY and c[2] < 9)

    im, at = dots()
    start, end = bar_line(im)
    assert at == pytest.approx([start + (end - start) * m / 800.0 for m in (300, 500)])
    assert not [a for a in im.lines if a[0] == a[2]]                              # nothing across the line
    hard, at_hard = dots(hard=[300.0])                                            # a holding point where A becomes B
    assert at_hard == at[1:] and len([a for a in hard.lines if a[0] == a[2] and a[4] == TS.BAR_YELLOW]) == 2
    assert dots(xrwy=[["18C/36C", 500.0]])[1] == at[:1]                           # a crossed runway where B becomes C


def test_a_stripe_is_never_under_a_sign_or_the_end_dot():
    cross = [["18C/36C", 330.0]]
    plain, im = drawn(xrwy=cross), drawn(xrwy=cross, hard=[300.0])
    ly = next(a[1] for a in plain.lines if a[1] == a[3])
    runway, = [r for r in im.rects if r not in drawn().rects and r[1] < ly < r[3]]       # the narrow runway on the line
    assert max(stripes(im, plain)) + 2 < runway[0]
    end = bar_line(drawn())[1]
    assert max(stripes(drawn(hard=[800.0]), drawn())) + 1 < end - 9


class Picture(barcanvas.Canvas):
    """The real canvas, keeping the lines and boxes it is asked for."""
    def __init__(self, w=544, h=65):
        super().__init__(w, h)
        self.lines, self.rects = [], []

    def add_line(self, *a):
        self.lines.append(a)
        super().add_line(*a)

    def add_rect_filled(self, *a):
        self.rects.append(a)
        super().add_rect_filled(*a)


def real(progress, hard, xrwy, total=6703.8, names=(("C3", 0.0), ("W5", 3911.1), ("Z", 4474.1)), size=(544, 65), **more):
    """A departure as flown at EHAM; returns the picture, the aircraft box, the line's x(m) and its height."""
    pieces = [{"name": n, "from_m": a, "to_m": b} for (n, a), b in zip(names, [a for _n, a in names[1:]] + [total])]
    t = {"kind": "departure", "icao": "EHAM", "total_m": total, "progress_m": progress, "segments": pieces,
         "start": {"label": "B24", "sub": "STAND"}, "end": {"label": "RWY 36L", "sub": "HOLD V4"}, "hard": hard, "xrwy": xrwy}
    im = Picture(*size)
    hits = TS.draw_taxi_bar(im, t, 0)
    x0, x1, ly, _r = im.plane_box
    plane = im.plane_at(progress / total)
    assert hits[-1][:4] == pytest.approx(plane, abs=0.01)           # the click is where the symbol is
    return im, plane, lambda m: x0 + (x1 - x0) * m / total, ly


def stripe(im):
    """(left edge, right edge) of each double yellow stripe."""
    up = sorted((a[0], a[5]) for a in im.lines if a[0] == a[2] and a[4] == TS.BAR_YELLOW)
    return [(a[0] - a[1] / 2.0, b[0] + b[1] / 2.0) for a, b in zip(up[::2], up[1::2])]


def boxes(im, ly):
    """(runways on the line, boxes under the line)."""
    runways = [r for r in im.rects if r[1] < ly < r[3] and r[4] == TS.BAR_SLATE]
    return runways, [r for r in im.rects if r[1] > ly + 8]           # the row of the names


def apart(under):
    under = sorted(under)
    return all(a[2] <= b[0] for a, b in zip(under, under[1:]))


def test_aircraft_stripe_and_runway_each_at_their_place():
    im, plane, x, ly = real(3927.9, [3953.4, 6703.8], [["18C/36C", 4109.8]])
    left, right = stripe(im)[0]
    (runway,), under = boxes(im, ly)
    assert (left + right) / 2.0 == pytest.approx(x(3953.4), abs=0.01)
    assert (runway[0] + runway[2]) / 2.0 == pytest.approx(x(4109.8), abs=0.01) and 3 <= runway[2] - runway[0] <= 8
    assert plane[2] <= left and right < runway[0]
    assert "xRWY 18C/36C" in im.texts and "W5" in im.texts and apart(under)
    sign, = [r for r in under if r[4] == TS.BAR_SIGN_BLUE]
    assert sign[0] <= x(4109.8) <= sign[2]


def test_past_the_holding_point_the_aircraft_is_at_its_progress():
    im, plane, x, _ly = real(4300.0, [3953.4, 6703.8], [["18C/36C", 4109.8]])
    assert (plane[0] + plane[2]) / 2.0 == pytest.approx(x(4300.0), abs=0.01)


def test_two_runways_close_together_and_the_names_stay_apart():
    for names in ((("C3", 0.0), ("W5", 3911.1), ("Z", 4474.1)), (("A", 0.0), ("B", 2000.0), ("C", 6500.0))):
        for progress in (10.0, 3000.0, 4150.0, 6600.0):
            im, _plane, x, ly = real(progress, [3953.4, 6703.8], [["18C/36C", 4109.8], ["09/27", 4250.0]], names=names)
            runways, under = boxes(im, ly)
            signs = [r for r in under if r[4] == TS.BAR_SIGN_BLUE]
            assert len(runways) == 2 and len(signs) == 2 and apart(under)
            now = [n for n, a in names if a <= progress][-1]
            assert now in im.texts


def test_on_a_crowded_bar_no_box_leaves_the_line_or_covers_another():
    """An arrival that crosses just after the runway exit, and two crossings at the start: everything stays on the line."""
    cases = [(960, 83, (("V1", 0.0), ("A", 400.0), ("B", 3000.0)), [90.0], [["18C/36C", 180.0]]),
             (960, 83, (("C3", 0.0), ("W5", 3911.0), ("Z", 4474.0)), [10.0], [["18C/36C", 60.0], ["09/27", 200.0]]),
             (200, 45, (("C3", 0.0), ("W5", 3911.0), ("Z", 4474.0)), [20.0], [["18C/36C", 150.0], ["09/27", 300.0]])]
    for w, h, names, hard, xrwy in cases:
        im, _plane, x, ly = real(0.0, hard, xrwy, names=names, size=(w, h))
        runways, under = boxes(im, ly)
        signs = [r for r in under if r[4] == TS.BAR_SIGN_BLUE]
        assert len(runways) == len(xrwy) and apart(under)
        assert all(x(0.0) - 0.01 <= r[0] and r[2] <= x(6703.8) + 0.01 for r in signs)
        assert signs or w == 200                                        # only a very small bar has no room for a name


def test_an_aircraft_held_before_a_stripe_stays_on_the_line():
    im, plane, x, _ly = real(0.0, [10.0], [["18C/36C", 150.0]])
    assert (plane[0] + plane[2]) / 2.0 == pytest.approx(x(0.0), abs=0.01)

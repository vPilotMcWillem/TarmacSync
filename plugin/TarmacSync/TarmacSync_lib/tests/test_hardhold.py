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
    # E15: W5 has no room in its short piece beside the runway's name: it moves, it is not left out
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


# -- E15: every taxiway has its name, in the order of driving
ROUTE = (("A3", 253), ("A", 20), ("A3", 92), ("B", 4296), ("C", 568), ("C3", 122), ("W5", 563), ("Z", 61), ("V", 1725), ("V4", 563))
SHOWN = ["A3", "B", "C", "C3", "W5", "Z", "V", "V4"]          # A3 - 20 m of A - A3 is one taxiway A3
SIGN = "xRWY 18C/36C"


def route_taxi(route=ROUTE, progress=0.0, **more):
    pieces, at = [], 0.0
    for name, length in route:
        pieces.append({"name": name, "from_m": at, "to_m": at + length, "change": bool(pieces)})
        at += length
    return dict({"kind": "departure", "icao": "EHAM", "total_m": at, "progress_m": progress, "segments": pieces,
                 "start": {"label": "B24", "sub": "STAND"}, "end": {"label": "RWY 36L", "sub": "HOLD V4"},
                 "hard": [5539.0, at], "xrwy": [["18C/36C", 5689.0]]}, **more)


def row_of(t, w=936, h=68, over=None):
    """The real canvas: the (words, left, right) of the boxes under the line from left to right, and the click areas."""
    im = Picture(w, h)
    words, real_text = [], im.text_colored

    def keep(txt, *col):
        words.append((txt, im._cursor[0], im._cursor[1]))
        real_text(txt, *col)

    im.text_colored = keep
    hits = TS.draw_taxi_bar(im, t, 0, over=over)
    ly = im.plane_box[2] if "bare" not in t else 0
    under = sorted({(r[0], r[2]) for r in im.rects if r[1] > ly + 8})
    named = [next((q for q, x, y in words if a <= x <= b and y > ly + 8), "") for a, b in under]
    return [(q, a, b) for q, (a, b) in zip(named, under)], hits, im


def check(row, im):
    x0, x1 = im.plane_box[:2]
    assert all(x0 - 0.01 <= a < b <= x1 + 0.01 for _q, a, b in row)
    assert all(one[2] + 1.0 <= two[1] for one, two in zip(row, row[1:]))


def test_the_real_route_shows_every_name_in_order_and_the_crossing_as_one_taxiway():
    t = route_taxi()
    row, hits, im = row_of(t)
    check(row, im)
    assert [q for q, _a, _b in row] == ["GO"] + SHOWN[:5] + [SIGN] + SHOWN[5:]
    assert t == route_taxi()                                    # the data of the route stays as it was
    x0, x1, ly, _r = im.plane_box
    x = lambda m: x0 + (x1 - x0) * m / t["total_m"]
    on = lambda px, py: TS.on_taxiway((px, -py), (0, 0), hits)
    for i, g in enumerate(t["segments"]):                       # on the line each piece keeps its own number
        if g["change"]:
            assert on((x(g["from_m"]) + x(g["to_m"])) / 2.0, ly) == i
    box = {q: ((a + b) / 2.0, b - a) for q, a, b in row}
    low = max(r[3] for r in im.rects if r[1] > ly + 8) - 1
    assert on(box["A3"][0], low) == 2                           # the longest A3 that can be changed, not the longer first one
    fixed = route_taxi()
    for g in fixed["segments"][:3]:
        g["change"] = False
    _row, none, _im = row_of(fixed)
    assert TS.on_taxiway((box["A3"][0], -low), (0, 0), none) is None
    for q, i in (("B", 3), ("C", 4), ("C3", 5), ("W5", 6), ("Z", 7), ("V", 8), ("V4", 9)):
        assert on(box[q][0], low) == i, q
    colours = {r[4] for r in im.rects if r[0] == row[1][1] and r[1] > ly + 8}
    assert TS.BAR_YELLOW in colours
    for progress, yellow in ((260.0, True), (300.0, True), (400.0, False)):     # on A, on the second A3, on B
        row, _hits, im = row_of(route_taxi(progress=progress))
        assert (TS.BAR_YELLOW in {r[4] for r in im.rects if r[0] == row[1][1] and r[1] > ly + 8}) is yellow


def test_a_long_piece_between_the_same_name_stays():
    g = route_taxi((("B", 2000), ("N2", 315), ("B", 2000)))["segments"]
    assert [p["name"] for p in TS.shown_pieces(g)] == ["B", "N2", "B"]
    g = route_taxi((("A3", 90), ("A", 60), ("A3", 90), ("Q", 30), ("A3", 90)))["segments"]
    assert [(p["name"], p["parts"]) for p in TS.shown_pieces(g)] == [("A3", [0, 1, 2, 3, 4])]


def test_the_names_do_not_move_while_the_aircraft_does():
    first = row_of(route_taxi())[0]
    for progress in (100.0, 273.0, 3000.0, 5500.0, 8264.0):
        assert row_of(route_taxi(progress=progress))[0] == first, progress


def test_an_arrival_and_a_long_route_show_every_name():
    long = (("A3", 187), ("A", 20), ("A3", 92), ("B", 2134), ("N2", 316), ("B", 2034), ("C", 1763), ("Y", 2582),
            ("V", 1029), ("VS", 642), ("V4", 410))
    for w, h in ((936, 68), (1280, 83), (700, 60)):
        row, _hits, im = row_of(route_taxi(long, hard=[11208.0], xrwy=[]), w, h)
        check(row, im)
        assert [q for q, _a, _b in row] == ["GO", "A3", "B", "N2", "B", "C", "Y", "V", "VS", "V4"]
    t = route_taxi(tuple(reversed(ROUTE)), kind="arrival", start={"label": "RWY 36L"}, end={"label": "B24", "sub": "STAND"},
                   hard=[], xrwy=[["18C/36C", 2575.0]])
    row, _hits, im = row_of(t)
    check(row, im)
    assert [q for q, _a, _b in row if q != SIGN] == ["GO"] + SHOWN[::-1] and SIGN in [q for q, _a, _b in row]


TINY = (["A3", "B"], ["C", "C3"], ["V", "V4"])          # what fits on a bar 300 wide


def test_a_tiny_bar_keeps_the_taxiway_of_now_and_the_next_ones():
    """From now on as far as there is room; only when all ahead fit, the nearest ones behind; runways in what is left."""
    for progress, expected in ((0.0, TINY[0]), (5200.0, TINY[1]), (8000.0, TINY[2])):
        row, _hits, im = row_of(route_taxi(progress=progress), 300, 68)
        check(row, im)
        assert [q for q, _a, _b in row] == expected, progress


def test_a_runway_sign_stands_after_every_taxiway_that_starts_before_it():
    """By where the pieces start on the route, not by where their names would like to be."""
    route = ROUTE[:-2] + (("V", 2188), ("V4", 100))
    total = float(sum(length for _n, length in route))
    row, _hits, im = row_of(route_taxi(route, hard=[total], xrwy=[["18C/36C", total - 110.0]]))
    check(row, im)
    assert [q for q, _a, _b in row][-3:] == ["V", SIGN, "V4"]
    at = sum(length for _n, length in ROUTE[:6]) - 65.0           # W5 starts 65 m after this runway
    row, _hits, im = row_of(route_taxi(xrwy=[["09/27", at]]))
    check(row, im)
    assert [q for q, _a, _b in row] == ["GO"] + SHOWN[:4] + ["xRWY 09/27"] + SHOWN[4:]

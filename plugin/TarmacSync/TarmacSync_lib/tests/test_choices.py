"""The runways and stands that can be chosen in the bars themselves."""
import json
import os

import pytest
import test_ownroute as O
import test_tarmacsync as T
from TarmacSync import main as TS
from TarmacSync.TarmacSync_lib import choices

# 09/27 lies east-west, 18/36 north-south
FIELD = {"runways": [{"name": "09", "lat": 52.0, "lon": 4.0}, {"name": "18", "lat": 52.02, "lon": 4.0},
                     {"name": "27", "lat": 52.0, "lon": 4.03}, {"name": "36", "lat": 52.0, "lon": 4.0}],
         "stands": [{"name": n} for n in ["A%d" % i for i in range(1, 41)] + ["Cargo 7", "International Ramp 7"]]}


@pytest.mark.parametrize("wind, order, first", [
    ("270/20", ["27", "18", "36", "09"], ("headwind 20 kt", "")),
    ("180/10G25", ["18", "09", "27", "36"], ("headwind 10 kt", "")),
    ("210/10", ["18", "27", "09", "36"], ("headwind 9 kt", "crosswind 5 kt")),
])
def test_the_runway_with_the_most_headwind_comes_first(wind: str, order: list[str], first: tuple[str, str]) -> None:
    rows = choices.runway_rows(FIELD, wind)
    assert [r["name"] for r in rows] == order and (rows[0]["middle"], rows[0]["end"]) == first
    assert rows[-1]["middle"].startswith("tailwind")


@pytest.mark.parametrize("wind, title", [(None, "RWY TEST - no wind report:"), ("CALM", "RWY TEST - wind calm:"), ("VRB/3", "RWY TEST - wind VRB/3:")])
def test_without_a_wind_direction_nothing_is_made_up(wind: str | None, title: str) -> None:
    assert choices.runway_rows(FIELD, wind) == [{"name": n} for n in ("09", "18", "27", "36")]
    assert choices.runway_title("TEST", wind) == title


def test_a_runway_without_its_other_end_goes_by_its_number() -> None:
    assert choices.heading("24L", {"24L": {"lat": 52.0, "lon": 4.0}}) == 240.0 and choices.heading("N", {}) is None


def test_every_stand_can_be_reached_and_only_equal_numbers_keep_their_name() -> None:
    g = choices.grid(FIELD, 1.25, 3)
    assert g.labels[:2] == ("A1", "A2") and g.labels[-2:] == ("Cargo 7", "International ")
    assert g.rows == 3 < g.all_rows
    row, pad, seen = 26.0, 8.0, set()
    for scroll in range(g.all_rows):
        for line in range(g.rows):
            for column in range(g.columns):
                seen.add(choices.cell_at(g, scroll, pad + (column + 0.5) * g.cell, pad + (line + 1.5) * row, row, pad))
    assert seen - {None} == set(range(len(g.names)))
    assert choices.cell_at(g, 0, pad + 5, pad + 5, row, pad) is None        # the title
    assert g.first(99) == g.all_rows - 3 and g.first(-4) == 0


def open_list(p: TS.PythonInterface, t: dict, what: int, monkeypatch: pytest.MonkeyPatch, bar: str = "bar") -> dict:
    """Draw the bar, click its sign, and give the open list."""
    im = T.FakeImgui()
    monkeypatch.setattr(TS, "xp", T.FakeXp((400, 157, 1488, 41)))
    p.bar_taxi = t
    if bar == "bar":
        p.bar_hits = TS.draw_taxi_bar(im, t, 0)[:-1]
    else:
        p.fbar_hits = TS.draw_flight_bar(im, p.fbar_data)[:-1]
    p.choice_open(what, bar)
    return p.pick


def test_another_runway_from_the_blue_sign_gives_a_new_route(tmp_path, monkeypatch) -> None:
    p = O.plugin(tmp_path, monkeypatch)
    t = O.taxi(p, O.GATE)
    p.weather["EHAM"] = (TS.time.monotonic(), {"wind": "060/12"})
    pick = open_list(p, t, TS.RUNWAY, monkeypatch)
    assert pick["now"] == "24" and [r[0] for r in TS.pick_rows(pick)] == ["06", "24"] and "wind 060/12" in TS.pick_head(pick)
    p.pick_choose("06")
    assert p.pick is None and p.sel["dep"]["rwy"] == "06"
    assert O.taxi(p, O.GATE)["end"]["label"] == "RWY 06"
    with open(p.sel_path(), encoding="utf-8") as f:
        assert json.load(f)["dep"]["rwy"] == "06"


def test_another_gate_at_the_departure_is_the_planned_one_from_then_on(tmp_path, monkeypatch) -> None:
    p = O.plugin(tmp_path, monkeypatch)
    t = O.taxi(p, O.GATE)
    assert "wrong_stand" not in t
    pick = open_list(p, t, TS.STAND, monkeypatch)
    assert pick["side"] == "dep" and pick["state"] == "list" and pick["now"] == "C8"
    p.pick_choose("12")
    t = O.taxi(p, O.GATE)
    assert p.sel["dep"]["gate"] == "12" and t["wrong_stand"] == ("C8", "12")       # you are still on C8
    assert t["start"]["label"] == "C8"
    open_list(p, t, TS.STAND, monkeypatch)
    p.pick_choose("C8")
    assert "wrong_stand" not in O.taxi(p, O.GATE)


def _stand(name: str, size: str, use: str, cats: str = "jets") -> dict:
    return {"name": name, "lat": 0.0, "lon": 0.0, "hdg": 0.0, "kind": "tie_down", "size": size, "use": use, "cats": cats.split("|"), "airlines": []}


MIXED = {"stands": [_stand("G1", "A", "general_aviation", "props"), _stand("G2", "B", "general_aviation"), _stand("G3", "C", "general_aviation"),
                    _stand("H1", "A", "none", "helos"), _stand("C1", "C", "airline"), _stand("D1", "D", "airline"), _stand("E1", "E", "airline"),
                    _stand("F1", "F", "cargo"), _stand("M1", "C", "military"), _stand("X1", "", "")]}


@pytest.mark.parametrize("kind, names", [
    ("C172", ["G1", "G2", "X1"]), ("GLF5", ["G3", "X1"]), ("A321", ["C1", "D1", "X1"]), ("B77W", ["E1", "F1", "X1"]),
    ("C130", ["D1", "E1", "X1"]), ("ZZZZ", [s["name"] for s in MIXED["stands"]])])
def test_only_stands_that_suit_the_aircraft(kind: str, names: list[str]) -> None:
    assert [s["name"] for s in TS.aptdata.suited(MIXED, kind)] == names


def test_never_an_empty_list_when_nothing_suits() -> None:
    big = {"stands": [_stand("E1", "E", "airline"), _stand("E2", "E", "general_aviation")]}
    assert [s["name"] for s in TS.aptdata.suited(big, "C172")] == ["E2"]                       # bigger, but its own kind
    assert [s["name"] for s in TS.aptdata.suited({"stands": big["stands"][:1]}, "C172")] == ["E1"]
    assert [s["name"] for s in TS.aptdata.suited({"stands": MIXED["stands"][:1]}, "B77W")] == ["G1"]


def test_a_cessna_is_never_sent_to_an_airline_gate() -> None:
    assert {TS.aptdata.pick_stand({"stands": MIXED["stands"][:-1]}, "C172", "klm", seed) for seed in range(9)} == {"G1"}


def test_the_list_holds_the_suited_stands_and_the_chosen_one(tmp_path, monkeypatch) -> None:
    p = O.plugin(tmp_path, monkeypatch)
    p.state.aircraft = "C172"
    monkeypatch.setattr(TS, "xp", T.FakeXp((400, 157, 1488, 41)))
    monkeypatch.setattr(p, "ready_airport", lambda side: MIXED)
    p.sel["arr"] = {"stand": "E1"}
    p.pick = {"side": "arr", "box": TS.STAND, "state": "list"}
    p.choice_fill()
    assert p.pick["grid"].names == ("G1", "G2", "E1", "X1") and p.pick["title"].endswith(" for C172:")
    p.state.aircraft = "B77W"
    monkeypatch.setattr(p, "ready_airport", lambda side: {"stands": MIXED["stands"][:3]})
    p.choice_fill()
    assert p.pick["grid"].names == ("G1", "G2", "G3") and p.pick["title"].endswith("too small for B77W:")


def test_runways_with_tailwind_are_greyed_out() -> None:
    rows = [{"name": "24", "middle": "headwind 10 kt", "right": "crosswind 2 kt"}, {"name": "06", "middle": "tailwind 10 kt", "right": "crosswind 2 kt"},
            {"name": "09", "middle": "tailwind 9 kt", "right": "crosswind 3 kt"}]
    seen: list[tuple] = []

    class Seen(TS.barcanvas.Canvas):
        def text_colored(self, words, *colour):
            seen.append((words, colour))

    TS.draw_pick(Seen(400, 200, False, 0.5), {"state": "list", "name": "", "title": "RWY", "options": rows, "now": "09"}, None)
    colours = dict(seen)
    assert colours["24"] == colours["headwind 10 kt"] == TS.BAR_INK
    assert colours["06"] == colours["tailwind 10 kt"] == colours["tailwind 9 kt"] == TS.PICK_DIM
    assert colours["09"] == TS.BAR_YELLOW                                                      # the chosen one stays yellow


def test_another_stand_while_taxiing_in(tmp_path, monkeypatch) -> None:
    p = O.plugin(tmp_path, monkeypatch, O.ofp("EKCH", "EHAM", arr_rwy="24", gate="", arr_gate="12"))
    for _ in range(5):
        O.taxi(p, O.at(52.05, 4.0, 140.0, hdg=180.0, ground=False))
    t = O.taxi(p, O.at(52.0185, 4.0000, 40.0, hdg=180.0))
    pick = open_list(p, t, TS.STAND, monkeypatch)
    assert pick["side"] == "arr" and pick["now"] == "12" and "C8" in pick["grid"].names
    assert not any(h[4] == TS.RUNWAY for h in p.bar_hits)                    # you have landed on it
    p.pick_choose("C8")
    p.own.next_at = 0.0
    t = O.taxi(p, O.at(52.0180, 4.0000, 30.0, hdg=180.0))
    assert p.sel["arr"]["stand"] == "C8" and t["end"] == {"label": "C8", "sub": "STAND"}


def test_the_flight_bar_chooses_the_arrival_runway_exit_and_stand(tmp_path, monkeypatch) -> None:
    p = O.plugin(tmp_path, monkeypatch, O.ofp("EKCH", "EHAM", arr_rwy="24", gate="", arr_gate="12"))
    O.taxi(p, O.at(52.05, 4.0, 140.0, ground=False))
    p.fbar_data = TS.flight_bar_data(p.state.plan, None, None, p.sel["arr"])
    assert dict(p.fbar_data["fields"])["ARR RWY"] == "24" and dict(p.fbar_data["fields"])["STAND"] == "12"
    pick = open_list(p, {"kind": "departure"}, TS.RUNWAY, monkeypatch, "fbar")
    assert pick["side"] == "arr"
    p.pick_choose("06")
    assert p.sel["arr"]["rwy"] == "06" and p.sel["dep"].get("rwy") != "06"
    pick = open_list(p, {}, TS.EXIT, monkeypatch, "fbar")
    if pick["state"] == "list":
        assert TS.pick_rows(pick)[0][0] == "auto" and pick["now"] == "auto"
        p.pick_choose("auto")
        assert p.sel["arr"]["exit"] == ""


def test_with_a_tarmacpilot_route_file_our_signs_stay_clickable(tmp_path, monkeypatch) -> None:
    p = O.plugin(tmp_path, monkeypatch)
    p.cfg["tarmacpilot"] = True
    O.tp_route(p, end={"label": "RWY 24"}, start={"label": "C8", "sub": "STAND"})
    O.taxi(p, O.GATE)
    t = p.taxi_now(O.GATE, None)
    assert t["source"] == "tarmacsync" and len(TS.draw_taxi_bar(T.FakeImgui(), t, 0)) > 1
    assert os.path.exists(os.path.join(p.root, TS.TAXI_FILE))


# -- the lists keep to their own bar: centred on it, never wider, nothing cut off
NARROW = (100, 400, 733, 1400)
SCREEN = (0, 1440, 2560, 0)
WINDY = [{"name": "%02d%s" % (n, side), "middle": "%s %d kt" % ("headwind" if n < 18 else "tailwind", n), "end": "crosswind 12 kt"}
         for n in (6, 18, 24) for side in ("L", "C", "R", "")]
TITLE = "RWY EHAM - wind 060/12G25:"


def bars(wide: int) -> list[tuple[int, int, int, int]]:
    """A bar of this width at the left edge, in the middle and at the right edge of the screen."""
    return [(left, 700, left + wide, 645) for left in (0, 900, 2560 - wide)]


class Drawn(TS.barcanvas.Canvas):
    """The real canvas, noting where every word stands."""

    def __init__(self, geo: tuple) -> None:
        super().__init__(geo[2] - geo[0], geo[1] - geo[3])
        self.words: list[tuple[str, float, float, float, float]] = []

    def text_colored(self, words, *colour):
        (x, y), (w, h) = self._cursor, self.calc_text_size(words)
        self.words.append((words, x, y, w, h))
        super().text_colored(words, *colour)

    def inside(self) -> None:
        for words, x, y, w, h in self.words:
            assert x >= 0 and y >= 0 and x + w <= self.w + 1 and y + h <= self.h, (words, x, w, self.w)
            assert h >= TS.barcanvas.LINE_H * 0.6, words                       # still readable
        for a in self.words:
            for b in self.words:
                assert a is b or a[2] != b[2] or a[1] + a[3] <= b[1] + 1 or b[1] + b[3] <= a[1] + 1, (a, b)


def keeps_to(geo: tuple, bar: tuple) -> None:
    assert bar[0] <= geo[0] < geo[2] <= bar[2], (geo, bar)
    assert abs((geo[0] + geo[2]) - (bar[0] + bar[2])) <= 1, (geo, bar)         # from the middle of the bar outward
    assert geo[1] == bar[3] - 4 or geo[3] == bar[1] + 4                        # below the bar, or above it


def at_row(geo: tuple, row: int, head: int) -> tuple[float, float]:
    return (geo[0] + geo[2]) / 2.0, geo[1] - TS.PICK_PAD - (head + row + 0.5) * TS.PICK_ROW


@pytest.mark.parametrize("wide", NARROW)
@pytest.mark.parametrize("options", [WINDY[:1], WINDY, [{"name": "09"}]])
def test_the_runway_list_is_centred_under_its_bar_and_stays_within(wide: int, options: list) -> None:
    for bar in bars(wide):
        pick = {"state": "list", "box": TS.RUNWAY, "name": "", "title": TITLE, "options": options, "now": ""}
        geo = TS.pick_geo(pick, bar, (0, 0, 20, 20, TS.RUNWAY), SCREEN)
        keeps_to(geo, bar)
        canvas = Drawn(geo)
        TS.draw_pick(canvas, pick, None)
        canvas.inside()
        written = " ".join(w[0] for w in canvas.words)
        assert all(part in written for part in TITLE.split()) and all(o["name"] in written for o in options)
        head = len({w[2] for w in canvas.words}) - len(options)
        for number in (0, len(options) - 1):
            assert TS.pick_row_at(pick, at_row(geo, number, head), geo) == number
            assert any(w[0] == options[number]["name"] and w[2] // TS.PICK_ROW == head + number for w in canvas.words)
        assert TS.pick_geo(pick, bar, (0, 0, 20, 20, TS.RUNWAY), SCREEN) == geo      # the next tick: no jump


def test_a_narrow_list_still_tells_head_tail_and_crosswind_apart() -> None:
    pick = {"state": "list", "box": TS.RUNWAY, "name": "", "title": TITLE, "options": [WINDY[0], WINDY[-1]], "now": ""}
    canvas = Drawn(TS.pick_geo(pick, bars(100)[1], (0, 0, 20, 20, TS.RUNWAY), SCREEN))
    TS.draw_pick(canvas, pick, None)
    assert {"H6", "T24", "X12"} <= {w[0] for w in canvas.words}
    pick.pop("room")
    wide = Drawn(TS.pick_geo(pick, bars(1400)[1], (0, 0, 20, 20, TS.RUNWAY), SCREEN))
    TS.draw_pick(wide, pick, None)
    assert {"headwind 6 kt", "tailwind 24 kt", "crosswind 12 kt", TITLE} <= {w[0] for w in wide.words}


@pytest.mark.parametrize("wide", NARROW)
@pytest.mark.parametrize("names", [["C%d" % i for i in range(1, 6)], ["A%d" % i for i in range(1, 231)],
                                   ["7", "Cargo 7", "International Ramp 7"]])
@pytest.mark.parametrize("title", ["Stand EHAM for C172:", "Stand ENGM - too small for B77W:"])
def test_the_stands_are_centred_under_their_bar_and_stay_within(wide: int, names: list[str], title: str) -> None:
    for bar in bars(wide):
        natural = choices.grid({"stands": [{"name": n} for n in names]}, TS.PICK_SCALE, 14)
        pick = {"state": "list", "box": TS.STAND, "name": "", "title": title, "options": [], "now": "", "grid": natural}
        geo = TS.pick_geo(pick, bar, (0, 0, 20, 20, TS.STAND), SCREEN)
        keeps_to(geo, bar)
        g, shown = pick["grid"], []
        assert g.columns <= natural.columns and g.names == natural.names
        for scroll in (0, g.first(len(names))):
            canvas = Drawn(geo)
            choices.draw_grid(canvas, g, title, "", scroll, None, g.scale, TS.PICK_ROW, TS.PICK_PAD)
            canvas.inside()
            assert all(part in " ".join(w[0] for w in canvas.words) for part in title.split())
            for label, x, y, w, h in canvas.words[g.head:]:
                number = TS.pick_row_at(dict(pick, scroll=scroll), (geo[0] + x + w / 2.0, geo[1] - y - h / 2.0), geo)
                assert g.labels[number] == label
                shown.append(number)
        assert min(shown) == 0 and max(shown) == len(names) - 1                  # first and last can be clicked
    if wide >= 1400:
        assert g.columns == natural.columns and g.scale == TS.PICK_SCALE


@pytest.mark.parametrize("wide", NARROW)
def test_a_list_at_a_taxiway_stays_at_it_but_not_beside_the_bar(wide: int) -> None:
    for bar in bars(wide):
        for x in (0, wide - 20):
            pick = {"state": "list", "box": 300.0, "name": "A", "options": [{"name": "B", "extra": 200, "crosses": ["09/27", "18/36"]}]}
            geo = TS.pick_geo(pick, bar, (x, 0, x + 20, 20, 1), SCREEN)
            if wide > 100:                  # on the smallest bar rather readable than inside
                assert bar[0] <= geo[0] < geo[2] <= bar[2]
            canvas = Drawn(geo)
            TS.draw_pick(canvas, pick, None)
            canvas.inside()
    bar = bars(1400)[1]
    geo = TS.pick_geo(pick, bar, (600, 0, 620, 20, 1), SCREEN)
    assert abs((geo[0] + geo[2]) / 2.0 - (bar[0] + 610)) <= 1


@pytest.mark.parametrize("font", [100, 200])
def test_the_first_picture_of_a_list_is_already_in_its_place(tmp_path, monkeypatch, font: int) -> None:
    """Nothing is drawn before the list has its place, and drawing it moves nothing."""
    p = O.plugin(tmp_path, monkeypatch)
    p.cfg["bar_font"] = font
    pick = open_list(p, O.taxi(p, O.GATE), TS.STAND, monkeypatch)
    x, shown = TS.xp, []
    p.pick_win = type("W", (), {"windowID": 1, "ready": lambda s: True, "show": lambda s, *a: shown.append(a[0]), "scrolled": 0,
                                "clicked": False, "is_window_hovered": lambda s: False, "failed": lambda s, e: pytest.fail(repr(e))})()
    p.pick_draw(1, None)
    assert shown == []                                                          # not at the place of another list
    p.bar_win, p.bar_shown, p.pick_shown = p.pick_win, True, True
    bar = x.geo
    monkeypatch.setattr(p, "bar_win", type("B", (), {"windowID": 2})())
    x.getWindowGeometry = lambda wid: bar if wid == 2 else x.list
    x.setWindowGeometry = lambda wid, *geo: setattr(x, "list", geo)
    x.list = (0, 10, 10, 0)
    p.pick_tick()
    first = x.list
    keeps_to(first, bar)
    p.pick_draw(1, None)
    p.pick_tick()
    assert shown == [first] and x.list == first and pick["grid"].names

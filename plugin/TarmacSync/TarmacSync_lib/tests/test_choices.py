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


def test_with_tarmacpilots_route_the_signs_are_not_to_click(tmp_path, monkeypatch) -> None:
    p = O.plugin(tmp_path, monkeypatch)
    p.cfg["tarmacpilot"] = True
    O.tp_route(p, end={"label": "RWY 24"}, start={"label": "C8", "sub": "STAND"})
    t = p.taxi_now(O.GATE, None)
    assert t["source"] == "tarmacpilot" and [h[4] for h in TS.draw_taxi_bar(T.FakeImgui(), t, 0)] == [TS.PLANE]
    assert os.path.exists(os.path.join(p.root, TS.TAXI_FILE))

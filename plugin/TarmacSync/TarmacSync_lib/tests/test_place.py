"""The airport loaded in X-Plane comes first, the SimBrief plan second."""
from types import SimpleNamespace

import pytest

from TarmacSync import main as TS

FIELDS = {"EHAM": (52.308, 4.764), "EDDM": (48.354, 11.786), "KATL": (33.637, -84.428), "GA99": (33.640, -84.430), "XEHAM": (52.309, 4.765)}


class Nav:
    """X-Plane's list of airports."""
    NAV_NOT_FOUND = -1
    Nav_Airport, MSG_AIRPORT_LOADED, MSG_PLANE_LOADED = 1, 103, 102

    def __init__(self) -> None:
        self.rows = [SimpleNamespace(navAidID=k, latitude=v[0], longitude=v[1]) for k, v in FIELDS.items()]
        self.asked = 0

    def findNavAid(self, name, code, lat, lon, freq, kind):
        self.asked += 1
        rows = [i for i, r in enumerate(self.rows) if not code or code == r.navAidID]
        return -1 if not rows else min(rows, key=lambda i: TS.aptdata.distance_m(lat, lon, self.rows[i].latitude, self.rows[i].longitude))

    def getNavAidInfo(self, ref): return self.rows[ref]
    def findFirstNavAidOfType(self, kind): return 0
    def findLastNavAidOfType(self, kind): return len(self.rows) - 1


@pytest.fixture
def rig(tmp_path, monkeypatch):
    nav = Nav()
    monkeypatch.setattr(TS, "xp", nav)
    p = TS.PythonInterface()
    p.root = p.state.root = str(tmp_path)
    p.load_cfg()
    p.state.plan = {"origin": "EHAM", "destination": "EDDM", "generated": "1"}
    p.start_fetch = lambda: None
    p.adopt_plan()
    return p, nav


def at(place, ground: bool = True) -> dict:
    return {"lat": place[0], "lon": place[1], "gs_kt": 0, "on_ground": ground}


def test_the_airport_of_x_plane_comes_before_the_plan_and_the_plan_counts_when_back(rig) -> None:
    p, nav = rig
    p.airports["GA99"], p.airports["KATL"] = {"runways": []}, {"runways": [{"name": "26L"}]}
    p.follow_place(at(FIELDS["EHAM"]))
    assert p.side_icao("dep") == "EHAM" and p.sel["dep"] == {}
    p.sel["dep"].update(rwy="24", gate="B24")
    p.XPluginReceiveMessage(0, nav.MSG_AIRPORT_LOADED, 0)
    for _ in range(3):                                               # first the heliport beside the terminal, then the airport
        p.follow_place(at((33.6405, -84.4300)))
    assert p.side_icao("dep") == "KATL" and p.sel["dep"] == {"icao": "KATL"} and p.side_icao("arr") == "EDDM"
    p.adopt_plan()                                                   # the same plan again: still where you are
    p.follow_place(at((33.6405, -84.4300)))
    assert p.side_icao("dep") == "KATL"
    p.XPluginReceiveMessage(0, nav.MSG_AIRPORT_LOADED, 0)
    p.follow_place(at(FIELDS["EHAM"]))
    assert p.side_icao("dep") == "EHAM" and p.sel["dep"] == {} and not p.sel["remarks_done"]


def test_a_planned_airport_x_plane_does_not_know(rig) -> None:
    p, _nav = rig
    p.state.plan = {"origin": "ZZZZ", "destination": "EDDM", "generated": "2"}
    p.adopt_plan()
    p.airports["KATL"] = {"runways": [{"name": "26L"}]}
    p.follow_place(at(FIELDS["KATL"]))
    assert p.side_icao("dep") == "KATL"


def test_without_a_plan_the_airport_is_there_too(rig) -> None:
    p, _nav = rig
    p.state.plan = None
    p.sel = TS.empty_selection()
    p.airports["KATL"] = {"runways": [{"name": "26L"}]}
    p.follow_place(at(FIELDS["KATL"]))
    assert p.side_icao("dep") == "KATL"


def test_taxiing_to_a_far_runway_keeps_the_airport_and_the_choices(rig) -> None:
    p, nav = rig
    p.follow_place(at(FIELDS["EHAM"]))
    p.sel["dep"].update(rwy="36L")
    nav.rows.append(SimpleNamespace(navAidID="EHXX", latitude=52.366, longitude=4.711))
    p.follow_place(at((52.3665, 4.7110)))                            # 7 km from the middle, beside another field
    assert p.side_icao("dep") == "EHAM" and p.sel["dep"] == {"rwy": "36L"}
    asked = nav.asked
    p.follow_place(at((52.3666, 4.7110)))
    assert nav.asked == asked                                        # standing there: not looked up every second


def test_landing_elsewhere_shows_that_airport_and_in_the_air_nothing_changes(rig) -> None:
    p, _nav = rig
    p.follow_place(at(FIELDS["EHAM"]))
    p.alone.airborne_seen = True
    p.follow_place(at(FIELDS["KATL"], False))
    assert p.side_icao("arr") == "EDDM"
    p.airports["KATL"] = {"runways": [{"name": "26L"}]}
    p.follow_place(at(FIELDS["KATL"]))
    assert p.side_icao("arr") == "KATL" and p.side_icao("dep") == "EHAM"


def test_far_from_every_airport_or_without_the_list_the_plan_stays(rig, monkeypatch) -> None:
    p, _nav = rig
    p.follow_place(at((0.0, 0.0)))
    assert p.side_icao("dep") == "EHAM"
    monkeypatch.setattr(TS, "xp", object())
    p.follow_place(at(FIELDS["KATL"]))
    assert p.side_icao("dep") == "EHAM"


def field(*names: str) -> dict:
    """Runways of 3 km, one beside the other; the name says where each begins."""
    out = []
    for i, name in enumerate(names):
        lon = -84.45 if int(name[:2]) < 18 else -84.41
        out.append({"name": name, "lat": 33.62 + 0.01 * (i // 2), "lon": lon})
    return {"icao": "KATL", "runways": out, "stands": []}


ATL = field("08L", "26R", "09R", "27L")
HERE = (33.62, -84.42)


@pytest.mark.parametrize(("wind", "takeoffs", "online", "found"), [
    ("270/10", {}, [], ("26R", 1)),                                  # the wind, and the nearest of the two
    ("090/10", {}, [], ("08L", 1)),
    ("CALM", {}, [], ("26R", 1)),
    ("270/10", {}, ["27L"], ("27L", 2)),                             # VATSIM or IVAO names it
    ("270/10", {"08L": 1}, [], ("26R", 1)),                          # one take-off is no proof
    ("270/10", {"08L": 2, "09R": 6}, ["27L"], ("09R", 3)),           # what really takes off counts most
    ("270/10", {"36": 9}, ["XX"], ("26R", 1)),                       # runways this airport does not have
    (None, {}, [], None),                                            # nothing known: nothing invented
])
def test_the_runway_in_use_comes_from_real_data(wind, takeoffs, online, found) -> None:
    assert TS.choices.runway_in_use(ATL, wind, takeoffs, online, HERE) == found


def test_a_runway_called_9l_has_its_length_too() -> None:
    """Atlanta: 9L and 27R, not 09L.  The long runway near the stands, not the short one that is nearer."""
    apt = {"runways": [{"name": "9L", "lat": 33.63, "lon": -84.45}, {"name": "27R", "lat": 33.63, "lon": -84.41},
                       {"name": "10", "lat": 33.62, "lon": -84.435}, {"name": "28", "lat": 33.62, "lon": -84.42}]}
    assert TS.choices.runway_in_use(apt, "270/10", {}, [], HERE) == ("27R", 1)
    assert TS.choices.runway_in_use(apt, "090/10", {}, [], HERE) == ("9L", 1)


def test_the_bar_takes_the_runway_of_now_and_leaves_the_choice_of_the_pilot(rig, monkeypatch) -> None:
    p, _nav = rig
    p.airports["KATL"] = ATL
    p.follow_place(at(FIELDS["KATL"]))
    monkeypatch.setattr(p, "map_weather", lambda icao: p.weather.update({icao: (0.0, {"wind": "270/10"})}))
    now = at(HERE)
    p.follow_now(now)
    assert p.sel["dep"]["rwy"] == "26R"
    p.own.seen = {"icao": "KATL", "takeoffs": {"27L": 4}, "online": []}
    p.follow_now(dict(now, gs_kt=8))
    assert p.sel["dep"]["rwy"] == "26R"                              # taxiing: the route stays
    p.follow_now(now)
    assert p.sel["dep"]["rwy"] == "27L"                              # standing: the real take-offs are better than the wind
    p.forget_now()
    p.own.seen = None
    p.follow_now(now)
    assert p.sel["dep"]["rwy"] == "26R"
    p.settings_act("dep.rwy", "08L")
    p.own.seen = {"icao": "KATL", "takeoffs": {"27L": 4}, "online": []}
    p.follow_now(now)
    p.forget_now()
    assert p.sel["dep"]["rwy"] == "08L"                              # the pilot chose


def test_without_simbrief_the_wind_of_x_plane_and_the_traffic_tell_the_runway(rig, monkeypatch) -> None:
    p, nav = rig
    p.state.plan, p.sel = None, TS.empty_selection()
    p.airports["KATL"] = dict(ATL, stands=[])
    monkeypatch.setattr(p, "map_weather", lambda icao: None)         # no weather report at all
    p.refs = {"wind_ms": 5.0, "wind_from": 268.0}
    nav.getDataf = float
    p.follow_place(at(FIELDS["KATL"]))
    p.follow_now(at(HERE))
    assert p.sel["dep"] == {"icao": "KATL", "rwy": "26R", "rwy_now": 1}
    asked = []
    monkeypatch.setattr(p.own, "_traffic", lambda icao, now, airborne: asked.append(icao))
    p.own.update(at(FIELDS["KATL"]), {"dep": {"icao": "KATL"}, "arr": {}}, p.airports["KATL"], None, False)
    assert asked == ["KATL"]                                         # also looked at while no runway is known


def test_landing_without_a_plan_shows_the_airport_and_a_stand_that_fits(rig, monkeypatch) -> None:
    p, _nav = rig
    p.state.plan, p.sel = None, TS.empty_selection()
    p.airports["KATL"] = dict(ATL)
    p.alone.airborne_seen = True
    monkeypatch.setattr(TS.aptdata, "pick_stand", lambda apt, kind, airline, seed: "D29")
    p.follow_place(at(FIELDS["KATL"]))
    p.follow_now(at(FIELDS["KATL"]))
    assert p.sel["arr"] == {"icao": "KATL", "stand": "D29"}


def test_the_runway_of_the_plan_stays(rig, monkeypatch) -> None:
    p, _nav = rig
    p.airports["EHAM"] = ATL
    monkeypatch.setattr(p, "map_weather", lambda icao: p.weather.update({icao: (0.0, {"wind": "270/10"})}))
    p.sel["dep"]["rwy"] = "09R"
    p.follow_now(at(FIELDS["EHAM"]))
    assert p.sel["dep"]["rwy"] == "09R"


def test_the_bar_never_says_not_at_the_airport_of_the_plan(rig) -> None:
    """The Mac, 24-12: the plan starts in Amsterdam, the aircraft stands in Atlanta."""
    p, _nav = rig
    p.airports["EHAM"] = {"icao": "EHAM", "runways": [{"name": "24", "lat": 52.30, "lon": 4.77}], "stands": []}
    assert p.waiting_bar(dict(at((0.0, 0.0)), hdg=0.0))["waiting"] == "Waiting for X-Plane..."      # just started: no place yet
    p.airports["KATL"] = dict(ATL)
    p.follow_place(at(FIELDS["KATL"]))
    bar = p.waiting_bar(dict(at(FIELDS["KATL"]), hdg=0.0))
    assert bar["icao"] == "KATL" and "EHAM" not in bar["waiting"]


def test_an_old_plan_on_the_disk_does_not_count_without_simbrief(rig, monkeypatch, tmp_path) -> None:
    """The Mac, 24-12: no Pilot ID, but a SimBrief file of November in Output/FMS plans."""
    p, _nav = rig
    folder = tmp_path / "Output" / "FMS plans"
    folder.mkdir(parents=True)
    (folder / "EHAMEDDL.xml").write_text("x")
    old = {"origin": "EHAM", "destination": "EDDL", "generated": "1"}
    monkeypatch.setattr(TS, "parse_ofp", lambda data: old)
    p.root = str(tmp_path)
    p.cfg["simbrief_id"] = ""
    p.cfg["tarmacpilot"] = False
    p.state.plan, p.sel = old, dict(TS.empty_selection("1"), dep={"rwy": "24"}, arr={"stand": "A14"})
    assert not p.load_newest_plan() and p.state.plan is None
    p.adopt_plan()
    assert p.sel["dep"] == {} and p.sel["arr"] == {}                 # nor what was chosen for it
    p.follow_place(at(FIELDS["KATL"]))
    assert p.side_icao("dep") == "KATL"
    p.cfg["simbrief_id"] = "1"
    assert p.load_newest_plan() and p.state.plan == old


PAIR = {"EDFI": (50.30, 11.00), "EDGT": (50.30, 11.06)}                # 4 km apart
STAND = {"name": "1", "lat": 50.30, "lon": 11.06, "hdg": 90.0, "kind": "tie_down"}


@pytest.mark.parametrize(("stands", "shown"), [([], "EDGT"), ([STAND], "EDFI")])
def test_of_two_airports_close_together_the_one_we_stand_on_counts(rig, monkeypatch, stands, shown) -> None:
    """The plan starts at EDFI.  On EDGT the bar shows EDGT, unless the aircraft is really on a stand of EDFI."""
    p, nav = rig
    p.state.plan = dict(p.state.plan or {}, origin="EDFI", destination="EDDL")
    monkeypatch.setattr(p, "field_near", lambda lat, lon, icao=None: (icao or "EDGT", TS.aptdata.distance_m(lat, lon, *PAIR[icao or "EDGT"])))
    p.airports["EDFI"] = "loading"
    here = dict(at(PAIR["EDGT"]), hdg=90.0)
    p.follow_place(here)
    assert p.at is None                                              # first that of the plan has to be read
    p.airports["EDFI"] = {"icao": "EDFI", "runways": [], "stands": stands}
    p.follow_place(here)
    assert p.at == shown

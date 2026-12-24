"""The airport map: X-Plane's own airport first, the scenery add-on adds to it."""
import pytest

from TarmacSync.TarmacSync_lib import airmap, aptdata

RUNWAY = "100 45.00 1 0 0.25 0 2 1 %s 52.0000 %.6f 0 0 3 0 0 1 %s 52.0200 %.6f 0 0 3 0 0 1"
AREA = "110 1 0.25 0.0 area\n111 %s 4.700\n111 %s 4.710\n113 52.005 4.710"
LINE = "120 line\n111 52.001 4.701 1\n115 52.009 4.701"


def write(path, *rows: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("I\n1100 test\n\n1 0 0 0 TEST Test\n" + "\n".join(rows) + "\n99\n", encoding="utf-8")


def built(tmp_path, own: list[str] | None, addon: list[str]) -> dict:
    write(tmp_path / "Custom Scenery" / "Addon" / "Earth nav data" / "apt.dat", *addon)
    (tmp_path / "Custom Scenery" / "scenery_packs.ini").write_text("I\n1000 Version\nSCENERY\n\nSCENERY_PACK Custom Scenery/Addon/\n")
    if own:
        write(tmp_path / "Global Scenery" / "Global Airports" / "Earth nav data" / "apt.dat", *own)
    airport = aptdata.load(str(tmp_path), "TEST")
    assert "Addon" in airport["source"]
    return airmap.build(str(tmp_path), airport)


def size(data: dict, layer: int = 0) -> int:
    return sum(len(tile[4]) for tile in data["layers"]["fine"][layer])


def painted(data: dict) -> int:
    return sum(len(tile[4]) for tile in data["lines"][airmap.LOD_M[0]])


ADDON = [RUNWAY % ("09", 4.72, "27", 4.72), AREA % ("52.000", "52.000")]


@pytest.mark.parametrize(("names", "lon", "used"), [
    (("9", "27"), 4.7201, True),                                     # 7 m beside it, and 9 is the same runway as 09
    (("09", "27"), 4.7300, False),                                   # 685 m away: another layout
    (("18", "36"), 4.7200, False),                                   # the add-on has a runway that X-Plane does not know
])
def test_the_lines_of_x_plane_are_on_the_map_of_an_add_on(tmp_path, names, lon, used) -> None:
    own = [RUNWAY % (names[0], lon, names[1], lon), AREA % ("52.010", "52.010"), LINE]
    data = built(tmp_path, own, ADDON)
    assert bool(painted(data)) == used
    assert (size(data) > size(built(tmp_path / "alone", None, ADDON))) == used     # the pavement of both


def test_lines_of_the_add_on_stay_when_x_plane_has_none(tmp_path) -> None:
    assert painted(built(tmp_path, [RUNWAY % ("09", 4.72, "27", 4.72)], ADDON + [LINE]))


@pytest.mark.parametrize(("scale", "wide"), [(1.0, 45.0), (0.02, 250.0)])
def test_a_runway_has_its_own_width_and_never_disappears(scale, wide) -> None:
    edge, body, dashes = airmap.runway_shape((0.0, 0.0), (0.0, 3000.0), 45.0, scale)
    assert max(p[0] for p in body) - min(p[0] for p in body) == pytest.approx(wide)
    assert max(p[0] for p in edge) - min(p[0] for p in edge) == pytest.approx(wide + 2 * airmap.RUNWAY_RIM_PX / scale)
    assert dashes and all(p[0] == 0.0 and 0.0 < p[1] < 3000.0 for p in dashes)

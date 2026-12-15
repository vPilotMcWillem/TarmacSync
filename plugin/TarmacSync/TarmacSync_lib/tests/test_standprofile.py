# -*- coding: utf-8 -*-
"""GSI stand profiles: parsing, allowed/score/rank, caching, bad files."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tp"))

import standprofile as sp                      # noqa: E402


def stand(d, **kw):
    s = {"identity": {"designator": d}, "usage": {"primary": "Passenger"}, "airlines": [], "sizeCategories": []}
    s.update(kw)
    return s


def write(tmp, name, stands, icao="TEST"):
    p = tmp / name
    p.write_text(json.dumps({"schemaVersion": 2, "airport": {"icao": icao}, "stands": stands}), encoding="utf-8")
    return str(tmp)


def test_norm_matches_apt_dat_names():
    assert sp.norm("Gate D 7") == sp.norm("d-7") == "D7"


def test_airline_size_and_blocks(tmp_path):
    fol = write(tmp_path, "TEST.json", [
        stand("A1", airlines=["KLM"], sizeCategories=["Narrowbody"]),
        stand("A2", sizeCategories=["Regional"]),
        stand("A3", sizeCategories=["Widebody"]),
        stand("A4", onlyListedAirlines=True, airlines=["DLH"]),
        stand("A5", blockedAirlines=["KLM"]),
        stand("A6", usage={"primary": "Cargo"}),
        stand("A7", usage={"primary": "Maintenance"}),
        stand("A8", usage={"primary": "Excluded"}),
        stand("A9", blockedAircraftTypes=["B738"]),
    ])
    prof = sp.load_profile(fol, "TEST")
    names = ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "ZZ"]
    got = dict(sp.rank(prof, names, "KLM", "jets", "B738"))
    assert list(got)[0] == "A1" and got["A1"] > got["A3"] > 0       # listed airline first, larger stand allowed
    assert "A2" not in got                                          # regional stand too small
    for bad in ("A4", "A5", "A6", "A7", "A8", "A9"):
        assert bad not in got
    assert got["ZZ"] == 0                                            # not in the profile: neutral
    assert "A6" in dict(sp.rank(prof, names, "KLM", "jets", "B738", is_cargo=True))
    assert "A2" in dict(sp.rank(prof, names, None, "props"))
    assert sp.reason(prof["A1"], "KLM", "jets") == "KLM stand, Narrowbody"


def test_no_profile_and_bad_files(tmp_path):
    assert sp.load_profile(str(tmp_path), "NOPE") == {}
    (tmp_path / "BAD.json").write_text("{not json", encoding="utf-8")
    (tmp_path / "ODD.json").write_text(json.dumps({"airport": {"icao": "ODDX"}, "stands": [1, None, {"identity": 5},
                                      {"identity": {"designator": "B1"}, "airlines": "KLM", "sizeCategories": 7}]}), encoding="utf-8")
    assert sp.load_profile(str(tmp_path), "BADX") == {}
    assert list(sp.load_profile(str(tmp_path), "ODDX")) == ["B1"]
    assert sp.rank({}, ["A1"], "KLM", "jets") == [("A1", 0.0)]


def test_other_file_name_and_cache(tmp_path):
    fol = write(tmp_path, "my scenery.json", [stand("C1")], icao="CACH")
    assert "C1" in sp.load_profile(fol, "cach")
    os.remove(tmp_path / "my scenery.json")
    assert "C1" in sp.load_profile(fol, "CACH")                     # cached: no second read


def test_the_shipped_eham_profile_loads():
    prof = sp.load_profile(os.path.join(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "TarmacPilot"), "stand_profiles"), "EHAM")
    if prof:
        assert len(prof) > 200 and sp.rank(prof, ["A31"], "KLM", "props")


def test_size_from_type():
    assert sp.size_from_type("B77W") == "heavy" and sp.size_from_type("DH8D") == "turboprops" and sp.size_from_type("A320") == "jets"

# -*- coding: utf-8 -*-
"""What is kept for the next time: airport lists, network, map, last route."""
import json
import os
import pickle
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))

from TarmacSync.TarmacSync_lib import aptdata, store                                # noqa: E402
from TarmacSync.TarmacSync_lib.tests.test_tarmacsync import write_apt               # noqa: E402


def test_saved_data_comes_back_and_only_plain_data_is_read(tmp_path):
    root = str(tmp_path)
    assert store.save(root, "TEST", "route", ["a"], {"k": (1, 2.0, "x")})
    assert store.load(root, "TEST", "route") == (["a"], {"k": (1, 2.0, "x")})
    path = os.path.join(store.folder(root), "TEST.route")
    with open(path, "wb") as f:
        f.write(pickle.dumps((os.getcwd, ())))              # a function: never loaded
    assert store.load(root, "TEST", "route") is None
    with open(path, "wb") as f:
        f.write(b"damaged")
    assert store.load(root, "TEST", "route") is None


def test_only_the_airports_used_last_are_kept(tmp_path):
    for i in range(4):
        path = tmp_path / ("AAA%d.net" % i)
        path.write_bytes(b"x")
        os.utime(path, (1000 + i, 1000 + i))
    (tmp_path / "index-1.idx").write_text("{}")
    store.prune(str(tmp_path), keep=2)
    assert sorted(os.listdir(tmp_path)) == ["AAA2.net", "AAA3.net", "index-1.idx"]


def test_airport_from_the_cache_at_once_also_of_an_older_version(tmp_path):
    root = write_apt(tmp_path)
    assert aptdata.cached(root, "TEST") is None             # nothing is searched for
    a = aptdata.load(root, "TEST")
    assert aptdata.cached(root, "TEST") == json.loads(json.dumps(a)) and a["at"]
    name = os.path.join(store.folder(root), "TEST.json")
    with open(name, encoding="utf-8") as f:
        old = dict(json.load(f), version=3)
    with open(name, "w", encoding="utf-8") as f:
        json.dump(old, f)
    stale = aptdata.cached(root, "TEST")
    assert stale["stale"] and stale["stands"] == old["stands"] and stale["holds"] == {}
    assert aptdata.load(root, "TEST")["version"] == aptdata.CACHE_VERSION


def test_the_place_of_an_airport_in_a_big_file_is_remembered(tmp_path, monkeypatch):
    root = write_apt(tmp_path)
    path = aptdata.apt_files(root)[0]
    cache = str(tmp_path / "idx")
    found = aptdata.locate(path, "TEST")
    monkeypatch.setattr(aptdata, "INDEX_MIN_BYTES", 0)
    assert aptdata.index(path, cache) and not aptdata.index(path, cache)
    assert aptdata.locate(path, "TEST", cache)[0].rstrip().startswith(found[0].rstrip()[:200])
    assert aptdata.locate(path, "NONE", cache) is None
    assert aptdata.locate(path, "TEST", at=[3, 40])[1] == found[1]      # a wrong place: searched

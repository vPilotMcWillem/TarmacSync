# -*- coding: utf-8 -*-
"""Gedragstesten voor de specs van TarmacSync. Niets praat hardop en niets wordt in de bron geschreven.
SPEC_SYNC = map met de bron van TarmacSync, SPEC_PILOT = map met TarmacPilot (beide zet valideer.py)."""
import os
import sys
from types import SimpleNamespace

import pytest

sys.dont_write_bytecode = True
ROOT = os.environ.setdefault("SPEC_SYNC", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
PLUGIN = os.path.join(ROOT, "plugin")
TESTS = os.path.join(PLUGIN, "TarmacSync", "TarmacSync_lib", "tests")
for path in (os.path.dirname(os.path.abspath(__file__)), PLUGIN, TESTS):
    if path not in sys.path:
        sys.path.insert(0, path)

from TarmacSync.TarmacSync_lib import callouts                # noqa: E402

SAID = []


@pytest.fixture(autouse=True)
def silent_voice(monkeypatch):
    SAID.clear()
    monkeypatch.setattr(callouts, "Voice", lambda speak: SimpleNamespace(say=SAID.append, stop=lambda: None))
    yield SAID


@pytest.fixture
def sim(tmp_path, monkeypatch):
    import rig
    made = []

    def make(**kw):
        s = rig.Sim(tmp_path, monkeypatch, **kw)
        made.append(s)
        return s
    yield make
    for s in made:
        s.stop()

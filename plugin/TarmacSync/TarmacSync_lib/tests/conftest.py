# -*- coding: utf-8 -*-
"""No test ever speaks aloud on the pc it runs on: what would be said is kept in SAID."""
from types import SimpleNamespace

import pytest

from TarmacSync.TarmacSync_lib import callouts

SAID = []


@pytest.fixture(autouse=True)
def silent_voice(monkeypatch):
    SAID.clear()
    monkeypatch.setattr(callouts, "Voice", lambda log: SimpleNamespace(say=lambda text, priority=False: SAID.append(text), tick=lambda: None, stop=lambda: None))
    yield SAID

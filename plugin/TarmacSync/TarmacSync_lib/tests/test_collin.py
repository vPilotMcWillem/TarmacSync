# -*- coding: utf-8 -*-
"""The call-outs use the package's own voice (collin.py, the same file as TarmacPilot's)."""
import os
import subprocess
from pathlib import Path

import pytest

from TarmacSync.TarmacSync_lib import callouts as C
from TarmacSync.TarmacSync_lib import collin

ROOT = Path(__file__).resolve().parents[4]
PILOT = next((p for p in (ROOT / d / "TarmacPilot" / "collin.py" for d in ("pilot", "TarmacPilot")) if p.is_file()), None)


class RealVoice(C.collin.Collin):
    pass


def test_the_voice_folder_is_in_the_package_not_in_the_library():
    package = os.path.dirname(os.path.dirname(os.path.abspath(collin.__file__)))
    assert collin.VOICE == os.path.join(package, "voice")


def test_without_a_voice_folder_silent_with_one_log_line(tmp_path):
    logged = []
    v = RealVoice(logged.append, str(tmp_path / "voice"))
    v.say("Taxi route ready, runway two four")
    v.thread.join(5)
    v.tick()
    v.tick()
    v.say("again")
    assert v.dead and len(logged) == 1 and logged[0].startswith("no voice: ") and not v.items
    v.stop()


def test_nothing_of_the_computer_or_of_x_plane_speaks():
    for path in Path(collin.__file__).resolve().parents[1].rglob("*.py"):
        if "tests" not in path.parts:
            text = path.read_text(encoding="utf-8").lower()
            assert "speakstring" not in text and "system.speech" not in text, path.name


def test_no_thread_and_no_child_at_import(monkeypatch):
    import importlib.util
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("a child at import"))
    spec = importlib.util.spec_from_file_location("fresh_collin", collin.__file__)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.Collin(print).thread is None


@pytest.mark.skipif(PILOT is None, reason="TarmacPilot is not beside this repository")
def test_both_plugins_have_the_same_module():
    assert PILOT.read_bytes() == Path(collin.__file__).read_bytes()

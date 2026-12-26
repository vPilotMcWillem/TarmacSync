# -*- coding: utf-8 -*-
"""Testgroep INSTALLATIE: het laadbestand, de start en het netjes stoppen van de plugin."""
import os
import shutil
import subprocess
import sys

import pytest

from TarmacSync import main as TS

ROOT = os.environ["SPEC_SYNC"]


@pytest.mark.parametrize("where", ["naast", "plugins"])
def test_loader_finds_the_folder(tmp_path, where):
    plugins = tmp_path / "plugins"
    python = plugins / "PythonPlugins"
    home = (python if where == "naast" else plugins) / "TarmacSync"
    home.mkdir(parents=True)
    python.mkdir(exist_ok=True)
    (home / "main.py").write_text("class PythonInterface:\n    pass\n")
    (home / "__init__.py").write_text("")
    shutil.copy(os.path.join(ROOT, "plugin", "PI_TarmacSync.py"), python)
    code = "import sys; sys.path.insert(0, sys.argv[1]); import PI_TarmacSync; print(PI_TarmacSync.PythonInterface.__module__)"
    got = subprocess.run([sys.executable, "-B", "-I", "-c", code, str(python)], capture_output=True, text=True, timeout=30)
    assert got.stdout.strip() == "TarmacSync.main", got.stderr


def test_disable_closes_windows_and_web_server(sim):
    s = sim()
    s.xp.registerFlightLoopCallback = lambda *a: None
    s.xp.unregisterFlightLoopCallback = lambda *a: None
    s.p.cfg["port"] = "0"
    s.p.load_newest_plan = lambda: True
    s.p.start_fetch = lambda: None
    s.step(3)
    s.p.XPluginEnable()
    s.press("bar", TS.RUNWAY)
    assert s.p.pick_win is not None and len(s.xp.windows) == 2            # de balk en de lijst
    s.p.XPluginDisable()
    assert not s.xp.windows and s.p.server is None and s.p.bar_win is None and s.p.pick_win is None

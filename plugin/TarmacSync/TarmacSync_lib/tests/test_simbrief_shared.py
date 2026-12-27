"""One SimBrief Pilot ID, entered once: here or in TarmacPilot (only its settings file is read and written)."""
import os
import sys
import time
import types

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))

from TarmacSync import main as TS  # noqa: E402

TP = "TarmacPilot.prf"
SY = "TarmacSync.prf"


@pytest.fixture
def clean(tmp_path, monkeypatch):
    """Both installed, nothing saved yet."""
    (tmp_path / "Output" / "preferences").mkdir(parents=True)
    plugin = tmp_path / "PI_TarmacPilot.py"
    plugin.write_text("")
    monkeypatch.setattr(TS, "TP_PLUGIN", str(plugin))
    monkeypatch.setattr(TS, "xp", types.SimpleNamespace(getDatad=lambda r: 0.0))
    return tmp_path


def start(root):
    p = TS.PythonInterface()
    p.root = p.state.root = str(root)
    p.fetched = []
    p.start_fetch = lambda: p.fetched.append(p.pilot_id())
    p.load_cfg()
    return p


def tick(p):
    """A moment later: the flight loop."""
    p.sb_next, p.set_closing, p.set_wanted, p.refs = 0.0, False, False, {}
    p.loop(0.5, 0.5, 1, None)


def prf(root, name):
    return root / "Output" / "preferences" / name


def put(root, name, text):
    prf(root, name).write_text(text, encoding="utf-8")


def text(root, name):
    return prf(root, name).read_text(encoding="utf-8")


def test_typed_in_the_other_it_is_used_and_shown_at_once(clean):
    p = start(clean)
    put(clean, SY, "port 8737\nsimbrief_id 123456\n")
    tick(p)
    assert p.pilot_id() == "123456" and TS.SettingsView(p).simbrief_id == "123456" and p.fetched == ["123456"]


def test_the_flight_loop_takes_it_over_within_a_second(clean, monkeypatch):
    now = [100.0]
    monkeypatch.setattr(TS, "time", types.SimpleNamespace(monotonic=lambda: now[0], time=time.time))
    p = start(clean)
    p.set_closing, p.set_wanted, p.refs = False, False, {}
    p.loop(0.5, 0.5, 1, None)
    put(clean, SY, "simbrief_id 123456\n")
    now[0] += 1.0
    p.loop(0.5, 0.5, 2, None)
    assert p.cfg["simbrief_id"] == "123456"


def test_cleared_in_the_other_it_goes_here_with_the_plan(clean):
    put(clean, SY, "simbrief_id 123456\n")
    p = start(clean)
    p.state.plan = {"origin": "EHAM", "destination": "EGLL"}
    put(clean, SY, "simbrief_id\n")
    put(clean, TP, "simbrief_id 123456\n")          # even when its file still has it
    tick(p)
    assert p.pilot_id() == "" and p.state.plan is None and TS.SettingsView(p).tp_simbrief_id == ""
    assert start(clean).pilot_id() == ""


def test_typed_and_cleared_here_it_is_written_for_the_other_and_other_lines_stay(clean):
    put(clean, TP, "speech 1\nsimbrief_setup_done 1\n")
    p = start(clean)
    p.settings_act("simbrief_id", "123456")
    assert text(clean, TP) == "speech 1\nsimbrief_setup_done 1\nsimbrief_id 123456\n"
    p.settings_act("simbrief_id", "")
    assert text(clean, TP) == "speech 1\nsimbrief_setup_done 1\nsimbrief_id\n"
    assert "simbrief_id\n" in text(clean, SY) and start(clean).pilot_id() == ""


def test_the_other_has_no_file_yet_none_is_made(clean):
    p = start(clean)
    p.settings_act("simbrief_id", "123456")
    assert not prf(clean, TP).exists()              # it reads ours at its first start


@pytest.mark.parametrize("why", ["not installed", "connection off"])
def test_without_the_other_as_before_and_nothing_written_for_it(clean, monkeypatch, why):
    put(clean, TP, "simbrief_id 222222\n")
    if why == "not installed":
        monkeypatch.setattr(TS, "TP_PLUGIN", str(clean / "absent.py"))
    else:
        put(clean, SY, "tarmacpilot 0\n")
    p = start(clean)
    tick(p)
    assert p.pilot_id() == ""
    p.settings_act("simbrief_id", "123456")
    assert text(clean, TP) == "simbrief_id 222222\n" and p.pilot_id() == "123456"


def test_an_id_already_there_is_filled_in_at_the_start(clean):
    put(clean, TP, "simbrief_id 123456\n")
    p = start(clean)
    assert p.cfg["simbrief_id"] == "123456" and "simbrief_id 123456\n" in text(clean, SY)


def test_two_different_ids_at_the_start_both_stay(clean):
    put(clean, TP, "simbrief_id 111111\n")
    put(clean, SY, "simbrief_id 222222\n")
    p = start(clean)
    tick(p)
    assert p.pilot_id() == "222222" and text(clean, TP) == "simbrief_id 111111\n"


def test_switching_the_connection_on_fills_the_empty_one(clean):
    put(clean, TP, "simbrief_id 123456\n")
    put(clean, SY, "tarmacpilot 0\n")
    p = start(clean)
    p.settings_act("tarmacpilot", True)
    tick(p)
    assert p.cfg["simbrief_id"] == "123456"


@pytest.mark.parametrize("content", [None, b"", b"simbrief_id", b"\xff\xfe\x00garbage"])
def test_a_missing_half_written_or_unreadable_file_changes_nothing(clean, content):
    p = start(clean)
    p.settings_act("simbrief_id", "123456")
    path = prf(clean, SY)
    path.unlink() if content is None else path.write_bytes(content)
    tick(p)
    assert p.cfg["simbrief_id"] == "123456"


def test_a_locked_file_keeps_its_lines_and_is_tried_again(clean, monkeypatch):
    put(clean, TP, "speech 1\n")
    p = start(clean)
    real = TS.os.replace

    def locked(src, dst):
        if str(dst).endswith(TP):
            raise PermissionError("locked")
        real(src, dst)

    monkeypatch.setattr(TS.os, "replace", locked)
    p.settings_act("simbrief_id", "123456")
    tick(p)
    assert text(clean, TP) == "speech 1\n" and p.pilot_id() == "123456"
    monkeypatch.setattr(TS.os, "replace", real)
    tick(p)
    assert text(clean, TP) == "speech 1\nsimbrief_id 123456\n"


def test_no_temporary_file_is_left_when_writing_fails(clean, monkeypatch):
    def locked(src, dst):
        raise OSError("locked")

    monkeypatch.setattr(TS.os, "replace", locked)
    path = str(prf(clean, "TarmacSync.prf"))
    assert TS.write_simbrief_id(path, "123456") is False
    assert not list(prf(clean, "TarmacSync.prf").parent.glob("*.tmp"))

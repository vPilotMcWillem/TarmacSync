"""The Python beside X-Plane: a Mac stops the unsigned one of XPPython3."""
import time

import pytest

from TarmacSync.TarmacSync_lib import findpython, routeworker

OWN, NEW, OLD = "/x/python3.12", "/Library/Frameworks/Python.framework/Versions/3.14/bin/python3", \
    "/Library/Frameworks/Python.framework/Versions/3.9/bin/python3"


@pytest.fixture
def mac(monkeypatch):
    monkeypatch.setattr(findpython.sys, "platform", "darwin")
    monkeypatch.setattr(findpython, "_found", {})
    monkeypatch.setattr(findpython, "_trying", {})
    monkeypatch.setattr(findpython.netcache, "python_exe", lambda root: OWN)
    monkeypatch.setattr(findpython.glob, "glob", lambda pattern: [OLD, NEW.replace("3.14", "3.11"), NEW])
    monkeypatch.setattr(findpython.os.path, "isfile", lambda path: "/Versions/" in path)


def found(root: str = "r") -> str | None:
    assert findpython.find(root) == findpython.WAIT
    findpython._trying[root].join(5.0)
    return findpython.find(root)


@pytest.mark.parametrize(("good", "taken"), [({OWN, NEW}, OWN), ({NEW}, NEW), (set(), None)])
def test_the_first_python_that_really_starts_is_taken(mac, monkeypatch, good, taken) -> None:
    monkeypatch.setattr(findpython, "starts", lambda exe: exe in good)
    assert findpython.candidates("r") == [OWN, NEW, NEW.replace("3.14", "3.11")]    # the newest first, never one that is too old
    assert found() == taken


def test_windows_takes_that_of_xppython3_without_trying(monkeypatch) -> None:
    monkeypatch.setattr(findpython.sys, "platform", "win32")
    monkeypatch.setattr(findpython.netcache, "python_exe", lambda root: OWN)
    monkeypatch.setattr(findpython, "starts", None)
    assert findpython.find("r") == OWN and findpython.environment() is None and findpython.options() == ["-B"]


def test_a_program_that_is_stopped_or_missing_does_not_start(tmp_path) -> None:
    assert not findpython.starts(str(tmp_path / "none"))
    assert findpython.starts(routeworker.sys.executable)


def test_the_work_waits_for_the_python_and_then_runs() -> None:
    answers = iter([findpython.WAIT, findpython.WAIT, None])
    backend, got = routeworker.Backend(lambda job, send: job["do"], lambda root: next(answers)), []
    backend.send({"do": "airport", "root": "r"}, got.append)
    assert backend.busy() and backend.callback is None
    for _ in range(200):
        backend.poll()
        if got:
            break
        time.sleep(0.01)
    assert got == [{"answer": "airport"}]

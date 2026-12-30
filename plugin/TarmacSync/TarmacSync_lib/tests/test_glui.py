# -*- coding: utf-8 -*-
"""The settings window drawn in OpenGL (glui): every control through the real window callbacks, and the keyboard - ours
only while a text field is active."""
import io
import os
import re
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_tarmacsync as T                                                       # noqa: E402
from TarmacSync.TarmacSync_lib import airmap, barcanvas, glui, icons, letters, settings_ui, units      # noqa: E402

TS = T.TS


class Xp(T.FakeXp):
    UpFlag, ShiftFlag, ControlFlag, OptionAltFlag = 8, 1, 4, 2
    VK_BACK, VK_TAB, VK_RETURN, VK_ENTER, VK_NUMPAD_ENT, VK_ESCAPE = 8, 9, 13, 250, 251, 27
    VK_END, VK_HOME, VK_LEFT, VK_UP, VK_RIGHT, VK_DOWN, VK_DELETE = 35, 36, 37, 38, 39, 40, 46
    VK_A, VK_C, VK_V, VK_X, VK_Z = 65, 67, 86, 88, 90
    WindowDecorationRoundRectangle = WindowLayerFloatingWindows = 1

    def __init__(self):
        super().__init__((0, 620, 560, 0))
        self.focus, self.visible, self.made = None, 1, []

    def createWindowEx(self, *a):
        self.made.append(a)
        return 5

    def setWindowTitle(self, wid, title): self.title = title
    def takeKeyboardFocus(self, wid): self.focus = wid
    def hasKeyboardFocus(self, wid): return self.focus == wid
    def windowIsPoppedOut(self, wid): return 0
    def getWindowIsVisible(self, wid): return self.visible
    def getDatai(self, ref): return 0
    def findCommand(self, name): return None


class Rig:
    def __init__(self, tmp_path, monkeypatch, every_section=True):
        self.p = T.plugin(tmp_path)
        self.p.state.plan = {"origin": "TEST", "destination": "TEST", "callsign": "KL1", "generated": "1"}
        T.wait_airport(self.p, "TEST")
        stands = [{"name": "%s%d" % (c, i), "lat": 52.0, "lon": 4.0, "hdg": 0} for c in "BCDE" for i in range(1, 11)]
        self.p.airports["TEST"] = dict(self.p.airports["TEST"], stands=stands)
        self.p.sel = {"key": "1", "dep": {"rwy": "36"}, "arr": {"rwy": "36"}, "remarks_done": True}
        self.x, self.gl = Xp(), T.fake_gl(monkeypatch)
        monkeypatch.setattr(TS, "xp", self.x)
        monkeypatch.setattr(airmap, "xp", self.x)
        self.clip, self.held, self.now = [""], [False], [1000.0]

        def clipboard(put=None):                    # never the real one
            if put is not None:
                self.clip[0] = put
            return self.clip[0]
        monkeypatch.setattr(glui, "clipboard", clipboard)
        monkeypatch.setattr(glui, "button_down", lambda: self.held[0])
        monkeypatch.setattr(glui.time, "time", lambda: self.now[0])
        monkeypatch.setattr(settings_ui.time, "monotonic", lambda: self.now[0])
        settings_ui._draft.clear()
        if every_section:                           # else as the first time
            self.p.cfg["sections"] = dict.fromkeys(settings_ui.SECTIONS, True)
        self.p.open_settings()
        self.win = self.p.set_win
        self.draw()

    def draw(self, later=0.0):
        self.now[0] += later
        self.win.draw(5, None)

    def at(self, x, y):
        """A place in the window (from its top left corner) in X-Plane's coordinates."""
        return self.x.geo[0] + int(round(x)), self.x.geo[1] - int(round(y))

    def centre(self, ident):
        r = self.win.ui.hits[ident].rect
        high = self.x.geo[1] - self.x.geo[3]
        if not 0 <= (r[1] + r[3]) / 2 - self.win.scroll < high:
            self.win.scroll = max(0.0, r[1] - 100.0)
            self.win.limits()
        return (r[0] + r[2]) / 2.0, (r[1] + r[3]) / 2.0 - self.win.scroll

    def mouse(self, status, x, y):
        self.x.mouse = self.at(x, y)
        assert self.win.click(5, *self.x.mouse, status, None) == 1

    def click_at(self, x, y):
        self.now[0] += 1.0                          # never a double click by accident
        self.mouse(self.x.MouseDown, x, y)
        self.draw()
        self.mouse(self.x.MouseUp, x, y)
        self.draw()

    def click(self, ident):
        self.click_at(*self.centre(ident))

    def row(self, ident):
        """Click a row of the open list."""
        self.win.limits()
        top, bottom = next((t, b) for r, t, b in self.win.list_rows() if r.ident == ident)
        box = self.win.list_box
        assert box[1] <= top and bottom <= box[3] + 4, "scrolled out of the list"
        self.click_at(box[0] + 20, (top + bottom) / 2.0)

    def key(self, vkey=0, char="", flags=0):
        self.win.key_press(5, ord(char) if char else 0, flags, vkey or ord(char.upper() or "\0"), None, 0)
        self.draw()

    def type(self, text):
        for ch in text:
            self.key(char=ch)

    def prf(self):
        path = self.p.prf_path("TarmacSync.prf")
        return open(path).read() if os.path.isfile(path) else ""


@pytest.fixture
def rig(tmp_path, monkeypatch):
    yield Rig(tmp_path, monkeypatch)
    settings_ui._draft.clear()
    units.use("metric")


def test_the_window_is_x_planes_own_and_shows_every_section(rig):
    made = rig.x.made[-1]
    assert made[4] == 1 and made[11:13] == (1, 1) and rig.x.title == "TarmacSync settings"
    assert rig.win.size == (settings_ui.WINDOW_W, settings_ui.WINDOW_H)
    texts = rig.win.ui.canvas.texts
    for word in [title for title, _, _ in settings_ui.SECTIONS.values()] + ["Close"]:
        assert word in texts, word
    assert texts.index("Units (bars and map)") < texts.index("TarmacPilot")


def headings(rig: Rig) -> list[str]:
    """The names of the headings that are there, from top to bottom."""
    hits = rig.win.ui.hits
    return [k[5:] for k in sorted((k for k in hits if k.startswith("head:")), key=lambda k: hits[k].rect[1])]


@pytest.fixture
def first(tmp_path, monkeypatch):
    yield Rig(tmp_path, monkeypatch, every_section=False)
    settings_ui._draft.clear()
    units.use("metric")


def without_plan(rig):
    """Then the airports are typed in the settings."""
    rig.p.state.plan = None
    rig.draw(1.0)


def pick(gl, label, key, names, current, act, filterable=False, shown_as=None):
    """A list to choose from (first entry: none).  With filterable: a filter field at the top of the open list."""
    settings_ui._row(gl, label)
    gl.push_item_width(-1)
    try:
        combo = gl.begin_combo("##" + key, current or "-")
        opened = getattr(combo, "opened", bool(combo))
        if opened:
            try:
                shown = names
                if filterable:
                    fkey = key + ".filter"
                    _changed, text = gl.input_text("filter##" + key, settings_ui._draft.get(fkey, ("", 0))[0], 16,
                                                      getattr(gl, "INPUT_TEXT_CHARS_UPPERCASE", 0))
                    settings_ui._draft[fkey] = (text.upper(), 0)
                    want = TS.aptdata.norm_stand(text)
                    shown = [n for n in names if want in TS.aptdata.norm_stand(n)] if want else names
                if gl.selectable("-##none_" + key, not current)[0]:
                    act(key, "")
                for n in shown[:400]:
                    if gl.selectable("%s##%s" % ((shown_as or {}).get(n, n), key), n == current)[0]:
                        act(key, n)
                    if n == current:
                        gl.set_item_default_focus()
            finally:
                gl.end_combo()
    finally:                                        # always in balance, or ImGui crashes
        gl.pop_item_width()
    gl.separator()


@pytest.fixture
def gates(rig, monkeypatch):
    """A long list with a filter below the units: what the controls can do, whatever the settings use of it now."""
    real = settings_ui._units

    def both(gl, current, act):
        real(gl, current, act)
        pick(gl, "Gate", "dep.gate", [s["name"] for s in rig.p.airports["TEST"]["stands"]], rig.p.sel["dep"].get("gate"), act, True)
    monkeypatch.setattr(settings_ui, "_units", both)
    rig.win.dirty = True
    rig.draw(1.0)


def test_airports_are_typed_only_without_a_flight_plan(rig):
    assert "##dep.icao" not in rig.win.ui.hits and not any(h.startswith(("##dep.", "##arr.")) for h in rig.win.ui.hits)
    without_plan(rig)
    assert {"##dep.icao", "##arr.icao"} <= set(rig.win.ui.hits)


def test_the_first_time_everything_is_closed(first: Rig) -> None:
    assert headings(first) == ["integration", "flight", "screen", "sound", "connections"]
    first.click("head:integration")
    assert headings(first) == ["integration", "simbrief", "vatsim", "ivao", "navigraph", "flight", "screen", "sound",
                               "connections"]
    assert "##simbrief_id" not in first.win.ui.hits


# the headings of TarmacPilot's settings (GROUPS in its settings.py) without DRIVING and SUPPORT, which TarmacSync does
# not have; the flight bar and the wheel are TarmacSync's own parts
AS_PILOT = [(0, "ACCOUNTS", "connections"), (1, "SimBrief", "simbrief"), (1, "VATSIM", "traffic"), (1, "IVAO", "traffic"),
            (1, "Navigraph", "map"),
            (0, "FLIGHT", "simbrief"), (1, "Plan and destination", "simbrief"), (1, "Real traffic", "traffic"),
            (0, "SCREEN", "bar"), (1, "Taxi bar", "taxi_bar"), (1, "Flight bar", "flight_bar"),
            (1, "Tarmac Navigation Wheel", "map"), (1, "Units", "units"),
            (0, "SOUND", "voice"), (1, "Voice", "voice"),
            (0, "CONNECTIONS", "connections"), (1, "TarmacPilot", "tarmacpilot"), (1, "OBS", "camera")]


def test_headings_and_order_are_as_in_tarmacpilot(rig: Rig) -> None:
    assert [(level, *settings_ui.SECTIONS[n][:2]) for n, level in
            ((n, settings_ui.SECTIONS[n][2]) for n in headings(rig))] == AS_PILOT
    assert headings(rig) == list(settings_ui.SECTIONS)
    hits, texts = rig.win.ui.hits, rig.win.ui.canvas.texts
    top = {name: hits[name].rect[1] for name in hits}
    assert top["head:simbrief"] < top["##simbrief_id"] < top["head:vatsim"] < top["##vatsim_id"] < top["head:ivao"]
    assert top["head:ivao"] < top["##ivao_id"] < top["head:navigraph"] < top["head:flight"] < top["Fetch##fetch"]
    assert top["head:flightplan"] < top["head:traffic"] < top["##real_traffic"] < top["head:screen"]
    assert top["head:flight_bar"] < top["head:wheel"] < top["##ground_line"] < top["head:units"]
    assert top["head:sound"] < top["head:voice"] < top["##callouts"] < top["head:connections"]
    assert "not available yet" in texts


def test_the_pilot_ids_stay_without_real_traffic(rig: Rig) -> None:
    rig.click("##real_traffic")
    assert rig.p.cfg["real_traffic"] is False
    assert {"##vatsim_id", "##ivao_id"} <= set(rig.win.ui.hits)


def test_open_sections_are_kept_for_the_next_time(first: Rig) -> None:
    for name in ("screen", "units", "integration", "simbrief", "screen"):
        first.click("head:" + name)
    assert "sections integration:1 simbrief:1 screen:0 units:1" in first.prf()
    first.p.close_settings()
    first.p.load_cfg()
    first.p.open_settings()
    first.win = first.p.set_win
    first.draw()
    assert "##simbrief_id" in first.win.ui.hits and "##units" not in first.win.ui.hits
    first.click("head:screen")
    assert "##units" in first.win.ui.hits


def test_a_settings_file_with_the_old_groups_does_no_harm(first: Rig) -> None:
    first.p.cfg["vatsim_id"] = "12345"
    first.p.save_cfg(vatsim_id="12345", units="imperial",
                     sections="integration:1 flight:1 screen:1 units:1 voice:1 route:1 traffic:1")
    first.p.close_settings()
    first.p.load_cfg()
    assert first.p.cfg["sections"] == dict.fromkeys(("integration", "flight", "screen", "units", "voice", "traffic"), True)
    first.p.open_settings()
    first.win = first.p.set_win
    first.draw()
    assert {"##units", "##real_traffic"} <= set(first.win.ui.hits) and "##callouts" not in first.win.ui.hits
    first.click("head:sound")
    assert "##callouts" in first.win.ui.hits
    assert "vatsim_id 12345" in first.prf() and "units imperial" in first.prf()


def test_the_word_saved_is_yellow(rig: Rig, monkeypatch: pytest.MonkeyPatch) -> None:
    seen = {}
    real = glui.Ui.text_colored
    monkeypatch.setattr(glui.Ui, "text_colored", lambda ui, text, *col: (seen.__setitem__(text, col), real(ui, text, *col))[1])
    rig.p.cfg["simbrief_id"] = "123456"
    rig.draw(1.0)
    assert seen["saved!"] == settings_ui.WARN and seen["not needed with xPilot"] == settings_ui.NOTE


@pytest.mark.parametrize("text, kept", [("", {}), ("screen:1 obs:0", {"screen": True, "obs": False}), ("bars:1 flight:1", {"flight": True}),
                                        ("nonsense screen:x old:1", {})])
def test_a_strange_line_of_sections_does_no_harm(text: str, kept: dict[str, bool]) -> None:
    assert settings_ui.read_sections(text) == kept
    assert settings_ui.read_sections(settings_ui.write_sections(kept)) == kept


@pytest.mark.parametrize("name", sorted(icons.ICONS))
def test_every_icon_stays_inside_its_square(name: str) -> None:
    canvas = barcanvas.Canvas(40, 40)
    icons.draw(canvas, name, 10, 10, 16)
    points = list(canvas._v)
    assert points and min(points) >= 9 and max(points) <= 27
    assert name in {icon for _, icon, _ in settings_ui.SECTIONS.values()}


def test_the_keyboard_is_x_planes_until_a_field_is_active(rig):
    for _ in range(3):
        rig.draw(1.0)
    rig.key(char="v")
    rig.click("##real_traffic")
    assert rig.x.focus is None and rig.win.ui.field is None
    rig.click("##real_traffic")                                        # on again: the pilot IDs are back
    rig.click("##vatsim_id")
    assert rig.x.focus == 5 and rig.win.ui.field.ident == "##vatsim_id"


def test_digits_and_capitals_enter_saves_and_gives_the_keyboard_back(rig):
    without_plan(rig)
    rig.click("##vatsim_id")
    rig.type("12a3 45")
    assert rig.win.ui.field.text == "12345"
    rig.key(rig.x.VK_RETURN)
    assert rig.x.focus is None and rig.p.cfg["vatsim_id"] == "12345" and "vatsim_id 12345" in rig.prf()
    rig.click("##dep.icao")
    rig.type("a b")
    assert rig.win.ui.field.text == "A B"
    rig.key(rig.x.VK_ENTER)
    assert rig.x.focus is None and rig.p.sel["dep"]["icao"] == "A B"


def test_caret_delete_selection_copy_paste_and_undo(rig):
    without_plan(rig)
    rig.click("##dep.icao")
    f, x = rig.win.ui.field, rig.x
    rig.type("ABCDE")
    rig.key(x.VK_HOME)
    rig.key(x.VK_RIGHT)
    rig.key(x.VK_DELETE)
    assert f.text == "ACDE" and f.caret == 1
    rig.key(x.VK_END)
    rig.key(x.VK_BACK)
    rig.key(x.VK_LEFT)
    rig.type("x")
    assert f.text == "ACXD"
    rig.key(x.VK_END)
    rig.key(x.VK_LEFT, flags=x.ShiftFlag)
    rig.key(x.VK_LEFT, flags=x.ShiftFlag)
    rig.key(x.VK_C, flags=x.ControlFlag)
    assert rig.clip[0] == "XD" and f.text == "ACXD"
    rig.key(x.VK_X, flags=x.ControlFlag)
    assert f.text == "AC"
    rig.clip[0] = "q q\nsecond line"
    rig.key(x.VK_V, flags=x.ControlFlag)
    assert f.text == "ACQ Q"
    rig.key(x.VK_Z, flags=x.ControlFlag)
    assert f.text == "AC"
    rig.key(x.VK_A, flags=x.ControlFlag)
    rig.type("z")
    assert f.text == "Z"
    rig.win.key_press(5, ord("k"), x.UpFlag, 75, None, 0)            # a key going up types nothing
    assert f.text == "Z"
    rig.clip[0] = "12x34"
    rig.click("##ivao_id")
    rig.key(x.VK_V, flags=x.ControlFlag)
    assert rig.win.ui.field.text == "1234"


def test_tab_goes_to_the_next_field_and_a_double_click_takes_all(rig):
    rig.click("##vatsim_id")
    rig.type("1234567")
    rig.key(rig.x.VK_TAB)
    assert rig.p.cfg["vatsim_id"] == "1234567" and rig.win.ui.field.ident == "##ivao_id" and rig.x.focus == 5
    rig.type("88")
    r = rig.win.ui.hits["##ivao_id"].rect
    at = r[0] + 10, r[1] + 5 - rig.win.scroll
    rig.click_at(*at)
    rig.mouse(rig.x.MouseDown, *at)                                    # at once again
    rig.draw()
    assert rig.win.ui.field.selection() == (0, 2)


def test_escape_takes_the_typing_back_also_after_it_was_saved(rig):
    without_plan(rig)
    rig.click("##dep.icao")
    rig.type("A")
    rig.key(rig.x.VK_ESCAPE)
    assert rig.x.focus is None and not rig.p.sel["dep"].get("icao")
    rig.click("##dep.icao")
    rig.type("B")
    rig.draw(2.0)                                                     # a pause: saved while typing
    assert rig.p.sel["dep"]["icao"] == "B" and rig.x.focus == 5
    rig.key(rig.x.VK_ESCAPE)
    rig.draw(2.0)
    assert not rig.p.sel["dep"].get("icao") and rig.x.focus is None


def test_leaving_the_field_any_way_saves_it_and_gives_the_keyboard_back(rig):
    def typed(text):
        rig.click("##vatsim_id")
        rig.key(rig.x.VK_A, flags=rig.x.ControlFlag)
        rig.type("10000" + text)
        assert rig.x.focus == 5

    def saved(text):
        assert rig.x.focus is None and rig.win.ui.field is None and rig.p.cfg["vatsim_id"] == "10000" + text
    typed("1")
    rig.click_at(300, 5)                                             # a click elsewhere in the window
    saved("1")
    typed("2")
    rig.held[0], rig.x.mouse = True, (900, 900)                      # a press outside the window
    rig.draw()
    rig.draw()
    rig.held[0] = False
    saved("2")
    typed("3")
    rig.win.key_press(5, 0, 0, 0, None, 1)                           # X-Plane takes the keyboard
    rig.draw()
    saved("3")
    typed("4")
    rig.x.focus = None                                               # taken without a word: we do not take it back
    rig.draw()
    rig.draw()
    saved("4")
    typed("5")
    rig.p.settings_act("close", None)
    rig.p.close_settings()                                           # what the loop does
    assert rig.x.focus is None and rig.p.cfg["vatsim_id"] == "100005" and rig.p.set_win is None


def test_the_x_of_the_title_bar_closes_it_and_gives_the_keyboard_back(rig):
    rig.click("##vatsim_id")
    rig.type("1234569")
    rig.x.visible = 0
    rig.p.refs = {k: None for k in ("lat", "lon", "elev", "gs", "hdg", "ias", "vs", "gnd", "local")}
    rig.p.loop(0.5, 0.5, 1, None)
    assert rig.p.set_win is None and rig.x.focus is None and rig.p.cfg["vatsim_id"] == "1234569"


def test_a_drawing_failure_gives_the_keyboard_back_logs_once_and_keeps_the_settings(rig, capsys):
    rig.click("##vatsim_id")
    rig.type("6")
    real = dict(rig.p.cfg)

    def broken(*a):
        raise RuntimeError("no card")
    rig.gl.glDrawArrays = broken
    capsys.readouterr()
    for _ in range(4):
        rig.draw(2.0)
    assert capsys.readouterr().out.count("no card") == 1 and rig.x.focus is None and rig.p.set_win is rig.win
    assert {k: v for k, v in rig.p.cfg.items() if k != "vatsim_id"} == {k: v for k, v in real.items() if k != "vatsim_id"}
    del rig.gl.glDrawArrays
    rig.gl.calls.clear()
    rig.draw(barcanvas.RETRY_S)
    assert any(n == "glDrawArrays" for n, a in rig.gl.calls)


def test_copy_puts_the_web_address_on_the_clipboard(rig: Rig, monkeypatch: pytest.MonkeyPatch) -> None:
    url = dict(TS.SettingsView(rig.p).obs_urls)["Bar"]
    monkeypatch.setattr(glui, "sys", SimpleNamespace(platform="win32"))
    rig.click("Copy##Bar")
    assert rig.clip[0] == url
    ran: list[tuple[list[str], io.BytesIO]] = []

    class Stdin(io.BytesIO):
        def close(self) -> None:                    # keep what was written
            pass

    def popen(tool: list[str], **more: object) -> SimpleNamespace:
        ran.append((tool, Stdin()))
        return SimpleNamespace(stdin=ran[-1][1])
    monkeypatch.setattr(glui.subprocess, "Popen", popen)       # never the real clipboard
    monkeypatch.setattr(glui, "sys", SimpleNamespace(platform="darwin"))
    rig.click("Copy##Bar")
    assert [(tool, pipe.getvalue()) for tool, pipe in ran] == [(["pbcopy"], url.encode())]

    def missing(tool: list[str], **more: object) -> SimpleNamespace:
        ran.append((tool, Stdin()))
        raise FileNotFoundError(tool[0])
    ran.clear()
    monkeypatch.setattr(glui.subprocess, "Popen", missing)
    monkeypatch.setattr(glui, "sys", SimpleNamespace(platform="linux"))
    rig.click("Copy##Bar")                          # none of them there: no error
    assert [tool[0] for tool, _ in ran] == ["wl-copy", "xclip", "xsel"]


def test_checkbox_button_and_header(rig):
    rig.click("##flight_bar")                                         # on by default: the first click switches it off
    assert rig.p.cfg["flight_bar"] is False and "flight_bar 0" in rig.prf()
    rig.click("##flight_bar")
    assert rig.p.cfg["flight_bar"] is True and "flight_bar 1" in rig.prf()
    rig.click("##sim_bar")
    assert rig.p.cfg["sim_bar"] is False and "##bar_opacity" not in rig.win.ui.hits
    rig.click("##sim_bar")
    rig.p.cfg["bar_geo"] = "1 200 300 100"
    rig.click("Reset##bar_reset")
    assert rig.p.cfg["bar_geo"] == ""
    rig.click("head:simbrief")
    assert "##simbrief_id" not in rig.win.ui.hits
    rig.click("head:simbrief")
    assert "##simbrief_id" in rig.win.ui.hits
    pos = rig.centre("##sim_bar")
    rig.mouse(rig.x.MouseDown, *pos)                                  # released elsewhere: nothing happens
    rig.draw()
    rig.mouse(rig.x.MouseUp, pos[0] + 200, pos[1])
    rig.draw()
    assert rig.p.cfg["sim_bar"] is True
    rig.click("Close")
    assert rig.p.set_closing


def test_a_slider_applies_while_dragged_and_saves_when_released(rig):
    x, y = rig.centre("##bar_opacity")
    r = rig.win.ui.hits["##bar_opacity"].rect
    rig.mouse(rig.x.MouseDown, r[0] + 1, y)
    rig.draw()
    assert rig.p.cfg["bar_opacity"] == 10
    rig.mouse(rig.x.MouseDrag, x, y)
    rig.draw()
    assert rig.p.cfg["bar_opacity"] == 55 and "bar_opacity" not in rig.prf()
    rig.mouse(rig.x.MouseDrag, r[2] + 500, y + 300)
    rig.draw()
    assert rig.p.cfg["bar_opacity"] == 100
    rig.mouse(rig.x.MouseUp, r[2] + 500, y + 300)
    rig.draw()
    assert "bar_opacity 100" in rig.prf()


def test_the_blue_line_has_a_distance_slider_without_steps(rig):
    hits = lambda: rig.win.ui.hits
    assert "##ball_dist" in hits() and "##ball_mode" not in hits()
    _, y = rig.centre("##ball_dist")
    r = hits()["##ball_dist"].rect
    rig.mouse(rig.x.MouseDown, r[0] + 1, y)
    rig.draw()
    assert rig.p.cfg["ball_dist"] == 10.0 and "ball_dist" not in rig.prf()
    rig.mouse(rig.x.MouseDrag, r[0] + (r[2] - r[0]) * 0.4137, y)
    rig.draw()
    value = rig.p.cfg["ball_dist"]
    assert 10.0 < value < 100.0 and value != int(value)
    rig.mouse(rig.x.MouseUp, r[0] + (r[2] - r[0]) * 0.4137, y)
    rig.draw()
    assert "ball_dist %s\n" % value in rig.prf()
    rig.mouse(rig.x.MouseDown, r[0] + 20, y)
    rig.draw()
    rig.mouse(rig.x.MouseDrag, r[2] + 500, y)
    rig.draw()
    rig.mouse(rig.x.MouseUp, r[2] + 500, y)
    rig.draw()
    assert rig.p.cfg["ball_dist"] == 100.0 and "ball_dist 100.0" in rig.prf()
    rig.click("##ground_line")
    assert rig.p.cfg["ground_line"] is False and not any(k.startswith("##ball_") for k in hits())


def test_drop_down_lists_one_open_inside_the_window_and_closed_by_a_click_elsewhere(rig, gates):
    rig.click("##units")
    ui = rig.win.ui
    assert ui.combo == "##units" and [r.label for r in ui.rows] == ["Metric", "Imperial"]
    rig.row("Imperial##units")
    assert ui.combo is None and rig.p.cfg["units"] == "imperial" and "units imperial" in rig.prf()
    rig.click("##units")
    rig.click_at(500, 8)                                              # elsewhere: closes, and does nothing else
    assert ui.combo is None and rig.p.cfg["units"] == "imperial"
    for ident in ("##dep.gate",):
        rig.click(ident)
        assert ui.combo == ident
        box = rig.win.list_box
        assert box[0] >= 0 and box[1] >= 0 and box[2] <= 560 and box[3] <= 620
        rig.click_at(540, 5)
        assert ui.combo is None
    rig.click("##units")
    rig.held[0], rig.x.mouse = True, (900, 900)
    rig.draw()
    rig.draw()
    assert ui.combo is None


def test_a_long_list_scrolls_with_the_wheel_and_filters(rig, gates):
    rig.click("##dep.gate")
    ui, win = rig.win.ui, rig.win
    assert len(ui.rows) == 42                                        # filter, none, 40 stands
    box, before = win.list_box, win.scroll
    for _ in range(30):
        assert win.wheel(5, *rig.at(box[0] + 10, box[1] + 30), 0, -1, None) == 1
        rig.draw()
    assert win.scroll == before and win.list_scroll > 0 and "E10" in win.layers["list_rows"][1].texts
    rig.row("E10##dep.gate")
    assert rig.p.sel["dep"]["gate"] == "E10" and ui.combo is None
    rig.click("##dep.gate")
    assert win.list_scroll > 0                                        # opened at the chosen one
    win.list_scroll = 0.0
    rig.draw()
    rig.row("filter##dep.gate")
    assert rig.x.focus == 5 and ui.combo == "##dep.gate"
    rig.type("d1")
    assert [r.label for r in ui.rows] == ["filter", "-", "D1", "D10"]
    rig.row("D10##dep.gate")
    assert rig.p.sel["dep"]["gate"] == "D10" and rig.x.focus is None and ui.combo is None


def test_scrolling_with_wheel_and_scrollbar_and_a_resized_window(rig):
    win, ui = rig.win, rig.win.ui
    assert ui.height > 620 and win.thumb("main")
    win.wheel(5, *rig.at(200, 300), 0, -1, None)
    assert win.scroll == glui.WHEEL_PX
    for _ in range(100):
        win.wheel(5, *rig.at(200, 300), 0, -1, None)
    assert win.scroll == pytest.approx(ui.height - 620)
    (tx0, ty0, tx1, ty1), thumb = win.thumb("main")
    rig.mouse(rig.x.MouseDown, tx0 + 6, thumb[1] + 5)
    rig.mouse(rig.x.MouseDrag, tx0 + 6, -200)
    rig.mouse(rig.x.MouseUp, tx0 + 6, -200)
    rig.draw()
    assert win.scroll == 0
    win.scroll = 500.0
    rig.x.geo = (0, 2000, 800, 0)                                     # larger than all of it
    rig.draw()
    assert win.size == (800, 2000) and win.scroll == 0 and win.thumb("main") is None
    rig.x.geo = (0, 300, 400, 0)
    rig.draw()
    assert win.thumb("main") and ui.hits["##simbrief_id"].rect[2] <= 400


def test_the_footer_is_small_and_at_the_bottom_of_the_window(first: Rig, monkeypatch: pytest.MonkeyPatch) -> None:
    win, ui = first.win, first.win.ui
    texts = ui.canvas.texts
    assert texts[-2].startswith("TarmacSync v%s " % TS.VERSION) and "vPilotMcWillem" in texts[-2] and "MPL 2.0" in texts[-1]
    assert win.thumb("main") is None and win.size[1] - 2 * glui.PAD < ui.height <= win.size[1]      # at the bottom, no scrollbar for it
    assert all(ch in letters._FULL or ch.isspace() for ch in texts[-2] + texts[-1])
    placed, real = [], ui._text
    monkeypatch.setattr(ui, "_text", lambda x, y, text, col: placed.append((x, len(text) * glui.FONT_W * ui.canvas._scale, text)) or real(x, y, text, col))
    first.x.geo = (0, 150, 300, 0)                                    # small: below everything, still inside
    first.draw()
    assert ui.hits["Close"].rect[3] < ui.height - 2 * glui.FONT_H * 0.5
    small = [(x, w) for x, w, text in placed if "TarmacXP" in text or "MPL" in text][-2:]      # the last layout: beside the scrollbar
    assert len(small) == 2 and all(x >= 0 and x + w <= 300 - glui.BAR_W for x, w in small)


def test_laid_out_only_when_something_changed(rig, monkeypatch):
    runs, real = [], settings_ui.draw
    monkeypatch.setattr(settings_ui, "draw", lambda *a: runs.append(1) or real(*a))
    rig.draw(1.0)
    del runs[:]
    rig.gl.calls.clear()
    for _ in range(40):
        rig.draw(0.1)
    assert not runs and sum(n == "glDrawArrays" for n, a in rig.gl.calls) >= 80
    count = lambda name: sum(n == name for n, a in rig.gl.calls)
    assert count("glPushAttrib") == count("glPopAttrib") and count("glPushMatrix") == count("glPopMatrix")
    assert count("glPushClientAttrib") == count("glPopClientAttrib")
    rig.p.state.status = "Plan fetched"
    rig.draw(1.0)
    assert runs and "Plan fetched" in rig.win.ui.canvas.texts
    del runs[:]
    rig.x.mouse = rig.at(*rig.centre("Fetch##fetch"))                  # only the light under the mouse
    rig.win.cursor(5, *rig.x.mouse, None)
    rig.draw()
    assert not runs


def test_zero_and_o_differ_and_the_map_has_the_same_letters():
    assert letters.strokes("0") != letters.strokes("O")
    pairs = letters.lines("0", 0, 0, 6)
    assert [(a / 6, b / 6) for a, b in pairs] == [p for seg in letters.strokes("0") for p in seg]
    assert len(letters.lines("G", 0, 0, 6)) == 2 * len(letters.strokes("G"))


def test_nothing_uses_dear_imgui():
    top = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for name in ("main.py", "TarmacSync_lib/glui.py", "TarmacSync_lib/barcanvas.py", "TarmacSync_lib/settings_ui.py"):
        with open(os.path.join(top, name), encoding="utf-8") as f:
            assert not re.search(r"^\s*(from|import)\b.*imgui", f.read(), re.M), name


# ---------------------------------------------------------------- "saved!" behind a field that was changed
class Marks:
    """Where "saved!" stands in the last laying out: [(x, y, colour)]."""

    def __init__(self, rig: Rig, monkeypatch: pytest.MonkeyPatch) -> None:
        self.rig, self.at = rig, []
        begin, say = glui.Ui.begin, glui.Ui.text_colored

        def started(ui, *a):
            self.at.clear()
            begin(ui, *a)

        def said(ui, text, *col):
            if text == "saved!":
                self.at.append((ui.x, ui.y, col))
                assert ui.x + len(text) * glui.FONT_W <= ui._right(), "outside the window"
            say(ui, text, *col)
        monkeypatch.setattr(glui.Ui, "begin", started)
        monkeypatch.setattr(glui.Ui, "text_colored", said)
        monkeypatch.setattr(rig.p, "start_fetch", lambda: None)     # never the real SimBrief
        self.again()

    def again(self, later: float = 1.0) -> None:
        self.rig.win.dirty = True
        self.rig.draw(later)

    def fields(self) -> list[str]:
        """The controls with "saved!" on their line, one entry for each word."""
        hits = self.rig.win.ui.hits
        assert all(col == settings_ui.WARN for _, _, col in self.at)
        out = []
        for x, y, _ in self.at:
            line = [k for k, h in hits.items() if not k.startswith("head:") and abs(h.rect[1] - y) < 2 and h.rect[2] < x]
            assert len(line) == 1, (line, x, y)
            out += line
        return sorted(out)


@pytest.fixture
def marks(rig: Rig, monkeypatch: pytest.MonkeyPatch, tmp_path) -> Marks:
    plugin = tmp_path / "PI_TarmacPilot.py"
    plugin.write_text("")
    monkeypatch.setattr(TS, "TP_PLUGIN", str(plugin))
    return Marks(rig, monkeypatch)


def slide(rig: Rig, ident: str, part: float, release: bool = True) -> None:
    """Press on a slider and drag to this part of it."""
    _, y = rig.centre(ident)
    left, _, right, _ = rig.win.ui.hits[ident].rect
    rig.now[0] += 1.0
    rig.mouse(rig.x.MouseDown, left + 10, y)
    rig.draw()
    rig.mouse(rig.x.MouseDrag, left + (right - left) * part, y)
    rig.draw()
    if release:
        rig.mouse(rig.x.MouseUp, left + (right - left) * part, y)
        rig.draw()


def fill(rig: Rig, ident: str, text: str) -> None:
    rig.click(ident)
    rig.key(rig.x.VK_A, flags=rig.x.ControlFlag)
    rig.type(text)
    rig.draw(2.0)                                   # a pause: written


CHECKS = ["##sim_bar", "##callouts", "##flight_bar", "##ground_line", "##real_traffic", "##tarmacpilot"]
SLIDERS = ["##bar_opacity", "##bar_font", "##fbar_opacity", "##fbar_font", "##ball_size", "##ball_dist",
           "##ball_bright", "##ball_glow"]
LISTS = [("##units", "Imperial##units"), ("##ball_day", "Yellow##ball_day"),
         ("##ball_night", "White##ball_night")]
TYPED = [("##vatsim_id", "1234567"), ("##ivao_id", "654321"), ("##simbrief_id", "123456"), ("##dep.icao", "EHAM"),
         ("##arr.icao", "KJFK")]


def change(rig: Rig, ident: str) -> None:
    if ident in CHECKS:
        rig.click(ident)
    elif ident in SLIDERS:
        slide(rig, ident, 0.9)
    elif ident in dict(LISTS):
        rig.click(ident)
        rig.row(dict(LISTS)[ident])
    else:
        fill(rig, ident, dict(TYPED)[ident])


EVERY = CHECKS + SLIDERS + [i for i, _ in LISTS] + [i for i, _ in TYPED]


@pytest.mark.parametrize("ident", EVERY)
def test_a_changed_field_says_saved_behind_it(rig: Rig, marks: Marks, ident: str) -> None:
    without_plan(rig)
    assert marks.fields() == []                     # nothing changed yet
    change(rig, ident)
    marks.again()
    assert marks.fields() == [ident]


@pytest.mark.parametrize("ident", EVERY)
def test_no_saved_when_writing_fails(rig: Rig, marks: Marks, monkeypatch: pytest.MonkeyPatch, tmp_path, ident: str) -> None:
    def locked(*a):
        raise OSError("locked")
    without_plan(rig)
    (tmp_path / "a_file").write_text("")
    monkeypatch.setattr(TS, "write_prefs", locked)
    monkeypatch.setattr(TS, "write_simbrief_id", lambda *a: False)
    monkeypatch.setattr(rig.p, "sel_path", lambda: str(tmp_path / "a_file" / "sel.json"))
    change(rig, ident)
    marks.again()
    assert marks.fields() == []


@pytest.mark.parametrize("ident", ["##simbrief_id", "##vatsim_id", "##ivao_id"])
def test_a_cleared_id_says_saved_behind_the_grey_words(rig: Rig, marks: Marks, ident: str) -> None:
    fill(rig, ident, "123456")
    rig.key(rig.x.VK_A, flags=rig.x.ControlFlag)
    rig.key(rig.x.VK_DELETE)
    rig.draw(2.0)
    marks.again()
    words = {"##simbrief_id": "not set", "##vatsim_id": "not needed with xPilot", "##ivao_id": "when you fly on IVAO"}
    assert words[ident] in rig.win.ui.canvas.texts and marks.fields() == [ident]


def test_a_slider_says_saved_only_when_it_is_let_go(rig: Rig, marks: Marks) -> None:
    slide(rig, "##bar_font", 0.9, release=False)
    assert marks.fields() == []
    x, y = rig.x.mouse
    rig.mouse(rig.x.MouseUp, x - rig.x.geo[0], rig.x.geo[1] - y)
    rig.draw()
    assert marks.fields() == ["##bar_font"]
    slide(rig, "##bar_font", 0.3, release=False)    # dragged again: gone until it is written
    assert marks.fields() == []
    x, y = rig.x.mouse
    rig.mouse(rig.x.MouseUp, x - rig.x.geo[0], rig.x.geo[1] - y)
    rig.draw()
    assert marks.fields() == ["##bar_font"]


def test_saved_goes_by_itself_and_comes_back_with_a_new_change(rig: Rig, marks: Marks) -> None:
    change(rig, "##callouts")
    marks.again(2.5)
    assert marks.fields() == ["##callouts"]
    rig.draw(0.6)                                   # X-Plane just draws on: no click, nothing changed
    assert marks.fields() == []
    change(rig, "##callouts")
    marks.again()
    assert marks.fields() == ["##callouts"]
    rig.draw(3.0)
    assert marks.fields() == [] and not settings_ui.fading()


def test_each_saved_goes_at_its_own_time(rig: Rig, marks: Marks) -> None:
    change(rig, "##callouts")
    rig.draw(2.0)
    change(rig, "##units")
    rig.draw(1.5)
    assert marks.fields() == ["##units"]
    rig.draw(2.0)
    assert marks.fields() == []


def test_the_wheel_label_fits_before_its_box(rig: Rig) -> None:
    shown = rig.win.ui.canvas.texts
    assert "Tarmac Navigation Wheel" in shown and "Blue line on ground" not in shown
    end = glui.PAD + glui.INDENT + len("Tarmac Navigation Wheel") * glui.FONT_W       # it stands under a group
    assert end + glui.GAP_X <= settings_ui.CONTROL_X
    assert rig.win.ui.hits["##ground_line"].rect[0] == settings_ui.CONTROL_X


def test_saved_is_gone_after_the_window_is_closed(rig: Rig, marks: Marks) -> None:
    change(rig, "##callouts")
    marks.again()
    assert marks.fields() == ["##callouts"]
    rig.p.close_settings()
    rig.p.open_settings()
    rig.win = rig.p.set_win
    rig.draw()
    assert marks.fields() == []


def test_saved_stands_after_the_grey_words(rig: Rig, marks: Marks) -> None:
    for ident, words in (("##callouts", "each once per flight"), ("##real_traffic", "looked at when you are at an airport")):
        change(rig, ident)
        if ident == "##real_traffic":               # on again: the longest words, still inside the window
            change(rig, ident)
        marks.again()
        assert words in rig.win.ui.canvas.texts and ident in marks.fields()
    change(rig, "##tarmacpilot")                    # it was off: TarmacPilot was not there at the start
    marks.again()
    assert "leads while it shows a route" in rig.win.ui.canvas.texts and "##tarmacpilot" in marks.fields()


def test_buttons_and_headings_say_nothing(rig: Rig, marks: Marks) -> None:
    rig.click("Reset##bar_reset")
    rig.click("Fetch##fetch")
    rig.click("head:obs")
    rig.click("head:obs")
    marks.again()
    assert marks.fields() == []


# every act name the settings window had before the groups were laid out as TarmacPilot's
ACTS = {"real_traffic", "vatsim_id", "ivao_id", "simbrief_id", "fetch", "tarmacpilot", "sim_bar", "bar_opacity",
        "bar_opacity_save", "bar_font", "bar_font_save", "bar_reset", "callouts", "ground_line", "ball_dist",
        "ball_dist_save", "ball_day", "ball_night", "ball_size", "ball_size_save", "ball_bright", "ball_bright_save", "ball_glow", "ball_glow_save", "flight_bar", "fbar_opacity", "fbar_opacity_save", "fbar_font", "fbar_font_save", "fbar_reset",
        "units", "dep.icao", "arr.icao", "close", "section"}


def test_every_act_is_still_reached(rig: Rig, marks: Marks, monkeypatch: pytest.MonkeyPatch) -> None:
    without_plan(rig)
    seen = set()
    real = rig.p.settings_act
    monkeypatch.setattr(rig.p, "settings_act", lambda name, value: seen.add(name) or real(name, value))
    marks.again()
    for ident in SLIDERS + [i for i, _ in LISTS] + [i for i, _ in TYPED]:       # first: a box switched off hides them
        change(rig, ident)
    for ident in ("Reset##bar_reset", "Reset##fbar_reset", "Fetch##fetch", "head:obs"):
        rig.click(ident)
    for ident in CHECKS:
        rig.click(ident)
    rig.click("Close")
    assert seen == ACTS

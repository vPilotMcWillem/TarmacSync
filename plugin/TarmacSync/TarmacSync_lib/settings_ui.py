# -*- coding: utf-8 -*-
"""The TarmacSync settings window, drawn in OpenGL (glui) in the colours of the bars.

draw(gl, ui, act):  `gl` = the controls (glui.Ui, which answers Dear ImGui's calls); `ui` gives the values, `act(name, value)` changes them.  ui has:
  simbrief_id, status, plan (dict or None), tp_available, tarmacpilot, sim_bar, sel {"dep": {...}, "arr": {...}},
  obs_urls, version.
act returns True when the change was written to its file, so the field can say "saved!".
act names: real_traffic, vatsim_id, ivao_id, simbrief_id, fetch, tarmacpilot, sim_bar, bar_opacity, bar_opacity_save, bar_font, bar_font_save, bar_reset,
callouts, ground_line, ball_day, ball_night, ball_size, ball_size_save, ball_dist, ball_dist_save,
ball_bright, ball_bright_save, ball_glow, ball_glow_save, ball_speed, flight_bar, fbar_opacity, fbar_opacity_save, fbar_font, fbar_font_save, fbar_reset, dep.<field>, arr.<field>, close,
section (name, open)."""
import os
import time

from . import barcanvas, glui, night, units


NOTE, WARN = barcanvas.GREY, barcanvas.YELLOW

WINDOW_W, WINDOW_H = 560, 620
CONTROL_X = 200                     # every control starts here: one straight column
BUTTON_W = 110
ID_PAUSE_S = 1.5                    # typing paused this long = the field is complete
FOOTER = ("TarmacSync v%s   (c) 2026 vPilotMcWillem, creator of TarmacXP",
          "Open-source software under the Mozilla Public License 2.0 (MPL 2.0)")
_draft = {}                         # field -> (text being typed, time of the last key)
SAVED_S = 3.0                       # "saved!" stays this long
_saved = {}                         # field -> when its last change was written; False: it was not
_sliding = set()                    # sliders being dragged: their new value is not written yet


def opened():
    """The window is opened: no field says "saved!" yet."""
    _saved.clear()
    _sliding.clear()


def fading():
    """A "saved!" still has to go: the window is to be laid out again."""
    return any(at is not False for at in _saved.values())


def draw(gl, ui, act):
    now = time.monotonic()
    for field in [f for f, at in _saved.items() if at is not False and now - at >= SAVED_S]:
        del _saved[field]
    _window(gl, ui, act)


# ---------------------------------------------------------------- widgets
def _row(gl, label):
    gl.align_text_to_frame_padding()
    gl.text(label)
    gl.same_line(CONTROL_X)


def _change(act, name, value, field=None):
    _saved[field or name] = time.monotonic() if act(name, value) else False


def _mark(gl, field):
    """"saved!" behind the control (and its grey words) on this line."""
    if _saved.get(field, False) is not False and field not in _sliding:
        gl.same_line()
        gl.text_colored("saved!", *WARN)            # saved: seen at a glance


def _note(gl, text, colour=NOTE):
    gl.push_text_wrap_pos(0.0)
    gl.text_colored(text, *colour)
    gl.pop_text_wrap_pos()


# The headings, in the order of the window (as TarmacPilot's): name -> (title, icon, level).  All are closed until the pilot
# opens them.
SECTIONS = {
    "integration": ("ACCOUNTS", "connections", 0),
    "simbrief": ("SimBrief", "simbrief", 1),
    "vatsim": ("VATSIM", "traffic", 1),
    "ivao": ("IVAO", "traffic", 1),
    "navigraph": ("Navigraph", "map", 1),
    "flight": ("FLIGHT", "simbrief", 0),
    "flightplan": ("Plan and destination", "simbrief", 1),
    "traffic": ("Real traffic", "traffic", 1),
    "screen": ("SCREEN", "bar", 0),
    "taxi_bar": ("Taxi bar", "taxi_bar", 1),
    "flight_bar": ("Flight bar", "flight_bar", 1),
    "wheel": ("TarmacRabbit", "rabbit", 1),
    "units": ("Units", "units", 1),
    "sound": ("SOUND", "voice", 0),
    "voice": ("Voice", "voice", 1),
    "connections": ("CONNECTIONS", "connections", 0),
    "tarmacpilot": ("TarmacPilot", "tarmacpilot", 1),
    "obs": ("OBS", "camera", 1),
}


def read_sections(text: str) -> dict[str, bool]:
    """The line of the settings file ("screen:1 obs:0") -> {name: open}; what is not a section is left out."""
    pairs = (word.partition(":") for word in text.split())
    return {name: value == "1" for name, _, value in pairs if name in SECTIONS and value in ("0", "1")}


def write_sections(kept: dict[str, bool]) -> str:
    """The other way round."""
    return " ".join("%s:%d" % (name, kept[name]) for name in SECTIONS if name in kept)


def _section(gl, ui, act, name: str) -> bool:
    """The heading of a section; True when it is open."""
    title, icon, level = SECTIONS[name]
    shown = ui.sections.get(name, False)
    if gl.section(name, title, icon, shown, level):
        shown = not shown
        act("section", (name, shown))
    return shown


def _check(gl, label, state, name, act, enabled=True, after=""):
    _row(gl, label)
    if not enabled:
        gl.text_disabled("not installed")
        gl.separator()
        return
    clicked, _ = gl.checkbox("##" + name, bool(state))
    if clicked:
        _change(act, name, not state)
    if after:
        gl.same_line()
        gl.text_colored(after, *NOTE)
    _mark(gl, name)
    gl.separator()


def _text_field(gl, label, key, saved, act, width=-1, digits=False, hint="", fixed=False):
    """A field that saves itself after a short pause in typing or when it is left.  hint: grey words behind it;
    fixed: it holds an ID, so it says "saved!" as long as it has one (never when writing it failed)."""
    _row(gl, label)
    gl.push_item_width(width)
    shown = _draft[key][0] if key in _draft else (saved or "")
    flags = getattr(gl, "INPUT_TEXT_CHARS_DECIMAL", 0) if digits else getattr(gl, "INPUT_TEXT_CHARS_UPPERCASE", 0)
    changed, typed = gl.input_text("##" + key, shown, 64, flags)
    gl.pop_item_width()
    if changed:
        typed = "".join(c for c in typed if c.isdigit())[:9] if digits else typed.upper()
        _draft[key] = (typed, time.monotonic())
    if key in _draft and (gl.is_item_deactivated() or time.monotonic() - _draft[key][1] >= ID_PAUSE_S):
        value = _draft.pop(key)[0].strip()
        if value != (saved or ""):
            _change(act, key, value)
    if fixed and saved and _saved.get(key) is not False:
        gl.same_line()
        gl.text_colored("saved!", *WARN)
    else:
        if hint:
            gl.same_line()
            gl.text_colored(hint, *NOTE)
        _mark(gl, key)
    gl.separator()


def _units(gl, current, act):
    _row(gl, "Units (bars and map)")
    gl.push_item_width(200)
    try:
        combo = gl.begin_combo("##units", current.capitalize())
        if getattr(combo, "opened", bool(combo)):
            try:
                for name in units.NAMES:
                    if gl.selectable("%s##units" % name.capitalize(), name == current)[0] and name != current:
                        _change(act, "units", name)
            finally:
                gl.end_combo()
    finally:                                        # always in balance, or ImGui crashes
        gl.pop_item_width()
    _mark(gl, "units")
    gl.separator()


def _slider(gl, act, name: str, value: float, low: float, high: float, form: str) -> None:
    """A slider: shown at once while dragged, written when it is let go."""
    gl.push_item_width(200)
    if isinstance(low, float):                  # without steps
        changed, v = gl.slider_float("##" + name, float(value), low, high, form)
    else:
        changed, v = gl.slider_int("##" + name, int(value), low, high, form)
    gl.pop_item_width()
    if changed:
        _sliding.add(name)
        act(name, v)
    if gl.is_item_deactivated():
        _sliding.discard(name)
    if gl.is_item_deactivated_after_edit():
        _change(act, name + "_save", None, name)
    _mark(gl, name)


def _choice(gl, act, label: str, name: str, value: str, choices) -> None:
    """A drop down list of words; the choice is written at once."""
    _row(gl, label)
    gl.push_item_width(200)
    try:
        combo = gl.begin_combo("##" + name, value.capitalize())
        if getattr(combo, "opened", bool(combo)):
            try:
                for word in choices:
                    if gl.selectable("%s##%s" % (word.capitalize(), name), word == value)[0] and word != value:
                        _change(act, name, word)
            finally:
                gl.end_combo()
    finally:                                        # always in balance, or ImGui crashes
        gl.pop_item_width()
    _mark(gl, name)


def _ball(gl, ui, act) -> None:
    """The ball on the line: its colours, size, how far ahead it rolls when you stand, how bright it is and
    how strong its glow, and whether it goes further ahead with more speed."""
    _choice(gl, act, "Colour vision", "ball_vision", ui.ball_vision, night.VISION)
    _choice(gl, act, "Colour by day", "ball_day", ui.ball_day, night.COLOURS)
    _choice(gl, act, "Colour at night", "ball_night", ui.ball_night, night.COLOURS)
    _row(gl, "Size")
    _slider(gl, act, "ball_size", ui.ball_size, *night.RANGES["ball_size"][1:], "%d cm")
    _row(gl, "Distance")
    _slider(gl, act, "ball_dist", ui.ball_dist, *night.RANGES["ball_dist"][1:], "%.0f m")
    _row(gl, "Brightness")
    _slider(gl, act, "ball_bright", ui.ball_bright, *night.RANGES["ball_bright"][1:], "%d%%")
    _row(gl, "Glow")
    _slider(gl, act, "ball_glow", ui.ball_glow, *night.RANGES["ball_glow"][1:], "%d%%")
    _check(gl, "Speed dependent", ui.ball_speed, "ball_speed", act)
    gl.separator()


# ---------------------------------------------------------------- the parts of the window
def _simbrief(gl, ui, act):
    _text_field(gl, "SimBrief Pilot ID", "simbrief_id", ui.simbrief_id, act, 120, digits=True,
                hint="" if ui.simbrief_id else ("from TarmacPilot" if ui.tp_simbrief_id else "not set"), fixed=True)


def _network(gl, ui, act, network, hint):
    saved = getattr(ui, network + "_id")
    _text_field(gl, "%s pilot ID" % network.upper(), network + "_id", saved, act, 120, digits=True,
                hint="" if saved else hint, fixed=True)


def _vatsim(gl, ui, act):
    _network(gl, ui, act, "vatsim", "not needed with xPilot")


def _ivao(gl, ui, act):
    _network(gl, ui, act, "ivao", "when you fly on IVAO")


def _navigraph(gl, ui, act):
    _row(gl, "Navigraph")                       # a place for later, as TarmacPilot: no field, no setting, no network
    gl.text_disabled("not available yet")
    gl.separator()


def _flight_plan(gl, ui, act):
    plan = ui.plan
    _row(gl, "Flight plan")
    if gl.button("Fetch##fetch", BUTTON_W, 0):
        act("fetch", None)
    gl.same_line()
    gl.text(("%s - %s  %s" % (plan["origin"], plan["destination"], plan.get("callsign") or "")) if plan else "none")
    _note(gl, ui.status or "")
    for side, label in (("dep", "Departure airport"), ("arr", "Arrival airport")):
        typed = (ui.sel.get(side) or {}).get("icao")
        if typed or not plan:                   # with a flight plan they come from there; the rest is chosen in the bars
            _text_field(gl, label, side + ".icao", typed, act, 120)


def _taxi_bar(gl, ui, act):
    _bar(gl, act, "Taxi bar in X-Plane", "sim_bar", ui.sim_bar, "bar", ui.bar_opacity, ui.bar_font)


def _flight_bar(gl, ui, act):
    _bar(gl, act, "Flight bar in X-Plane", "flight_bar", ui.flight_bar, "fbar", ui.fbar_opacity, ui.fbar_font)


def _units_part(gl, ui, act):
    _units(gl, ui.units, act)


def _voice(gl, ui, act):
    _check(gl, "Spoken call-outs", ui.callouts, "callouts", act, after="each once per flight")


def _blue_line(gl, ui, act):
    """The line on the ground: the wheel on your route."""
    _check(gl, "TarmacRabbit", ui.ground_line, "ground_line", act)
    if ui.ground_line:
        _ball(gl, ui, act)


def _tarmacpilot(gl, ui, act):
    _check(gl, "TarmacPilot", ui.tarmacpilot, "tarmacpilot", act, ui.tp_available,
           "leads while it shows a route" if ui.tarmacpilot else "")


def _obs(gl, ui, act):
    for title, url in ui.obs_urls:
        _row(gl, title)
        gl.text(url)
        gl.same_line()
        if gl.button("Copy##%s" % title):
            glui.copy(url)


def _bar(gl, act, label: str, switch: str, shown: bool, bar: str, opacity: int, font: int) -> None:
    """One of the two bars: on or off, how it looks, and back to its first size and place."""
    _check(gl, label, shown, switch, act)
    if not shown:
        return
    for title, name, value, low, high in (("Opacity", bar + "_opacity", opacity, 10, 100), ("Text size", bar + "_font", font, 50, 200)):
        _row(gl, title)
        _slider(gl, act, name, value, low, high, "%d%%")
    _row(gl, "Size and place")
    if gl.button("Reset##%s_reset" % bar, BUTTON_W, 0):
        act(bar + "_reset", None)
    _note(gl, "Drag the bar to move it; the yellow stripes in its corner resize it, the letters grow along.")
    _note(gl, "Top left: x closes the bar. Click the icon to make it a small square, click that to open the bar again.")


def _traffic(gl, ui, act):
    _row(gl, "Real traffic")
    clicked, _ = gl.checkbox("##real_traffic", bool(ui.real_traffic))
    if clicked:
        _change(act, "real_traffic", not ui.real_traffic)
    gl.same_line()
    gl.text_colored(ui.traffic_text, *NOTE)
    _mark(gl, "real_traffic")
    gl.separator()
    if ui.real_traffic:
        _note(gl, "Your own route goes with the taxi traffic: online VATSIM or IVAO, else the real traffic of now "
              "(adsb.fi, adsb.lol), else LiveTraffic, else the airport data.")


# ---------------------------------------------------------------- the window
# the groups and their parts, in the order of the window
GROUPS = (("integration", (("simbrief", _simbrief), ("vatsim", _vatsim), ("ivao", _ivao), ("navigraph", _navigraph))),
          ("flight", (("flightplan", _flight_plan), ("traffic", _traffic))),
          ("screen", (("taxi_bar", _taxi_bar), ("flight_bar", _flight_bar), ("wheel", _blue_line), ("units", _units_part))),
          ("sound", (("voice", _voice),)),
          ("connections", (("tarmacpilot", _tarmacpilot), ("obs", _obs))))


def _window(gl, ui, act):
    """The groups with their parts, under the headings and in the order of TarmacPilot's settings."""
    for group, parts in GROUPS:
        if not _section(gl, ui, act, group):
            continue
        for name, part in parts:
            if _section(gl, ui, act, name):
                part(gl, ui, act)
    gl.end_sections()
    gl.spacing()
    if gl.button("Close", BUTTON_W, 0):
        act("close", None)
    gl.footer(*(line % ui.version if "%s" in line else line for line in FOOTER))

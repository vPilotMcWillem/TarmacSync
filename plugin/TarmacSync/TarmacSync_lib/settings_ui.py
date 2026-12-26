# -*- coding: utf-8 -*-
"""The TarmacSync settings window, drawn in OpenGL (glui) in the colours of the bars.

draw(gl, ui, act):  `gl` = the controls (glui.Ui, which answers Dear ImGui's calls); `ui` gives the values, `act(name, value)` changes them.  ui has:
  simbrief_id, status, plan (dict or None), tp_available, tarmacpilot, sim_bar, sel {"dep": {...}, "arr": {...}},
  obs_urls, version.
act names: real_traffic, vatsim_id, ivao_id, simbrief_id, fetch, tarmacpilot, sim_bar, bar_opacity, bar_opacity_save, bar_font, bar_font_save, bar_reset,
callouts, flight_bar, fbar_opacity, fbar_opacity_save, fbar_font, fbar_font_save, fbar_reset, dep.<field>, arr.<field>, close,
section (name, open)."""
import os
import time

from . import barcanvas, units


NOTE, WARN = barcanvas.GREY, barcanvas.YELLOW

WINDOW_W, WINDOW_H = 560, 620
CONTROL_X = 200                     # every control starts here: one straight column
BUTTON_W = 110
ID_PAUSE_S = 1.5                    # typing paused this long = the field is complete
FOOTER = ("TarmacSync v%s   (c) 2026 vPilotMcWillem, creator of TarmacXP",
          "Open-source software under the Mozilla Public License 2.0 (MPL 2.0)")
_draft = {}                         # field -> (text being typed, time of the last key)


def draw(gl, ui, act):
    _window(gl, ui, act)


# ---------------------------------------------------------------- widgets
def _row(gl, label):
    gl.align_text_to_frame_padding()
    gl.text(label)
    gl.same_line(CONTROL_X)


def _note(gl, text, colour=NOTE):
    gl.push_text_wrap_pos(0.0)
    gl.text_colored(text, *colour)
    gl.pop_text_wrap_pos()


# The headings: name -> (title, icon, level).  All are closed until the pilot opens them.
SECTIONS = {
    "flight": ("FLIGHT", "simbrief", 0),
    "simbrief": ("SimBrief", "simbrief", 1),
    "bars": ("PROGRESS BARS", "bar", 0),
    "taxi_bar": ("Taxi bar", "taxi_bar", 1),
    "flight_bar": ("Flight bar", "flight_bar", 1),
    "units": ("Units", "units", 1),
    "route": ("ROUTE AND TRAFFIC", "map", 0),
    "traffic": ("Real traffic", "traffic", 1),
    "connections": ("CONNECTIONS", "connections", 0),
    "tarmacpilot": ("TarmacPilot", "tarmacpilot", 1),
    "obs": ("OBS", "camera", 1),
}


def read_sections(text: str) -> dict[str, bool]:
    """The line of the settings file ("bars:1 obs:0") -> {name: open}; what is not a section is left out."""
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
        act(name, not state)
    if after:
        gl.same_line()
        gl.text_colored(after, *NOTE)
    gl.separator()


def _text_field(gl, label, key, saved, act, width=-1, digits=False, hint=""):
    """A field that saves itself after a short pause in typing or when it is left."""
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
            act(key, value)
    if hint:
        gl.same_line()
        gl.text_colored(hint, *(WARN if hint == "saved" else NOTE))       # saved: seen at a glance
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
                        act("units", name)
            finally:
                gl.end_combo()
    finally:                                        # always in balance, or ImGui crashes
        gl.pop_item_width()
    gl.separator()


# ---------------------------------------------------------------- the window
def _window(gl, ui, act):
    """Four groups, the one needed for every flight first."""
    if _section(gl, ui, act, "flight"):
        _flight(gl, ui, act)
    if _section(gl, ui, act, "bars"):
        if _section(gl, ui, act, "taxi_bar"):
            _bar(gl, act, "Taxi bar in X-Plane", "sim_bar", ui.sim_bar, "bar", ui.bar_opacity, ui.bar_font)
            _check(gl, "Spoken call-outs", ui.callouts, "callouts", act, after="each once per flight")
        if _section(gl, ui, act, "flight_bar"):
            _bar(gl, act, "Flight bar in X-Plane", "flight_bar", ui.flight_bar, "fbar", ui.fbar_opacity, ui.fbar_font)
        if _section(gl, ui, act, "units"):
            _units(gl, ui.units, act)
    if _section(gl, ui, act, "route") and _section(gl, ui, act, "traffic"):
        _traffic(gl, ui, act)
    if _section(gl, ui, act, "connections"):
        if _section(gl, ui, act, "tarmacpilot"):
            _check(gl, "TarmacPilot", ui.tarmacpilot, "tarmacpilot", act, ui.tp_available,
                   "leads while it shows a route" if ui.tarmacpilot else "")
        if _section(gl, ui, act, "obs"):
            for title, url in ui.obs_urls:
                _row(gl, title)
                gl.text(url)
    gl.end_sections()
    gl.spacing()
    if gl.button("Close", BUTTON_W, 0):
        act("close", None)
    gl.footer(*(line % ui.version if "%s" in line else line for line in FOOTER))


def _flight(gl, ui, act):
    plan = ui.plan
    if _section(gl, ui, act, "simbrief"):
        _text_field(gl, "SimBrief Pilot ID", "simbrief_id", ui.simbrief_id, act, 120, digits=True,
                    hint="saved" if ui.simbrief_id else ("from TarmacPilot" if ui.tp_simbrief_id else "not set"))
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


def _bar(gl, act, label: str, switch: str, shown: bool, bar: str, opacity: int, font: int) -> None:
    """One of the two bars: on or off, how it looks, and back to its first size and place."""
    _check(gl, label, shown, switch, act)
    if not shown:
        return
    for title, name, value, low, high in (("Opacity", bar + "_opacity", opacity, 10, 100), ("Text size", bar + "_font", font, 50, 200)):
        _row(gl, title)
        gl.push_item_width(200)
        changed, v = gl.slider_int("##" + name, int(value), low, high, "%d%%")
        gl.pop_item_width()
        if changed:
            act(name, v)
        if gl.is_item_deactivated_after_edit():
            act(name + "_save", None)
    _row(gl, "Size and place")
    if gl.button("Reset##%s_reset" % bar, BUTTON_W, 0):
        act(bar + "_reset", None)
    _note(gl, "Drag the bar to move it; the yellow stripes in its corner resize it, the letters grow along.")
    _note(gl, "Top left: x closes the bar. Click the icon to make it a small square, click that to open the bar again.")


def _traffic(gl, ui, act):
    _row(gl, "Real traffic")
    clicked, _ = gl.checkbox("##real_traffic", bool(ui.real_traffic))
    if clicked:
        act("real_traffic", not ui.real_traffic)
    gl.same_line()
    gl.text_colored(ui.traffic_text, *NOTE)
    gl.separator()
    if ui.real_traffic:
        for network in ("vatsim", "ivao"):
            saved = getattr(ui, network + "_id")
            _text_field(gl, "%s pilot ID" % network.upper(), network + "_id", saved, act, 120, digits=True,
                        hint="saved" if saved else "not needed with xPilot" if network == "vatsim" else "when you fly on IVAO")
        _note(gl, "Your own route goes with the taxi traffic: online VATSIM or IVAO, else the real traffic of now "
              "(adsb.fi, adsb.lol), else LiveTraffic, else the airport data.")

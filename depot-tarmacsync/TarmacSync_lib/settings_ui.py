# -*- coding: utf-8 -*-
"""The TarmacSync settings window, drawn in OpenGL (glui) in the colours of the bars.

draw(gl, ui, act):  `gl` = the controls (glui.Ui, which answers Dear ImGui's calls); `ui` gives the values, `act(name, value)` changes them.  ui has:
  simbrief_id, status, plan (dict or None), tp_available, tarmacpilot, sim_bar, sel {"dep": {...}, "arr": {...}},
  airport(icao) -> airport dict / "loading" / None, tp_taxi (TarmacPilot's taxi route now, or None), obs_urls.
act names: real_traffic, vatsim_id, ivao_id, simbrief_id, fetch, tarmacpilot, sim_bar, bar_opacity, bar_opacity_save, bar_font, bar_font_save, bar_reset,
flight_bar, fbar_opacity, fbar_opacity_save, fbar_font, fbar_font_save, fbar_reset, dep.<field>, arr.<field>, close."""
import os
import time

from . import aptdata, barcanvas, units


NOTE, WARN, OK = barcanvas.GREY, barcanvas.YELLOW, barcanvas.GREEN

WINDOW_W, WINDOW_H = 560, 620
CONTROL_X = 200                     # every control starts here: one straight column
BUTTON_W = 110
ID_PAUSE_S = 1.5                    # typing paused this long = the field is complete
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


def _category(gl, title, open_first=False):
    flags = getattr(gl, "TREE_NODE_DEFAULT_OPEN", 0) if open_first else 0
    res = gl.collapsing_header(title, None, flags)
    return res[0] if isinstance(res, tuple) else bool(res)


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
        gl.text_colored(hint, *NOTE)
    gl.separator()


def _pick(gl, label, key, names, current, act, filterable=False, shown_as=None):
    """A list to choose from (first entry: none).  With filterable: a filter field at the top of the open list."""
    _row(gl, label)
    gl.push_item_width(-1)
    try:
        combo = gl.begin_combo("##" + key, current or "-")
        opened = getattr(combo, "opened", bool(combo))
        if opened:
            try:
                shown = names
                if filterable:
                    fkey = key + ".filter"
                    _changed, text = gl.input_text("filter##" + key, _draft.get(fkey, ("", 0))[0], 16,
                                                      getattr(gl, "INPUT_TEXT_CHARS_UPPERCASE", 0))
                    _draft[fkey] = (text.upper(), 0)
                    want = aptdata.norm_stand(text)
                    shown = [n for n in names if want in aptdata.norm_stand(n)] if want else names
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


def _show(gl, label, value):
    _row(gl, label)
    gl.text_disabled(value or "-")


# ---------------------------------------------------------------- the window
def _window(gl, ui, act):
    plan = ui.plan
    if _category(gl, "SimBrief", True):
        _text_field(gl, "SimBrief Pilot ID", "simbrief_id", ui.simbrief_id, act, 120, digits=True,
                    hint="saved" if ui.simbrief_id else ("from TarmacPilot" if ui.tp_simbrief_id else "not set"))
        _row(gl, "Flight plan")
        if gl.button("Fetch##fetch", BUTTON_W, 0):
            act("fetch", None)
        gl.same_line()
        gl.text(("%s - %s  %s" % (plan["origin"], plan["destination"], plan.get("callsign") or "")) if plan else "none")
        _note(gl, ui.status or "")
        gl.separator()
    _units(gl, getattr(ui, "units", "metric"), act)             # TarmacSync's own: not under TarmacPilot
    if _category(gl, "Integration", True):
        _check(gl, "TarmacPilot", ui.tarmacpilot, "tarmacpilot", act, ui.tp_available,
               "leads while it shows a route" if ui.tarmacpilot else "")
    if _category(gl, "Route", True):
        _row(gl, "Real traffic")
        clicked, _ = gl.checkbox("##real_traffic", bool(getattr(ui, "real_traffic", True)))
        if clicked:
            act("real_traffic", not ui.real_traffic)
        gl.same_line()
        gl.text_colored(getattr(ui, "traffic_text", ""), *NOTE)
        gl.separator()
        if getattr(ui, "real_traffic", True):
            for network in ("vatsim", "ivao"):
                saved = getattr(ui, network + "_id", "")
                _text_field(gl, "%s pilot ID" % network.upper(), network + "_id", saved, act, 120, digits=True,
                            hint="saved" if saved else "not needed with xPilot" if network == "vatsim" else "when you fly on IVAO")
            _note(gl, "Your own route goes with the taxi traffic: online VATSIM or IVAO, else the real traffic of now "
                  "(adsb.fi, adsb.lol), else LiveTraffic, else the airport data.")
            gl.separator()
    if _category(gl, "Taxi bar", True):
        _check(gl, "Taxi bar in X-Plane", ui.sim_bar, "sim_bar", act)
        if ui.sim_bar:
            _row(gl, "Opacity")
            gl.push_item_width(200)
            changed, v = gl.slider_int("##bar_opacity", int(getattr(ui, "bar_opacity", 92)), 10, 100, "%d%%")
            gl.pop_item_width()
            if changed:
                act("bar_opacity", v)
            if gl.is_item_deactivated_after_edit():
                act("bar_opacity_save", None)
            _row(gl, "Text size")
            gl.push_item_width(200)
            changed, v = gl.slider_int("##bar_font", int(getattr(ui, "bar_font", 130)), 50, 200, "%d%%")
            gl.pop_item_width()
            if changed:
                act("bar_font", v)
            if gl.is_item_deactivated_after_edit():
                act("bar_font_save", None)
            _row(gl, "Size and place")
            if gl.button("Reset##bar_reset", BUTTON_W, 0):
                act("bar_reset", None)
            _note(gl, "Drag the bar to move it; its bottom right corner resizes it, the letters grow along.")
            _note(gl, "Top left: x closes the bar. Click the icon to make it a small square, click that to open the bar again.")
            gl.separator()
    if _category(gl, "Flight bar", True):
        _check(gl, "Flight bar in X-Plane", ui.flight_bar, "flight_bar", act)
        if ui.flight_bar:
            _row(gl, "Opacity")
            gl.push_item_width(200)
            changed, v = gl.slider_int("##fbar_opacity", int(getattr(ui, "fbar_opacity", 92)), 10, 100, "%d%%")
            gl.pop_item_width()
            if changed:
                act("fbar_opacity", v)
            if gl.is_item_deactivated_after_edit():
                act("fbar_opacity_save", None)
            _row(gl, "Text size")
            gl.push_item_width(200)
            changed, v = gl.slider_int("##fbar_font", int(getattr(ui, "fbar_font", 130)), 50, 200, "%d%%")
            gl.pop_item_width()
            if changed:
                act("fbar_font", v)
            if gl.is_item_deactivated_after_edit():
                act("fbar_font_save", None)
            _row(gl, "Size and place")
            if gl.button("Reset##fbar_reset", BUTTON_W, 0):
                act("fbar_reset", None)
            _note(gl, "Drag the bar to move it; its bottom right corner resizes it, the letters grow along.")
            gl.separator()
    tp = ui.tp_taxi if ui.tarmacpilot else None
    if _category(gl, "Departure", True):
        _side(gl, ui, act, "dep", plan["origin"] if plan else "", tp if tp and tp.get("kind") == "departure" else None)
    if _category(gl, "Arrival", True):
        _side(gl, ui, act, "arr", plan["destination"] if plan else "", tp if tp and tp.get("kind") == "arrival" else None)
    if _category(gl, "OBS"):
        for title, url in ui.obs_urls:
            _row(gl, title)
            gl.text(url)
    gl.spacing()
    if gl.button("Close", BUTTON_W, 0):
        act("close", None)


def _side(gl, ui, act, side, plan_icao, tp):
    sel = ui.sel.get(side) or {}
    if tp:                                          # TarmacPilot leads: show what it drives, change nothing
        st, en = tp.get("start") or {}, tp.get("end") or {}
        _note(gl, "TarmacPilot shows a route: these come from TarmacPilot.", OK)
        _show(gl, "Airport", tp.get("icao"))
        _show(gl, "From", ("%s %s" % (st.get("label") or "", st.get("sub") or "")).strip())
        _show(gl, "Via", " ".join(g.get("name") or "" for g in tp.get("segments") or ()))
        _show(gl, "To", ("%s %s" % (en.get("label") or "", en.get("sub") or "")).strip())
        gl.separator()
        return
    _text_field(gl, "Airport", side + ".icao", sel.get("icao") or plan_icao, act, 120,
                hint="from the flight plan" if not sel.get("icao") and plan_icao else "")
    icao = sel.get("icao") or plan_icao
    apt = ui.airport(icao) if icao else None
    if apt == "loading":
        _note(gl, "Reading %s from apt.dat ..." % icao)
        gl.separator()
        return
    if not apt:
        _note(gl, ("%s is not in any apt.dat." % icao) if icao else "No airport: fetch a flight plan or type the ICAO.", WARN)
        gl.separator()
        return
    _note(gl, "TarmacSync plans the route. Runway from SimBrief; your choice stays." if side == "dep" else
          "The route is ready at touchdown. Runway from SimBrief; your choice stays.")
    stands = [s["name"] for s in apt["stands"]]
    runways = [r["name"] for r in apt["runways"]]
    if side == "dep":
        _pick(gl, "Gate", "dep.gate", stands, sel.get("gate"), act, filterable=True)
        _pick(gl, "RWY", "dep.rwy", runways, sel.get("rwy"), act)
        points = apt["holds"].get(sel.get("rwy") or "") or ()
        holds = [h["name"] for h in points]
        if sel.get("rwy"):
            _pick(gl, "HP", "dep.hp", holds, aptdata.saved_choice(apt, sel, "departure").get("hp"), act,
                  shown_as={h["name"]: "%s - %s" % (h["name"], units.runway_left(h["left"])) for h in points})
            if not holds:
                _note(gl, "apt.dat has no holding point that leads onto RWY %s: the bar ends at the threshold." % sel["rwy"])
        _text_field(gl, "VIA", "dep.via", sel.get("via"), act, hint="")
    else:
        _pick(gl, "RWY", "arr.rwy", runways, sel.get("rwy"), act)
        if sel.get("rwy"):
            _pick(gl, "Exit", "arr.exit", (apt.get("exits") or {}).get(sel["rwy"]) or [], aptdata.saved_choice(apt, sel, "arrival").get("exit"),
                  act)
        _pick(gl, "Stand", "arr.stand", stands, sel.get("stand"), act, filterable=True)
        _text_field(gl, "VIA", "arr.via", sel.get("via"), act)
    unknown = [w for w in (sel.get("via") or "").replace(",", " ").upper().split() if w not in set(apt["taxiways"])]
    if unknown:
        _note(gl, "Not a taxiway at %s: %s" % (icao, " ".join(unknown)), WARN)
    gl.separator()

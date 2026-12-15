# -*- coding: utf-8 -*-
"""The TarmacSync settings window (Dear ImGui, pyimgui 2.0 as bundled with XPPython3), in the colours of the native X-Plane
plugin menus (measured on LiveTraffic, the same as the TarmacPilot settings).

draw(imgui, ui, act):  `ui` gives the values, `act(name, value)` changes them.  ui has:
  simbrief_id, status, plan (dict or None), tp_available, tarmacpilot, sim_bar, sel {"dep": {...}, "arr": {...}},
  airport(icao) -> airport dict / "loading" / None, tp_taxi (TarmacPilot's taxi route now, or None), obs_urls.
act names: simbrief_id, fetch, tarmacpilot, sim_bar, bar_opacity, bar_opacity_save, bar_font, bar_font_save, bar_reset,
flight_bar, fbar_opacity, fbar_opacity_save, fbar_font, fbar_font_save, fbar_reset, dep.<field>, arr.<field>, close."""
import os
import time

from . import aptdata


def _rgb(code, a=1.0):
    return tuple(int(code[i:i + 2], 16) / 255.0 for i in (0, 2, 4)) + (a,)


BAR, FRAME, HOVER, ACTIVE = _rgb("1A2838"), _rgb("1E314B"), _rgb("233A5A"), _rgb("25476F")
GRAB, CHECK, BUTTON, LINE = _rgb("3D85E0"), _rgb("4296FA"), _rgb("2A5486"), _rgb("1E2A3A")
NOTE, WARN, OK = (0.55, 0.62, 0.72, 1.0), _rgb("FFB323"), _rgb("23C16B")
THEME = (("COLOR_HEADER", BAR), ("COLOR_HEADER_HOVERED", HOVER), ("COLOR_HEADER_ACTIVE", ACTIVE),
         ("COLOR_FRAME_BACKGROUND", FRAME), ("COLOR_FRAME_BACKGROUND_HOVERED", HOVER),
         ("COLOR_FRAME_BACKGROUND_ACTIVE", ACTIVE), ("COLOR_CHECK_MARK", CHECK), ("COLOR_BUTTON", BUTTON),
         ("COLOR_BUTTON_HOVERED", GRAB), ("COLOR_BUTTON_ACTIVE", CHECK), ("COLOR_SEPARATOR", LINE))

WINDOW_W, WINDOW_H = 560, 620
CONTROL_X = 200                     # every control starts here: one straight column
BUTTON_W = 110
ID_PAUSE_S = 1.5                    # typing paused this long = the field is complete
_draft = {}                         # field -> (text being typed, time of the last key)


def draw(imgui, ui, act):
    pushed = 0
    try:
        for name, colour in THEME:
            if hasattr(imgui, name):
                imgui.push_style_color(getattr(imgui, name), *colour)
                pushed += 1
        _window(imgui, ui, act)
    finally:
        if pushed:
            imgui.pop_style_color(pushed)


# ---------------------------------------------------------------- widgets
def _row(imgui, label):
    imgui.align_text_to_frame_padding()
    imgui.text(label)
    imgui.same_line(CONTROL_X)


def _note(imgui, text, colour=NOTE):
    imgui.push_text_wrap_pos(0.0)
    imgui.text_colored(text, *colour)
    imgui.pop_text_wrap_pos()


def _category(imgui, title, open_first=False):
    flags = getattr(imgui, "TREE_NODE_DEFAULT_OPEN", 0) if open_first else 0
    res = imgui.collapsing_header(title, None, flags)
    return res[0] if isinstance(res, tuple) else bool(res)


def _check(imgui, label, state, name, act, enabled=True, after=""):
    _row(imgui, label)
    if not enabled:
        imgui.text_disabled("not installed")
        imgui.separator()
        return
    clicked, _ = imgui.checkbox("##" + name, bool(state))
    if clicked:
        act(name, not state)
    if after:
        imgui.same_line()
        imgui.text_colored(after, *NOTE)
    imgui.separator()


def _text_field(imgui, label, key, saved, act, width=-1, digits=False, hint=""):
    """A field that saves itself after a short pause in typing or when it is left."""
    _row(imgui, label)
    imgui.push_item_width(width)
    shown = _draft[key][0] if key in _draft else (saved or "")
    flags = getattr(imgui, "INPUT_TEXT_CHARS_DECIMAL", 0) if digits else getattr(imgui, "INPUT_TEXT_CHARS_UPPERCASE", 0)
    changed, typed = imgui.input_text("##" + key, shown, 64, flags)
    imgui.pop_item_width()
    if changed:
        typed = "".join(c for c in typed if c.isdigit())[:9] if digits else typed.upper()
        _draft[key] = (typed, time.monotonic())
    if key in _draft and (imgui.is_item_deactivated() or time.monotonic() - _draft[key][1] >= ID_PAUSE_S):
        value = _draft.pop(key)[0].strip()
        if value != (saved or ""):
            act(key, value)
    if hint:
        imgui.same_line()
        imgui.text_colored(hint, *NOTE)
    imgui.separator()


_suit = {}                          # (icao, airline, aircraft, number of stands) -> (stand names, best first, suited ones)


def _suited(icao, plan, stands):
    """The arrival stands ordered by the GSI stand profile of the airport (TarmacPilot/stand_profiles, then
    TarmacSync_lib/stand_profiles), for the plan's airline and aircraft: -> (all names, suited names) - or (stands, []) when
    there is no profile.  Worked out once per airport and plan; nothing is read while drawing."""
    plan = plan or {}
    key = (icao, plan.get("airline"), plan.get("aircraft"), len(stands))
    if key not in _suit:
        out = (stands, [])
        try:
            from .tp import standprofile
            here = os.path.dirname(os.path.abspath(__file__))
            prof = standprofile.load_profile([os.path.join(os.path.dirname(os.path.dirname(here)), "TarmacPilot", "stand_profiles"),
                                              os.path.join(here, "stand_profiles")], icao)
            if prof:
                size, air = standprofile.size_from_type(plan.get("aircraft")), plan.get("airline")
                ranked = standprofile.rank(prof, stands, air, size, plan.get("aircraft"))
                ok = {n for n, _s in ranked}
                top = [n for n, s in ranked if s >= (100.0 if air and any(s2 >= 100.0 for _n, s2 in ranked) else 10.0)]
                out = ([n for n, _s in ranked] + [n for n in stands if n not in ok], top)
        except Exception:                           # noqa
            pass
        _suit[key] = out
    return _suit[key]


def _pick(imgui, label, key, names, current, act, filterable=False):
    """A list to choose from (first entry: none).  With filterable: a filter field at the top of the open list."""
    _row(imgui, label)
    imgui.push_item_width(-1)
    try:
        combo = imgui.begin_combo("##" + key, current or "-")
        opened = getattr(combo, "opened", bool(combo))
        if opened:
            try:
                shown = names
                if filterable:
                    fkey = key + ".filter"
                    _changed, text = imgui.input_text("filter##" + key, _draft.get(fkey, ("", 0))[0], 16,
                                                      getattr(imgui, "INPUT_TEXT_CHARS_UPPERCASE", 0))
                    _draft[fkey] = (text.upper(), 0)
                    want = aptdata.norm_stand(text)
                    shown = [n for n in names if want in aptdata.norm_stand(n)] if want else names
                if imgui.selectable("-##none_" + key, not current)[0]:
                    act(key, "")
                for n in shown[:400]:
                    if imgui.selectable("%s##%s" % (n, key), n == current)[0]:
                        act(key, n)
                    if n == current:
                        imgui.set_item_default_focus()
            finally:
                imgui.end_combo()
    finally:                                        # always in balance, or ImGui crashes
        imgui.pop_item_width()
    imgui.separator()


def _show(imgui, label, value):
    _row(imgui, label)
    imgui.text_disabled(value or "-")


# ---------------------------------------------------------------- the window
def _window(imgui, ui, act):
    plan = ui.plan
    if _category(imgui, "SimBrief", True):
        _text_field(imgui, "SimBrief Pilot ID", "simbrief_id", ui.simbrief_id, act, 120, digits=True,
                    hint="saved" if ui.simbrief_id else ("from TarmacPilot" if ui.tp_simbrief_id else "not set"))
        _row(imgui, "Flight plan")
        if imgui.button("Fetch##fetch", BUTTON_W, 0):
            act("fetch", None)
        imgui.same_line()
        imgui.text(("%s - %s  %s" % (plan["origin"], plan["destination"], plan.get("callsign") or "")) if plan else "none")
        _note(imgui, ui.status or "")
        imgui.separator()
    if _category(imgui, "Integration", True):
        _check(imgui, "TarmacPilot", ui.tarmacpilot, "tarmacpilot", act, ui.tp_available,
               "leads while it shows a route" if ui.tarmacpilot else "")
    if _category(imgui, "Taxi bar", True):
        _check(imgui, "Taxi bar in X-Plane", ui.sim_bar, "sim_bar", act)
        if ui.sim_bar:
            _row(imgui, "Opacity")
            imgui.push_item_width(200)
            changed, v = imgui.slider_int("##bar_opacity", int(getattr(ui, "bar_opacity", 92)), 10, 100, "%d%%")
            imgui.pop_item_width()
            if changed:
                act("bar_opacity", v)
            if imgui.is_item_deactivated_after_edit():
                act("bar_opacity_save", None)
            _row(imgui, "Text size")
            imgui.push_item_width(200)
            changed, v = imgui.slider_int("##bar_font", int(getattr(ui, "bar_font", 130)), 50, 200, "%d%%")
            imgui.pop_item_width()
            if changed:
                act("bar_font", v)
            if imgui.is_item_deactivated_after_edit():
                act("bar_font_save", None)
            _row(imgui, "Size and place")
            if imgui.button("Reset##bar_reset", BUTTON_W, 0):
                act("bar_reset", None)
            _note(imgui, "Drag the bar to move it; its bottom right corner resizes it, the letters grow along.")
            imgui.separator()
    if _category(imgui, "Flight bar", True):
        _check(imgui, "Flight bar in X-Plane", ui.flight_bar, "flight_bar", act)
        if ui.flight_bar:
            _row(imgui, "Opacity")
            imgui.push_item_width(200)
            changed, v = imgui.slider_int("##fbar_opacity", int(getattr(ui, "fbar_opacity", 92)), 10, 100, "%d%%")
            imgui.pop_item_width()
            if changed:
                act("fbar_opacity", v)
            if imgui.is_item_deactivated_after_edit():
                act("fbar_opacity_save", None)
            _row(imgui, "Text size")
            imgui.push_item_width(200)
            changed, v = imgui.slider_int("##fbar_font", int(getattr(ui, "fbar_font", 130)), 50, 200, "%d%%")
            imgui.pop_item_width()
            if changed:
                act("fbar_font", v)
            if imgui.is_item_deactivated_after_edit():
                act("fbar_font_save", None)
            _row(imgui, "Size and place")
            if imgui.button("Reset##fbar_reset", BUTTON_W, 0):
                act("fbar_reset", None)
            _note(imgui, "Drag the bar to move it; its bottom right corner resizes it, the letters grow along.")
            imgui.separator()
    tp = ui.tp_taxi if ui.tarmacpilot else None
    if _category(imgui, "Departure", True):
        _side(imgui, ui, act, "dep", plan["origin"] if plan else "", tp if tp and tp.get("kind") == "departure" else None)
    if _category(imgui, "Arrival", True):
        _side(imgui, ui, act, "arr", plan["destination"] if plan else "", tp if tp and tp.get("kind") == "arrival" else None)
    if _category(imgui, "OBS"):
        for title, url in ui.obs_urls:
            _row(imgui, title)
            imgui.text(url)
    imgui.spacing()
    if imgui.button("Close", BUTTON_W, 0):
        act("close", None)


def _side(imgui, ui, act, side, plan_icao, tp):
    sel = ui.sel.get(side) or {}
    if tp:                                          # TarmacPilot leads: show what it drives, change nothing
        st, en = tp.get("start") or {}, tp.get("end") or {}
        _note(imgui, "TarmacPilot shows a route: these come from TarmacPilot.", OK)
        _show(imgui, "Airport", tp.get("icao"))
        _show(imgui, "From", ("%s %s" % (st.get("label") or "", st.get("sub") or "")).strip())
        _show(imgui, "Via", " ".join(g.get("name") or "" for g in tp.get("segments") or ()))
        _show(imgui, "To", ("%s %s" % (en.get("label") or "", en.get("sub") or "")).strip())
        imgui.separator()
        return
    _text_field(imgui, "Airport", side + ".icao", sel.get("icao") or plan_icao, act, 120,
                hint="from the flight plan" if not sel.get("icao") and plan_icao else "")
    icao = sel.get("icao") or plan_icao
    apt = ui.airport(icao) if icao else None
    if apt == "loading":
        _note(imgui, "Reading %s from apt.dat ..." % icao)
        imgui.separator()
        return
    if not apt:
        _note(imgui, ("%s is not in any apt.dat." % icao) if icao else "No airport: fetch a flight plan or type the ICAO.", WARN)
        imgui.separator()
        return
    stands = [s["name"] for s in apt["stands"]]
    runways = [r["name"] for r in apt["runways"]]
    if side == "dep":
        _pick(imgui, "Gate", "dep.gate", stands, sel.get("gate"), act, filterable=True)
        _pick(imgui, "RWY", "dep.rwy", runways, sel.get("rwy"), act)
        holds = [h["name"] for h in (apt["holds"].get(sel.get("rwy") or "") or ())]
        if sel.get("rwy"):
            _pick(imgui, "HP", "dep.hp", holds, sel.get("hp"), act)
            if not holds:
                _note(imgui, "apt.dat has no hold-short zones for RWY %s: the bar ends at the threshold." % sel["rwy"])
        _text_field(imgui, "VIA", "dep.via", sel.get("via"), act, hint="")
    else:
        _pick(imgui, "RWY", "arr.rwy", runways, sel.get("rwy"), act)
        if sel.get("rwy"):
            _pick(imgui, "Exit", "arr.exit", [h["name"] for h in (apt["holds"].get(sel["rwy"]) or ())], sel.get("exit"), act)
        ordered, suited = _suited(icao, ui.plan, stands)
        if suited:
            who = (ui.plan or {}).get("airline") or "this aircraft"
            _note(imgui, "Suited for %s (stand profile): %s%s" % (who, ", ".join(suited[:8]), " ..." if len(suited) > 8 else ""))
        _pick(imgui, "Stand", "arr.stand", ordered, sel.get("stand"), act, filterable=True)
        _text_field(imgui, "VIA", "arr.via", sel.get("via"), act)
    unknown = [w for w in (sel.get("via") or "").replace(",", " ").upper().split() if w not in set(apt["taxiways"])]
    if unknown:
        _note(imgui, "Not a taxiway at %s: %s" % (icao, " ".join(unknown)), WARN)
    imgui.separator()

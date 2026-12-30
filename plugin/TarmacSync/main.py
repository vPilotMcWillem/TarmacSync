# PI_TarmacSync.py - TarmacSync for XPPython3 (X-Plane 12).
#
# Fetches the latest SimBrief flight plan (OFP, XML), reads the aircraft position from X-Plane and
# serves both to OBS on this computer only:
#     http://127.0.0.1:8737/bar      the one to use: the taxi bar, the flight bar from the holding point to the landing
#     http://127.0.0.1:8737/flight   flight bar  (route, aircraft, callsign, altitude, speed, distance to go)
#     http://127.0.0.1:8737/taxi     taxi bar    (TarmacPilot's taxi route: runway exit -> stand, or stand -> runway)
#     http://127.0.0.1:8737/state.json   the data itself
#   Another computer (OBS elsewhere): put  host 192.168.1.150  (this computer's address) in TarmacSync.prf.
#
# Settings: menu Plugins -> TarmacXP -> TarmacSync. Saved in Output/preferences/TarmacSync.prf. The runway, stand, exit and
# holding point are chosen with a click in the bars and saved in Output/TarmacSync/selection.json.
# The taxi bar, the map and the voice show the route TarmacSync plans itself (TarmacSync_lib/ownroute.py); it is given to
# TarmacPilot in Output/TarmacSync/route.json.  From Output/TarmacPilot/taxi_route.json the clearance and the TaxiBot's
# red dot are taken.  The blue line on the ground (TarmacSync_lib/groundline.py, line/) lies over that same route line.
# SimBrief Pilot ID: our own; when empty and TarmacPilot is on, the one TarmacPilot saved. Without a Pilot ID the newest
# SimBrief OFP in Output/FMS plans is read. Nothing here changes TarmacPilot or the flight.
import gzip
import json
import math
import os
import re
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

try:
    import xp
except ImportError:                                 # outside X-Plane (tests)
    xp = None

from .TarmacSync_lib import airmap, aptdata, barcanvas, callouts, choices, crosscheck, glui, groundline, night, osm, ownroute, standalone, settings_ui, units, weather, webmap, xpmenu
from .TarmacSync_lib.route import gearlayout, localtraffic, presence, pushback, taxiexport, trafficsource
from .TarmacSync_lib.route.config import FLOW_FOLLOW_MIN_PIECES

VERSION = "1.2.16"
NAME = "TarmacSync"
HOST = "127.0.0.1"
PORT = 8737
SIMBRIEF_API = "https://www.simbrief.com/api/xml.fetcher.php?userid=%s"
REFETCH_STAND_S = 120.0                             # parked on a stand before the flight: more often
REFETCH_S = 600.0                                   # on the ground: look for a newer SimBrief plan this often
LOOP_S = 0.5
# Put somewhere else (a saved situation loaded): further in one step than the aircraft can have rolled.  200 m is more
# than a standing or pushed aircraft ever moves between two readings; on top of that what it covers at its speed at 16x
# simulation speed, over at most 5 s (X-Plane stands still in a longer stall).
JUMP_M, JUMP_SIM_SPEED, JUMP_MAX_S, JUMP_LAND_S = 200.0, 16, 5.0, 3.0
FBAR_S = 0.4                    # the flight bar's data: again at every live position (the loop, LOOP_S)
AHEAD_S = 2.0                   # between two samples its aircraft goes on with the ground speed, at most this long
WEATHER_S = 60.0                # the weather under the maps is asked again this often
GROUND_S = 0.4                  # the blue line on the ground: every pass of the loop, never faster than this
HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "TarmacSync_web")
NM = 1852.0
RETRY_S = 5.0                                       # a broken SimBrief download is tried once more after this
BAR_ON_REF = "tarmacsync/taxi_bar_on"               # int, read by TarmacPilot: our taxi bar is switched on (no wayfinder then)
CLEARANCE_CMD = "tarmacpilot/clearance"             # TarmacPilot's own command; clearance is never given another way
TP_PLUGIN = next((p for p in (os.path.join(os.path.dirname(HERE), *d, "PI_TarmacPilot.py") for d in ((), ("PythonPlugins",))) if os.path.isfile(p)),
                 os.path.join(os.path.dirname(HERE), "PI_TarmacPilot.py"))     # next to this folder, or in PythonPlugins
OWN_KEYS = ("simbrief_id", "port", "host", "sim_bar", "tarmacpilot", "real_traffic", "vatsim_id", "ivao_id", "bar_opacity", "bar_geo", "bar_font",
            "flight_bar", "fbar_opacity", "fbar_geo", "fbar_font", "bar_min", "fbar_min", "map_zoom", "map_wh", "units", "sections", "callouts", "ground_line",
            "ball_vision", "ball_day", "ball_night", "ball_size", "ball_dist", "ball_bright",
            "ball_glow", "ball_speed")


# ---------------------------------------------------------------- flight plan (SimBrief OFP)
def _txt(node, path, default=None):
    found = node.find(path) if node is not None else None
    return found.text.strip() if found is not None and found.text and found.text.strip() else default


def _num(node, path):
    try:
        return float(_txt(node, path))
    except (TypeError, ValueError):
        return None


def gc_nm(a, b):
    """Great-circle distance in nautical miles between (lat, lon) points."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371008.8 * math.asin(min(1.0, math.sqrt(h))) / NM


def remark(text, *keys):
    """A value from the dispatcher remarks that RFD (RealFlight Dispatcher) writes, e.g. "DepGate: D7" or
    "ARRIVAL_STAND=B42;" (SimBrief may upper-case them). The first key found wins."""
    for key in keys:
        m = re.search(r"\b" + key + r"\s*[:=]\s*([A-Za-z0-9][A-Za-z0-9 _\-]*?)\s*(?:;|\||\r|\n|$|\b[A-Z_]+\s*[:=])",
                      text, re.I)
        if m and m.group(1).strip():
            return m.group(1).strip().upper()
    return None


def picked_gates(text):
    """{"DEP": gate, "ARR": gate}: the gates our script chose itself ("PICKED_GATES=DEP D25,ARR 420;"), not real flight data."""
    m = re.search(r"\bPICKED_GATES\s*=\s*([^;<\r\n]*)", text or "", re.I)
    return {side.upper(): " ".join(gate.split()).upper() for side, gate in re.findall(r"\b(DEP|ARR) +([^,]+)", m.group(1) if m else "", re.I)}


def parse_ofp(data):
    """SimBrief OFP XML (bytes or text) -> plan dict, or None when it is not an OFP."""
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return None
    org, dst = root.find("origin"), root.find("destination")
    if org is None or dst is None or not _txt(org, "icao_code") or not _txt(dst, "icao_code"):
        return None
    pts = [{"ident": _txt(org, "icao_code").upper(), "lat": _num(org, "pos_lat"), "lon": _num(org, "pos_long"),
            "kind": "dep", "label": True}]
    for fix in root.findall("navlog/fix"):
        ident = (_txt(fix, "ident") or "").upper()
        lat, lon = _num(fix, "pos_lat"), _num(fix, "pos_long")
        if lat is None or lon is None or ident in ("TOC", "TOD", ""):
            continue
        if ident == pts[0]["ident"] or ident == _txt(dst, "icao_code").upper():
            continue                                # the airports themselves are added once
        sidstar = _txt(fix, "is_sid_star") == "1"
        pts.append({"ident": ident, "lat": lat, "lon": lon, "kind": "fix", "label": not sidstar})
    pts.append({"ident": _txt(dst, "icao_code").upper(), "lat": _num(dst, "pos_lat"), "lon": _num(dst, "pos_long"),
                "kind": "arr", "label": True})
    pts = [p for p in pts if p["lat"] is not None and p["lon"] is not None]
    if len(pts) < 2:
        return None
    cum = 0.0
    for i, p in enumerate(pts):
        if i:
            cum += gc_nm((pts[i - 1]["lat"], pts[i - 1]["lon"]), (p["lat"], p["lon"]))
        p["nm"] = round(cum, 1)
    rmk = "\n".join((e.text or "") for e in root.iter("dx_rmk"))
    dep_rwy, arr_rwy = ((_txt(n, "plan_rwy") or "").upper() for n in (org, dst))
    dep_gate, arr_gate, picked = remark(rmk, "DEPGATE"), remark(rmk, "ARRIVAL_STAND", "ARRGATE"), picked_gates(rmk)
    callsign = _txt(root, "atc/callsign") or ((_txt(root, "general/icao_airline") or "") + (_txt(root, "general/flight_number") or ""))
    return {
        "origin": pts[0]["ident"], "destination": pts[-1]["ident"],
        "callsign": (callsign or "").upper() or None,
        "airline": (_txt(root, "general/icao_airline") or "").upper() or None,
        "aircraft": _txt(root, "aircraft/icaocode") or _txt(root, "aircraft/icao_code"),
        "aircraft_name": _txt(root, "aircraft/name"),
        "cruise_ft": _num(root, "general/initial_altitude"),
        "generated": _txt(root, "params/time_generated"),
        "total_nm": round(cum, 1),
        "dep_rwy": dep_rwy,
        "arr_rwy": arr_rwy,
        "dep_gate": dep_gate,
        "dep_picked": bool(dep_gate) and picked.get("DEP") == dep_gate,       # chosen by our script, not a real gate
        "dep_term": remark(rmk, "DEPTERM"),
        "arr_gate": arr_gate,                       # the stand openSAM uses, else the real gate
        "arr_picked": bool(arr_gate) and picked.get("ARR") == arr_gate,
        "arr_term": remark(rmk, "ARRTERM"),
        "points": pts,
        "metars": {(_txt(n, "icao_code") or "").upper(): _txt(n, "metar")           # the weather reports in the OFP
                   for n in [org, dst] + root.findall("alternate") if _txt(n, "metar")},
    }


def progress(plan, lat, lon):
    """Distance flown along the planned route (nm), from the point on the route nearest to the aircraft."""
    pts = plan["points"]
    best = None
    k = math.cos(math.radians(lat))
    east = lambda p: (p["lon"] - lon + 180.0) % 360.0 - 180.0     # the short way round, also over the date line
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        # local flat projection around the aircraft (nm); fine for the distances between two waypoints
        ax, ay = east(a) * 60 * k, (a["lat"] - lat) * 60
        bx, by = east(b) * 60 * k, (b["lat"] - lat) * 60
        dx, dy = bx - ax, by - ay
        seg2 = dx * dx + dy * dy
        t = 0.0 if seg2 == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / seg2))
        px, py = ax + t * dx, ay + t * dy
        off = math.hypot(px, py)
        if best is None or off < best[0] - 1e-9:
            best = (off, a["nm"] + t * (b["nm"] - a["nm"]))
    flown = max(0.0, min(plan["total_nm"], best[1]))
    return {"flown_nm": round(flown, 1), "togo_nm": round(plan["total_nm"] - flown, 1),
            "frac": round(flown / plan["total_nm"], 4) if plan["total_nm"] else 0.0, "off_route_nm": round(best[0], 1)}


# ---------------------------------------------------------------- shared state (flight loop <-> web server)
TAXI_FILE = os.path.join("Output", "TarmacPilot", "taxi_route.json")     # written by TarmacPilot while it shows a route
ROUTE_FILE = os.path.join("Output", "TarmacSync", "route.json")          # our route, for TarmacPilot
TAXI_FRESH_S = 5.0


MARK_ON_LINE_M = 30.0      # a crossed runway of the route file counts when our line passes this close to it


def read_taxi(root):
    """TarmacPilot's current taxi route, or None when TarmacPilot shows no route (file missing or older than 5 s)."""
    try:
        with open(os.path.join(root, TAXI_FILE), encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or time.time() - float(data.get("t", 0)) > TAXI_FRESH_S:
            return None
        return data
    except (OSError, ValueError, TypeError):
        return None


def read_dot(root):
    """TarmacPilot's TaxiBot dot: metres before the end of the route, or None.  Its own time: the rest of the file is left
    stale by TarmacPilot while this taxi bar is on."""
    try:
        with open(os.path.join(root, TAXI_FILE), encoding="utf-8") as f:
            dot = json.load(f)["taxibot_dot"]
        return float(dot["m"]) if time.time() - float(dot["t"]) <= TAXI_FRESH_S else None
    except (OSError, ValueError, TypeError, KeyError):
        return None


def bare_bar(tp):
    """TarmacPilot waits at a holding point and no route is shown: a bar with just the head and the CLEARANCE button."""
    return {"version": 1, "t": time.time(), "kind": "departure", "icao": str(tp.get("icao") or ""), "start": {}, "end": {},
            "total_m": 1.0, "progress_m": 0.0, "segments": [], "clearance": tp["clearance"], "bare": True}


ASK_FILE = os.path.join("Output", "TarmacPilot", "taxi_ask.json")            # a click on a taxiway of the bar, for TarmacPilot
ANSWER_FILE = os.path.join("Output", "TarmacPilot", "taxi_choices.json")     # what TarmacPilot answers


def write_ask(root, data):
    """Atomic, so TarmacPilot never reads half a file."""
    path = os.path.join(root, ASK_FILE)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(path + ".tmp", path)


def read_answer(root, n):
    """TarmacPilot's answer to question n, or None as long as it is not there."""
    try:
        with open(os.path.join(root, ANSWER_FILE), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) and data.get("n") == n else None
    except (OSError, ValueError):
        return None


# -- The taxi bar and the flight bar inside X-Plane: drawn straight in OpenGL (barcanvas)
BAR_NAVY, BAR_EDGE = barcanvas.NAVY, barcanvas.EDGE
BAR_YELLOW, BAR_BLUE = barcanvas.YELLOW, barcanvas.BLUE
BAR_INK, BAR_GREY, BAR_SLATE = barcanvas.INK, barcanvas.GREY, barcanvas.SLATE
BAR_SIGN_BLUE = barcanvas.SIGN_BLUE
BAR_DARK, BAR_GREEN, BAR_RED = barcanvas.DARK, barcanvas.GREEN, barcanvas.RED
draw_sync_icon, draw_warning_icon = barcanvas.draw_sync_icon, barcanvas.draw_warning_icon
draw_xp_icon, draw_aircraft = barcanvas.draw_xp_icon, barcanvas.draw_aircraft
BAR_H, BAR_MARGIN = 118, 36         # design height: at this height the bar is drawn 1:1, any other size scales with the window
BAR_DEFAULT = 0.5                   # first start: half the screen wide, at the bottom in the middle
BAR_START_SCALE = 0.7               # first start: this height; the pilot resizes freely after that
BAR_MIN_SCALE = 0.25                # everything scales, so only a grip-sized lower limit
BAR_MIN_W, BAR_MIN_H = 100, int(round(BAR_H * BAR_MIN_SCALE))
BAR_FONT = 130                      # text size in percent of the bar (settings: Taxi bar text size); scales with the bar
BAR_FONT_MIN, BAR_FONT_MAX = 50, 200
BAR_GRIP_PX = 24                    # the bottom right corner with the yellow stripes resizes the bar
BAR_BTN_PX = 16                     # the x and - buttons are at least this big (a very small bar: as big as fits)
BAR_TILE = 60                       # the minimised bar: a square with the icon, the same size for both bars
BAR_CLICK_PX = 4                    # the mouse may move this much and it is still a click on the square
BAR_OPACITY = 92                    # background, percent (settings: Taxi bar opacity)


def metres(m):
    """A distance on the ground in the pilot's units (the data stays metres)."""
    return units.distance(m)


AIRCRAFT = airmap.AIRCRAFT           # one shape for the bars and the map
AIRCRAFT_R = 17                     # half its length on the bar (BAR_H = 1:1)
PLANE = -1                          # the number of the aircraft among the things to click; taxiways count from 0
CLEARANCE = -2                      # the CLEARANCE button
SETTINGS = -3                       # the line of the waiting bar that says what is missing: a click opens the settings
RUNWAY, STAND, EXIT = -4, -5, -6     # the blue signs of the runway, the stand and the exit: a click lists the others
GO = -7                              # the label GO with a list: the lines behind the stand
CHOICE = {RUNWAY: "rwy", STAND: "stand", EXIT: "exit", GO: "line"}


def on_bar_grip(mouse, geo):
    """Is the mouse (x, y) on the resize corner (bottom right) of the bar (left, top, right, bottom)?"""
    return geo[2] - BAR_GRIP_PX <= mouse[0] <= geo[2] + 2 and geo[3] - 2 <= mouse[1] <= geo[3] + BAR_GRIP_PX


def bar_controls(h):
    """The left column of a bar of height h, from its top left corner (y down): the box (x0, y0, x1, y1) of the
    close button, and below it the icon (x, y, size): a click on the icon minimises. Drawing and clicking both use this."""
    col, pad = h * 0.78, h * 0.11
    size = min(max(BAR_BTN_PX, h * 0.2), col * 0.46)
    gap, top = col * 0.08, h * 0.09
    iy = top + size + gap
    isz = h - iy - h * 0.09
    return {"close": (pad, top, pad + size, top + size),
            "icon": (pad + (col - isz) / 2.0, iy, isz)}


def on_bar_button(mouse, geo):
    """"close", "icon" or None: what is under the mouse (both in X-Plane coordinates, y up)."""
    x, y = mouse[0] - geo[0], geo[1] - mouse[1]
    boxes = bar_controls(geo[1] - geo[3])
    ix, iy, size = boxes["icon"]
    boxes["icon"] = (ix, iy, ix + size, iy + size)
    return next((k for k in ("close", "icon") if boxes[k][0] <= x <= boxes[k][2] and boxes[k][1] <= y <= boxes[k][3]), None)


def draw_bar_buttons(gl, over):
    """The x at the top left of a bar; only the x lights up under the mouse (over = which). The icon gets no border."""
    dl, c = gl.get_window_draw_list(), gl.get_color_u32_rgba
    wx, wy = gl.get_window_position()
    boxes = bar_controls(gl.get_window_size()[1])
    x0, y0, x1, y1 = boxes["close"]
    x0, y0, x1, y1 = wx + x0, wy + y0, wx + x1, wy + y1
    size, hot = x1 - x0, over == "close"
    dl.add_rect_filled(x0, y0, x1, y1, c(*(BAR_SLATE if hot else BAR_DARK)), size * 0.25)
    dl.add_rect(x0, y0, x1, y1, c(*(BAR_BLUE if hot else BAR_SLATE)), size * 0.25, 0, 1.0)
    col, th, m = c(*(BAR_INK if hot else BAR_GREY)), max(1.5, size * 0.1), size * 0.3
    dl.add_line(x0 + m, y0 + m, x1 - m, y1 - m, col, th)
    dl.add_line(x0 + m, y1 - m, x1 - m, y0 + m, col, th)


def draw_bar_tile(gl: barcanvas.Canvas, warn: bool = False) -> None:
    """The minimised bar: only the TarmacSync icon, never a border around it; warn: the warning icon."""
    dl, c = gl.get_window_draw_list(), gl.get_color_u32_rgba
    wx, wy = gl.get_window_position()
    size = min(gl.get_window_size())
    pad = size * 0.1
    (draw_warning_icon if warn else draw_sync_icon)(dl, c, wx + pad, wy + pad, size - 2 * pad)


def draw_bar_grip(gl: barcanvas.Canvas) -> None:
    """Draw the three yellow stripes in the bottom right corner: there the bar is resized.

    They are always there, not only under the mouse, grow along with the bar and stay inside its round corner.

    Args:
        gl: the canvas the bar is drawn on.
    """
    dl = gl.get_window_draw_list()
    wx, wy = gl.get_window_position()
    w, h = gl.get_window_size()
    s = max(BAR_MIN_SCALE, h / float(BAR_H))
    col = gl.get_color_u32_rgba(*BAR_YELLOW)
    edge, step = max(2.5, 4.5 * s), max(2.8, 4.2 * s)         # small enough to stay clear of "by TarmacXP"
    x1, y1 = wx + w - edge, wy + h - edge
    for k in (step, 2.0 * step, 3.0 * step):
        dl.add_line(x1 - k, y1, x1, y1 - k, col, max(1.3, 1.9 * s))


def bar_frame(gl, opacity, font, warn=False):
    """The look both bars share: rounded navy panel, text helpers, TarmacSync icon left and TarmacXP icon right.
    Everything scales with the window height (BAR_H = 1:1); the letters also with the text size from the settings.
    Returns dl, c, wx, wy, w, h, s, fs, text, width, lx, rx (lx..rx = the room between the two icons)."""
    dl = gl.get_window_draw_list()
    c = gl.get_color_u32_rgba
    wx, wy = gl.get_window_position()
    w, h = gl.get_window_size()
    s = max(BAR_MIN_SCALE, h / float(BAR_H))      # one scale for the bar
    fs = s * max(BAR_FONT_MIN, min(BAR_FONT_MAX, font or BAR_FONT)) / 100.0      # the letters: with the bar, times the setting
    a = max(0.0, min(1.0, opacity / 100.0))
    dl.add_rect_filled(wx, wy, wx + w, wy + h, c(*(BAR_NAVY[:3] + (a,))), 18.0 * s)
    if a > 0.05:
        dl.add_rect(wx, wy, wx + w, wy + h, c(*(BAR_EDGE[:3] + (a,))), 18.0 * s, 0, max(1.0, 2.0 * s))

    def text(x, y, txt, col, scale=1.0):
        gl.set_window_font_scale(scale * fs)
        gl.set_cursor_screen_pos((x, y))
        gl.text_colored(txt, *col)
        gl.set_window_font_scale(1.0)

    def width(txt, scale=1.0):
        gl.set_window_font_scale(scale * fs)
        tw = gl.calc_text_size(txt)[0]
        gl.set_window_font_scale(1.0)
        return tw

    isz = h * 0.78                                  # TarmacSync on the left; right bottom a small "by TarmacXP"
    ipad = (h - isz) / 2.0
    kx, ky, ksz = bar_controls(h)["icon"]           # below the x
    (draw_warning_icon if warn else draw_sync_icon)(dl, c, wx + kx, wy + ky, ksz)
    by = "byTarmacXP"                               # vertical along the right edge, turned clockwise, from the top: the yellow stripes stay free
    th = gl.calc_text_size("A")[1] * fs           # one text size for all text in the bars: fs
    room = h - 12 * s - BAR_GRIP_PX - 2
    k = max(0.3, min(1.0, room / max(1.0, width(by))))
    if not dl.text_turned(wx + w - ipad - th / 2.0, wy + 12 * s + width(by, k) / 2.0, by, c(*BAR_GREY), fs * k):
        text(wx + w - ipad - width(by), wy + h - ipad - th, by, BAR_GREY)     # fallback: flat in the corner
    lx = wx + ipad + isz + 10 * s                   # the room stays symmetric, so the progress bar stays in the middle
    rx = wx + w - ipad - isz - 10 * s
    return dl, c, wx, wy, w, h, s, fs, text, width, lx, rx


def bar_geo_default(bounds: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    """First start (left, top, right, bottom), both bars: half the screen wide, in the middle, at the top."""
    left, top, right, bottom = bounds
    w = max(BAR_MIN_W, int((right - left - 2 * BAR_MARGIN) * BAR_DEFAULT))
    h = int(round(BAR_H * BAR_START_SCALE))
    l = left + (right - left - w) // 2
    return l, top - BAR_MARGIN, l + w, top - BAR_MARGIN - h


def bar_geo_parse(text, bounds):
    """The saved "l t r b" as a tuple, as long as it is big enough and still on the screen; else None."""
    try:
        l, t, r, b = (int(v) for v in str(text or "").split())
    except ValueError:
        return None
    left, top, right, bottom = bounds
    if r - l < BAR_MIN_W or t - b < BAR_MIN_H or r <= left + 40 or l >= right - 40 or t <= bottom + 20 or b >= top - 20:
        return None
    return l, t, r, b


def bar_on_screen(geo, bounds):
    """The same size, moved just far enough to be on the screen."""
    l, t, r, b = geo
    left, top, right, bottom = bounds
    w, h = r - l, t - b
    l = max(left, min(l, right - w))
    t = min(top, max(t, bottom + h))
    return l, t, l + w, t - h


def bar_tile_geo(geo, bounds):
    """The minimised bar: a square with its top left corner where that of the bar is."""
    l, t, r, b = geo
    return bar_on_screen((l, t, l + BAR_TILE, t - BAR_TILE), bounds)


def draw_sign(gl, dl, c, text, x, mid, w, high, s, label, bold=False, can=False, over=False, k=1.0):
    """A blue sign with yellow letters, x = its left side, mid = halfway its height, w = with its two edges.  One that can be
    clicked has a light edge, under the mouse it lights up.  Returns its box."""
    box = (x, mid - high * k / 2.0 - 4 * s, x + w, mid + high * k / 2.0 + 4 * s)
    dl.add_rect_filled(*box, c(*(BAR_BLUE if can and over else BAR_SIGN_BLUE)), 5.0 * s)
    if can:
        dl.add_rect(*box, c(*BAR_BLUE), 5.0 * s, 0, max(1.0, 2.0 * s))
    gl.bold = bold
    text(x + SIGN_EDGE * s, mid - high * k / 2.0, label, BAR_YELLOW, k)
    gl.bold = False
    return box


SIGN_EDGE = 7                       # room beside the letters of a blue sign (BAR_H = 1:1)


def flight_fraction(togo_nm, total_nm):
    """Flown part of the flight, 0..1 (1 - togo / total); 0 when the plan has no length."""
    try:
        total = float(total_nm)
        if total <= 0:
            return 0.0
        return max(0.0, min(1.0, 1.0 - float(togo_nm) / total))
    except (TypeError, ValueError):
        return 0.0


def _alt_text(ft):                                  # as TarmacSync_web/common.js altText
    return "FL%03d" % round(ft / 100.0) if ft >= 18000 else "%d ft" % (round(ft / 10.0) * 10)


def _nm_text(v):                                    # as common.js nm
    return "-" if v is None else ("%d nm" % round(v) if v >= 100 else "%.1f nm" % v)


def flight_bar_data(plan, live, prog, arr=None):
    """What the flight bar shows, as the OBS flight page: None without a plan, else origin, destination, the fields
    (label, value; empty ones left out) and the flown fraction. arr = the runway, exit and stand chosen for the arrival, when its
    airport is known: these are signs to click ("signs").  Built once a second, never in the draw callback."""
    if not plan:
        return None
    gate = lambda g, t: ("T%s - " % t if t else "") + str(g)
    fields = [("ROUTE", "%s > %s" % (plan.get("origin") or "----", plan.get("destination") or "----"))]
    for lab, val in (("DEP GATE", gate(plan["dep_gate"], plan.get("dep_term")) if plan.get("dep_gate") else ""),
                     ("ARR GATE", gate(plan["arr_gate"], plan.get("arr_term")) if plan.get("arr_gate") else ""),
                     ("AIRCRAFT", plan.get("aircraft") or ""), ("CALLSIGN", plan.get("callsign") or "")):
        if val:
            fields.append((lab, val))
    fresh = bool(live) and time.time() - float(live.get("t", 0)) < 3
    fields.append(("ALT", "-" if not fresh else ("GND" if live.get("on_ground") else _alt_text(max(0, live.get("alt_ft") or 0)))))
    fields.append(("GS", "%s kt" % live["gs_kt"] if fresh else "-"))
    total = plan.get("total_nm")
    togo = prog["togo_nm"] if prog else total
    fields.append(("TO GO", _nm_text(togo)))
    signs = {}
    if arr is not None:
        fields = [f for f in fields if f[0] != "ARR GATE"]
        for lab, number, val in (("ARR RWY", RUNWAY, arr.get("rwy") or "-"), ("EXIT", EXIT, arr.get("exit") or "auto"),
                                 ("STAND", STAND, airmap.stand_number(arr["stand"]) if arr.get("stand") else "-")):
            if number != EXIT or arr.get("rwy"):
                fields.append((lab, val))
                signs[lab] = number
    return {"signs": signs, "origin": plan.get("origin") or "", "destination": plan.get("destination") or "", "fields": fields,
            "frac": flight_fraction(togo, total) if prog else 0.0}


def flight_ahead(d, now, paused):
    """The flown fraction to draw now: that of the sample, carried on with its ground speed; never past the destination."""
    if not d or paused or not d.get("total_nm"):
        return d["frac"] if d else 0.0
    age = max(0.0, min(AHEAD_S, now - d.get("t", 0)))
    return min(1.0, d["frac"] + (d.get("gs_kt") or 0) * age / 3600.0 / d["total_nm"])


def draw_flight_bar(gl, d, opacity=BAR_OPACITY, font=BAR_FONT, over=None, frac=None):
    """The flight bar: the fields in a row, below it the progress bar origin > destination with the aircraft on it.
    d = flight_bar_data() or None (then: No flight plan). Draws from cached data only.
    Returns the signs to click and last the aircraft as (x0, y0, x1, y1, number) from the top left corner, as the taxi bar;
    over = what is under the mouse."""
    dl, c, wx, wy, w, h, s, fs, text, width, lx, rx = bar_frame(gl, opacity, font)
    if not d:
        msg = "No flight plan"
        text(lx + (rx - lx - width(msg)) / 2.0, wy + h / 2.0 - gl.calc_text_size("A")[1] * fs / 2.0, msg, BAR_GREY)
        return []
    top = wy + 10 * s
    fields = list(d["fields"])
    drop = ("AIRCRAFT", "CALLSIGN", "DEP GATE", "ARR GATE", "GS", "ALT", "EXIT", "TO GO")       # what goes first when the bar is narrow
    signs, hits, th = d.get("signs") or {}, [], gl.calc_text_size("A")[1] * fs
    full = lambda fl: sum(width(lab + " ") + width(val + "   ") + (2 * SIGN_EDGE * s if lab in signs else 0) for lab, val in fl)
    for lab in drop:
        if full(fields) <= rx - lx:
            break
        fields = [f for f in fields if f[0] != lab]
    xx = lx
    for lab, val in fields:
        text(xx, top, lab + " ", BAR_GREY)
        xx += width(lab + " ")
        if lab in signs:
            box = draw_sign(gl, dl, c, text, xx, top + th / 2.0, width(val) + 2 * SIGN_EDGE * s, th, s, val, lab == "STAND", True, over == signs[lab])
            hits.append((box[0] - wx, box[1] - wy, box[2] - wx, box[3] - wy, signs[lab]))
            xx += width(val + "   ") + 2 * SIGN_EDGE * s
            continue
        text(xx, top, val, BAR_YELLOW if lab == "ARR GATE" else (BAR_BLUE if lab == "CALLSIGN" else BAR_INK))
        xx += width(val + "   ")
    ly = wy + 82 * s
    o, dst = d["origin"], d["destination"]
    x0, x1 = lx + width(o) + 14 * s, rx - width(dst) - 14 * s
    if x1 - x0 < 20 * s:
        x0, x1 = lx + 40 * s, rx - 40 * s
    px = x0 + (x1 - x0) * max(0.0, min(1.0, d["frac"] if frac is None else frac))
    dl.add_line(x0, ly, x1, ly, c(*BAR_EDGE), 7.0 * s)
    dl.live_line(x0, x1, ly, s, False)                        # still to go blue, as the taxi bar; flown yellow
    dl.add_circle_filled(x0, ly, 9 * s, c(*BAR_YELLOW))
    dl.add_circle_filled(x1, ly, 9 * s, c(*BAR_YELLOW))
    text(x0 - 14 * s - width(o), ly - th / 2.0, o, BAR_INK)
    text(x1 + 14 * s, ly - th / 2.0, dst, BAR_INK)
    r = AIRCRAFT_R * s
    dl.live_plane(x0, x1, ly, r, over == PLANE)
    return hits + [(px - r - wx, ly - r - wy, px + r - wx, ly + r - wy, PLANE)]


def bar_size(width: float, height: float) -> tuple[int, int]:
    """The size a dragged bar gets: by its own yellow stripes and by those of the map."""
    return max(BAR_MIN_W, int(round(width))), max(BAR_MIN_H, int(round(height)))


def bar_mouse(gl, wid, grab, tile=False, hits=()):
    """As TarmacPilot's wayfinder: grab the bar anywhere to move it; the bottom right corner resizes it (everything
    inside, the letters too, grows along). The x works when the mouse is pressed and released on it, and never drags.
    A click on the icon minimises the bar, a click on the minimised bar (tile) opens it again; both can be dragged too.
    hits = the taxiways that can be clicked, (x0, y0, x1, y1, number) from the top left corner: also a click, dragging goes on.
    grab = state between frames (None, or mouse, geometry, what). Returns grab, action ("close", "min", "open", the number of
    a taxiway or None)."""
    if grab is None:
        if gl.is_mouse_clicked(0) and gl.is_window_hovered():
            mouse, geo = tuple(xp.getMouseLocationGlobal()), tuple(xp.getWindowGeometry(wid))
            what = "tile" if tile else on_bar_button(mouse, geo) or ("corner" if on_bar_grip(mouse, geo) else "move")
            if what == "move":
                hit = on_taxiway(mouse, geo, hits)
                what = "move" if hit is None else hit
            return (mouse, geo, what), None
        return None, None
    (mx, my), (l, t, r, b), what = grab
    nx, ny = xp.getMouseLocationGlobal()
    dx, dy = nx - mx, ny - my
    click = max(abs(dx), abs(dy)) <= BAR_CLICK_PX
    if not gl.is_mouse_down(0):
        if what in ("tile", "icon") or isinstance(what, int):
            still = click and tuple(xp.getWindowGeometry(wid)) == (l, t, r, b)
            return None, {"tile": "open", "icon": "min"}.get(what, what) if still else None
        return None, "close" if what == "close" and on_bar_button((nx, ny), (l, t, r, b)) == "close" else None
    if what == "corner":                            # left and top stay, right and bottom follow the mouse
        w, h = bar_size((r - l) + dx, (t - b) - dy)
        xp.setWindowGeometry(wid, l, t, l + w, t - h)
    elif (what == "move" and (dx or dy)) or ((what in ("tile", "icon") or isinstance(what, int)) and not click):
        xp.setWindowGeometry(wid, l + dx, t + dy, r + dx, b + dy)
    return grab, None


# -- the list of other taxiways: opens at a taxiway of the taxi bar
PICK_SCALE, PICK_ROW, PICK_PAD = 1.25, 26, 8
PICK_SMALL = 0.8                     # smaller letters than this: a list at a taxiway rather keeps its width, beside a tiny bar
PICK_DIM = (0.40, 0.45, 0.52, 1.0)   # a runway with tailwind: greyed out, but it can be chosen
PICK_TEXT_S, PICK_WAIT_S = 4.0, 30.0                         # a message stays this long; no answer after this long


def pick_rows(pick):
    """[(name, how much longer, runways it crosses)] of an open list; no rows while there is only a message."""
    def middle(o):
        if "middle" in o:                       # a runway: the wind along it
            return o["middle"]
        if "left" in o:                         # a holding point: the runway left from there
            return units.runway_left(o["left"])
        if "ahead" in o:                        # an exit: how far ahead it is
            return units.distance(o["ahead"])
        return str(units.extra(o.get("extra")) or "")
    return [(str(o.get("name") or ""), middle(o), o.get("end") or ("crosses " + " ".join(o["crosses"]) if o.get("crosses") else ""))
            for o in pick.get("options") or ()] if pick.get("state") == "list" else []


def pick_head(pick):
    if pick.get("state") != "list":
        return str(pick.get("text") or "")
    title = pick.get("title")           # of a holding point or an exit list; "" (under GO): only the names
    return str("Instead of %s:" % pick["name"] if title is None else title)


def pick_layout(pick):
    """The words of a list of rows, in the room its bar gives (choices.row_layout); without a bar as wide as they are."""
    return choices.row_layout(pick_head(pick), pick_rows(pick), pick.get("room", math.inf), PICK_SCALE, PICK_PAD)


def pick_geo(pick, bar, hit, bounds):
    """Where the list goes (left, top, right, bottom), below the bar, or above it when there is no room: the runways and
    stands from the edge of the bar on the side of the clicked sign (hit, from the left of the bar) towards the middle and
    never wider than the bar, the others at their taxiway, within the bar as long
    as their letters stay readable.  Notes in the list the room it has, so its first picture is already right."""
    pick["room"] = room = bar[2] - bar[0]
    own = pick.get("box") in (RUNWAY, STAND)
    if pick.get("grid"):
        pick["grid"] = choices.fit(pick["grid"], pick["title"], room, PICK_PAD)
        w, h = pick["grid"].size(PICK_ROW, PICK_PAD)
    else:
        layout = pick_layout(pick)
        if not own and layout.scale < PICK_SMALL:
            pick["room"] = math.inf
            layout = pick_layout(pick)
        w, h = layout.width, int(PICK_ROW * (len(layout.head) + len(layout.rows)) + 2 * PICK_PAD)
    if own and w <= room:
        left = bar[0] if (hit[0] + hit[2]) / 2.0 < room / 2.0 else bar[2] - w
    elif w > room:
        left = bar[0] + (room - w) // 2
    else:
        left = max(bar[0], min(int(bar[0] + (hit[0] + hit[2]) / 2.0 - w / 2.0), bar[2] - w))
    top = bar[3] - 4 if bar[3] - 4 - h >= bounds[3] else bar[1] + 4 + h
    return bar_on_screen((left, top, left + w, top - h), bounds)


def pick_row_at(pick, mouse, geo):
    """The number of the row under the mouse, or None."""
    if not (geo[0] <= mouse[0] <= geo[2] and geo[3] <= mouse[1] <= geo[1]):
        return None
    if pick.get("grid"):
        return choices.cell_at(pick["grid"], pick["scroll"], mouse[0] - geo[0], geo[1] - mouse[1], PICK_ROW, PICK_PAD)
    row = int((geo[1] - mouse[1] - PICK_PAD) // PICK_ROW) - len(pick_layout(pick).head)
    return row if 0 <= row < len(pick_rows(pick)) else None


def draw_pick(gl, pick, over, opacity=BAR_OPACITY):
    """The list itself: a panel in the style of the bar; the row under the mouse lights up."""
    dl, c = gl.get_window_draw_list(), gl.get_color_u32_rgba
    wx, wy = gl.get_window_position()
    w, h = gl.get_window_size()
    dl.add_rect_filled(wx, wy, wx + w, wy + h, c(*(BAR_NAVY[:3] + (max(0.0, min(1.0, opacity / 100.0)),))), 8.0)
    dl.add_rect(wx, wy, wx + w, wy + h, c(*BAR_BLUE), 8.0, 0, 1.5)

    def text(x, y, txt, col):
        gl.set_cursor_screen_pos((x, y))
        gl.text_colored(txt, *col)
    layout = pick_layout(pick)
    gl.set_window_font_scale(layout.scale)
    x, y = wx + PICK_PAD + 4, wy + PICK_PAD + 4
    for line in layout.head:
        text(x, y, line, BAR_GREY)
        y += PICK_ROW
    for i, ((name, extra, cross), (_name, short, other)) in enumerate(zip(pick_rows(pick), layout.rows)):    # columns: taxiway | how much longer | crosses
        if i == over:
            dl.add_rect_filled(wx + 4, y - 4, wx + w - 4, y - 4 + PICK_ROW, c(*BAR_SLATE), 5.0)
        dim, head = extra.startswith("tailwind"), extra.startswith("headwind")
        text(x, y, name, BAR_YELLOW if name == pick.get("now") else PICK_DIM if dim else BAR_INK)
        text(x + layout.x2, y, short, PICK_DIM if dim else BAR_INK if head else BAR_GREY)
        if cross:
            text(x + layout.x3, y, other, PICK_DIM if dim else BAR_GREY if cross.startswith("crosswind") else BAR_YELLOW)
        y += PICK_ROW
    gl.set_window_font_scale(1.0)


def on_taxiway(mouse, geo, hits):
    """The number of the clickable taxiway under the mouse, or None."""
    x, y = mouse[0] - geo[0], geo[1] - mouse[1]
    return next((h[4] for h in hits if h[0] <= x <= h[2] and h[1] <= y <= h[3]), None)


def is_now(t, g, prog):
    """Is this piece of the route the yellow one: the taxiway of now?  The same for the taxi bar and the map."""
    here = t.get("here")                            # stand-alone: the taxiway the aircraft is really on
    return (g.get("name") == here) if here else g["from_m"] <= prog < g["to_m"]


def taxi_shown(t, extra_m, gs_kt):
    """What the taxi bar writes and colours now (its picture is made again only when this changes), and how far along the
    line the aircraft is (0..1)."""
    if "waiting" in t:
        return repr([t.get(k) for k in ("waiting", "icao", "stand", "rwy", "ask", "kind", "wrong_stand")]), 0.0
    total = float(t["total_m"])
    prog = min(total, float(t.get("progress_m") or 0) + extra_m)
    said = repr([t.get(k) for k in ("kind", "icao", "start", "end", "wrong_stand", "bare", "times", "clearance", "total_m", "choose", "xrwy", "hard", "engine_dot_m", "lines")])
    pieces = tuple((g.get("name"), g["from_m"], g["to_m"], bool(g.get("change")), is_now(t, g, prog), prog >= g["to_m"])
                   for g in t.get("segments") or ())
    far = () if t.get("bare") else (metres(total - prog), metres(prog), gs_kt)
    return (said, pieces, far), prog / total if total else 0.0


def draw_waiting_bar(gl, t, opacity, font, over):
    """The taxi bar while there is no route yet: the same size and place, the airport and stand when known, the aircraft
    (a click opens the map) and one line that says what is missing (a click opens the list, or the settings).  The runway to
    leave from and the stand to go to are signs to click."""
    dl, c, wx, wy, w, h, s, fs, text, width, lx, rx = bar_frame(gl, opacity, font, bool(t.get("wrong_stand")))
    line_h = gl.calc_text_size("A")[1] * fs
    pad = 12 * s
    top, y1 = wy + pad, wy + h - pad
    y0 = y1 - line_h - 8 * s
    ly = (top + line_h + y0) / 2.0
    head = "TAXI" + (" - " + t["icao"] if t.get("icao") else "")
    wrong = t.get("wrong_stand")
    edges, hits = 2 * SIGN_EDGE * s, []
    stand = airmap.stand_number(wrong[0] if wrong else t["stand"]) if wrong or t.get("stand") else ""
    rwy = "RWY " + t["rwy"] if t.get("rwy") else ""
    plan = " PLAN " + wrong[1] if wrong else ""
    parts = [(rwy, RUNWAY, True), ("  STAND " if stand else "", None, False), (stand, STAND, True), (plan, None, False)]
    k = max(0.3, min(1.0, (rx - lx - 24 * s - 2 * edges) / max(1.0, width(head + "".join(p[0] for p in parts)))))      # never 0: the window can still be the small square
    text(lx, top, head, BAR_GREY, k)
    xx = rx - sum(width(p[0], k) + (edges if p[1] else 0) for p in parts if p[0])
    for words, number, can in parts:
        if words and number:
            wide = width(words, k) + edges
            box = draw_sign(gl, dl, c, text, xx, top + line_h * k / 2.0, wide, line_h, s, words, number == STAND, can, over == number, k)
            if can:
                hits.append((box[0] - wx, box[1] - wy, box[2] - wx, box[3] - wy, number))
            xx += wide
        elif words:
            text(xx, top, words, BAR_RED if words == plan else BAR_GREY, k)
            xx += width(words, k)
    mid = (lx + rx) / 2.0
    r = AIRCRAFT_R * s
    dl.add_line(lx, ly, mid - r * 1.6, ly, c(*BAR_EDGE), 7.0 * s)
    dl.add_line(mid + r * 1.6, ly, rx, ly, c(*BAR_EDGE), 7.0 * s)
    if over == PLANE:
        dl.add_circle_filled(mid, ly, r * 1.25, c(*BAR_SLATE))
    draw_aircraft(dl, c(*BAR_INK), mid, ly, r)
    say = t["waiting"]
    k = max(0.3, min(1.0, (rx - lx - 16 * s) / max(1.0, width(say))))
    half = width(say, k) / 2.0 + 8 * s
    box = (mid - half, y0, mid + half, y1)
    ask = t.get("ask") or SETTINGS
    dl.add_rect_filled(*box, c(*(BAR_SLATE if over == ask else BAR_DARK)), 5.0 * s)
    dl.add_rect(*box, c(*BAR_BLUE), 5.0 * s, 0, max(1.0, 2.0 * s))
    text(mid - half + 8 * s, y0 + 4 * s + line_h * (1.0 - k) / 2.0, say, BAR_INK, k)
    return hits + [(box[0] - wx, box[1] - wy, box[2] - wx, box[3] - wy, ask),
            (mid - r - wx, ly - r - wy, mid + r - wx, ly + r - wy, PLANE)]


XRWY_M = 60                         # a crossed runway on the line of the taxi bar is this wide, to scale


CROSSING_M = 60                     # a piece this short between two of one name only crosses that other taxiway


def shown_pieces(pieces):
    """The pieces the taxi bar shows, for the display only: A3 - a few metres of A - A3 is one taxiway A3.  Each with
    "parts", the numbers of the pieces of the route it is made of."""
    out, i = [], 0
    while i < len(pieces):
        g = pieces[i]
        if (out and i + 1 < len(pieces) and g["to_m"] - g["from_m"] <= CROSSING_M and out[-1]["name"]
                and out[-1]["name"] == str(pieces[i + 1].get("name") or "")):
            out[-1]["to_m"] = pieces[i + 1]["to_m"]
            out[-1]["parts"] += [i, i + 1]
            i += 2
            continue
        out.append({"name": str(g.get("name") or ""), "from_m": g["from_m"], "to_m": g["to_m"], "parts": [i]})
        i += 1
    return out


def place_row(wanted, widths, weights, lo, hi, gap):
    """The middles of boxes in one row: in this order, gap apart, inside lo..hi, each as near to its wanted middle as
    the others allow; the heavier one gives way less.  The boxes must fit in lo..hi (pool adjacent violators)."""
    if not wanted:
        return []
    off = [0.0]                                     # of each middle from the first one, all pushed together
    for one, two in zip(widths, widths[1:]):
        off.append(off[-1] + (one + two) / 2.0 + gap)
    pools = []                                      # [weighted sum of the first middle, weight, boxes]
    for m, o, weight in zip(wanted, off, weights):
        pools.append([(m - o) * weight, weight, 1])
        while len(pools) > 1 and pools[-2][0] / pools[-2][1] > pools[-1][0] / pools[-1][1]:
            last = pools.pop()
            pools[-1] = [a + b for a, b in zip(pools[-1], last)]
    first, last = lo + widths[0] / 2.0, hi - widths[-1] / 2.0 - off[-1]
    starts = [max(first, min(last, total / weight)) for total, weight, n in pools for _ in range(n)]
    return [start + o for start, o in zip(starts, off)]


def draw_taxi_bar(gl, t, gs_kt, extra_m=0.0, opacity=BAR_OPACITY, font=BAR_FONT, over=None):
    """TarmacPilot's taxi route as a straight line: blue route still to go, yellow dashed taxi line = taxied, the taxiway you are on is yellow.
    Everything scales with the bar (BAR_H = 1:1); the letters also with the text size from the settings.
    Taxiways that TarmacPilot can change ("change") get a blue edge; over = the one under the mouse.
    Returns them as (x0, y0, x1, y1, number), from the top left corner of the bar; the last one is the aircraft (PLANE).
    With "clearance" in t (TarmacPilot) the place beside LIVE is kept for CLEARANCE, so nothing moves when it comes.
    With "waiting" in t there is no route yet: draw_waiting_bar."""
    if "waiting" in t:
        return draw_waiting_bar(gl, t, opacity, font, over)
    dl, c, wx, wy, w, h, s, fs, text, width, lx, rx = bar_frame(gl, opacity, font, bool(t.get("wrong_stand")))
    hits = []

    total = float(t["total_m"])
    prog = min(total, float(t.get("progress_m") or 0) + extra_m)
    head = ("TAXI IN" if t.get("kind") == "arrival" else "TAXI OUT") + (" - " + t["icao"] if t.get("icao") else "")
    st, en = t.get("start") or {}, t.get("end") or {}
    st, en = [[str(e.get(k) or "") for k in ("label", "sub")] for e in (st, en)]
    wrong = t.get("wrong_stand")                    # (the stand the aircraft is on, the stand of the SimBrief plan)
    if wrong:
        st = [wrong[0], "PLAN " + wrong[1]]
    if st[1] == "START":                            # no stand or runway there: the label GO at the start says it
        st[1] = ""
    stands = [bool(e[0]) and not e[0].startswith("RWY ") for e in (st, en)]
    for e, is_stand in zip((st, en), stands):       # only the number, as on the map
        e[0] = airmap.stand_number(e[0]) if is_stand else e[0]
    # three rows with the same margin above and below: the data | the progress bar | the taxiway names
    line_h = gl.calc_text_size("A")[1] * fs
    pad = 12 * s
    top, y1 = wy + pad, wy + h - pad
    y0 = y1 - line_h - 8 * s                        # the boxes of the taxiway names
    ly = (top + line_h + y0) / 2.0                  # the progress bar halfway between the two rows of text
    # two margins: lx and rx. The labels of the line stand on them, so does the data row; the line itself stays in the middle
    edges = 2 * SIGN_EDGE * s                       # of the blue signs round the runway and the stand
    side = max(width(q) + (edges if i == 0 else 0) for e in (st, en) for i, q in enumerate(e)) + 24 * s
    x0, x1 = lx + side, rx - side
    # the data on one line and in one letter size: left | chrono, time to go, arrival in the middle | right
    bare = t.get("bare")                            # only the clearance: no route, no distances
    right = "" if bare else "TO GO %s%s" % (metres(total - prog), " - %d kt" % gs_kt if gs_kt is not None else "")
    tm = t.get("times") or {}
    parts = [("CHRONO ", tm.get("chrono") or "-"), ("TO GO ", tm.get("ttg") or "-"), ("ARRIVAL ", tm.get("eta") or "-")] if tm else []
    gap, mid = "   ", wx + w / 2.0
    taxied = "" if bare else "TAXIED %s - " % metres(prog)
    cleared = t.get("clearance")                    # None: no such field, nothing to show
    live = "  LIVE" if cleared is None else "  LIVE   CLEARANCE "
    widest = lambda: max(width(head + live), width(("TAXIED 99.9 %s - " % units.long_unit() if taxied else "") + "TO GO 99.9 %s - 99 kt" % units.long_unit()))     # fixed: the letters do not change size while taxiing
    fit = lambda: (mid - lx - 12 * s) / (widest() + width(gap.join(p + q for p, q in parts)) / 2.0)
    if fit() < 1.0:                                 # no room: the letters keep the size of the other rows, the yellow line shows what is taxied
        taxied = ""
    right = taxied + right
    while parts and fit() < 0.75:                    # a very small bar: better less data than unreadable letters
        parts.pop()
    k = max(0.3, min(1.0, fit()))
    ty = top + line_h * (1.0 - k) / 2.0
    text(lx, ty, head, BAR_GREY, k)
    text(lx + width(head + "  ", k), ty, "LIVE", BAR_GREEN, k)
    if cleared in ("needed", "given"):
        cx = lx + width(head + "  LIVE   ", k)
        if cleared == "needed":                     # the button; a click is TarmacPilot's clearance command
            box = (cx - 6 * s, ty - 4 * s, cx + width("CLEARANCE", k) + 6 * s, ty + line_h * k + 4 * s)
            dl.add_rect_filled(*box, c(*(BAR_INK if over == CLEARANCE else BAR_YELLOW)), 5.0 * s)
            text(cx, ty, "CLEARANCE", BAR_DARK, k)
            hits.append((box[0] - wx, box[1] - wy, box[2] - wx, box[3] - wy, CLEARANCE))
        else:
            text(cx, ty, "CLEARED", BAR_GREEN, k)
    text(rx - width(right, k), ty, right, BAR_GREY, k)
    xx = mid - width(gap.join(p + q for p, q in parts), k) / 2.0
    for p, q in parts:
        text(xx, ty, p, BAR_GREY, k)
        xx += width(p, k)
        text(xx, ty, q, BAR_INK, k)
        xx += width(q + gap, k)

    if bare:
        return hits + [(-1.0, -1.0, -1.0, -1.0, PLANE)]      # no line, no aircraft to click
    x = lambda m: x0 + (x1 - x0) * (m / total)
    px = x(prog)
    dl.add_line(x0, ly, x1, ly, c(*BAR_EDGE), 7.0 * s)
    dl.live_line(x0, x1, ly, s, True)     # still to go: solid blue (house style); already taxied: the dashed yellow taxi line
    pieces = t.get("segments") or []
    hold = str(pieces[-1].get("name") or "") if pieces and t.get("kind") == "departure" else ""
    sign_x = min(x(pieces[-1]["from_m"]), x1 - max(40 * s, width(hold) + 16 * s)) if hold else x1

    def span(g, last):                              # a piece on the line
        ga, gb = x(g["from_m"]), x(g["to_m"])
        if hold:                                    # the holding point always has its sign just before the runway: when its
            if not last:                            # piece is short, the one before gives room
                return min(ga, sign_x), min(gb, sign_x)
            return (min(ga, sign_x) if len(g.get("parts", ())) > 1 else sign_x), x1
        return ga, gb

    first_piece_hit = len(hits)                     # the names go before the pieces: the first hit under the mouse counts
    lines = [span(g, i == len(pieces) - 1) for i, g in enumerate(pieces)]
    for i, (g, (ga, gb)) in enumerate(zip(pieces, lines)):     # clicks on the line: each piece of the route by itself
        if g.get("name") and g.get("change"):       # the whole piece, so one too short for its name can be clicked too
            hits.append((ga - wx, ly - 12 * s - wy, gb - wx, y1 - wy, i))
    shown = shown_pieces(pieces)                    # what is seen: a crossed taxiway is part of the one you drive
    spans = [span(g, n == len(shown) - 1) for n, g in enumerate(shown)]
    labels = {}                                     # n -> [wanted middle, width, weight] of the name of shown[n]
    for n, g in enumerate(shown):
        ga, gb = spans[n]
        if g["name"]:
            wide = width(g["name"]) + 16 * s
            fits = gb - ga >= max(40 * s, wide) - 0.01      # a name that fits in its own piece stays there
            labels[n] = [(ga + gb) / 2.0, wide, 100.0 if fits else 1.0]
            if en[1] == "HOLD " + g["name"] and n == len(shown) - 1:    # the holding point: its sign stands at the runway
                labels[n] = [gb - wide / 2.0, wide, 1e6]
    # the names of the taxiways and of the crossed runways share one row, in the order of driving
    cross = sorted((x(at), "xRWY " + rwy) for rwy, at in t.get("xrwy") or ())
    for j, (cx, lab) in enumerate(cross):           # a sign wants to stay under its runway: key -1, -2, ...
        labels[-1 - j] = [cx, width(lab) + edges, 100.0]
    apart = 2 * s                                   # room between two boxes
    go = width("GO") + 16 * s                       # the label GO under the start of the route, always there
    # where each starts on the route: that gives the order in the row (cross and crossed_at run the same way)
    crossed_at = sorted(at for _rwy, at in t.get("xrwy") or ())
    starts = {n: g["from_m"] for n, g in enumerate(shown)}
    starts.update({-1 - j: at for j, at in enumerate(crossed_at)})
    # a very small bar has no room for all: the taxiway of now first, then the next ones, then those behind, then the
    # runways; so a runway never takes the place of a taxiway and the furthest one is left out
    current = [any(is_now(t, pieces[i], prog) for i in g["parts"]) for g in shown]
    todo = [n for n, g in enumerate(shown) if prog < g["to_m"]]
    now = next((n for n in todo if current[n]), todo[0] if todo else len(shown) - 1)
    order = [n for n in [*range(now, len(shown)), *range(now - 1, -1, -1)] if n in labels]
    order.insert(2, None)                           # None = GO: only the taxiway of now and the next one go before it
    room, row, has_go = x1 - x0 + apart, [], False
    for n in order:
        wide = go if n is None else labels[n][1]
        if wide + apart > room + 0.01:
            if n is None:
                continue
            break
        room -= wide + apart
        if n is None:
            has_go = True
        else:
            row.append(n)
    row.sort()
    for n in sorted((n for n in labels if n < 0), key=lambda n: abs(labels[n][0] - px)):
        if labels[n][1] + apart <= room + 0.01:     # each runway before the first piece that starts after it
            room -= labels[n][1] + apart
            row.insert(next((i for i, o in enumerate(row) if starts[o] > starts[n]), len(row)), n)
    boxes = [[x0, go, 1e9]] * has_go + [labels[n] for n in row]     # GO stays put, the others make room for it
    placed = place_row(*([b[k] for b in boxes] for k in range(3)), x0, x1, apart)
    go_mid = placed.pop(0) if has_go else None
    mids = dict(zip(row, placed))
    names = {n: m for n, m in mids.items() if n >= 0}
    signs = [(m - labels[n][1] / 2.0, labels[n][1], cross[-1 - n][1]) for n, m in mids.items() if n < 0]
    changes = [ga for ga, _gb in spans[1:]]         # where one taxiway becomes the next: a grey dot on the line

    def name_box(mid, wide, name, cur=False, done=False, can=False, lit=False):      # a label in the row of the taxiway names
        dl.add_rect_filled(mid - wide / 2, y0, mid + wide / 2, y1, c(*(BAR_YELLOW if cur else BAR_SLATE if lit else BAR_DARK)), 5.0 * s)
        if not cur:
            dl.add_rect(mid - wide / 2, y0, mid + wide / 2, y1, c(*(BAR_BLUE if can else BAR_SLATE)), 5.0 * s, 0, max(1.0, 2.0 * s))
        text(mid - (wide - 16 * s) / 2, y0 + 4 * s, name, BAR_DARK if cur else (BAR_INK if done else BAR_GREY))

    if has_go:
        can = bool(t.get("lines"))                  # a line behind the stand with a choice: GO has a list
        name_box(go_mid, go, "GO", can=can, lit=can and over == GO)
        left, right = go_mid - go / 2.0, go_mid + go / 2.0
        if can or any(p.get("change") and a < right and b > left for p, (a, b) in zip(pieces, lines)):      # GO without a list
            hits.insert(first_piece_hit, (left - wx, y0 - wy, right - wx, y1 - wy, GO if can else None))    # is no button
    for n, m in names.items():
        g, (ga, gb), wide = shown[n], spans[n], labels[n][1]
        name = g["name"]
        # on the name: the longest piece of the route with that name that can be changed
        number = max((i for i in g["parts"] if str(pieces[i].get("name") or "") == name and pieces[i].get("change")),
                     key=lambda i: pieces[i]["to_m"] - pieces[i]["from_m"], default=None)
        can = number is not None
        cur, done = current[n], prog >= g["to_m"]
        lit = can and over in g["parts"]
        name_box(m, wide, name, cur, done, can, lit)
        # a name over more than its own piece of the route is clicked at its box first; one that cannot be changed
        # keeps the click from the piece under it
        left, right = m - wide / 2.0, m + wide / 2.0
        if len(g["parts"]) > 1 or left < ga - 0.01 or right > gb + 0.01:
            if can or any(p.get("change") and a < right and b > left for p, (a, b) in zip(pieces, lines)):
                hits.insert(first_piece_hit, (left - wx, y0 - wy, right - wx, y1 - wy, number))
    dl.add_circle_filled(x0, ly, 9 * s, c(*BAR_YELLOW))
    dl.add_circle_filled(x1, ly, 9 * s, c(*BAR_YELLOW))
    thick, gap = max(1.0, 2.0 * s), 3.0 * s
    half = 3.0 * s + thick / 2.0                    # of the double stripe of a hard holding point
    stripes = [(at, min(x(at), x1 - 9 * s - gap - half)) for at in sorted(t.get("hard") or ())]    # free of the dot at the end of the line
    half_w = max(3.0 * s, 1.5, (x1 - x0) * XRWY_M / total / 2.0)
    runways = []                                    # the narrow runways on the line: where they lie
    for cx, _lab in cross:
        a = max([cx - half_w] + [hx + half + 2 * s for _at, hx in stripes if hx < cx])    # never into the stripe before it
        runways.append((cx, a, max(cx + half_w, a + half_w)))
    marked = [(hx - half, hx + half) for _at, hx in stripes] + [(a, b) for _cx, a, b in runways]
    marked += [(x0 - 9 * s, x0 + 9 * s), (x1 - 9 * s, x1 + 9 * s)]                        # the end dots
    for at in changes:                              # no dot on or against a stripe, a runway or an end dot
        if all(at + 5 * s <= a or at - 5 * s >= b for a, b in marked):
            dl.add_circle_filled(at, ly, 5.0 * s, c(*BAR_DARK))        # the rim: readable on the blue and on the yellow
            dl.add_circle_filled(at, ly, 3.8 * s, c(*BAR_GREY))
    for cx, a, b in runways:                        # the runway itself: asphalt with its white dashed centre line
        dl.add_rect_filled(a, ly - 15 * s, b, ly + 15 * s, c(*BAR_SLATE))
        for k in (-10.0, 0.0, 10.0):
            dl.add_line(cx, ly + (k - 3.0) * s, cx, ly + (k + 3.0) * s, c(*BAR_INK), max(1.0, 1.5 * s))
    for sx, wide, lab in signs:
        draw_sign(gl, dl, c, text, sx, (y0 + y1) / 2.0, wide, line_h, s, lab)
    r = AIRCRAFT_R * s
    stops = []                                      # with a crossed runway the aircraft stays before a stripe until it is there
    for at, hx in stripes:
        if cross:
            stops.append((x(at), max(x0, hx - half - r - s)))    # never left of the line
        for dx in (-3.0 * s, 3.0 * s):
            dl.add_line(hx + dx, ly - 12 * s, hx + dx, ly + 12 * s, c(*BAR_YELLOW), thick)
    if t.get("engine_dot_m") is not None:           # TaxiBot: start the engines from here; no button
        at, rr = x(t["engine_dot_m"]), 5.0 * s
        for a, b in sorted([(hx - half, hx + half) for _at, hx in stripes] + [(a, b) for _cx, a, b in runways], reverse=True):
            if at + rr > a and at - rr < b:         # never over a holding point stripe or a runway: just before it
                at = a - rr - 2 * s
        dl.add_circle_filled(at, ly, rr, c(*BAR_DARK))        # the rim and the dot: as big as the grey one
        dl.add_circle_filled(at, ly, 3.8 * s, c(*BAR_RED))
    if hold and en[1] == "HOLD " + hold and len(shown) - 1 in names:    # the sign of the holding point says it already
        en[1] = ""
    for (lab, sub), right_align in ((st, False), (en, True)):       # on the margins, sub text on the row of the taxiway names
        if lab:                                                     # a blue sign: the stands, and the runway to leave from, can be chosen
            number = STAND if stands[right_align] else RUNWAY
            wide, can = width(lab) + edges, bool(t.get("choose")) and (number == STAND or right_align)
            box = draw_sign(gl, dl, c, text, rx - wide if right_align else lx, ly, wide, line_h, s, lab, number == STAND, can, can and over == number)
            if can:
                hits.append((box[0] - wx, box[1] - wy, box[2] - wx, box[3] - wy, number))
        text(rx - width(sub) if right_align else lx, y0 + 4 * s, sub, BAR_RED if wrong and not right_align else BAR_GREY)
    dl.live_plane(x0, x1, ly, r, over == PLANE, stops)
    px = barcanvas.held(px, stops)
    hits.append((px - r - wx, ly - r - wy, px + r - wx, ly + r - wy, PLANE))
    return hits


class State:
    def __init__(self):
        self.lock = threading.Lock()
        self.plan, self.live, self.status = None, None, "starting"
        self.taxi = None                            # the taxi route the bars show now (TarmacPilot's or our own), with times
        self.root, self.aircraft = "", ""           # aircraft: the ICAO type loaded in X-Plane
        self.show = "taxi"                          # which bar the /bar page shows: "taxi" or "flight"
        self.map = webmap.WebMap()                  # the map under the taxi bar on the /bar page

    def stand(self, icao, ac_type, airline):
        """For our SimBrief script, when the flight has no gate: a stand of the scenery that fits the aircraft, else None."""
        known = ac_type if ac_type in aptdata.SIZE else self.aircraft
        return aptdata.pick_stand(aptdata.load(self.root, icao), known, airline)

    def snapshot(self):
        with self.lock:
            plan, live, status, taxi = self.plan, self.live, self.status, self.taxi
        if taxi and time.time() - float(taxi.get("t", 0)) > TAXI_FRESH_S:
            taxi = None
        out = {"ok": plan is not None, "version": VERSION, "status": status, "live": live, "plan": None, "progress": None,
               "taxi": taxi, "show": self.show}
        if plan:
            out["plan"] = {k: v for k, v in plan.items() if k != "points"}
            out["plan"]["points"] = [{"ident": p["ident"], "nm": p["nm"], "kind": p["kind"], "label": p["label"]}
                                     for p in plan["points"]]
            if live:
                out["progress"] = progress(plan, live["lat"], live["lon"])
        return out


class Handler(BaseHTTPRequestHandler):
    state = None
    PAGES = {"/flight": "flight.html", "/route": "route.html", "/taxi": "route.html", "/bar": "bar.html",
             "/": "index.html"}
    TYPES = {".html": "text/html; charset=utf-8", ".svg": "image/svg+xml", ".js": "text/javascript", ".css": "text/css"}

    def log_message(self, *args):                   # keep X-Plane's log clean
        pass

    def send(self, code, body, ctype, encoding=""):
        self.send_response(code)
        if encoding:
            self.send_header("Content-Encoding", encoding)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path, query = urllib.parse.urlparse(self.path).path, urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if path == "/stand.json":
            icao, kind, airline = (re.sub(r"[^A-Z0-9]", "", query.get(k, [""])[0].upper())[:7] for k in ("icao", "type", "airline"))
            return self.send(200, json.dumps({"icao": icao, "stand": self.state.stand(icao, kind, airline)}).encode(), "application/json")
        if path == "/state.json":
            return self.send(200, json.dumps(self.state.snapshot()).encode(), "application/json")
        if path == "/map.json":
            return self.send_map(query)
        name = self.PAGES.get(path, path.lstrip("/"))
        if not re.fullmatch(r"[A-Za-z0-9_\-]+\.(html|svg|js|css)", name):
            return self.send(404, b"not found", "text/plain")
        try:
            with open(os.path.join(WEB, name), "rb") as f:
                body = f.read()
        except OSError:
            return self.send(404, b"not found", "text/plain")
        self.send(200, body, self.TYPES[os.path.splitext(name)[1]])

    def send_map(self, query):
        """The map of the /bar page; a fault here leaves the bars as they are."""
        try:
            with self.state.lock:
                live = self.state.live
            have, route = (query.get(k, [""])[0] for k in ("have", "route"))
            body = self.state.map.answer(live, have, route).encode()
        except Exception as exc:                    # noqa
            print("TarmacSync: web map:", repr(exc))
            return self.send(500, b'{"key":null}', "application/json")
        if len(body) > 2000 and "gzip" in (self.headers.get("Accept-Encoding") or ""):
            return self.send(200, gzip.compress(body, 5), "application/json", "gzip")
        self.send(200, body, "application/json")


# ---------------------------------------------------------------- settings (files, no X-Plane calls)
def _int(v, default, lo, hi):
    try:
        return max(lo, min(hi, int(float(v))))
    except (TypeError, ValueError, OverflowError):
        return default


def read_prefs(path, keys):
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                k, _, v = line.strip().partition(" ")
                if k in keys and v.strip() and k not in out:
                    out[k] = v.strip()
    except OSError:
        pass
    return out


def write_prefs(path, values):
    """Set these keys in a .prf file and keep every other line (an empty value removes the key)."""
    lines = []
    try:
        with open(path, encoding="utf-8") as f:
            lines = [ln.rstrip("\n") for ln in f if ln.strip().partition(" ")[0] not in values]
    except OSError:
        pass
    lines += ["%s %s" % (k, v) for k, v in values.items() if str(v).strip()]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, path)


# -- one SimBrief Pilot ID, also shared with TarmacPilot (only its simbrief_id line is read and written)
SB_LOOK_S = 0.5                     # the settings files are looked at this often, never every frame


def read_simbrief_id(path):
    """(readable, ID): digits, "" = cleared by the pilot (the key alone, with a line end), None = never given."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except FileNotFoundError:
        return True, None
    except OSError:
        return False, None
    for line in data.splitlines(True):
        parts = line.split(None, 1)
        if parts and parts[0] == b"simbrief_id":
            value = parts[1].strip() if len(parts) > 1 else b""
            if value.isdigit() or (not value and line.endswith((b"\n", b"\r"))):
                return True, value.decode()
    return True, None


def write_simbrief_id(path, value):
    """Set the ID line ("" = the key alone: cleared) and keep every other line byte for byte; the file is replaced as a
    whole.  False: not written (locked), nothing changed."""
    try:
        try:
            with open(path, "rb") as f:
                lines = f.read().splitlines(True)
        except FileNotFoundError:
            lines = []
        lines = [line for line in lines if line.split()[:1] != [b"simbrief_id"]]
        if lines and not lines[-1].endswith((b"\n", b"\r")):
            lines[-1] += b"\n"
        lines.append(("simbrief_id %s" % value).rstrip().encode() + b"\n")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "wb") as f:
            f.write(b"".join(lines))
        os.replace(path + ".tmp", path)
        return True
    except OSError:
        try:
            os.remove(path + ".tmp")                # of a write that failed
        except OSError:
            pass
        return False


LOOK_AGAIN_M = 500.0                # so far from the last look the airport is looked up again
STAY_M = 10000.0                    # still at the same airport, also on its farthest runway


def empty_selection(key: str | None = None) -> dict[str, Any]:
    return {"key": key, "dep": {}, "arr": {}, "remarks_done": False}


class SimTraffic:
    """The traffic in the simulator (LiveTraffic and others) and xPilot's connection, read on X-Plane's own thread with
    TarmacPilot's code (route/localtraffic.py).  Nothing is fetched here."""
    local_taxi_traffic = localtraffic.local_taxi_traffic
    livetraffic_taxi_traffic = localtraffic.livetraffic_taxi_traffic
    livetraffic_installed = localtraffic.livetraffic_installed
    vatsim_connected = localtraffic.vatsim_connected

    def __init__(self, root, refs):
        self.root, self.R = root, refs

    def log(self, text):
        print("TarmacSync: " + text)

    def note_runway_use(self, net, moving):         # TarmacSync takes its runways from SimBrief
        pass


# ---------------------------------------------------------------- the plugin
class PythonInterface:
    def __init__(self):
        self.Name, self.Sig, self.Desc = NAME, "tarmacxp.tarmacsync", "TarmacSync %s - SimBrief plan and live flight for OBS" % VERSION
        self.state = State()
        self.server = None
        self.root = ""
        self.refs = {}
        self.fetching = False
        self.last_fetch = 0.0
        self.flown = None                           # the plan that has been flown: its departure stand no longer counts
        self.on_stand = False
        self.was_at: dict[str, Any] | None = None  # the reading before this one, to see that the aircraft was moved
        self.moved_t: float | None = None           # moved, and not yet seen on the ground there
        self.menu = None
        self.label_dirty = False
        self.bar_win = None
        self.bar_taxi = None
        self.bar_shown = False
        self.bar_closed: set[str] = set()           # "sim_bar" / "flight_bar": closed with the x, never saved
        self.in_air = False
        self.lined_up = False                       # past the holding point before the take-off (standalone.lined_up)
        self.hold_end = (None, None)                # (our route's key, where its line ends: the holding position)
        self.bar_grab = None
        self.at: str | None = None                  # the airport the aircraft is at
        self.looked: tuple | None = None            # for what and where that was looked up
        self.no_runway: set[str] = set()            # heliports: never the airport of the taxi bar
        self.bar_geo_now = ""
        self.bar_screen: dict[str, tuple[int, ...]] = {}    # per bar the screen it was placed on
        self.bar_next = 0.0
        self.fbar_win, self.fbar_data, self.fbar_shown, self.fbar_grab = None, None, False, None
        self.fbar_hits = []                         # the signs in the flight bar
        self.bar_hits, self.pick, self.pick_was, self.pick_n = [], None, None, 0      # the list of other taxiways
        self.pick_win, self.pick_shown = None, False
        self.plane_hit = None                       # where the aircraft is on the taxi bar: a click opens the map
        self.map_options = (None, set())            # (route, the other taxiways its lists gave): named on the map
        self.map_win, self.map_line, self.maps = None, (None, None), {}      # maps: ICAO -> airmap.read(), "loading" or None
        self.map_shape: tuple[int, int] | None = None     # the bar at the start of a drag of the map
        self.web_map_next = 0.0
        self.read_failed = {}
        self.fbar_geo_now, self.fbar_next = "", 0.0
        self.cfg = {}
        self.sel = empty_selection()
        self.weather = {}                           # the map: ICAO -> (when asked, what its report says)
        self.weather_reading = set()                # ICAOs whose report is being looked up in X-Plane's files
        self.airports = {}                          # ICAO -> airport dict, "loading" or None (not in apt.dat)
        self.osm = {}                               # ICAO -> the taxiways of OpenStreetMap, None while there are none
        self.scenery = {}                           # ICAO -> the lines of the scenery (crosscheck.py), for when there are none
        self.behind = None                          # ... behind the last stand asked for: ((ICAO, stand), lines, found)
        self.go_lines = None                        # the list under GO: {"icao", "stand", "at": {text: (name, (lat, lon)[, way])}, "now": the chosen text}
        self.warmed = set()                         # arrival airports already prepared for later
        self.alone = standalone.Standalone()
        self.own = ownroute.Planner()               # our own route, the only one the bars show
        self.route_given = None                     # what route.json holds now (give_route)
        self.ground = groundline.GroundLine()       # the blue line on the ground, over that route
        self.lines = night.Wheel(self.ground)        # ... shown as a ball that rolls along it
        self.ground_start, self.ground_next, self.bot_seen, self.tug_seen = None, 0.0, None, None
        self.tnw_back = False                       # the choices of before a reload that had the line on the ground shown
        self.sim_traffic, self.set_wanted = None, False
        self.clock = standalone.Clock()
        self.enabled, self.on_ref = False, None
        self.set_win = None
        self.set_closing = False
        self.once = self.voice = None               # the spoken call-outs, made at the first one
        self.voice_err = False

    # -- files
    def prf_path(self, name):
        return os.path.join(self.root, "Output", "preferences", name)

    def load_cfg(self):
        own = read_prefs(self.prf_path("TarmacSync.prf"), OWN_KEYS)
        tp_on = own.get("tarmacpilot", "1") != "0" and os.path.isfile(TP_PLUGIN)
        wh = own.get("map_wh", "").split()          # the map as the pilot dragged it; none: as wide as the bar
        map_wh = (int(wh[0]), int(wh[1])) if len(wh) == 2 and all(v.isdecimal() and len(v) < 6 for v in wh) else None
        self.cfg = {"simbrief_id": own.get("simbrief_id", ""), "host": own.get("host", HOST), "port": own.get("port", ""),
                    "sim_bar": own.get("sim_bar", "1") != "0", "tarmacpilot": tp_on,
                    "bar_opacity": _int(own.get("bar_opacity"), BAR_OPACITY, 10, 100), "bar_geo": own.get("bar_geo", ""),
                    "bar_font": _int(own.get("bar_font"), BAR_FONT, BAR_FONT_MIN, BAR_FONT_MAX),
                    "flight_bar": own.get("flight_bar", "1") != "0",
                    "fbar_opacity": _int(own.get("fbar_opacity"), BAR_OPACITY, 10, 100), "fbar_geo": own.get("fbar_geo", ""),
                    "fbar_font": _int(own.get("fbar_font"), BAR_FONT, BAR_FONT_MIN, BAR_FONT_MAX),
                    "bar_min": own.get("bar_min", "0") == "1", "fbar_min": own.get("fbar_min", "0") == "1",
                    "map_open": False, "map_zoom": _int(own.get("map_zoom"), 0, 0, int(airmap.MAX_M)),
                    "map_wh": map_wh,
                    "ball_speed": own.get("ball_speed", "1") != "0",
                    "units": units.use(own.get("units")), "callouts": own.get("callouts", "1") != "0",
                    "real_traffic": own.get("real_traffic", "1") != "0",        # on, as in TarmacPilot
                    "vatsim_id": own.get("vatsim_id", ""), "ivao_id": own.get("ivao_id", ""),
                    "sections": settings_ui.read_sections(own.get("sections", ""))}
        ground = own.get("ground_line") or read_prefs(self.prf_path("TarmacPilot.prf"), ("ground_line",)).get("ground_line")
        self.cfg["ground_line"] = ground != "0"    # none of our own yet: as it was set in TarmacPilot
        for key, choices, default in (("ball_day", night.COLOURS, night.DAY_COLOUR),
                                      ("ball_night", night.COLOURS, night.NIGHT_COLOUR)):
            self.cfg[key] = own.get(key) if own.get(key) in choices else default
        self.cfg["ball_vision"] = own.get("ball_vision", "")
        for key, (default, lo, hi) in night.RANGES.items():
            try:
                value = type(default)(float(own.get(key)))
            except (TypeError, ValueError, OverflowError):
                value = default
            self.cfg[key] = value if lo <= value <= hi else default      # "not a number" too
        self.ball_look()
        self.sb_seen = read_simbrief_id(self.prf_path("TarmacSync.prf"))[1]
        self.sb_cleared, self.sb_pending = self.sb_seen == "", {}
        self.follow_simbrief_id()                   # TarmacPilot's ID, while none was ever given here

    def ball_look(self):
        """The ball on the ground takes the colours, size, brightness, glow and Speed dependent of the settings."""
        self.lines.look(*(self.cfg[key] for key in ("ball_day", "ball_night", "ball_size", "ball_bright", "ball_glow", "ball_speed")))

    def save_cfg(self, **values) -> bool:
        """True: written."""
        try:
            write_prefs(self.prf_path("TarmacSync.prf"), values)
            seen = self.__dict__.get("prf_seen")
            if seen:
                for key in self.BAR_SWITCHES:
                    if key in values:
                        seen[key] = str(values[key])
        except OSError as exc:
            print("TarmacSync: settings not saved:", exc)
            return False
        return True

    def tp_simbrief_id(self):
        if self.__dict__.get("sb_cleared"):         # cleared by the pilot: never filled in again from there
            return ""
        return read_prefs(self.prf_path("TarmacPilot.prf"), ("simbrief_id",)).get("simbrief_id", "")

    # -- one SimBrief ID for TarmacSync and TarmacPilot
    def tp_prf(self):
        """TarmacPilot.prf when the ID is shared: TarmacPilot is installed and its connection is on."""
        return self.prf_path("TarmacPilot.prf") if self.cfg.get("tarmacpilot") else None

    def put_simbrief_id(self, path, value):
        if not write_simbrief_id(path, value):
            self.sb_pending[path] = value           # locked: tried again

    def pilot_simbrief_id(self, value) -> bool:
        """The pilot typed or cleared it here: the last thing done wins, in both.  True: written in both."""
        self.cfg["simbrief_id"], self.sb_cleared, self.sb_pending = value, not value, {}
        own = self.prf_path("TarmacSync.prf")
        self.put_simbrief_id(own, value)
        self.sb_seen = read_simbrief_id(own)[1]
        other = self.tp_prf()
        if other and os.path.isfile(other):         # without its file it takes ours at its first start
            self.put_simbrief_id(other, value)
        written = not self.sb_pending
        self.simbrief_id_changed(value)
        return written

    def follow_simbrief_id(self):
        """What TarmacPilot wrote in our settings file, or its ID while we never had one.  Returns the new ID, else None."""
        path = self.prf_path("TarmacSync.prf")
        ok, value = read_simbrief_id(path)
        if not ok:
            return None
        if value is None:
            other = self.tp_prf()
            if not other or self.cfg.get("simbrief_id") or self.sb_cleared or path in self.sb_pending:
                return None
            value = read_simbrief_id(other)[1]
            if not value:
                return None
            self.put_simbrief_id(path, value)
        elif value == self.sb_seen:
            return None
        else:
            self.sb_pending = {}                    # the pilot did something in TarmacPilot after ours
        self.sb_seen = value
        if value and value == self.cfg.get("simbrief_id"):
            return None
        self.cfg["simbrief_id"], self.sb_cleared = value, not value
        return value

    def simbrief_id_changed(self, value):
        if not self.pilot_id().isdigit():
            self.load_newest_plan()                 # no ID any more: the plan goes too
        if value:
            self.start_fetch()

    def simbrief_id_tick(self):
        now = time.monotonic()
        if now < self.__dict__.get("sb_next", 0.0) or not self.root or not self.cfg:
            return
        self.sb_next = now + SB_LOOK_S
        try:
            value = self.follow_simbrief_id()
            for path, wanted in list(self.sb_pending.items()):
                if write_simbrief_id(path, wanted):
                    del self.sb_pending[path]
            if value is not None:                   # as if typed here
                self.simbrief_id_changed(value)
                self.bar_next = 0.0
        except Exception as exc:                    # noqa - never stops the flight loop
            print("TarmacSync: SimBrief ID not followed:", repr(exc))

    # -- real traffic for our own route (traffic.py)
    def network_ids(self):
        """Your VATSIM / IVAO pilot IDs; like the SimBrief ID, TarmacPilot's when none is typed here."""
        ids = {n: self.cfg.get(n + "_id", "") for n in ("vatsim", "ivao")}
        if self.cfg.get("tarmacpilot"):
            tp = read_prefs(self.prf_path("TarmacPilot.prf"), ("vatsim_id", "ivao_id"))
            ids = {n: v or tp.get(n + "_id", "") for n, v in ids.items()}
        return ids

    def traffic_env(self, frame, airborne=False):
        """What the planner's process needs for a look at the traffic.  frame: given when the simulator's traffic is wanted."""
        if not self.cfg.get("real_traffic", True):
            return {"on": False}
        if self.sim_traffic is None:
            self.sim_traffic = SimTraffic(self.root, self.refs)
        sim, local, connected, lt = self.sim_traffic, None, False, False
        try:
            connected = sim.vatsim_connected()
            lt = sim.livetraffic_installed()
            if frame is not None:
                local = sim.local_taxi_traffic(frame, airborne=airborne)
        except Exception as exc:                    # noqa - without the simulator's traffic the rest still works
            print("TarmacSync: traffic in the simulator not read:", repr(exc))
        return {"on": True, "ids": self.network_ids(), "xpilot": connected, "livetraffic": lt, "local": local}

    def traffic_text(self):
        """The grey words beside the switch: the source in use (TarmacPilot's trafficsource)."""
        if not self.cfg.get("real_traffic", True):
            return "off: airport data only"
        seen = self.own.seen
        if not seen:
            return "looked at when you are at an airport"
        label = trafficsource.label("auto", seen["source"], seen["pieces"], FLOW_FOLLOW_MIN_PIECES)[len("AUTO: "):]
        return "airport data only (no traffic)" if label == "MAP" else "in use: " + label.replace("MAP", "airport data")

    # -- the bar while there is no route
    def waiting_bar(self, live):
        """What the taxi bar says while there is nothing to show: it is always there on the ground when switched on."""
        flown = self.alone.airborne_seen
        side, mode = ("arr", "arrival") if flown else ("dep", "departure")
        icao = self.side_icao(side).strip().upper()
        apt = self.airport(icao) if icao else None
        choice = aptdata.saved_choice(apt if isinstance(apt, dict) else None, self.sel.get(side), mode)
        rwy, stand = choice.get("rwy"), choice.get("stand") if flown else None
        here = isinstance(apt, dict) and standalone.Standalone._at(apt, live["lat"], live["lon"])
        if here and not flown:
            found = aptdata.stands_here(apt, live["lat"], live["lon"], live.get("hdg") or 0.0)
            stand = self.own.stand or (found[0][1] if found else None)
        ask = None                                  # what a click on the line lists; None: it opens the settings
        if not icao:
            say = "Waiting for X-Plane..."          # the airport comes from X-Plane, a flight plan is not needed
        elif apt == "loading":
            say = "Reading %s..." % icao
        elif not isinstance(apt, dict):
            say = "%s is not in any apt.dat" % icao
        elif not here:
            # just started, X-Plane gives no place yet; else away from every airport.  Never "not at" that of the plan
            say = "Waiting for X-Plane..." if abs(live["lat"]) < 0.01 and abs(live["lon"]) < 0.01 else "No airport here"
        elif not (stand if flown else rwy):
            say = "Choose a stand" if flown else "Choose a runway"
            ask = STAND if flown else RUNWAY
        elif self.own.key in self.own.done:
            say = "At stand %s" % stand if flown else "At the holding point of RWY %s" % rwy
        elif self.own.failed:
            say = "No taxi route from here"
        else:
            say = "Planning the route..."
        bar = {"waiting": say, "icao": icao, "stand": stand or "", "kind": mode, "ask": ask,
               "rwy": rwy if here and not flown else ""}
        wrong = None if flown else self.stand_check(live)
        if wrong:
            bar["wrong_stand"] = wrong
        return bar

    def pilot_id(self):
        own = self.cfg.get("simbrief_id", "")
        return own or (self.tp_simbrief_id() if self.cfg.get("tarmacpilot") else "")

    def sel_path(self):
        return os.path.join(self.root, "Output", "TarmacSync", "selection.json")

    def load_sel(self) -> None:
        """The choices of before, kept when they were saved since X-Plane started: then only the scripts were reloaded."""
        try:
            with open(self.sel_path(), encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("dep"), dict) and isinstance(data.get("arr"), dict):
                self.sel = data
                if self.same_run(data.get("run")):
                    if data.get("tnw") is True:     # the line was there before the reload: back without waiting
                        self.tnw_back = data
                    self.load_driven()
                    return
        except (OSError, ValueError):
            pass
        self.new_flight()                           # also notes this run of X-Plane, for the next reload

    def driven_path(self):
        return os.path.join(self.root, "Output", "TarmacSync", "driven.json")

    def load_driven(self) -> None:
        """The stand and what was driven, of before a reload of the scripts; read once."""
        try:
            with open(self.driven_path(), encoding="utf-8") as f:
                data = json.load(f)
            os.remove(self.driven_path())
            if self.same_run(data.get("run")) and data.get("flight") == self.sel.get("key"):
                self.own.saved = ownroute.read_memo(data)
        except (OSError, ValueError, AttributeError):
            pass                                    # missing or damaged: as without it

    def save_driven(self) -> None:
        """Only when the plugin stops: nothing is written while taxiing."""
        try:
            data = self.own.memo()
            if data:
                os.makedirs(os.path.dirname(self.driven_path()), exist_ok=True)
                with open(self.driven_path(), "w", encoding="utf-8") as f:
                    json.dump(dict(data, run=self.run_mark(), flight=self.sel.get("key")), f)
        except Exception as exc:                    # noqa - the plugin must still stop
            print("TarmacSync: driven part not saved:", exc)

    def run_mark(self) -> dict[str, float]:
        """This run of X-Plane: its process and how long it has been up.  A reload of the Python scripts keeps both."""
        try:
            up = float(xp.getDataf(xp.findDataRef("sim/time/total_running_time_sec")))
        except Exception:                           # noqa - then by the process alone
            up = 0.0
        return {"pid": os.getpid(), "up_s": up}

    def same_run(self, mark: object) -> bool:
        """Saved since X-Plane started.  A process number can come back after a restart, but then the clock began again."""
        if not isinstance(mark, dict) or not isinstance(mark.get("up_s"), (int, float)):
            return False                            # no mark: a file of an older version, so of an old flight
        now = self.run_mark()
        return mark.get("pid") == now["pid"] and now["up_s"] >= mark["up_s"] - 1.0

    def new_flight(self) -> None:
        """A new flight starts clean, also with the same SimBrief plan; what the plan says is filled in again."""
        self.sel = empty_selection(self.sel.get("key"))
        self.alone = standalone.Standalone()
        self.at, self.looked = None, None
        self.own.reset()
        self.own.saved = None
        self.lines.clear_line()
        self.route_given, self.ground_start, self.bot_seen, self.tug_seen = None, None, None, None
        self.bar_closed.discard("sim_bar")          # a taxi bar closed with its x is back
        self.save_sel()                             # at once: TarmacPilot reads the file
        self.bar_next = 0.0                         # and the plan is filled in again in this pass of the loop

    def save_sel(self) -> bool:
        """True: written."""
        try:
            os.makedirs(os.path.dirname(self.sel_path()), exist_ok=True)
            self.sel["run"] = self.run_mark()
            tmp = self.sel_path() + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.sel, f)
            os.replace(tmp, self.sel_path())
        except OSError as exc:
            print("TarmacSync: choices not saved:", exc)
            return False
        return True

    def own_file(self):
        return os.path.join(self.root, "Output", "TarmacSync", "simbrief_latest.xml")

    def load_newest_plan(self):
        """The newest OFP: our own download, or any SimBrief XML in Output/FMS plans (TarmacPilot keeps one there).
        Only with SimBrief in use, so with a Pilot ID: without it an old plan on the disk never counts."""
        if not self.pilot_id().isdigit():
            with self.state.lock:
                self.state.plan = None
            self.label_dirty = True
            return False
        files = []
        if os.path.isfile(self.own_file()):
            files.append(self.own_file())
        folder = os.path.join(self.root, "Output", "FMS plans")
        try:
            files += [os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(".xml")]
        except OSError:
            pass
        files.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        for path in files[:8]:
            try:
                with open(path, "rb") as f:
                    plan = parse_ofp(f.read())
            except OSError:
                continue
            if plan:
                with self.state.lock:
                    self.state.plan = plan
                    self.state.status = "plan %s-%s" % (plan["origin"], plan["destination"])
                self.label_dirty = True             # the menu label is written in the flight loop (X-Plane calls only there)
                return True
        return False

    def fetch(self):
        """Download the latest SimBrief OFP (worker thread, no X-Plane calls). A broken download is tried once more."""
        pid = self.pilot_id()
        if not pid.isdigit():
            with self.state.lock:
                self.state.status = "no SimBrief Pilot ID: type it in Plugins > TarmacXP > TarmacSync"
            self.fetching = False
            return
        err = None
        for attempt in (1, 2):
            try:
                req = urllib.request.Request(SIMBRIEF_API % pid, headers={"User-Agent": "TarmacSync/" + VERSION})
                with urllib.request.urlopen(req, timeout=20) as r:
                    data = r.read()
                if parse_ofp(data):
                    os.makedirs(os.path.dirname(self.own_file()), exist_ok=True)
                    tmp = self.own_file() + ".tmp"
                    with open(tmp, "wb") as f:
                        f.write(data)
                    os.replace(tmp, self.own_file())
                    self.load_newest_plan()
                else:
                    m = re.search(rb"<status>(.*?)</status>", data, re.S)
                    with self.state.lock:
                        self.state.status = "SimBrief: %s" % (m.group(1).decode("utf-8", "ignore").strip() if m else "no plan")
                err = None
                break
            except Exception as exc:                # noqa - never stop X-Plane for a network problem
                err = exc
                if attempt == 1:
                    time.sleep(RETRY_S)
        if err is not None:
            with self.state.lock:
                self.state.status = "SimBrief download failed (%s); using the newest plan on disk" % err
        self.fetching = False

    def start_fetch(self):
        if not self.fetching:
            self.fetching, self.last_fetch = True, time.time()
            threading.Thread(target=self.fetch, name="TarmacSync-SimBrief", daemon=True).start()

    # -- airports and maps (apt.dat is read by the planner process: a thread here hardly gets time)
    def airport(self, icao, ask=True):
        """The airport, "loading" or None.  From the cache at once; else the planner process reads it (ask=False: not yet)."""
        icao = (icao or "").strip().upper()
        if not icao:
            return None
        if icao not in self.airports:
            data = aptdata.cached(self.root, icao) if self.root else None
            if data and not data.get("stale"):
                self.airports[icao] = data
                return data
            if data:                                # of an older version: what is still right at once, the rest follows
                self.airports[icao] = data
                self.read_in_worker("airport", icao, self.airports, lambda new: new, "stands and runways of " + icao)
                return data
            if not ask:
                return "loading"
            self.airports[icao] = "loading"
            self.read_in_worker("airport", icao, self.airports, lambda data: data, "stands and runways of " + icao)
        elif self.airports[icao] == "loading":
            self.own.poll()
        return self.airports.get(icao, "loading")

    def read_in_worker(self, do, icao, store, take, what):
        """store[icao] = the answer, when it comes.  A failed reading is tried once more."""
        began = time.monotonic()

        def got(message):
            if icao not in store:
                return
            if "error" in message:
                self.read_failed[do, icao] = self.read_failed.get((do, icao), 0) + 1
                print("TarmacSync: %s not read: %s" % (what, message["error"]))      # a broken apt.dat never stops X-Plane
                if self.read_failed[do, icao] < 2:
                    del store[icao]
                else:
                    store[icao] = None
                return
            store[icao] = take(message["answer"])
            self.bar_next = 0.0                     # on the bar at once
            print("TarmacSync: %s read in %.1f s" % (what, time.monotonic() - began))
        self.own.backend.send({"do": do, "root": self.root, "icao": icao}, got)

    def stop_worker(self):
        """The separate process ends; what it still had to read is asked again."""
        self.own.stop()
        for store in (self.airports, self.maps):
            for icao in [k for k, v in store.items() if v == "loading"]:
                del store[icao]

    def side_icao(self, side):
        plan = self.state.plan
        own = (self.sel.get(side) or {}).get("icao")
        return own or (plan and plan["origin" if side == "dep" else "destination"]) or ""

    def ready_airport(self, side, ask=True):
        a = self.airport(self.side_icao(side), ask)
        return a if isinstance(a, dict) else None

    # -- the airport the aircraft really is at
    def field_near(self, lat: float, lon: float, icao: str | None = None) -> tuple[str, float] | None:
        """(airport, metres) of the airport of X-Plane nearest to this place, or of the airport with this code."""
        ref = xp.findNavAid(None, icao, lat, lon, None, xp.Nav_Airport)
        if ref == xp.NAV_NOT_FOUND:
            return None
        info = xp.getNavAidInfo(ref)
        if icao and info.navAidID != icao:              # X-Plane also finds a code that only holds these letters
            return None
        return info.navAidID.strip().upper(), aptdata.distance_m(lat, lon, info.latitude, info.longitude)

    def at_planned(self, planned: str, live: dict) -> bool | None:
        """Two airports can be a few kilometres apart: at that of the plan when it is the nearest, or when the aircraft is on one of
        its stands or runways.  None: that airport is still being read."""
        lat, lon = live["lat"], live["lon"]
        nearest = self.field_near(lat, lon)
        if not nearest or nearest[0] == planned or nearest[0] in self.no_runway:
            return True
        apt = self.airport(planned)
        if apt == "loading":
            return None
        return isinstance(apt, dict) and bool(aptdata.stands_here(apt, lat, lon, live.get("hdg") or 0.0) or choices.on_runway(apt, lat, lon))

    def field_with_runway(self, lat: float, lon: float) -> tuple[str, float] | None:
        """The nearest airport that is not a heliport: only looked for when the nearest one of all had no runway."""
        best = None
        for ref in range(xp.findFirstNavAidOfType(xp.Nav_Airport), xp.findLastNavAidOfType(xp.Nav_Airport) + 1):
            info = xp.getNavAidInfo(ref)
            if abs(info.latitude - lat) > 0.1 or info.navAidID in self.no_runway:
                continue
            away = aptdata.distance_m(lat, lon, info.latitude, info.longitude)
            if best is None or away < best[1]:
                best = (info.navAidID.strip().upper(), away)
        return best

    def follow_place(self, live: dict | None) -> None:
        """The airport loaded in X-Plane comes before that of the flight plan: the bar and the map are always of the airport
        the aircraft is at.  Back at the airport of the plan, the plan counts again."""
        if not live or not live.get("on_ground"):
            return
        side = "arr" if self.alone.airborne_seen else "dep"
        lat, lon, current = live["lat"], live["lon"], self.side_icao(side).strip().upper()
        if current and current not in self.no_runway:
            apt = self.airports.get(current)
            if self.at == current and apt != "loading" and current in self.airports and not (apt or {}).get("runways"):
                self.no_runway.add(current)             # a heliport: the next one
                self.looked = None
        look = (side, self.sel.get("key"), current)
        if self.looked and self.looked[0] == look and aptdata.distance_m(lat, lon, *self.looked[1]) < LOOK_AGAIN_M:
            return
        self.looked = (look, (lat, lon))
        plan = self.state.plan
        planned = str((plan or {}).get("origin" if side == "dep" else "destination") or "").strip().upper()
        try:
            for icao in dict.fromkeys((self.at, planned)):      # a big airport: still there on its farthest runway
                found = self.field_near(lat, lon, icao) if icao and icao not in self.no_runway else None
                if found and found[1] <= (STAY_M if icao == self.at else standalone.NEAR_FIELD_M):
                    here = icao == self.at or self.at_planned(icao, live)
                    if here is None:
                        self.looked = None                  # looked at again when it has been read
                        return
                    if here:
                        break
            else:
                found = self.field_near(lat, lon)
                if found and found[0] in self.no_runway:
                    found = self.field_with_runway(lat, lon)
        except Exception as exc:                        # noqa - no list of airports: the plan, as before
            print("TarmacSync: the airport here is not known:", repr(exc))
            return
        if not found or found[1] > (STAY_M if found[0] == self.at else standalone.NEAR_FIELD_M):
            return
        self.at = found[0]
        if self.at == current:
            return
        self.sel[side] = {} if self.at == planned else {"icao": self.at}
        if self.at == planned:                          # its gate and runway of the plan are filled in again
            self.sel["remarks_done"] = False
        self.sel["rwy_filled"] = [s for s in self.sel.get("rwy_filled") or () if s != side]
        self.alone.reset()
        self.alone.done.clear()
        self.own.reset()
        self.save_sel()
        self.looked = ((side, self.sel.get("key"), self.at), (lat, lon))
        print("TarmacSync: you are at %s%s" % (self.at, "" if self.at == planned or not planned else ", not at %s of the flight plan" % planned))

    def adopt_plan(self) -> None:
        """A new flight plan: new choices."""
        plan = self.state.plan
        key = plan.get("generated") or "%s-%s" % (plan["origin"], plan["destination"]) if plan else None
        if key and self.sel.get("key") != key:
            self.sel = empty_selection(key)
            self.alone = standalone.Standalone()
            self.at, self.looked = None, None
            self.own.reset()
            self.own.saved = None
            self.save_sel()
        elif not plan and self.sel.get("key") and not self.pilot_id().isdigit():     # what an old plan had chosen goes with it
            self.sel = empty_selection()
            self.at, self.looked = None, None
            self.own.reset()
            self.own.saved = None
            self.save_sel()

    def follow_plan(self):
        """The gates from the dispatcher remarks are filled in once the airports are read."""
        self.adopt_plan()
        plan = self.state.plan
        key = self.sel.get("key")
        if plan and not self.sel.get("remarks_done"):
            dep, arr = self.airport(self.side_icao("dep")), self.airport(self.side_icao("arr"), False)
            if dep == "loading" or arr == "loading":    # the arrival is read after the departure (prefetch)
                gate = aptdata.match_stand(dep if isinstance(dep, dict) else None, plan.get("dep_gate"))
                if gate and not self.sel["dep"].get("gate"):
                    self.sel["dep"]["gate"] = gate
                    self.save_sel()
                self.fill_runways()                     # the departure's runway does not wait for the arrival
                return
            gate = aptdata.match_stand(dep if isinstance(dep, dict) else None, plan.get("dep_gate"))
            stand = aptdata.match_stand(arr if isinstance(arr, dict) else None, plan.get("arr_gate"))
            if gate and not self.sel["dep"].get("gate"):
                self.sel["dep"]["gate"] = gate
            if stand and not self.sel["arr"].get("stand"):
                self.sel["arr"]["stand"] = stand
            elif not stand and not self.sel["arr"].get("stand") and (plan.get("arr_picked") or not plan.get("arr_gate")):
                self.sel["arr"]["stand"] = aptdata.pick_stand(arr if isinstance(arr, dict) else None, plan.get("aircraft"),
                                                              plan.get("airline"), key) or ""      # no real gate known
            self.sel["remarks_done"] = True
            self.save_sel()
        self.fill_runways()

    def fill_runways(self):
        """The runways of the SimBrief plan, once, where the pilot chose none (also for choices saved before 1.2.12)."""
        plan, done = self.state.plan, self.sel.setdefault("rwy_filled", [])
        if not plan:
            return
        for side, airport_key, field in (("dep", "origin", "dep_rwy"), ("arr", "destination", "arr_rwy")):
            if side in done or self.side_icao(side) != plan[airport_key] or (side == "arr" and not self.sel.get("remarks_done")):
                continue
            apt = self.airport(plan[airport_key], side == "dep")
            if apt == "loading":
                continue
            want = (plan.get(field) or "").lstrip("0")
            name = next((r["name"] for r in (apt or {}).get("runways") or () if want and r["name"].lstrip("0") == want), None)
            if name and not self.sel[side].get("rwy"):
                self.sel[side]["rwy"] = name
            done.append(side)
            self.save_sel()

    def forget_now(self) -> None:
        """The runway in use is looked up again (X-Plane started, or put at an airport); a runway the pilot chose stays."""
        side = self.sel["dep"]
        if side.pop("rwy_now", None):
            side.pop("rwy", None)
            side.pop("hp", None)

    def wind_now(self, icao: str) -> str | None:
        """The wind of the real weather report, else the wind X-Plane has at the aircraft."""
        self.map_weather(icao)
        report = self.weather.get(icao, (0.0, {}))[1].get("wind")
        if report:
            return report
        try:
            knots = round(xp.getDataf(self.refs["wind_ms"]) * 3600 / NM)
            return "%03d/%02d" % (round(xp.getDataf(self.refs["wind_from"])) % 360, knots) if knots else "CALM"
        except Exception:                           # noqa - not in this X-Plane: no wind
            return None

    def follow_now(self, live: dict | None) -> None:
        """No runway in the plan for this airport, or no plan: the runway in use now, from real traffic, else VATSIM or IVAO, else
        the wind.  Landed at another airport than planned: a stand that fits.  What the pilot chose is never changed."""
        if not live or not live.get("on_ground"):
            return
        if self.alone.airborne_seen:
            side = self.sel["arr"]
            apt = self.ready_airport("arr") if side.get("icao") and not side.get("stand") else None
            if apt:
                plan = self.state.plan or {}
                side["stand"] = aptdata.pick_stand(apt, self.state.aircraft or plan.get("aircraft"), plan.get("airline"), side["icao"]) or ""
                self.save_sel()
            return
        side = self.sel["dep"]
        sure = int(side.get("rwy_now") or 0)
        if (side.get("rwy") and not sure) or sure >= 3 or float(live.get("gs_kt") or 0) >= 1 or self.own.pushed:
            return
        apt, icao = self.ready_airport("dep"), self.side_icao("dep").strip().upper()
        if not apt:
            return
        seen = self.own.seen if self.own.seen and self.own.seen["icao"] == icao else {}
        found = choices.runway_in_use(apt, self.wind_now(icao), seen.get("takeoffs") or {},
                                      seen.get("online") or [], (live["lat"], live["lon"]))
        if found and found[1] > sure:
            if found[0] != side.get("rwy"):
                side.pop("hp", None)
                print("TarmacSync: runway in use at %s now: %s (%s)" % (icao, found[0], ("wind", "VATSIM or IVAO", "real take-offs")[found[1] - 1]))
            side.update(rwy=found[0], rwy_now=found[1])
            self.save_sel()

    def stand_check(self, live):
        """(stand, planned stand) while the aircraft is parked on another stand than the SimBrief plan says, else None."""
        plan, self.on_stand = self.state.plan, False
        if not plan or not live:
            return None
        key = plan.get("generated") or "%s-%s" % (plan["origin"], plan["destination"])
        if not live.get("on_ground"):
            self.flown = key
        if self.flown == key or not live.get("on_ground") or float(live.get("gs_kt") or 0) >= 1:
            return None
        apt = self.airport(plan["origin"])
        if not isinstance(apt, dict):
            return None
        self.on_stand = bool(aptdata.stands_here(apt, live["lat"], live["lon"], live["hdg"]))
        dep = self.sel.get("dep") or {}
        if dep.get("gate_chosen"):                  # the pilot chose the gate in the bar
            return aptdata.wrong_stand(apt, dep.get("gate"), live["lat"], live["lon"], live["hdg"])
        return None if plan.get("dep_picked") else aptdata.wrong_stand(apt, plan.get("dep_gate"), live["lat"], live["lon"], live["hdg"])

    # -- the taxi route the bars show
    def read_gear(self):
        """Wheelbase and nose wheel of this aircraft (for our own route line)."""
        try:
            z = [0.0] * 10
            xp.getDatavf(self.refs["gear"], z, 0, 10)
            found = gearlayout.gear_geometry(z)
        except Exception:                           # noqa - then the usual sizes
            found = None
        self.own.wheelbase, self.own.nose_off = found or (ownroute.DEFAULT_WHEELBASE, ownroute.DEFAULT_NOSE_OFFSET)
        try:
            steer = xp.getDataf(self.refs["steerdeg"])
        except Exception:                           # noqa - then the usual angle
            steer = 0.0
        self.own.steer_max = steer if steer > 5.0 else ownroute.STEER_MAX_DEG

    def prefetch(self):
        """When the departure is ready and the planner has nothing to do: the arrival airport with its network and map
        (kept for later), and once the index of the big apt.dat."""
        if self.own.busy() or self.airports.get(self.side_icao("dep").strip().upper()) == "loading":
            return
        arr = self.side_icao("arr").strip().upper()
        if arr and arr not in self.warmed:
            self.warmed.add(arr)
            if self.airport(arr) != "loading":
                self.own.backend.send({"do": "warm", "root": self.root, "icao": arr}, lambda message: None)
            else:
                self.warmed.discard(arr)            # its stands first; the rest the next time round
        elif arr and self.airports.get(arr) != "loading" and "index" not in self.warmed:
            self.warmed.add("index")
            self.own.backend.send({"do": "index", "root": self.root, "icao": ""}, lambda message: None)

    def route_path(self):
        return os.path.join(self.root, ROUTE_FILE)

    def give_route(self):
        """Our route for others: written only when it changes; its time of change says once a second that we are here."""
        try:                                        # nothing leaves the flight loop; what failed is tried again
            data = self.own.handover()
            path = self.route_path()
            if data is None:                        # a plan is being made: the last route stays. At the start there
                data = {} if self.route_given is None else self.route_given     # is none: an earlier run's is emptied
            if data == self.route_given and os.path.exists(path):
                os.utime(path)
                return
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, path)
            self.route_given = data
        except Exception as exc:                    # noqa
            if not getattr(self, "route_err_logged", False):
                self.route_err_logged = True
                print("TarmacSync: route not saved:", exc)

    def take_route_back(self):
        self.route_given = None
        try:
            os.remove(self.route_path())
        except OSError:
            pass

    def own_route(self, live):
        """Today's simple bar, or our own planned route when there is one."""
        dep = self.ready_airport("dep")
        arr = self.ready_airport("arr", bool(live and not live.get("on_ground")) or self.alone.airborne_seen)
        simple = self.alone.update(live, self.sel, dep, arr)     # also notes that we have flown
        self.own.root = self.root
        self.own.osm_lines = self.osm
        for apt in (dep, arr):                       # for the crosscheck of the route (crosscheck.py)
            if isinstance(apt, dict) and apt.get("stands") and apt.get("icao") and apt["icao"] not in self.osm:
                osm.load_in_background(self.root, apt, self.osm, lambda text: print("TarmacSync: " + text))
        t = self.own.update(live, {"dep": self.sel.get("dep"), "arr": self.sel.get("arr")}, dep, arr, self.alone.airborne_seen)
        self.prefetch()
        if t == ownroute.HIDE:
            return None
        if not t and simple and simple["kind"] == "departure" and dep and live:    # parked: the stand it is on
            here = aptdata.stands_here(dep, live["lat"], live["lon"], live.get("hdg") or 0.0)
            if here:
                simple["start"] = {"label": here[0][1], "sub": "STAND"}
        self.line_choices(t, live, dep)
        return t or simple

    def line_choices(self, t, live, apt):
        """Parked for departure: t["lines"] = the rows of the lines behind the stand, from L to R, when there are two or
        more; with one line its two directions.  A line chosen for another stand is forgotten."""
        self.go_lines = None
        side, here = self.sel.get("dep") or {}, self.own.stand
        chosen = side.get("line")
        if chosen and apt and here and (chosen["icao"], chosen["stand"]) != (apt.get("icao"), here):
            del side["line"]
            self.save_sel()
        if not apt or not live or self.alone.airborne_seen or self.own.pushed or self.own.push.busy:
            return
        if apt.get("icao") not in self.osm:
            osm.load_in_background(self.root, apt, self.osm, lambda text: print("TarmacSync: " + text))
        if not t or t.get("kind") != "departure":
            return
        on = {name for _d, name in aptdata.stands_here(apt, live["lat"], live["lon"], live.get("hdg") or 0.0)}
        stand = next((s for s in apt.get("stands") or () if s["name"] == here and here in on and s.get("kind") != "tie_down"), None)
        if not stand:
            return
        at_stand = (stand["lat"], stand["lon"], stand["hdg"])
        lines = self.osm.get(apt.get("icao"))
        if lines:
            found = ownroute.lines_behind(lines, at_stand)
        else:
            lines, found = self.scenery_behind(apt, at_stand)
        heads = self.own.heads([at for _name, _d, at in found]) if len(found) > 1 else None
        rows = ownroute.line_rows(found, heads, stand["hdg"]) if heads else []
        chosen = side.get("line") or {}
        if len(found) == 1 and (self.own.plan or "way" in chosen):     # also without a route: the other direction stays open
            rows = ownroute.way_rows(lines, found[0][0], found[0][2])
        if rows:
            now = next((text for text, name, at, *way in rows
                        if name == chosen.get("name") and aptdata.distance_m(*at, *chosen["at"]) <= ownroute.OWN_GAP_M
                        and (not way or "way" in chosen and abs((way[0] - chosen["way"] + 180.0) % 360.0 - 180.0) < 90.0)), "")
            self.go_lines = {"icao": apt["icao"], "stand": here, "at": {row[0]: row[1:] for row in rows}, "now": now}
            t["lines"] = [row[0] for row in rows]

    def scenery_behind(self, apt, stand):
        """(lines, found) without OpenStreetMap: from the scenery, read once in the background; once per stand."""
        icao = apt.get("icao")
        if icao not in self.scenery:
            crosscheck.load_in_background(self.root, apt, self.scenery, lambda text: print("TarmacSync: " + text))
        sources = self.scenery.get(icao)
        if sources is None:
            return [], []
        key = (icao, stand, len(sources))           # the planner's lines come in later
        if not self.behind or self.behind[0] != key:
            self.behind = (key, *crosscheck.behind(sources, stand))
        return self.behind[1:]

    def taxi_now(self, live, local_s):
        tp = read_taxi(self.root) if self.cfg.get("tarmacpilot") else None
        t = self.own_route(live)                    # always our own route
        if tp and "clearance" in tp:                # TarmacPilot's clearance on it
            if t and t.get("total_m"):
                t["clearance"] = tp["clearance"]
                if tp.get("clearance_rwy"):
                    t["clearance_rwy"] = tp["clearance_rwy"]
            elif tp["clearance"] in ("needed", "given"):
                t = bare_bar(tp)
        wrong = self.stand_check(live)
        if not t or not t.get("total_m"):
            return None
        if t.get("bare"):
            return t
        if wrong and t.get("kind") == "departure":
            t["wrong_stand"] = wrong
        t["choose"] = True                          # the sign at the end of our route can be changed
        dot = read_dot(self.root) if self.cfg.get("tarmacpilot") else None
        if dot is not None and t.get("kind") == "departure":     # metres along the bar; a shorter route: at its start
            t["engine_dot_m"] = max(0.0, float(t["total_m"]) - dot)
        left = max(0.0, float(t["total_m"]) - float(t.get("progress_m") or 0.0))
        key = (t.get("kind"), t.get("icao"), (t.get("end") or {}).get("label"))
        t["times"] = self.clock.times(key, left, float(live.get("gs_kt") or 0) if live else 0.0, local_s)
        return t

    def route_marks(self, t, tp):
        """The added keys of the route file: t["xrwy"] = [[runway, metres along the bar]] of the crossed runways and
        t["hard"] = [metres along the bar] of the hard holding points that lie on the line of this bar;
        t["hard_map"] = the same points for the map."""
        if str(tp.get("icao") or "") != str(t.get("icao") or ""):
            return
        try:
            crossings, hard = tp.get("crossings") or [], tp.get("hard") or []
            if hard:
                t["hard_map"] = [(*h["at"], *h["to"]) for h in hard]
            line = self.map_route(t) if crossings or hard else None
            if not line or not line.get("lines"):
                return
            flat = airmap.projection(line["lines"][0][0])
            pts = [flat(*p) for part in line["lines"] for p in part]
            total = ownroute.length_of(pts)

            def on_bar(at):                         # metres along the bar, None when not on our line
                off, along = ownroute.nearest_on(pts, flat(*at))
                return round(along / total * float(t["total_m"]), 1) if off <= MARK_ON_LINE_M and total > 0 else None

            found = [[str(c["rwy"]), m] for c in crossings for m in [on_bar(c["at"])] if m is not None]
            if found:
                t["xrwy"] = found
            stripes = [m for h in hard for m in [on_bar(h["at"])] if m is not None]
            if stripes:
                t["hard"] = stripes
        except (KeyError, TypeError, ValueError):
            pass

    # -- the blue line on the ground
    def ground_points(self, live, nose):
        """The route line to draw now [[lat, lon]], or None.  A departure waits for the pushback."""
        route = self.route_given or {}
        if not self.cfg.get("ground_line", True) or not live or not live.get("on_ground") or not route.get("line"):
            return None
        if route.get("kind") == "arrival":
            return None if self.own.key in self.own.done else route["line"]          # parked on the stand: over
        return None if self.line_waits_for_pushback(live, nose) else route["line"]

    def line_waits_for_pushback(self, live, nose):
        """The departure line planned at the gate is drawn only when the pushback is over: drawn at the gate it starts
        behind the aircraft.  Standing with the engines off, nothing is drawn, unless TarmacPilot's TaxiBot is on (it
        drives with the engines off).  Leaving the gate forwards shows it as soon as the aircraft is off the stand."""
        tp = read_taxi(self.root)
        now = time.monotonic()
        if tp and tp.get("taxibot") in ("ready", "on"):
            self.bot_seen = now
        if tp and tp.get("taxibot") == "on":        # the tug pulls
            self.tug_seen = now
        if self.bot_seen is not None and now - self.bot_seen <= TAXI_FRESH_S:    # TarmacPilot writes a stale file in between
            self.tnw_back = False                                               # from here on as always
            return False
        engines = self.engines_running()
        if self.tnw_back is self.sel:               # not for a new flight or plan: those have new choices
            if not engines and not self.own.push.busy:
                return False
            self.tnw_back = False
        if engines is False and float(live.get("gs_kt") or 0.0) < 1.0:
            return True
        if self.own.push.busy:
            return True
        plan = self.own.plan
        if plan and plan.get("given") is self.route_given:      # where this line was planned
            self.ground_start = plan
        start = self.ground_start
        if not start or not start.get("from_push") or self.own.pushed:
            return False
        net = start["net"]
        apt = self.ready_airport("dep", False)
        stands = [(*net.proj(s["lat"], s["lon"]), s["hdg"]) for s in (apt or {}).get("stands") or () if s.get("kind") != "tie_down"]
        if pushback.at_gate(*net.proj(*nose), float(live.get("hdg") or 0.0), stands):
            return True
        if engines:
            return False
        x, y = net.proj(live["lat"], live["lon"])
        return math.hypot(x - start["origin"][0], y - start["origin"][1]) < 10.0

    def engines_running(self):
        """True / False, None when X-Plane does not say."""
        try:
            n = max(1, min(8, xp.getDatai(self.refs["neng"])))
            run = [0] * 16
            xp.getDatavi(self.refs["running"], run, 0, 16)
            return sum(run[:n]) > 0
        except Exception:                           # noqa
            return None

    def ground_tick(self, live):
        now = time.monotonic()
        if live.get("on_ground") and now < self.ground_next:       # in the air: gone at once
            return
        self.ground_next = now + GROUND_S
        try:
            h = math.radians(float(live.get("hdg") or 0.0))
            north, east = self.own.nose_off * math.cos(h), self.own.nose_off * math.sin(h)
            nose = (live["lat"] + north / groundline.M_PER_DEG,
                    live["lon"] + east / (groundline.M_PER_DEG * math.cos(math.radians(live["lat"]))))
            self.ground.root = self.root
            points = self.ground_points(live, nose)
            route = self.route_given or {}
            if route.get("line") and route.get("kind") != "arrival":   # no route yet after a reload: nothing to note
                if bool(self.sel.get("tnw")) != bool(points):
                    self.sel["tnw"] = bool(points)
                    self.save_sel()
            self.lines.tug = self.tug_seen is not None and now - self.tug_seen <= TAXI_FRESH_S
            self.lines.line_tick(points, nose, self.cfg.get("ball_dist", night.RANGES["ball_dist"][0]))
        except Exception as exc:                    # noqa - the bars go on without the line
            if not getattr(self, "ground_err_logged", False):
                self.ground_err_logged = True
                print("TarmacSync: line on the ground:", repr(exc))
            self.lines.clear_line()

    # -- X-Plane
    def XPluginStart(self):
        self.root = xp.getSystemPath()
        self.state.root = self.root
        self.load_cfg()
        self.load_sel()
        for key, name in (("lat", "sim/flightmodel/position/latitude"), ("lon", "sim/flightmodel/position/longitude"),
                          ("elev", "sim/flightmodel/position/elevation"), ("gs", "sim/flightmodel/position/groundspeed"),
                          ("hdg", "sim/flightmodel/position/true_psi"), ("mag", "sim/flightmodel/position/mag_psi"), ("ias", "sim/flightmodel/position/indicated_airspeed"),
                          ("vs", "sim/flightmodel/position/vh_ind_fpm"), ("gnd", "sim/flightmodel/failures/onground_any"),
                          ("local", "sim/time/local_time_sec"), ("paused", "sim/time/paused"), ("acf", "sim/aircraft/view/acf_ICAO"),
                          ("track", "sim/flightmodel/position/hpath"), ("wind_from", "sim/weather/aircraft/wind_now_direction_degt"),
                          ("wind_ms", "sim/weather/aircraft/wind_now_speed_msc"), ("gear", "sim/aircraft/parts/acf_gear_znodef"),
                          ("steerdeg", "sim/aircraft/gear/acf_nw_steerdeg1"),
                          ("replay", "sim/time/is_in_replay"),
                          ("running", "sim/flightmodel/engine/ENGN_running"), ("neng", "sim/aircraft/engine/acf_num_engines")):
            self.refs[key] = xp.findDataRef(name)
        self.own.traffic_env = self.traffic_env
        self.on_ref = xp.registerDataAccessor(BAR_ON_REF, dataType=xp.Type_Int, writable=0, readInt=self.read_bar_on)
        self.cmd = xp.createCommand("tarmacsync/fetch", "TarmacSync: fetch SimBrief flight plan")
        xp.registerCommandHandler(self.cmd, self.cmd_cb, 1, None)
        self.cmd_set = xp.createCommand("tarmacsync/settings", "TarmacSync: settings window")
        xp.registerCommandHandler(self.cmd_set, self.cmd_cb, 1, None)
        self.menu = xpmenu.Entry(xp, NAME, self.cmd_set, lambda text: print("TarmacSync: " + text))
        self.menu.join()                            # Plugins > TarmacXP > TarmacSync: opens the settings window
        return self.Name, self.Sig, self.Desc

    def bar_wanted(self):
        """The taxi bar is switched on and not closed with its x."""
        return bool(self.cfg.get("sim_bar", True)) and "sim_bar" not in self.bar_closed

    def fbar_wanted(self):
        return bool(self.cfg.get("flight_bar", False)) and "flight_bar" not in self.bar_closed

    def read_bar_on(self, refCon):
        """tarmacsync/taxi_bar_on: 1 while we run with the taxi bar switched on and not closed, also
        minimised and in the air.  0 when TarmacPilot
        is switched off under Connections: our bar ignores it then, so it keeps its wayfinder (CLEARANCE)."""
        return 1 if self.enabled and self.bar_wanted() and self.cfg.get("tarmacpilot") else 0

    def bar_geo_default(self):
        """First start: half the screen wide, in the middle at the bottom."""
        return bar_geo_default(xp.getScreenBoundsGlobal())

    # -- both bars: p = "bar" (taxi bar) or "fbar" (flight bar), the first part of their names and settings
    def bar_geo_full(self, p):
        """The size and place the pilot gave the bar, as long as it is still on the screen; else the default."""
        return bar_geo_parse(self.cfg.get(p + "_geo"), xp.getScreenBoundsGlobal()) or getattr(self, p + "_geo_default")()

    def bar_geo_show(self, p):
        """Where the window goes: the bar, or the small square when it is minimised."""
        geo = self.bar_geo_full(p)
        return bar_tile_geo(geo, xp.getScreenBoundsGlobal()) if self.cfg.get(p + "_min") else geo

    def bar_place(self, p):
        geo = self.bar_geo_show(p)
        xp.setWindowGeometry(getattr(self, p + "_win").windowID, *geo)
        self.bar_placed(p, geo)

    def bar_placed(self, p: str, geo: tuple[int, int, int, int]) -> None:
        """Note where the bar was put and how big the screen was then."""
        setattr(self, p + "_geo_now", "%d %d %d %d" % tuple(geo))
        self.bar_screen[p] = tuple(xp.getScreenBoundsGlobal())

    def bar_remember(self, p):
        """Once a second: a new size or place is saved, so the next flight starts with it. Of a minimised bar only the
        place is new: the size of the square never replaces the size of the bar. Another screen size (X-Plane still loading,
        window or full screen): the bar is put in its place again; where X-Plane moved it is not the pilot's choice."""
        if getattr(self, p + "_grab") is None and self.bar_screen.get(p) not in (None, tuple(xp.getScreenBoundsGlobal())):
            self.bar_place(p)
            return
        try:
            geo = tuple(xp.getWindowGeometry(getattr(self, p + "_win").windowID))
        except Exception:                           # noqa
            return
        now = "%d %d %d %d" % geo
        if now == getattr(self, p + "_geo_now") or getattr(self, p + "_grab") is not None:
            return
        setattr(self, p + "_geo_now", now)
        if self.cfg.get(p + "_min"):
            l, t, r, b = self.bar_geo_full(p)
            geo = (geo[0], geo[1], geo[0] + r - l, geo[1] - (t - b))
        self.bar_geo_save(p, geo)

    def bar_geo_save(self, p, geo):
        self.cfg[p + "_geo"] = "%d %d %d %d" % tuple(geo)
        self.save_cfg(**{p + "_geo": self.cfg[p + "_geo"]})

    def bar_minimise(self, p, on):
        self.bar_remember(p)                        # a move or resize of less than a second ago counts too
        if not on:
            self.bar_geo_save(p, bar_on_screen(self.bar_geo_full(p), xp.getScreenBoundsGlobal()))
        self.cfg[p + "_min"] = on
        self.save_cfg(**{p + "_min": "1" if on else "0"})
        if p == "bar" and self.cfg.get("map_open"):         # the icon opens only the bar; the map opens with a click on the aircraft
            self.cfg["map_open"] = False
        self.bar_place(p)

    def bar_controls_draw(self, p):
        """The mouse, after the bar itself is drawn. The x only switches the setting: the loop hides the window
        (never do that inside its own draw callback)."""
        win, tile = getattr(self, p + "_win"), bool(self.cfg.get(p + "_min"))
        grab, action = bar_mouse(win, win.windowID, getattr(self, p + "_grab"), tile,
                                 [self.plane_hit] * bool(self.plane_hit) + self.bar_hits if p == "bar" else self.fbar_hits)
        win.clicked = False                         # this press has been seen
        setattr(self, p + "_grab", grab)
        if grab is None and (not isinstance(action, int) or action in (PLANE, CLEARANCE, SETTINGS)):
            self.pick_was = None                    # no click on a sign: the next one always opens its list
        if grab is not None:
            self.pick_press()                       # any click on the bar closes the list
            if p == "bar" and self.map_win is not None and not tile:      # the map hangs on the bar while it is dragged or resized
                self.map_win.place(self.map_geo())
        if action == PLANE:
            self.map_toggle()
            return
        if action == CLEARANCE:
            self.give_clearance()
            return
        if action == SETTINGS:
            self.set_wanted = True                  # the loop opens the window, never inside a draw callback
            return
        if action in CHOICE:
            self.choice_open(action, p)
            return
        if isinstance(action, int):
            self.pick_open(action)
            return
        if grab is None:
            self.pick_was = None
        if action == "close":
            self.bar_remember(p)
            self.bar_closed.add("sim_bar" if p == "bar" else "flight_bar")   # the setting stays on
            self.bar_next = self.fbar_next = 0.0                                 # hidden in the next pass of the loop
        elif action:
            self.bar_minimise(p, action == "min")

    def give_clearance(self):
        """The pilot clicked CLEARANCE: TarmacPilot's own command, nothing else."""
        cmd = xp.findCommand(CLEARANCE_CMD)
        if cmd:
            xp.commandOnce(cmd)

    def bar_make(self):
        geo = self.bar_geo_show("bar")
        self.bar_win = barcanvas.Window(xp, geo, self.bar_draw, "taxi bar")
        self.bar_placed("bar", geo)

    # -- flight bar (the sibling of the taxi bar: progress origin > destination; own settings, own place)
    def fbar_geo_default(self):
        """First start: the same place as the taxi bar, which it takes turns with."""
        return bar_geo_default(xp.getScreenBoundsGlobal())

    def fbar_make(self):
        geo = self.bar_geo_show("fbar")
        self.fbar_win = barcanvas.Window(xp, geo, self.fbar_draw, "flight bar")
        self.bar_placed("fbar", geo)

    def bar_under(self, win, geo, hits):
        """What the mouse lights up now: (a thing to click, "close" / "icon" / None, is it over the bar)."""
        if not win.is_window_hovered():
            return None, None, False
        mouse = tuple(xp.getMouseLocationGlobal())
        return on_taxiway(mouse, geo, hits), on_bar_button(mouse, geo), True

    def bar_tile_draw(self, win, geo, opacity, warn=False):
        win.show(geo, ("tile", opacity, warn, win.is_window_hovered()),
                 lambda canvas: draw_bar_tile(canvas, warn))

    def fbar_draw(self, windowID, refCon):
        if not self.fbar_wanted():                  # just closed: nothing to see until the loop hides the window
            return
        win = self.fbar_win
        if win is None or not win.ready():
            return
        try:
            geo = tuple(xp.getWindowGeometry(win.windowID))
            opacity = self.cfg.get("fbar_opacity", BAR_OPACITY)
            if self.cfg.get("fbar_min"):
                self.bar_tile_draw(win, geo, opacity)
            else:
                d, font = self.fbar_data, self.cfg.get("fbar_font", BAR_FONT)
                over, button, hovered = self.bar_under(win, geo, self.fbar_hits)
                paused = bool(self.refs.get("paused") and xp.getDatai(self.refs["paused"]))
                frac = flight_ahead(d, time.time(), paused)

                def build(canvas):
                    hits = draw_flight_bar(canvas, d, opacity, font, over, frac)
                    draw_bar_buttons(canvas, button)
                    draw_bar_grip(canvas)
                    return hits
                said = d and (tuple(d["fields"]), d["origin"], d["destination"])
                win.show(geo, (said, opacity, font, over, button, hovered), build, lambda *a: frac)
                self.fbar_hits = (win.result or [])[:-1]      # the last one is the aircraft
            self.bar_controls_draw("fbar")
        except Exception as exc:                    # noqa - never break X-Plane over a picture
            self.fbar_grab = None
            win.failed(exc)

    PHASE_S = 3.0                                   # a change of air/ground counts after this long: a bounce does not switch

    def phase(self, on_ground):
        """In the air (from take-off) or on the ground (from touchdown). The flight bar belongs to the air, the taxi bar to
        the ground; a change only counts once it has lasted PHASE_S seconds, so a bounce on landing does not flip the bars."""
        now, air = time.time(), not on_ground
        st = self.__dict__.setdefault("phase_st", {"air": air, "since": None})
        if air == st["air"]:
            st["since"] = None
        elif st["since"] is None:
            st["since"] = now
        elif now - st["since"] >= self.PHASE_S:
            st["air"], st["since"] = air, None
        return st["air"]

    @property
    def flight_phase(self):
        """The flight bar's turn: in the air, and at departure from the holding point on."""
        return self.in_air or self.lined_up

    def line_up(self, live):
        """Past the holding point of the chosen departure runway?  Only from what is already in memory."""
        own, plan = self.own, self.own.plan
        if plan and plan.get("kind") == "departure":        # kept: the plan is gone once the holding point is reached
            if self.hold_end[0] != own.key:
                net, (x, y) = plan["net"], plan["points"][-1][:2]
                self.hold_end = (own.key, (net.lat0 + y / net.ky, net.lon0 + x / net.kx))
        icao = self.side_icao("dep").strip().upper()
        apt = self.airports.get(icao)
        if not isinstance(apt, dict):
            return False
        side = aptdata.saved_choice(apt, self.sel.get("dep"), "departure")
        rwy = side.get("rwy") or ""
        runway = standalone.departure_runway(apt, rwy)
        if runway is None:
            return False
        key = own.key
        reached = bool(key and key in own.done and key[:2] == ("departure", apt.get("icao")) and key[3] == side.get("rwy"))
        points = (apt.get("holds") or {}).get(rwy) or ()
        hold = aptdata.item(points, side.get("hp"))
        offs = [runway.off_along(h["lat"], h["lon"])[0] for h in ([hold] if hold else points)]
        hold_m = min(offs) if offs else None
        if reached and self.hold_end[0] == key:             # where the line ends is where one waits
            end_m = runway.off_along(*self.hold_end[1])[0]
            hold_m = end_m if hold is None else min(hold_m, end_m)
        return standalone.lined_up(self.lined_up, live, self.alone.airborne_seen, runway, hold_m, reached)

    def follow_move(self, live: dict[str, Any]) -> None:
        """Suddenly somewhere else on the ground, as after loading a saved situation: a new flight."""
        was, self.was_at = self.was_at, live
        try:                                        # winding a replay back and forth moves nothing
            if xp.getDatai(self.refs["replay"]):
                self.was_at, self.moved_t = None, None
                return
        except Exception:                           # noqa
            pass
        if was is not None:
            dt = max(0.0, min(live["t"] - was["t"], JUMP_MAX_S))
            rolled = max(was["gs_kt"], live["gs_kt"]) * NM / 3600 * JUMP_SIM_SPEED * dt
            if aptdata.distance_m(was["lat"], was["lon"], live["lat"], live["lon"]) > JUMP_M + rolled:
                self.moved_t = live["t"]
        if self.moved_t is None:
            return
        if live["t"] - self.moved_t > JUMP_LAND_S:  # it stays in the air
            self.moved_t = None
        elif live["on_ground"]:                     # just after a load the wheels may not touch yet
            self.moved_t, self.flown = None, None
            self.new_flight()

    def follow_phase(self, live):
        """Which bar now; on a change both are redrawn at once."""
        was = self.flight_phase
        self.in_air = self.phase(live["on_ground"])
        try:
            self.lined_up = False if self.in_air else self.line_up(live)
        except Exception as exc:                    # noqa - then as before: the flight bar from take-off
            self.lined_up = False
            if not getattr(self, "lineup_err_logged", False):
                self.lineup_err_logged = True
                print("TarmacSync: line-up not seen:", repr(exc))
        self.state.show = "flight" if self.flight_phase else "taxi"
        if was != self.flight_phase:                # both bars change over at once, their maps with them
            self.bar_next = self.fbar_next = 0.0

    def fbar_tick(self, live):
        """Twice a second, with every live position: the flight bar's data from the plan (cached for the draw callback)."""
        now = time.time()
        if now < self.fbar_next:
            return
        self.fbar_next = now + FBAR_S
        show = self.fbar_wanted() and self.flight_phase         # from the holding point to touchdown
        if show:
            plan = self.state.plan
            try:
                prog = progress(plan, live["lat"], live["lon"]) if plan and live and len(plan.get("points") or ()) > 1 else None
                to = self.ready_airport("arr") if plan else None
                self.fbar_data = flight_bar_data(plan, live, prog, aptdata.saved_choice(to, self.sel.get("arr"), "arrival") if to else None)
                if self.fbar_data:
                    if prog:                        # to carry the aircraft on between two samples
                        self.fbar_data.update(t=live.get("t", 0), gs_kt=live.get("gs_kt") or 0, total_nm=plan.get("total_nm"))
            except Exception:                       # noqa
                self.fbar_data = None
        if show and self.fbar_win is None:
            try:
                self.fbar_make()
            except Exception as exc:                # noqa - no window: then without the bar
                print("TarmacSync: flight bar not available:", exc)
                self.cfg["flight_bar"] = False
                return
        if self.fbar_win is not None and self.fbar_shown:
            self.bar_remember("fbar")
        if self.fbar_win is not None and show != self.fbar_shown:
            xp.setWindowIsVisible(self.fbar_win.windowID, 1 if show else 0)
            self.fbar_shown = show

    def bar_draw(self, windowID, refCon):
        t = self.bar_taxi
        win = self.bar_win
        if not t or not self.bar_wanted() or win is None or not win.ready():
            return
        try:
            geo = tuple(xp.getWindowGeometry(win.windowID))
            opacity = self.cfg.get("bar_opacity", BAR_OPACITY)
            if self.cfg.get("bar_min"):
                self.bar_tile_draw(win, geo, opacity, bool(t.get("wrong_stand")))
                self.bar_controls_draw("bar")
                return
            gs_ms = max(0.0, xp.getDataf(self.refs["gs"]))     # every frame: the bar moves with the aircraft
            extra = 0.0 if t.get("here") else min(30.0, gs_ms * max(0.0, time.time() - float(t.get("t", 0))))
            gs_kt, font = round(gs_ms * 3600 / NM), self.cfg.get("bar_font", BAR_FONT)
            over, button, hovered = self.bar_under(win, geo, [self.plane_hit] * bool(self.plane_hit) + self.bar_hits)
            said, frac = taxi_shown(t, extra, gs_kt)

            def build(canvas):
                hits = draw_taxi_bar(canvas, t, gs_kt, extra, opacity, font, over)
                draw_bar_buttons(canvas, button)
                draw_bar_grip(canvas)
                return hits
            win.show(geo, (said, opacity, font, over, button, hovered), build, lambda *a: frac)
            hits, plane = win.result, win.picture.plane_at(frac)
            self.bar_hits, self.plane_hit = hits[:-1], plane + (PLANE,) if plane else hits[-1]
            self.bar_controls_draw("bar")
        except Exception as exc:                    # noqa - never break X-Plane over a picture
            self.bar_grab = None
            win.failed(exc)

    # -- the map: a click on the aircraft in the taxi bar unfolds it under the bar, another click closes it
    def map_toggle(self):
        """Only the switch: the loop opens and closes the window (never do that inside a draw callback)."""
        self.cfg["map_open"] = not self.cfg.get("map_open")
        try:
            xp.setFlightLoopCallbackInterval(self.loop, -1.0, 1, None)       # now, not half a second later
        except Exception:                           # noqa - then with the next loop
            pass

    def map_geo(self):
        return airmap.window_geo(tuple(xp.getWindowGeometry(self.bar_win.windowID)), xp.getScreenBoundsGlobal(),
                                 self.cfg.get("map_wh"))

    def map_plain(self) -> tuple[int, int] | None:
        """The size of the map had it not been dragged; None = it was not."""
        if self.cfg.get("map_wh") is None:
            return None
        left, top, right, bottom = airmap.window_geo(tuple(xp.getWindowGeometry(self.bar_win.windowID)), xp.getScreenBoundsGlobal())
        return right - left, top - bottom

    def map_above(self) -> bool:
        return self.map_geo()[3] >= xp.getWindowGeometry(self.bar_win.windowID)[1]

    def map_resized(self, width: int, height: int, done: bool) -> None:
        """Dragged by the yellow stripes: the bar gets the same width and keeps its own shape; of the map the size the window
        really gets is kept."""
        l, t, r, b = xp.getWindowGeometry(self.bar_win.windowID)
        wide, tall = self.map_shape = self.map_shape or (r - l, t - b)     # of the start of the drag: no drifting
        w, h = bar_size(width, tall * width / wide)
        bar = bar_on_screen((l, t, l + w, t - h), xp.getScreenBoundsGlobal())
        xp.setWindowGeometry(self.bar_win.windowID, *bar)
        self.cfg["map_wh"] = (w, height)
        left, top, right, bottom = self.map_geo()
        self.cfg["map_wh"] = (right - left, top - bottom)
        if self.map_win is not None:
            self.map_win.place((left, top, right, bottom))
        if done:
            self.map_shape = None
            self.bar_placed("bar", bar)
            self.bar_geo_save("bar", bar)
            self.save_cfg(map_wh="%d %d" % self.cfg["map_wh"])

    def map_size(self):
        """The letters on the map grow with the bar and with its text setting."""
        l, t, r, b = xp.getWindowGeometry(self.bar_win.windowID)
        return (t - b) / 68.0 * self.cfg.get("bar_font", BAR_FONT) / float(BAR_FONT)

    def map_here(self):
        r = self.refs
        return xp.getDatad(r["lat"]), xp.getDatad(r["lon"]), xp.getDataf(r["hdg"])

    def map_mag(self):
        """The magnetic heading, as in the cockpit, for the foot of the map."""
        ref = self.refs.get("mag")
        return None if ref is None else xp.getDataf(ref)

    def map_zoomed(self, half_m):
        self.cfg["map_zoom"] = int(half_m)                 # saved when the map closes, not at every step of the wheel

    def map_close(self):
        win, self.map_win, self.map_shape = self.map_win, None, None
        if win is not None:
            win.close()
            self.save_cfg(map_zoom=str(self.cfg.get("map_zoom", 0)))

    def airport_map(self, icao):
        """The map of an airport (read by the planner process), "loading", or None when there is nothing to draw."""
        airport = self.airport(icao)
        if not isinstance(airport, dict):
            return airport
        if icao not in self.maps:
            data, current = airmap.kept(self.root, airport)     # the saved map at once
            self.maps = {icao: airmap.ready(data) if data else "loading"}       # one airport at a time is enough
            if not current:
                self.read_in_worker("map", icao, self.maps, airmap.ready, "map of " + icao)
        elif self.maps[icao] == "loading":
            self.own.poll()
        return self.maps.get(icao)

    def map_weather(self, icao):
        """Wind, temperature and QNH of this airport, longest line first; asked again once a minute (never every frame).
        The newest report of X-Plane, its real weather files and the SimBrief plan; the last known one stays."""
        at, items = self.weather.get(icao, (0.0, {}))
        now = time.monotonic()
        told = ((self.state.plan or {}).get("metars") or {}).get(icao)
        if icao and (icao not in self.weather or now - at >= WEATHER_S):
            metar = ""
            try:
                get = getattr(xp, "getMETARForAirport", None)
                metar = get(icao) if get else ""
            except Exception:                           # noqa - then X-Plane's own files
                pass
            self.weather[icao] = (now, items)
            if not self.root:
                self.take_weather(icao, metar)
            else:
                if weather.fresh(metar if isinstance(metar, str) else ""):
                    self.take_weather(icao, metar)      # at once; an old one waits, the files may have a newer report
                def got(message):
                    self.weather_reading.discard(icao)
                    self.take_weather(icao, message.get("answer"), metar, told)
                self.weather_reading.add(icao)
                self.own.backend.send({"do": "metar", "root": self.root, "icao": icao}, got)
        if icao not in self.weather_reading:            # also a plan that came in after the last asking
            self.take_weather(icao, told)
        return weather.texts(self.weather.get(icao, (0.0, {}))[1])

    def take_weather(self, icao, *reports):
        """Keep the newest of these reports and the one already known."""
        at, items = self.weather.get(icao, (0.0, {}))
        known = items.get("metar", "")
        metar = weather.newest((known,) + reports)
        if metar != known:
            self.weather[icao] = (at, dict(weather.parse(metar), metar=metar))

    def map_route(self, t):
        """The line of the route on the bar: our own from memory, TarmacPilot's from its file (read again only when new)."""
        if t.get("source") == "tarmacsync":
            return self.own.line(t.get("route_id"))
        if t.get("source") != "tarmacpilot":
            return None
        try:
            stamp = os.stat(os.path.join(self.root, airmap.LINE_FILE)).st_mtime_ns
        except OSError:
            return None
        if self.map_line[0] != stamp:
            self.map_line = stamp, airmap.read_line(self.root)
        line = self.map_line[1]
        return line if line and line.get("route_id") == t.get("route_id") else None

    def map_tick(self):
        """Once a loop: the map opened, closed, hung under the taxi bar and given what it shows."""
        t = self.bar_taxi
        if not (t and self.cfg.get("map_open") and self.bar_shown and not self.cfg.get("bar_min")):
            self.map_close()
            return
        win = self.map_win
        if win is None:
            win = self.map_win = airmap.MapWindow(
                self.map_geo(), self.map_here, self.map_zoomed, self.cfg.get("map_zoom") or None,
                lambda: self.cfg.get("bar_opacity", BAR_OPACITY), self.map_size, self.map_mag,
                self.map_resized, self.map_above, self.map_plain)
        win.place(self.map_geo())
        icao = (t.get("icao") or "").strip().upper()
        data = self.airport_map(icao)
        win.weather = self.map_weather(icao)
        win.text = "Reading the airport..." if data == "loading" else "No map of this airport"
        win.hard = tuple(t.get("hard_map") or ())
        win.show(data if isinstance(data, dict) else None, *self.map_inputs(t, icao))

    def map_inputs(self, t, icao):
        """What a map shows of the taxi bar t: (line, taxiways, runway, other taxiways, the one of now, holding points, ours)."""
        rwy = next((str(e.get("label") or "")[4:] for e in (t.get("start") or {}, t.get("end") or {})
                    if str(e.get("label") or "").startswith("RWY ")), "")
        return (self.map_route(t), tuple(str(g.get("name") or "") for g in t.get("segments") or ()), rwy,
                tuple(sorted(self.map_options[1])) if self.map_options[0] == t.get("route_id") else (),
                next((str(g.get("name") or "") for g in t.get("segments") or () if is_now(t, g, float(t.get("progress_m") or 0))), ""),
                *self.map_holds(t, icao, rwy))

    def web_map_tick(self, live):
        """For the map on the /bar page, only while it asks: once a second what it shows is handed to the web server.
        It does not matter whether the map or the bar in X-Plane is open."""
        web = self.state.map
        if not web.wanted():
            web.publish(None)
            self.web_map_next = 0.0
            return
        now = time.monotonic()
        if now < self.web_map_next:
            return
        t = None
        if self.state.show != "flight" and live["on_ground"]:
            t = self.state.taxi or self.bar_taxi or self.waiting_bar(live)
        icao = ((t or {}).get("icao") or "").strip().upper()
        data = self.airport_map(icao) if icao else None
        if not isinstance(data, dict):              # no airport, or still being read: asked again with the next loop
            web.publish(None)
            return
        self.web_map_next = now + 1.0
        line, names, rwy, options, current, holds, hold = self.map_inputs(t, icao)
        web.publish({"data": data, "line": line, "names": names, "runway": rwy, "options": options, "current": current,
                     "holds": holds, "hold": hold, "weather": tuple(self.map_weather(icao)), "imperial": units.imperial(),
                     "zoom": self.cfg.get("map_zoom") or 0, "font": self.cfg.get("bar_font", BAR_FONT) / float(BAR_FONT),
                     "opacity": self.cfg.get("bar_opacity", BAR_OPACITY)})

    def map_holds(self, t, icao, rwy):
        """(the holding points of the runway you leave from, the one of this route) for the map; none after landing."""
        airport = self.airport(icao)
        if t.get("kind") != "departure" or not isinstance(airport, dict):
            return (), ""
        sub = str((t.get("end") or {}).get("sub") or "")
        own = t.get("source") == "tarmacsync"           # only our own line ends at the holding point; TarmacPilot's runs on to the runway
        return tuple((h["name"], h["lat"], h["lon"]) for h in (airport.get("holds") or {}).get(rwy) or ()), sub[5:] if own and sub.startswith("HOLD ") else ""

    # -- another taxiway: click it in the taxi bar, pick from the list; TarmacPilot plans the rest of the route again
    def pick_press(self):
        if self.pick:
            seen = self.pick["state"] != "busy"     # after a choice the list is hidden: this click opens it, never closes it
            self.pick_was, self.pick = (self.pick["route"], self.pick["box"]) if seen else None, None

    def choice_open(self, what, p):
        """A click on a blue sign of bar p: the list of the other runways, exits or stands.  A second click closes it."""
        was, self.pick_was = self.pick_was, None
        hit = next((h for h in (self.bar_hits if p == "bar" else self.fbar_hits) if h[4] == what), None)
        if hit is None or was == (None, what):
            return
        side = "dep" if p == "bar" and (self.bar_taxi or {}).get("kind") != "arrival" else "arr"
        self.pick = {"route": None, "box": what, "name": "", "hit": hit, "since": time.time(), "state": "list", "own": True,
                     "bar": p, "side": side, "scroll": 0}
        if self.pick_win is not None:
            self.pick_win.scrolled = 0
        self.choice_fill()

    def choice_fill(self):
        """The rows of an open list of runways, exits or stands, with the wind as it is known now."""
        pick, side = self.pick, self.pick["side"]
        apt, icao = self.ready_airport(side), self.side_icao(side).strip().upper()
        if not apt:
            pick.update(state="no", text="Reading %s..." % icao if icao else "No airport yet")
            return
        what, sel = pick["box"], self.sel.get(side) or {}
        if what == GO:                              # only the rows, from L to R
            names = (self.bar_taxi or {}).get("lines")
            if names:
                pick.update(title="", options=[{"name": n} for n in names], now=(self.go_lines or {}).get("now", ""))
            return
        pick["now"] = sel.get("gate" if what == STAND and side == "dep" else CHOICE[what]) or ""
        if what == RUNWAY:
            self.map_weather(icao)                  # asks for the report when it is not there yet
            wind = self.weather.get(icao, (0.0, {}))[1].get("wind")
            pick.update(title=choices.runway_title(icao, wind), options=choices.runway_rows(apt, wind))
        elif what == EXIT:
            pick["now"] = pick["now"] or "auto"
            pick.update(title="Exit RWY %s:" % sel.get("rwy"),
                        options=[{"name": n} for n in ["auto"] + list((apt.get("exits") or {}).get(sel.get("rwy")) or ())])
        else:
            _left, top, _right, bottom = xp.getScreenBoundsGlobal()
            kind = next((k for k in (self.state.aircraft, str((self.state.plan or {}).get("aircraft") or "").upper()) if k in aptdata.SIZE), "")
            fit = {s["name"] for s in aptdata.suited(apt, kind)} | {pick["now"]}      # the chosen one always shows
            apt = dict(apt, stands=[s for s in apt.get("stands") or () if s["name"] in fit])
            big = any(not s.get("size") or s["size"] >= aptdata.SIZE.get(kind, "") for s in apt["stands"] if s["name"] != pick["now"])
            pick.update(title="Stand %s%s:" % (icao, (" for " if big else " - too small for ") + kind if kind else ""), options=[], grid=choices.grid(apt, PICK_SCALE, max(1, (top - bottom) // PICK_ROW - 8)))
        if not (pick["options"] or pick.get("grid") and pick["grid"].names):
            pick.update(state="no", text="None in the airport data", grid=None)

    def pick_open(self, number):
        """A click on a taxiway: ask TarmacPilot (or our own planner) what can be taken there.  A second click on the same one closes the list."""
        t = self.bar_taxi or {}
        was, self.pick_was = self.pick_was, None
        hit = next((h for h in self.bar_hits if h[4] == number), None)
        try:
            seg = t["segments"][number]
        except (KeyError, IndexError):
            return
        if hit is None or not seg.get("change") or was == (t.get("route_id"), seg["from_m"]):
            return
        self.pick = {"route": t.get("route_id"), "box": seg["from_m"], "name": seg["name"], "hit": hit, "since": time.time(),
                     "state": "ask", "text": "One moment...", "own": t.get("source") == "tarmacsync"}
        self.pick_send(None)

    def pick_send(self, name):
        self.pick_n = max(self.pick_n + 1, int(time.time() * 10))        # never a number of before a restart
        self.pick.update(n=self.pick_n, since=time.time())
        if self.pick.get("own"):
            self.own.ask(self.pick_n, self.pick["route"], self.pick["box"], name)
        else:
            write_ask(self.root, {"t": time.time(), "n": self.pick_n, "route": self.pick["route"], "box": self.pick["box"], "pick": name})

    def pick_tick(self):
        """Several times a second while a list is open: the answer of TarmacPilot, the window, closing by itself."""
        pick, now = self.pick, time.time()
        if pick and pick["box"] in CHOICE:
            p = pick["bar"]
            if self.cfg.get(p + "_min") or not getattr(self, p + "_shown") or (p == "bar" and self.bar_taxi is None) or \
                    not any(h[4] == pick["box"] for h in (self.bar_hits if p == "bar" else self.fbar_hits)) or \
                    (pick["state"] == "no" and now - pick["since"] > PICK_TEXT_S):
                pick = self.pick = None
            else:
                if pick["state"] == "list":
                    self.choice_fill()              # the wind can come in while the list is open
                geo = pick_geo(pick, xp.getWindowGeometry(getattr(self, p + "_win").windowID), pick["hit"], xp.getScreenBoundsGlobal())
        elif pick and (self.bar_taxi is None or self.cfg.get("bar_min") or not self.bar_shown):
            pick = self.pick = None
        if pick and pick["box"] not in CHOICE:
            if pick["state"] in ("ask", "busy"):
                got = self.own.answer(pick["n"]) if pick.get("own") else read_answer(self.root, pick["n"])
                if got and got.get("state") != pick["state"]:
                    pick.update(state=got.get("state"), text=got.get("text") or "", options=got.get("options") or [], since=now,
                                title=got.get("title"), hold=bool(got.get("hold")), exit=bool(got.get("exit")))
                    if self.map_options[0] != pick["route"]:
                        self.map_options = (pick["route"], set())
                    self.map_options[1].update(str(o.get("name") or "") for o in pick["options"])
                elif now - pick["since"] > PICK_WAIT_S:
                    pick.update(state="no", text="No answer" + ("" if pick.get("own") else " from TarmacPilot"), since=now)
            geo = pick_geo(pick, xp.getWindowGeometry(self.bar_win.windowID), pick["hit"], xp.getScreenBoundsGlobal())
            seg = next((g for g in self.bar_taxi.get("segments") or () if g["from_m"] == pick["box"]), {})
            stale = pick["state"] == "list" and (self.bar_taxi.get("route_id") != pick["route"] or not seg.get("change"))
            if stale or pick["state"] == "done" or (pick["state"] == "no" and now - pick["since"] > PICK_TEXT_S):
                pick = self.pick = None             # another route, the junction is too near now, or it is done
        shown = bool(pick) and pick["state"] != "busy"       # chosen: the list closes at once; only a refusal shows again
        if shown:
            if self.pick_win is None:
                self.pick_win = barcanvas.Window(xp, geo, self.pick_draw, "taxiway list")
            if tuple(xp.getWindowGeometry(self.pick_win.windowID)) != tuple(geo):
                xp.setWindowGeometry(self.pick_win.windowID, *geo)
        if self.pick_win is not None and shown != self.pick_shown:
            self.pick_shown = shown
            xp.setWindowIsVisible(self.pick_win.windowID, 1 if shown else 0)
            if shown:
                xp.bringWindowToFront(self.pick_win.windowID)

    def pick_choose(self, name):
        """A row of the list was clicked."""
        pick = self.pick
        if pick["box"] in CHOICE:
            self.pick = None
            field = "gate" if pick["box"] == STAND and pick["side"] == "dep" else CHOICE[pick["box"]]
            if field == "gate":
                self.sel["dep"]["gate_chosen"] = True       # from now on this one is the planned stand, not that of SimBrief
            value = "" if name == "auto" else name
            if field == "line":                             # kept with its stand and its place
                found = self.go_lines
                if not found or name not in found["at"]:
                    return
                line, at, *way = found["at"][name]
                value = {"icao": found["icao"], "stand": found["stand"], "name": line, "at": list(at)}
                if way:
                    value["way"] = way[0]
            self.settings_act("%s.%s" % (pick["side"], field), value)
            self.bar_next = self.fbar_next = 0.0    # the bar shows it at once
            return
        if pick.get("own") and (pick.get("hold") or pick.get("exit")):    # the same as choosing it in the settings
            self.pick = None
            self.settings_act("dep.hp" if pick.get("hold") else "arr.exit", name)
            return
        pick.update(state="busy", text="New route %s %s..." % ("to" if pick.get("hold") else "over", name))
        self.pick_send(name)

    def pick_draw(self, windowID, refCon):
        pick, win = self.pick, self.pick_win
        if not pick or pick["state"] == "busy" or "room" not in pick or win is None or not win.ready():
            return                                  # not yet at its place: the window is still that of the list before
        try:
            geo = tuple(xp.getWindowGeometry(windowID))
            over = pick_row_at(pick, xp.getMouseLocationGlobal(), geo) if win.is_window_hovered() else None
            stands = pick.get("grid")
            opacity = self.cfg.get(pick.get("bar", "bar") + "_opacity", BAR_OPACITY)      # always that of its own bar
            if stands:
                pick["scroll"], win.scrolled = stands.first(pick["scroll"] - 2 * win.scrolled), 0
                win.show(geo, (stands, pick["title"], pick["now"], pick["scroll"], over, opacity),
                         lambda canvas: choices.draw_grid(canvas, stands, pick["title"], pick["now"], pick["scroll"], over, stands.scale, PICK_ROW, PICK_PAD, opacity))
            else:
                win.show(geo, (pick_head(pick), pick_rows(pick), pick.get("now"), over, opacity), lambda canvas: draw_pick(canvas, pick, over, opacity))
            clicked, win.clicked = win.clicked, False
            if over is not None and clicked:
                name = stands.names[over] if stands else pick_rows(pick)[over][0]
                self.pick_choose(name)
        except Exception as exc:                    # noqa - never break X-Plane over a list
            win.failed(exc)

    BAR_SWITCHES = ("sim_bar", "flight_bar")

    def follow_prf(self):
        """TarmacPilot (settings > Integrations) switches the taxi bar and the flight bar by writing sim_bar / flight_bar in
        TarmacSync.prf, the same place the settings window here uses: one setting, two ways to change it.  Once a second: when
        the file holds another value than the last one read, that value is taken over at once (no restart)."""
        try:
            own = read_prefs(self.prf_path("TarmacSync.prf"), self.BAR_SWITCHES)
        except Exception:                           # noqa
            return
        seen = self.__dict__.setdefault("prf_seen", {})
        if not seen:                                # first look: what the start read is the last known state
            seen.update(sim_bar=own.get("sim_bar", "1"), flight_bar=own.get("flight_bar", "1"))
            return
        for key, default in (("sim_bar", "1"), ("flight_bar", "1")):
            value = own.get(key, default)
            if value != seen.get(key):
                seen[key] = value
                self.cfg[key] = value != "0"
                self.bar_closed.discard(key)        # switched there: a bar closed with its x is back

    def call_out(self, taxi, live):
        """Say what matters now, once per flight (TarmacSync_lib/callouts.py)."""
        if not self.cfg.get("callouts", True) or not live:
            return
        try:
            togo = None
            plan = self.state.plan
            if self.in_air and plan and len(plan.get("points") or ()) > 1:
                togo = progress(plan, live["lat"], live["lon"])["togo_nm"]
            words = callouts.wanted(taxi, self.sel.get("arr") or {}, self.in_air, togo)
            if not words and (taxi or {}).get("turns") is None:
                return
            if self.once is None:
                self.once = callouts.Once(os.path.join(self.root, "Output", "TarmacSync", "said.json"))
                self.voice = callouts.Voice(lambda reason: print("TarmacSync:", reason))
            now, last = time.monotonic(), self.__dict__.setdefault("call_last", {})
            new = lambda name: self.once.new(self.sel.get("key"), name)
            for name, text in words:
                if new(name):
                    self.voice.say(text, name.startswith("hold "))      # a holding point is never lost behind talk
                    last["any"] = now
                    if name.startswith("route "):
                        last["name"] = now
            for text in callouts.guidance(taxi, live.get("gs_kt") or 0, now, new, last):
                self.voice.say(text)
        except Exception as exc:                    # noqa - the bars go on without a voice
            if not self.voice_err:
                self.voice_err = True
                print("TarmacSync: call-outs:", repr(exc))

    def bar_tick(self, live):
        """Once a second: the taxi route now (TarmacPilot's or our own), for OBS and the bar in X-Plane."""
        now = time.time()
        if now < self.bar_next:
            return
        self.bar_next = now + 1.0
        self.follow_prf()
        try:
            local_s = xp.getDataf(self.refs["local"]) if self.refs.get("local") else None
        except Exception:                           # noqa
            local_s = None
        try:
            self.state.aircraft = (xp.getDatas(self.refs["acf"]) or "").strip("\0 ").upper() if self.refs.get("acf") else ""
        except Exception:                           # noqa
            pass
        self.read_gear()
        try:
            self.adopt_plan()
            self.follow_place(live)
            self.follow_plan()
            self.follow_now(live)
            t = self.taxi_now(live, local_s)
        except Exception as exc:                    # noqa - the taxi bar never stops X-Plane
            if not getattr(self, "taxi_err_logged", False):
                self.taxi_err_logged = True
                import traceback
                print("TarmacSync: taxi route failed:\n" + traceback.format_exc())
            t = None
        self.give_route()
        with self.state.lock:
            self.state.taxi = t
        self.call_out(t, live)
        gone = self.in_air or (self.lined_up and self.fbar_wanted())            # never no bar at all
        self.bar_taxi = t if t and self.bar_wanted() and not gone else None     # the taxi bar: on the ground
        if not t and live and self.bar_wanted() and not gone:       # switched on: always there on the ground
            try:
                self.bar_taxi = self.waiting_bar(live)
            except Exception as exc:                # noqa - a calm bar in any case
                print("TarmacSync: taxi bar:", repr(exc))
                self.bar_taxi = {"waiting": "No taxi route yet", "icao": "", "stand": ""}
        show = self.bar_taxi is not None
        if show and self.bar_win is None:
            try:
                self.bar_make()
            except Exception as exc:                # noqa - no window: then without the bar
                print("TarmacSync: taxi bar not available:", exc)
                self.cfg["sim_bar"] = False
                return
        if self.bar_win is not None and self.bar_shown:
            self.bar_remember("bar")
        if self.bar_win is not None and show != self.bar_shown:
            xp.setWindowIsVisible(self.bar_win.windowID, 1 if show else 0)
            self.bar_shown = show

    def host(self):
        # "host 192.168.1.150" in TarmacSync.prf: OBS on another computer in the network can reach the pages.
        # Default: this computer only.
        return self.cfg.get("host") or HOST

    def port(self):
        try:
            return int(self.cfg.get("port") or PORT)
        except ValueError:
            return PORT

    def set_label(self):
        """The plan is shown in the settings window; the menu only opens that window"""
        return

    # -- the settings window
    def open_settings(self):
        if self.set_win is not None:
            closing = self.set_closing
            self.close_settings()
            if not closing:
                return
        try:
            left, top, right, bottom = xp.getScreenBoundsGlobal()
            w, h = settings_ui.WINDOW_W, settings_ui.WINDOW_H
            settings_ui.opened()
            x, y = (left + right) // 2 - w // 2, top - 120
            self.set_win = glui.Window(xp, (x, y, x + w, y - h), "TarmacSync settings", self.settings_layout,
                                       self.settings_look, self.settings_waiting)
        except Exception as exc:                    # noqa
            self.set_win = None
            print("TarmacSync: settings window not available:", exc)

    def close_settings(self):
        win, self.set_win, self.set_closing = self.set_win, None, False
        if win is not None:
            try:
                win.close()                         # saves what was being typed, gives the keyboard back
            except Exception:                       # noqa
                pass

    def settings_layout(self, ui):
        settings_ui.draw(ui, SettingsView(self), self.settings_act)

    def settings_look(self):
        """What the settings window shows, to see whether it must be laid out again."""
        v = SettingsView(self)
        plan = v.plan or {}
        fields = {k: value for k, value in vars(v).items() if k not in ("pi", "plan")}
        return repr((fields, [plan.get(k) for k in ("origin", "destination", "callsign")]))

    def settings_waiting(self):
        """A typed field that is still to be saved (settings_ui saves it after a short pause), or a "saved!" that is
        still to go."""
        return settings_ui.fading() or any(not key.endswith(".filter") for key in settings_ui._draft)

    def settings_act(self, name, value):
        """True: the change was written to its file."""
        written = False
        if name == "close":                         # pressed while ImGui is drawing this window: deleting it here crashes X-Plane
            self.set_closing = True
            try:
                xp.setWindowIsVisible(self.set_win.windowID, 0)
            except Exception:                       # noqa - the flight loop deletes it anyway
                pass
        elif name == "fetch":
            self.start_fetch()
        elif name == "section":
            section, shown = value
            self.cfg.setdefault("sections", {})[section] = shown
            self.save_cfg(sections=settings_ui.write_sections(self.cfg["sections"]))
        elif name == "simbrief_id":
            written = self.pilot_simbrief_id(value)
        elif name == "real_traffic":
            self.cfg["real_traffic"] = bool(value)
            written = self.save_cfg(real_traffic="1" if value else "0")
            self.own.traffic_on = self.own.traffic_on and bool(value)
            self.own.traffic_changed()
        elif name in ("vatsim_id", "ivao_id"):
            value = str(value or "").strip()
            if not value or (presence.command("%s %s" % (name[:-3], value)) or ("", "", "bad"))[2] is None:
                self.cfg[name] = value
                written = self.save_cfg(**{name: value})
                self.own.traffic_changed()
        elif name == "tarmacpilot":
            self.cfg["tarmacpilot"] = bool(value) and os.path.isfile(TP_PLUGIN)
            written = self.save_cfg(tarmacpilot="1" if self.cfg["tarmacpilot"] else "0")
        elif name == "sim_bar":
            self.cfg["sim_bar"] = bool(value)
            self.bar_closed.discard(name)
            written = self.save_cfg(sim_bar="1" if value else "0")
            self.bar_next = 0.0
        elif name == "ground_line":
            self.cfg["ground_line"] = bool(value)
            written = self.save_cfg(ground_line="1" if value else "0")
            if not value:
                self.lines.clear_line()            # gone at once
            self.ground_next = 0.0
        elif name == "ball_speed":
            self.cfg["ball_speed"] = bool(value)
            written = self.save_cfg(ball_speed="1" if value else "0")
            self.ball_look()
            self.ground_next = 0.0
        elif name == "ball_vision":                 # both colours at once
            if value in night.VISION:
                day, dark = night.VISION[value]
                self.cfg.update(ball_vision=value, ball_day=day, ball_night=dark)
                written = self.save_cfg(ball_vision=value, ball_day=day, ball_night=dark)
                self.ball_look()
                self.ground_next = 0.0
        elif name in ("ball_day", "ball_night"):
            if value in night.COLOURS:
                self.cfg[name] = value
                written = self.save_cfg(**{name: value})
                self.ball_look()
                self.ground_next = 0.0              # seen at the next loop
        elif name == "ball_dist":                   # a slider being dragged, any fraction
            default, lo, hi = night.RANGES[name]
            self.cfg[name] = max(lo, min(hi, float(value))) if value == value else default
            self.ground_next = 0.0
        elif name in night.RANGES:                  # a slider being dragged
            self.cfg[name] = _int(value, *night.RANGES[name])
            self.ball_look()                        # seen while dragging; written when let go
            self.ground_next = 0.0
        elif name in ("ball_size_save", "ball_dist_save", "ball_bright_save", "ball_glow_save"):
            key = name[:-len("_save")]
            written = self.save_cfg(**{key: str(self.cfg[key])})
            self.ball_look()                        # also a value written without a drag
            self.ground_next = 0.0
        elif name == "callouts":
            self.cfg["callouts"] = bool(value)
            if not value and self.voice is not None:
                self.voice.hush()                   # silent at once
            written = self.save_cfg(callouts="1" if value else "0")
        elif name == "units":
            self.cfg["units"] = units.use(value)
            written = self.save_cfg(units=self.cfg["units"])
            self.bar_next = self.fbar_next = 0.0
        elif name == "bar_opacity":
            self.cfg["bar_opacity"] = _int(value, BAR_OPACITY, 10, 100)
        elif name == "bar_opacity_save":
            written = self.save_cfg(bar_opacity=str(self.cfg.get("bar_opacity", BAR_OPACITY)))
        elif name == "bar_font":
            self.cfg["bar_font"] = _int(value, BAR_FONT, BAR_FONT_MIN, BAR_FONT_MAX)
        elif name == "bar_font_save":
            written = self.save_cfg(bar_font=str(self.cfg.get("bar_font", BAR_FONT)))
        elif name == "bar_reset":
            self.cfg.update(bar_geo="", bar_min=False)
            self.save_cfg(bar_geo="", bar_min="0")
            if self.bar_win is not None:
                self.bar_place("bar")
        elif name == "flight_bar":
            self.cfg["flight_bar"] = bool(value)
            self.bar_closed.discard(name)
            written = self.save_cfg(flight_bar="1" if value else "0")
            self.fbar_next = 0.0
        elif name == "fbar_opacity":
            self.cfg["fbar_opacity"] = _int(value, BAR_OPACITY, 10, 100)
        elif name == "fbar_opacity_save":
            written = self.save_cfg(fbar_opacity=str(self.cfg.get("fbar_opacity", BAR_OPACITY)))
        elif name == "fbar_font":
            self.cfg["fbar_font"] = _int(value, BAR_FONT, BAR_FONT_MIN, BAR_FONT_MAX)
        elif name == "fbar_font_save":
            written = self.save_cfg(fbar_font=str(self.cfg.get("fbar_font", BAR_FONT)))
        elif name == "fbar_reset":
            self.cfg.update(fbar_geo="", fbar_min=False)
            self.save_cfg(fbar_geo="", fbar_min="0")
            if self.fbar_win is not None:
                self.bar_place("fbar")
        elif "." in name:
            side, field = name.split(".", 1)
            if side in ("dep", "arr"):
                s = self.sel.setdefault(side, {})
                s[field] = value
                if field == "rwy":                  # the holding point / exit belongs to the runway
                    s.pop("hp" if side == "dep" else "exit", None)
                if field in ("rwy", "hp"):          # the pilot's own choice: real data does not change it any more
                    s.pop("rwy_now", None)
                if field == "icao":
                    for k in ("gate", "gate_chosen", "rwy", "rwy_now", "hp", "exit", "stand", "line"):
                        s.pop(k, None)
                self.alone.reset()
                self.own.soon()
                written = self.save_sel()
        return written

    def XPluginEnable(self):
        Handler.state = self.state
        self.enabled = True
        self.was_at, self.moved_t = None, None      # switched off in between: it may have been taxied meanwhile
        self.server = None
        for host in dict.fromkeys((self.host(), HOST)):     # configured address first, this computer as fallback
            try:
                self.server = ThreadingHTTPServer((host, self.port()), Handler)
            except OSError as exc:
                print("TarmacSync: web server could not start on %s:%d: %s" % (host, self.port(), exc))
                continue
            self.server.daemon_threads = True
            threading.Thread(target=self.server.serve_forever, name="TarmacSync-web", daemon=True).start()
            print("TarmacSync %s: OBS page on http://%s:%d/bar" % (VERSION, host, self.port()))
            break
        self.load_newest_plan()                     # the saved plan at once; a newer one follows
        self.own.root = self.root
        self.airport(self.side_icao("dep"))         # from the cache at once, else the planner process starts and reads it
        self.set_label()
        self.start_fetch()
        xp.registerFlightLoopCallback(self.loop, -1.0, None)
        return 1

    def XPluginDisable(self):
        self.enabled = False
        self.save_driven()
        self.stop_worker()                          # the separate planner process ends with us
        self.take_route_back()
        self.ground.close()
        self.lines.close()
        self.ground_start, self.bot_seen, self.tug_seen = None, None, None
        if self.voice is not None:
            self.voice.stop()
            self.once = self.voice = None
        xp.unregisterFlightLoopCallback(self.loop, None)
        self.close_settings()
        if self.bar_win is not None:
            try:
                self.bar_win.delete()
            except Exception:                       # noqa
                pass
            self.bar_win, self.bar_shown = None, False
        try:
            self.map_close()
        except Exception:                           # noqa
            pass
        if self.pick_win is not None:
            try:
                self.pick_win.delete()
            except Exception:                       # noqa
                pass
            self.pick_win, self.pick_shown, self.pick = None, False, None
        if self.fbar_win is not None:
            try:
                self.fbar_win.delete()
            except Exception:                       # noqa
                pass
            self.fbar_win, self.fbar_shown = None, False
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None

    def XPluginStop(self):
        if self.on_ref is not None:
            xp.unregisterDataAccessor(self.on_ref)
            self.on_ref = None
        xp.unregisterCommandHandler(self.cmd, self.cmd_cb, 1, None)
        xp.unregisterCommandHandler(self.cmd_set, self.cmd_cb, 1, None)
        if self.menu is not None:
            self.menu.leave()
            self.menu = None

    def XPluginReceiveMessage(self, inFrom, inMessage, inParam):
        """Another airport or another aircraft: read the newest SimBrief plan at once."""
        if inMessage == getattr(xp, "MSG_AIRPORT_LOADED", -1) or (inMessage == getattr(xp, "MSG_PLANE_LOADED", -1) and not inParam):
            self.flown = None
            if inMessage == getattr(xp, "MSG_AIRPORT_LOADED", -1):      # put at an airport by the pilot: a new flight
                self.new_flight()
                self.was_at, self.moved_t = None, None  # its jump there is this same new flight
            if time.time() - self.last_fetch > 10.0:
                self.start_fetch()

    def cmd_cb(self, cmdRef, phase, refCon):
        if phase == xp.CommandBegin:
            if cmdRef == self.cmd_set:
                self.open_settings()
            else:
                self.start_fetch()
        return 1

    def loop(self, since, elapsed, counter, ref):
        if self.menu is not None:
            self.menu.tick()                        # the TarmacXP menu is made anew when the plugin that made it left
        if self.set_closing or (self.set_win is not None and not xp.getWindowIsVisible(self.set_win.windowID)):
            self.close_settings()                   # also closed with the x of its title bar: the keyboard goes back
        if self.set_wanted:
            self.set_wanted = False
            if self.set_win is None:
                self.open_settings()
        self.simbrief_id_tick()
        if self.voice is not None:
            self.voice.tick()                       # plays what is to be heard now
        r = self.refs
        try:
            live = {
                "lat": xp.getDatad(r["lat"]), "lon": xp.getDatad(r["lon"]),
                "alt_ft": round(xp.getDatad(r["elev"]) / 0.3048),
                "gs_kt": round(xp.getDataf(r["gs"]) * 3600 / NM),
                "ias_kt": round(xp.getDataf(r["ias"])),
                "hdg": round(xp.getDataf(r["hdg"]) % 360),
                "vs_fpm": round(xp.getDataf(r["vs"])),
                "on_ground": bool(xp.getDatai(r["gnd"])),
                "t": time.time(),
            }
        except Exception:                           # noqa
            return LOOP_S
        try:
            live["track"] = xp.getDataf(r["track"])     # where it moves: a pushback goes backwards
        except Exception:                           # noqa
            pass
        with self.state.lock:
            self.state.live = live
        try:
            if self.own.poll():                     # the planner sent something: on the bar at once
                self.bar_next = 0.0
        except Exception as exc:                    # noqa - the bar goes on without it
            print("TarmacSync: route planner:", repr(exc))
            self.stop_worker()
        self.follow_move(live)
        self.follow_phase(live)
        self.bar_tick(live)
        self.ground_tick(live)
        self.fbar_tick(live)
        try:
            self.map_tick()
        except Exception as exc:                    # noqa - the bar goes on without the map
            print("TarmacSync: map:", repr(exc))
            self.cfg["map_open"] = False
        try:
            self.web_map_tick(live)
        except Exception as exc:                    # noqa - the bars go on without the map on the page
            self.state.map.publish(None)
            self.state.map.asked = -webmap.WANTED_S          # tried again at the next request
            print("TarmacSync: web map:", repr(exc))
        try:
            self.pick_tick()
        except Exception as exc:                    # noqa - the bar goes on without the list
            print("TarmacSync: taxiway list:", exc)
            self.pick = None
        if self.label_dirty:
            self.label_dirty = False
            self.set_label()
        if live["on_ground"] and time.time() - self.last_fetch > (REFETCH_STAND_S if self.on_stand else REFETCH_S):
            self.start_fetch()                      # a new plan made in SimBrief while standing at the gate
        return min(LOOP_S, 0.1) if self.pick or self.pick_shown or self.own.busy() else LOOP_S


class SettingsView:
    """What the settings window shows (settings_ui.draw reads these names)."""

    def __init__(self, pi):
        self.pi, self.version = pi, VERSION
        self.simbrief_id = pi.cfg.get("simbrief_id", "")
        self.tp_available = os.path.isfile(TP_PLUGIN)
        self.tp_simbrief_id = pi.tp_simbrief_id() if pi.cfg.get("tarmacpilot") and not self.simbrief_id else ""
        self.tarmacpilot = bool(pi.cfg.get("tarmacpilot"))
        self.real_traffic = bool(pi.cfg.get("real_traffic", True))
        self.ground_line = bool(pi.cfg.get("ground_line", True))
        for key in ("ball_day", "ball_night", "ball_size", "ball_dist", "ball_bright", "ball_glow", "ball_speed"):
            setattr(self, key, pi.cfg[key])
        pair, chosen = (self.ball_day, self.ball_night), pi.cfg.get("ball_vision")
        self.ball_vision = chosen if night.VISION.get(chosen) == pair else next(
            (name for name, colours in night.VISION.items() if colours == pair), "own")     # colours picked one by one
        self.traffic_text = pi.traffic_text()
        self.vatsim_id, self.ivao_id = pi.cfg.get("vatsim_id", ""), pi.cfg.get("ivao_id", "")
        self.sections = dict(pi.cfg.get("sections") or {})
        self.sim_bar = bool(pi.cfg.get("sim_bar", True))        # the check box: a bar closed with its x stays ticked
        self.units = pi.cfg.get("units", "metric")
        self.callouts = bool(pi.cfg.get("callouts", True))
        self.bar_opacity = pi.cfg.get("bar_opacity", BAR_OPACITY)
        self.bar_font = pi.cfg.get("bar_font", BAR_FONT)
        self.flight_bar = bool(pi.cfg.get("flight_bar", False))
        self.fbar_opacity = pi.cfg.get("fbar_opacity", BAR_OPACITY)
        self.fbar_font = pi.cfg.get("fbar_font", BAR_FONT)
        self.plan = pi.state.plan
        self.status = pi.state.status
        self.sel = pi.sel
        base = "http://%s:%d" % (pi.host(), pi.port())
        self.obs_urls = (("Bar", base + "/bar"),)

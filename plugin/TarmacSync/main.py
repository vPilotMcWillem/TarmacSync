# PI_TarmacSync.py - TarmacSync for XPPython3 (X-Plane 12).
#
# Fetches the latest SimBrief flight plan (OFP, XML), reads the aircraft position from X-Plane and
# serves both to OBS on this computer only:
#     http://127.0.0.1:8737/flight   flight bar  (route, aircraft, callsign, altitude, speed, distance to go)
#     http://127.0.0.1:8737/taxi     taxi bar    (TarmacPilot's taxi route: runway exit -> stand, or stand -> runway)
#     http://127.0.0.1:8737/state.json   the data itself
#   Another computer (OBS elsewhere): put  host 192.168.1.150  (this computer's address) in TarmacSync.prf.
#
# Settings: menu Plugins -> TarmacSync -> Settings... (SimBrief Pilot ID, TarmacPilot on/off, taxi bar, departure and
# arrival: gate, RWY, HP, exit, stand, VIA from the real apt.dat). Saved in Output/preferences/TarmacSync.prf and
# Output/TarmacSync/selection.json.
# Stand-alone: without TarmacPilot the taxi bar shows Gate -> VIA -> HP -> RWY (or RWY -> exit -> VIA -> stand) from those
# choices. With TarmacPilot on, TarmacPilot leads while it shows a route (Output/TarmacPilot/taxi_route.json).
# SimBrief Pilot ID: our own; when empty and TarmacPilot is on, the one TarmacPilot saved. Without a Pilot ID the newest
# SimBrief OFP in Output/FMS plans is read. Nothing here changes TarmacPilot or the flight.
import ctypes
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

try:
    import xp
except ImportError:                                 # outside X-Plane (tests)
    xp = None

from .TarmacSync_lib import airmap, aptdata, standalone, settings_ui

VERSION = "1.2.11"
NAME = "TarmacSync"
HOST = "127.0.0.1"
PORT = 8737
SIMBRIEF_API = "https://www.simbrief.com/api/xml.fetcher.php?userid=%s"
REFETCH_STAND_S = 120.0                             # parked on a stand before the flight: more often
REFETCH_S = 600.0                                   # on the ground: look for a newer SimBrief plan this often
LOOP_S = 0.5
HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "TarmacSync_web")
NM = 1852.0
RETRY_S = 5.0                                       # a broken SimBrief download is tried once more after this
TP_PLUGIN = next((p for p in (os.path.join(os.path.dirname(HERE), *d, "PI_TarmacPilot.py") for d in ((), ("PythonPlugins",))) if os.path.isfile(p)),
                 os.path.join(os.path.dirname(HERE), "PI_TarmacPilot.py"))     # next to this folder, or in PythonPlugins
OWN_KEYS = ("simbrief_id", "port", "host", "sim_bar", "tarmacpilot", "bar_opacity", "bar_geo", "bar_font",
            "flight_bar", "fbar_opacity", "fbar_geo", "fbar_font", "bar_min", "fbar_min", "map_open", "map_zoom")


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
        "dep_gate": dep_gate,
        "dep_picked": bool(dep_gate) and picked.get("DEP") == dep_gate,       # chosen by our script, not a real gate
        "dep_term": remark(rmk, "DEPTERM"),
        "arr_gate": arr_gate,                       # the stand openSAM uses, else the real gate
        "arr_picked": bool(arr_gate) and picked.get("ARR") == arr_gate,
        "arr_term": remark(rmk, "ARRTERM"),
        "points": pts,
    }


def progress(plan, lat, lon):
    """Distance flown along the planned route (nm), from the point on the route nearest to the aircraft."""
    pts = plan["points"]
    best = None
    k = math.cos(math.radians(lat))
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        # local flat projection around the aircraft (nm); fine for the distances between two waypoints
        ax, ay = (a["lon"] - lon) * 60 * k, (a["lat"] - lat) * 60
        bx, by = (b["lon"] - lon) * 60 * k, (b["lat"] - lat) * 60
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
TAXI_FRESH_S = 5.0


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


# -- The taxi bar inside X-Plane (Dear ImGui: its draw lists show in X-Plane 12, plain OpenGL does not)
def _rgba(h, a=1.0):
    return (int(h[1:3], 16) / 255.0, int(h[3:5], 16) / 255.0, int(h[5:7], 16) / 255.0, a)


BAR_NAVY, BAR_EDGE = _rgba("#16243F", 0.92), _rgba("#2C4170")
BAR_YELLOW, BAR_BLUE = _rgba("#FFB323"), _rgba("#3D8BFF")
BAR_INK, BAR_GREY, BAR_SLATE = _rgba("#EDFAFF"), _rgba("#B3BCBD"), _rgba("#4A5568")
BAR_DARK, BAR_GREEN, BAR_RED = _rgba("#0A0F1C"), _rgba("#23C16B"), _rgba("#FF3B30")
BAR_H, BAR_MARGIN = 118, 36         # design height: at this height the bar is drawn 1:1, any other size scales with the window
BAR_DEFAULT = 0.5                   # first start: half the screen wide, at the bottom in the middle
BAR_START_SCALE = 0.7               # first start: this height; the pilot resizes freely after that
BAR_MIN_SCALE = 0.25                # everything scales, so only a grip-sized lower limit
BAR_MIN_W, BAR_MIN_H = 100, int(round(BAR_H * BAR_MIN_SCALE))
BAR_FONT = 130                      # text size in percent of the bar (settings: Taxi bar text size); scales with the bar
BAR_FONT_MIN, BAR_FONT_MAX = 50, 200
BAR_GRIP_PX = 16                    # the bottom right corner resizes the bar (as TarmacPilot's wayfinder)
BAR_BTN_PX = 16                     # the x and - buttons are at least this big (a very small bar: as big as fits)
BAR_TILE = 60                       # the minimised bar: a square with the icon, the same size for both bars
BAR_CLICK_PX = 4                    # the mouse may move this much and it is still a click on the square
BAR_OPACITY = 92                    # background, percent (settings: Taxi bar opacity)


def metres(m):
    return "%.1f km" % (m / 1000.0) if m >= 1000 else "%d m" % (round(m / 10.0) * 10)


def draw_sync_icon(dl, c, ix, iy, size, background_only=False):
    """The TarmacSync icon (TarmacSync_web/TarmacSync_icon.svg, 512 x 512) drawn with lines: no texture needed."""
    k = size / 512.0
    P = lambda x, y: (ix + x * k, iy + y * k)
    try:
        dl.push_clip_rect(ix, iy, ix + size, iy + size, True)
    except Exception:                               # noqa
        pass
    dl.add_rect_filled(ix, iy, ix + size, iy + size, c(*BAR_DARK), 112 * k)
    try:                                            # the two yellow taxi lines behind
        for a, b, cc, d in (((0, 560), (140, 288), (265, 145), (560, 110)), ((140, 560), (140, 372), (335, 285), (560, 250))):
            dl.add_bezier_cubic(*(P(*a) + P(*b) + P(*cc) + P(*d)), c(*BAR_YELLOW), max(1.0, 8 * k))
    except Exception:                               # noqa - older pyimgui: no curves, the icon stays readable
        pass
    try:
        dl.pop_clip_rect()
    except Exception:                               # noqa
        pass
    if background_only:
        return
    dl.add_rect(*(P(140, 100) + P(372, 430)), c(*BAR_INK), 30 * k, 0, max(1.0, 26 * k))      # the clipboard
    dl.add_rect_filled(*(P(196, 74) + P(316, 130)), c(*BAR_INK), 18 * k)
    pts = ((200, 370), (236, 286), (296, 250), (312, 170))                                    # the route on it
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        dl.add_line(*(P(x1, y1) + P(x2, y2)), c(*BAR_BLUE), max(1.0, 18 * k))
    for (x, y), r, col in zip(pts, (17, 12, 12, 17), (BAR_YELLOW, BAR_INK, BAR_INK, BAR_YELLOW)):
        dl.add_circle_filled(*P(x, y), r * k, c(*col))


def draw_warning_icon(dl, c, ix, iy, size):
    """The warning icon (TarmacXP: TarmacSync/features/sync_wrong_stand.svg), in place of the TarmacSync icon."""
    k = size / 512.0
    P = lambda x, y: (ix + x * k, iy + y * k)
    dl.add_rect_filled(ix, iy, ix + size, iy + size, c(*BAR_DARK), 112 * k)
    dl.add_rect(ix, iy, ix + size, iy + size, c(*BAR_RED), 112 * k, 0, max(1.5, 20 * k))
    corners, th = ((256, 104), (420, 392), (92, 392)), max(1.5, 34 * k)
    for (x1, y1), (x2, y2) in zip(corners, corners[1:] + corners[:1]):
        dl.add_line(*(P(x1, y1) + P(x2, y2)), c(*BAR_INK), th)
        dl.add_circle_filled(*P(x1, y1), th / 2.0, c(*BAR_INK))
    dl.add_line(*(P(256, 208) + P(256, 290)), c(*BAR_RED), max(2.0, 40 * k))
    dl.add_circle_filled(*P(256, 340), max(1.2, 22 * k), c(*BAR_RED))


def draw_xp_icon(dl, c, ix, iy, size):
    """The TarmacXP icon (TarmacSync_web/TarmacXP_icon.svg): the same background as TarmacSync, then < / > ."""
    k = size / 512.0
    P = lambda x, y: (ix + x * k, iy + y * k)
    draw_sync_icon(dl, c, ix, iy, size, background_only=True)
    th = max(1.0, 34 * k)
    for pts in (((196, 166), (106, 256), (196, 346)), ((316, 166), (406, 256), (316, 346))):
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            dl.add_line(*(P(x1, y1) + P(x2, y2)), c(*BAR_INK), th)
        dl.add_circle_filled(*P(*pts[1]), th / 2.0, c(*BAR_INK))     # round corner, as stroke-linejoin round
    dl.add_line(*(P(284, 140) + P(228, 372)), c(*BAR_BLUE), th)


AIRCRAFT = airmap.AIRCRAFT           # one shape for the bars and the map
AIRCRAFT_R = 17                     # half its length on the bar (BAR_H = 1:1)
PLANE = -1                          # the number of the aircraft among the things to click; taxiways count from 0


def draw_aircraft(dl, col, x, y, r):
    """The aircraft from above with its nose to the right, r = half its length."""
    k = r / 62.0
    for part in AIRCRAFT:
        pts = [(x - py * k, y + px * k) for px, py in part]
        for a, b in zip(pts[1:], pts[2:]):
            dl.add_triangle_filled(*(pts[0] + a + b), col)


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


def draw_bar_buttons(imgui, wid):
    """The x at the top left of a bar; the x or the icon (click = minimise) lights up under the mouse."""
    dl, c = imgui.get_window_draw_list(), imgui.get_color_u32_rgba
    wx, wy = imgui.get_window_position()
    boxes = bar_controls(imgui.get_window_size()[1])
    over = on_bar_button(xp.getMouseLocationGlobal(), xp.getWindowGeometry(wid)) if imgui.is_window_hovered() else None
    x0, y0, x1, y1 = boxes["close"]
    x0, y0, x1, y1 = wx + x0, wy + y0, wx + x1, wy + y1
    size, hot = x1 - x0, over == "close"
    dl.add_rect_filled(x0, y0, x1, y1, c(*(BAR_SLATE if hot else BAR_DARK)), size * 0.25)
    dl.add_rect(x0, y0, x1, y1, c(*(BAR_BLUE if hot else BAR_SLATE)), size * 0.25, 0, 1.0)
    col, th, m = c(*(BAR_INK if hot else BAR_GREY)), max(1.5, size * 0.1), size * 0.3
    dl.add_line(x0 + m, y0 + m, x1 - m, y1 - m, col, th)
    dl.add_line(x0 + m, y1 - m, x1 - m, y0 + m, col, th)
    if over == "icon":
        ix, iy, size = boxes["icon"]
        dl.add_rect(wx + ix, wy + iy, wx + ix + size, wy + iy + size, c(*BAR_BLUE), size * 0.2, 0, 1.5)


def draw_bar_tile(imgui, opacity=BAR_OPACITY, warn=False):
    """The minimised bar: a small square with the TarmacSync icon; warn: with the warning icon."""
    dl, c = imgui.get_window_draw_list(), imgui.get_color_u32_rgba
    wx, wy = imgui.get_window_position()
    size = min(imgui.get_window_size())
    dl.add_rect_filled(wx, wy, wx + size, wy + size, c(*(BAR_NAVY[:3] + (max(0.0, min(1.0, opacity / 100.0)),))), size * 0.2)
    pad = size * 0.1
    (draw_warning_icon if warn else draw_sync_icon)(dl, c, wx + pad, wy + pad, size - 2 * pad)
    dl.add_rect(wx, wy, wx + size, wy + size, c(*(BAR_BLUE if imgui.is_window_hovered() else BAR_EDGE)), size * 0.2, 0, 1.5)


def draw_bar_grip(imgui):
    """Three small grey stripes in the bottom right corner while the mouse is over the bar (as the wayfinder)."""
    try:
        if not imgui.is_window_hovered():
            return
        dl = imgui.get_window_draw_list()
        wx, wy = imgui.get_window_position()
        w, h = imgui.get_window_size()
        col = imgui.get_color_u32_rgba(*(BAR_GREY[:3] + (0.8,)))
        x1, y1 = wx + w - 4.0, wy + h - 4.0
        for k in (4.0, 8.0, 12.0):
            dl.add_line(x1 - k, y1, x1, y1 - k, col, 1.0)
    except Exception:                               # noqa - only a hint
        pass


class _DrawVert(ctypes.Structure):                  # ImDrawVert of pyimgui 2.0 (imgui 1.82): pos, uv, colour = 20 bytes
    _fields_ = [("x", ctypes.c_float), ("y", ctypes.c_float), ("u", ctypes.c_float), ("v", ctypes.c_float),
                ("col", ctypes.c_uint32)]


def text_cw(imgui, dl, cx, cy, txt, col, scale):
    """Text turned 90 degrees clockwise (read top to bottom), centred on (cx, cy): ImGui cannot turn text, so the
    text is drawn flat and its own new corner points are turned in the draw list.  False when that is not possible."""
    try:
        if ctypes.sizeof(_DrawVert) != 20:
            return False
        imgui.set_window_font_scale(scale)
        tw, th = imgui.calc_text_size(txt)
        wx, wy = imgui.get_window_position()        # drawn flat in the middle of the window first: ImGui leaves out
        ww, wh = imgui.get_window_size()            # letters outside the window, so never draw it flat at the edge
        ox, oy = wx + ww / 2.0, wy + wh / 2.0
        a = dl.vtx_buffer_size
        dl.add_text(ox - tw / 2.0, oy - th / 2.0, col, txt)
        b = dl.vtx_buffer_size
        imgui.set_window_font_scale(1.0)
        if b <= a:
            return True                             # nothing drawn: nothing to turn
        vs = (_DrawVert * b).from_address(dl.vtx_buffer_data)
        for i in range(a, b):
            dx, dy = vs[i].x - ox, vs[i].y - oy
            vs[i].x, vs[i].y = cx - dy, cy + dx     # turned clockwise on screen (y down), then moved to (cx, cy)
        return True
    except Exception:                               # noqa - only the look
        try:
            imgui.set_window_font_scale(1.0)
        except Exception:                           # noqa
            pass
        return False


def bar_frame(imgui, opacity, font, warn=False):
    """The look both bars share: rounded navy panel, text helpers, TarmacSync icon left and TarmacXP icon right.
    Everything scales with the window height (BAR_H = 1:1); the letters also with the text size from the settings.
    Returns dl, c, wx, wy, w, h, s, fs, text, width, lx, rx (lx..rx = the room between the two icons)."""
    dl = imgui.get_window_draw_list()
    c = imgui.get_color_u32_rgba
    wx, wy = imgui.get_window_position()
    w, h = imgui.get_window_size()
    s = max(BAR_MIN_SCALE, h / float(BAR_H))      # one scale for the bar
    fs = s * max(BAR_FONT_MIN, min(BAR_FONT_MAX, font or BAR_FONT)) / 100.0      # the letters: with the bar, times the setting
    a = max(0.0, min(1.0, opacity / 100.0))
    dl.add_rect_filled(wx, wy, wx + w, wy + h, c(*(BAR_NAVY[:3] + (a,))), 18.0 * s)
    if a > 0.05:
        dl.add_rect(wx, wy, wx + w, wy + h, c(*(BAR_EDGE[:3] + (a,))), 18.0 * s, 0, max(1.0, 2.0 * s))

    def text(x, y, txt, col, scale=1.0):
        imgui.set_window_font_scale(scale * fs)
        imgui.set_cursor_screen_pos((x, y))
        imgui.text_colored(txt, *col)
        imgui.set_window_font_scale(1.0)

    def width(txt, scale=1.0):
        imgui.set_window_font_scale(scale * fs)
        tw = imgui.calc_text_size(txt)[0]
        imgui.set_window_font_scale(1.0)
        return tw

    isz = h * 0.78                                  # TarmacSync on the left; right bottom a small "by TarmacXP"
    ipad = (h - isz) / 2.0
    kx, ky, ksz = bar_controls(h)["icon"]           # below the x
    (draw_warning_icon if warn else draw_sync_icon)(dl, c, wx + kx, wy + ky, ksz)
    by = "by TarmacXP"                              # small, vertical along the right edge, turned clockwise
    th = imgui.calc_text_size("A")[1] * fs           # one text size for all text in the bars: fs
    if not text_cw(imgui, dl, wx + w - ipad - th / 2.0, wy + h / 2.0, by, c(*BAR_GREY), fs):
        text(wx + w - ipad - width(by), wy + h - ipad - th, by, BAR_GREY)     # fallback: flat in the corner
    lx = wx + ipad + isz + 10 * s                   # the room stays symmetric, so the progress bar stays in the middle
    rx = wx + w - ipad - isz - 10 * s
    return dl, c, wx, wy, w, h, s, fs, text, width, lx, rx


def bar_geo_default(bounds, at_top=False):
    """First start (left, top, right, bottom): half the screen wide, in the middle; at the bottom, or at the top."""
    left, top, right, bottom = bounds
    w = max(BAR_MIN_W, int((right - left - 2 * BAR_MARGIN) * BAR_DEFAULT))
    h = int(round(BAR_H * BAR_START_SCALE))
    l = left + (right - left - w) // 2
    if at_top:
        return l, top - BAR_MARGIN, l + w, top - BAR_MARGIN - h
    return l, bottom + BAR_MARGIN + h, l + w, bottom + BAR_MARGIN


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


def flight_bar_data(plan, live, prog):
    """What the flight bar shows, as the OBS flight page: None without a plan, else origin, destination, the fields
    (label, value; empty ones left out) and the flown fraction. Built once a second, never in the draw callback."""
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
    return {"origin": plan.get("origin") or "", "destination": plan.get("destination") or "", "fields": fields,
            "frac": flight_fraction(togo, total) if prog else 0.0}


def draw_flight_bar(imgui, d, opacity=BAR_OPACITY, font=BAR_FONT):
    """The flight bar: the fields in a row, below it the progress bar origin > destination with the aircraft on it.
    d = flight_bar_data() or None (then: No flight plan). Draws from cached data only."""
    dl, c, wx, wy, w, h, s, fs, text, width, lx, rx = bar_frame(imgui, opacity, font)
    if not d:
        msg = "No flight plan"
        text(lx + (rx - lx - width(msg)) / 2.0, wy + h / 2.0 - imgui.calc_text_size("A")[1] * fs / 2.0, msg, BAR_GREY)
        return
    top = wy + 10 * s
    fields = list(d["fields"])
    drop = ("AIRCRAFT", "CALLSIGN", "DEP GATE", "ARR GATE", "GS", "ALT")       # what goes first when the bar is narrow
    full = lambda fl: sum(width(lab + " ") + width(val + "   ") for lab, val in fl)
    for lab in drop:
        if full(fields) <= rx - lx:
            break
        fields = [f for f in fields if f[0] != lab]
    xx = lx
    for lab, val in fields:
        text(xx, top, lab + " ", BAR_GREY)
        xx += width(lab + " ")
        text(xx, top, val, BAR_YELLOW if lab == "ARR GATE" else (BAR_BLUE if lab == "CALLSIGN" else BAR_INK))
        xx += width(val + "   ")
    ly = wy + 82 * s
    o, dst = d["origin"], d["destination"]
    x0, x1 = lx + width(o) + 14 * s, rx - width(dst) - 14 * s
    if x1 - x0 < 20 * s:
        x0, x1 = lx + 40 * s, rx - 40 * s
    px = x0 + (x1 - x0) * max(0.0, min(1.0, d["frac"]))
    dl.add_line(x0, ly, x1, ly, c(*BAR_EDGE), 7.0 * s)
    dl.add_line(px, ly, x1, ly, c(*BAR_BLUE), 7.0 * s)       # still to go: blue, as the taxi bar
    dl.add_line(x0, ly, px, ly, c(*BAR_YELLOW), 7.0 * s)     # flown
    dl.add_circle_filled(x0, ly, 9 * s, c(*BAR_YELLOW))
    dl.add_circle_filled(x1, ly, 9 * s, c(*BAR_YELLOW))
    th = imgui.calc_text_size("A")[1] * fs
    text(x0 - 14 * s - width(o), ly - th / 2.0, o, BAR_INK)
    text(x1 + 14 * s, ly - th / 2.0, dst, BAR_INK)
    draw_aircraft(dl, c(*BAR_INK), px, ly, AIRCRAFT_R * s)


def bar_mouse(imgui, wid, grab, tile=False, hits=()):
    """As TarmacPilot's wayfinder: grab the bar anywhere to move it; the bottom right corner resizes it (everything
    inside, the letters too, grows along). The x works when the mouse is pressed and released on it, and never drags.
    A click on the icon minimises the bar, a click on the minimised bar (tile) opens it again; both can be dragged too.
    hits = the taxiways that can be clicked, (x0, y0, x1, y1, number) from the top left corner: also a click, dragging goes on.
    grab = state between frames (None, or mouse, geometry, what). Returns grab, action ("close", "min", "open", the number of
    a taxiway or None)."""
    if grab is None:
        if imgui.is_mouse_clicked(0) and imgui.is_window_hovered():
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
    if not imgui.is_mouse_down(0):
        if what in ("tile", "icon") or isinstance(what, int):
            still = click and tuple(xp.getWindowGeometry(wid)) == (l, t, r, b)
            return None, {"tile": "open", "icon": "min"}.get(what, what) if still else None
        return None, "close" if what == "close" and on_bar_button((nx, ny), (l, t, r, b)) == "close" else None
    if what == "corner":                            # left and top stay, right and bottom follow the mouse
        w = max(BAR_MIN_W, (r - l) + dx)
        h = max(BAR_MIN_H, (t - b) - dy)
        xp.setWindowGeometry(wid, l, t, l + w, t - h)
    elif (what == "move" and (dx or dy)) or ((what in ("tile", "icon") or isinstance(what, int)) and not click):
        xp.setWindowGeometry(wid, l + dx, t + dy, r + dx, b + dy)
    return grab, None


# -- the list of other taxiways: opens at a taxiway of the taxi bar
PICK_SCALE, PICK_ROW, PICK_PAD = 1.25, 26, 8
PICK_TEXT_S, PICK_WAIT_S = 4.0, 30.0                         # a message stays this long; no answer after this long


def pick_rows(pick):
    """[(name, how much longer, runways it crosses)] of an open list; no rows while there is only a message."""
    return [(str(o.get("name") or ""), str(o.get("extra") or ""), "crosses " + " ".join(o["crosses"]) if o.get("crosses") else "")
            for o in pick.get("options") or ()] if pick.get("state") == "list" else []


def pick_head(pick):
    return "Instead of %s:" % pick["name"] if pick.get("state") == "list" else str(pick.get("text") or "")


def pick_geo(pick, bar, hit, bounds):
    """Where the list goes (left, top, right, bottom): at its taxiway, below the bar, or above it when there is no room."""
    rows = pick_rows(pick)
    longest = max([len(pick_head(pick))] + [len(name) + len(extra) + len(cross) + 6 for name, extra, cross in rows])
    w = int(pick.get("width") or longest * 7 * PICK_SCALE + 2 * PICK_PAD + 12)       # measured when it was drawn
    h = int(PICK_ROW * (1 + len(rows)) + 2 * PICK_PAD)
    left = int(bar[0] + (hit[0] + hit[2]) / 2.0 - w / 2.0)
    top = bar[3] - 4 if bar[3] - 4 - h >= bounds[3] else bar[1] + 4 + h
    return bar_on_screen((left, top, left + w, top - h), bounds)


def pick_row_at(pick, mouse, geo):
    """The number of the row under the mouse, or None."""
    if not (geo[0] <= mouse[0] <= geo[2] and geo[3] <= mouse[1] <= geo[1]):
        return None
    row = int((geo[1] - mouse[1] - PICK_PAD) // PICK_ROW) - 1
    return row if 0 <= row < len(pick_rows(pick)) else None


def draw_pick(imgui, pick, over):
    """The list itself: a panel in the style of the bar; the row under the mouse lights up."""
    dl, c = imgui.get_window_draw_list(), imgui.get_color_u32_rgba
    wx, wy = imgui.get_window_position()
    w, h = imgui.get_window_size()
    dl.add_rect_filled(wx, wy, wx + w, wy + h, c(*(BAR_NAVY[:3] + (0.97,))), 8.0)
    dl.add_rect(wx, wy, wx + w, wy + h, c(*BAR_BLUE), 8.0, 0, 1.5)

    def text(x, y, txt, col):
        imgui.set_cursor_screen_pos((x, y))
        imgui.text_colored(txt, *col)
    imgui.set_window_font_scale(PICK_SCALE)
    x, y = wx + PICK_PAD + 4, wy + PICK_PAD + 4
    wide = lambda txt: imgui.calc_text_size(txt)[0] if txt else 0.0
    rows, gap = pick_rows(pick), wide("   ")
    x2 = x + max([wide(r[0]) for r in rows] or [0.0]) + gap          # columns: taxiway | how much longer | crosses
    x3 = x2 + max([wide(r[1]) for r in rows] or [0.0]) + gap
    end = max([x + wide(pick_head(pick)), x3 - gap if rows else x] + [x3 + wide(r[2]) for r in rows if r[2]])
    pick["width"] = int(end - wx + PICK_PAD + 6)
    text(x, y, pick_head(pick), BAR_GREY)
    for i, (name, extra, cross) in enumerate(rows):
        y += PICK_ROW
        if i == over:
            dl.add_rect_filled(wx + 4, y - 4, wx + w - 4, y - 4 + PICK_ROW, c(*BAR_SLATE), 5.0)
        text(x, y, name, BAR_INK)
        text(x2, y, extra, BAR_GREY)
        if cross:
            text(x3, y, cross, BAR_YELLOW)
    imgui.set_window_font_scale(1.0)


def make_bar_window(draw, geo, what):
    """A window without frame or background of its own, in the flight overlay layer: only our panel is drawn."""
    from XPPython3 import xp_imgui
    import imgui
    l, t, r, b = geo
    win = xp_imgui.Window(left=l, top=t, right=r, bottom=b, visible=0, draw=draw, refCon=None,
                          decoration=getattr(xp, "WindowDecorationNone", 0), layer=xp.WindowLayerFlightOverlay)
    try:
        imgui.set_current_context(win.imgui_context)
        st = imgui.get_style()
        st.window_border_size = st.frame_border_size = st.window_rounding = 0.0
        st.window_padding = (0.0, 0.0)
        st.colors[imgui.COLOR_WINDOW_BACKGROUND] = (0.0, 0.0, 0.0, 0.0)
        st.colors[imgui.COLOR_BORDER] = (0.0, 0.0, 0.0, 0.0)
    except Exception as exc:                        # noqa - only the look
        print("TarmacSync: %s style:" % what, exc)
    return win


def on_taxiway(mouse, geo, hits):
    """The number of the clickable taxiway under the mouse, or None."""
    x, y = mouse[0] - geo[0], geo[1] - mouse[1]
    return next((h[4] for h in hits if h[0] <= x <= h[2] and h[1] <= y <= h[3]), None)


def is_now(t, g, prog):
    """Is this piece of the route the yellow one: the taxiway of now?  The same for the taxi bar and the map."""
    here = t.get("here")                            # stand-alone: the taxiway the aircraft is really on
    return (g.get("name") == here) if here else g["from_m"] <= prog < g["to_m"]


def draw_taxi_bar(imgui, t, gs_kt, extra_m=0.0, opacity=BAR_OPACITY, font=BAR_FONT, over=None):
    """TarmacPilot's taxi route as a straight line: blue route still to go, yellow dashed taxi line = taxied, the taxiway you are on is yellow.
    Everything scales with the bar (BAR_H = 1:1); the letters also with the text size from the settings.
    Taxiways that TarmacPilot can change ("change") get a blue edge; over = the one under the mouse.
    Returns them as (x0, y0, x1, y1, number), from the top left corner of the bar; the last one is the aircraft (PLANE)."""
    dl, c, wx, wy, w, h, s, fs, text, width, lx, rx = bar_frame(imgui, opacity, font, bool(t.get("wrong_stand")))
    hits = []

    total = float(t["total_m"])
    prog = min(total, float(t.get("progress_m") or 0) + extra_m)
    head = ("TAXI IN" if t.get("kind") == "arrival" else "TAXI OUT") + (" - " + t["icao"] if t.get("icao") else "")
    st, en = t.get("start") or {}, t.get("end") or {}
    st, en = [[str(e.get(k) or "") for k in ("label", "sub")] for e in (st, en)]
    wrong = t.get("wrong_stand")                    # (the stand the aircraft is on, the stand of the SimBrief plan)
    if wrong:
        st = [wrong[0], "PLAN " + wrong[1]]
    # three rows with the same margin above and below: the data | the progress bar | the taxiway names
    line_h = imgui.calc_text_size("A")[1] * fs
    pad = 12 * s
    top, y1 = wy + pad, wy + h - pad
    y0 = y1 - line_h - 8 * s                        # the boxes of the taxiway names
    ly = (top + line_h + y0) / 2.0                  # the progress bar halfway between the two rows of text
    # two margins: lx and rx. The labels of the line stand on them, so does the data row; the line itself stays in the middle
    side = max(width(q) for q in st + en) + 24 * s
    x0, x1 = lx + side, rx - side
    # the data on one line and in one letter size: left | chrono, time to go, arrival in the middle | right
    right = "TO GO %s%s" % (metres(total - prog), " - %d kt" % gs_kt if gs_kt is not None else "")
    tm = t.get("times") or {}
    parts = [("CHRONO ", tm.get("chrono") or "-"), ("TO GO ", tm.get("ttg") or "-"), ("ARRIVAL ", tm.get("eta") or "-")] if tm else []
    gap, mid = "   ", wx + w / 2.0
    taxied = "TAXIED %s - " % metres(prog)
    widest = lambda: max(width(head + "  LIVE"), width(("TAXIED 99.9 km - " if taxied else "") + "TO GO 99.9 km - 99 kt"))     # fixed: the letters do not change size while taxiing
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
    text(rx - width(right, k), ty, right, BAR_GREY, k)
    xx = mid - width(gap.join(p + q for p, q in parts), k) / 2.0
    for p, q in parts:
        text(xx, ty, p, BAR_GREY, k)
        xx += width(p, k)
        text(xx, ty, q, BAR_INK, k)
        xx += width(q + gap, k)

    x = lambda m: x0 + (x1 - x0) * (m / total)
    px = x(prog)
    dl.add_line(x0, ly, x1, ly, c(*BAR_EDGE), 7.0 * s)
    dl.add_line(px, ly, x1, ly, c(*BAR_BLUE), 7.0 * s)       # the route still to go: solid blue (house style)
    d = x0
    while d < px:                                   # already taxied: the yellow taxi line, dashed
        dl.add_line(d, ly, min(d + 14 * s, px), ly, c(*BAR_YELLOW), 4.0 * s)
        d += 24 * s
    for i, g in enumerate(t.get("segments") or []):
        ga, gb = x(g["from_m"]), x(g["to_m"])
        cur = is_now(t, g, prog)
        done = prog >= g["to_m"]
        if i:
            dl.add_line(ga, ly - 12 * s, ga, ly + 12 * s, c(*BAR_GREY), max(1.0, 2.0 * s))
        name = str(g.get("name") or "")
        tw = width(name)
        can = bool(name and g.get("change"))
        if can:                                     # the whole piece, so one too short for its name can be clicked too
            hits.append((ga - wx, ly - 12 * s - wy, gb - wx, y1 - wy, i))
        if not name or gb - ga < max(40 * s, tw + 16 * s):
            continue
        m = (ga + gb) / 2.0
        dl.add_rect_filled(m - tw / 2 - 8 * s, y0, m + tw / 2 + 8 * s, y1, c(*(BAR_YELLOW if cur else BAR_SLATE if can and i == over else BAR_DARK)), 5.0 * s)
        if not cur:
            dl.add_rect(m - tw / 2 - 8 * s, y0, m + tw / 2 + 8 * s, y1, c(*(BAR_BLUE if can else BAR_SLATE)), 5.0 * s, 0, max(1.0, 2.0 * s))
        text(m - tw / 2, y0 + 4 * s, name, BAR_DARK if cur else (BAR_INK if done else BAR_GREY))
    dl.add_circle_filled(x0, ly, 9 * s, c(*BAR_YELLOW))
    dl.add_circle_filled(x1, ly, 9 * s, c(*BAR_YELLOW))
    for (lab, sub), right_align in ((st, False), (en, True)):       # on the margins, sub text on the row of the taxiway names
        text(rx - width(lab) if right_align else lx, ly - line_h / 2.0, lab, BAR_INK)
        text(rx - width(sub) if right_align else lx, y0 + 4 * s, sub, BAR_RED if wrong and not right_align else BAR_GREY)
    r = AIRCRAFT_R * s
    if over == PLANE:
        dl.add_circle_filled(px, ly, r * 1.25, c(*BAR_SLATE))
    draw_aircraft(dl, c(*BAR_INK), px, ly, r)
    hits.append((px - r - wx, ly - r - wy, px + r - wx, ly + r - wy, PLANE))
    return hits


class State:
    def __init__(self):
        self.lock = threading.Lock()
        self.plan, self.live, self.status = None, None, "starting"
        self.taxi = None                            # the taxi route the bars show now (TarmacPilot's or our own), with times
        self.root, self.aircraft = "", ""           # aircraft: the ICAO type loaded in X-Plane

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
               "taxi": taxi}
        if plan:
            out["plan"] = {k: v for k, v in plan.items() if k != "points"}
            out["plan"]["points"] = [{"ident": p["ident"], "nm": p["nm"], "kind": p["kind"], "label": p["label"]}
                                     for p in plan["points"]]
            if live:
                out["progress"] = progress(plan, live["lat"], live["lon"])
        return out


class Handler(BaseHTTPRequestHandler):
    state = None
    PAGES = {"/flight": "flight.html", "/route": "route.html", "/taxi": "route.html", "/": "index.html"}
    TYPES = {".html": "text/html; charset=utf-8", ".svg": "image/svg+xml", ".js": "text/javascript", ".css": "text/css"}

    def log_message(self, *args):                   # keep X-Plane's log clean
        pass

    def send(self, code, body, ctype):
        self.send_response(code)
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
        name = self.PAGES.get(path, path.lstrip("/"))
        if not re.fullmatch(r"[A-Za-z0-9_\-]+\.(html|svg|js|css)", name):
            return self.send(404, b"not found", "text/plain")
        try:
            with open(os.path.join(WEB, name), "rb") as f:
                body = f.read()
        except OSError:
            return self.send(404, b"not found", "text/plain")
        self.send(200, body, self.TYPES[os.path.splitext(name)[1]])


# ---------------------------------------------------------------- settings (files, no X-Plane calls)
def _int(v, default, lo, hi):
    try:
        return max(lo, min(hi, int(float(v))))
    except (TypeError, ValueError):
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


def imgui_window_class():
    """xp_imgui.Window with the mouse wheel: XPPython3's own Window swallows it, so lists and the settings window
    could not be scrolled."""
    from XPPython3 import xp_imgui
    import imgui

    class WheelWindow(xp_imgui.Window):
        def imguiHandleMouseWheel(self, inWindowID, x, y, wheel, clicks, inRefCon):
            if self.stop or self.imgui_context is None:      # window being closed: its context is gone
                return 1
            try:
                before = imgui.get_current_context()
            except Exception:                       # noqa
                before = None
            try:
                imgui.set_current_context(self.imgui_context)
                io = imgui.get_io()                 # the io of this window's own context, never a stale one
                io.mouse_pos = self.translateToImguiSpace(x, y)
                if wheel == 0:
                    io.mouse_wheel += clicks
                elif hasattr(io, "mouse_wheel_horizontal"):
                    io.mouse_wheel_horizontal += clicks
            except Exception:                       # noqa - never break X-Plane over a scroll
                pass
            finally:
                if before is not None:              # other imgui windows (TarmacPilot, ...) keep their context
                    try:
                        imgui.set_current_context(before)
                    except Exception:               # noqa
                        pass
            return 1

    return WheelWindow


def empty_selection(key=None):
    return {"key": key, "dep": {}, "arr": {}, "remarks_done": False}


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
        self.retry_at = None
        self.flown = None                           # the plan that has been flown: its departure stand no longer counts
        self.on_stand = False
        self.plan_source = None
        self.menu = None
        self.label_dirty = False
        self.bar_win = None
        self.bar_taxi = None
        self.bar_gs = None
        self.bar_shown = False
        self.in_air = False
        self.bar_grab = None
        self.bar_geo_now = ""
        self.bar_next = 0.0
        self.fbar_win, self.fbar_data, self.fbar_shown, self.fbar_grab = None, None, False, None
        self.bar_hits, self.pick, self.pick_was, self.pick_n = [], None, None, 0      # the list of other taxiways
        self.pick_win, self.pick_shown = None, False
        self.plane_hit = None                       # where the aircraft is on the taxi bar: a click opens the map
        self.map_options = (None, set())            # (route, the other taxiways its lists gave): named on the map
        self.map_win, self.map_line, self.maps = None, (None, None), {}      # maps: ICAO -> airmap.read(), "loading" or None
        self.fbar_geo_now, self.fbar_next = "", 0.0
        self.cfg = {}
        self.sel = empty_selection()
        self.airports = {}                          # ICAO -> airport dict, "loading" or None (not in apt.dat)
        self.alone = standalone.Standalone()
        self.clock = standalone.Clock()
        self.set_win = None
        self.set_closing = False
        self.imgui = None

    # -- files
    def prf_path(self, name):
        return os.path.join(self.root, "Output", "preferences", name)

    def load_cfg(self):
        own = read_prefs(self.prf_path("TarmacSync.prf"), OWN_KEYS)
        tp_on = own.get("tarmacpilot", "1") != "0" and os.path.isfile(TP_PLUGIN)
        self.cfg = {"simbrief_id": own.get("simbrief_id", ""), "host": own.get("host", HOST), "port": own.get("port", ""),
                    "sim_bar": own.get("sim_bar", "1") != "0", "tarmacpilot": tp_on,
                    "bar_opacity": _int(own.get("bar_opacity"), BAR_OPACITY, 10, 100), "bar_geo": own.get("bar_geo", ""),
                    "bar_font": _int(own.get("bar_font"), BAR_FONT, BAR_FONT_MIN, BAR_FONT_MAX),
                    "flight_bar": own.get("flight_bar", "0") == "1",
                    "fbar_opacity": _int(own.get("fbar_opacity"), BAR_OPACITY, 10, 100), "fbar_geo": own.get("fbar_geo", ""),
                    "fbar_font": _int(own.get("fbar_font"), BAR_FONT, BAR_FONT_MIN, BAR_FONT_MAX),
                    "bar_min": own.get("bar_min", "0") == "1", "fbar_min": own.get("fbar_min", "0") == "1",
                    "map_open": own.get("map_open", "0") == "1", "map_zoom": _int(own.get("map_zoom"), 0, 0, int(airmap.MAX_M))}

    def save_cfg(self, **values):
        try:
            write_prefs(self.prf_path("TarmacSync.prf"), values)
            seen = self.__dict__.get("prf_seen")
            if seen:
                for key in self.BAR_SWITCHES:
                    if key in values:
                        seen[key] = str(values[key])
        except OSError as exc:
            print("TarmacSync: settings not saved:", exc)

    def tp_simbrief_id(self):
        return read_prefs(self.prf_path("TarmacPilot.prf"), ("simbrief_id",)).get("simbrief_id", "")

    def pilot_id(self):
        own = self.cfg.get("simbrief_id", "")
        return own or (self.tp_simbrief_id() if self.cfg.get("tarmacpilot") else "")

    def prefs(self):                                # kept for older callers: the address settings
        return {"host": self.cfg.get("host", HOST), "port": self.cfg.get("port", "")}

    def sel_path(self):
        return os.path.join(self.root, "Output", "TarmacSync", "selection.json")

    def load_sel(self):
        try:
            with open(self.sel_path(), encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("dep"), dict) and isinstance(data.get("arr"), dict):
                self.sel = data
        except (OSError, ValueError):
            pass

    def save_sel(self):
        try:
            os.makedirs(os.path.dirname(self.sel_path()), exist_ok=True)
            tmp = self.sel_path() + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.sel, f)
            os.replace(tmp, self.sel_path())
        except OSError as exc:
            print("TarmacSync: choices not saved:", exc)

    def own_file(self):
        return os.path.join(self.root, "Output", "TarmacSync", "simbrief_latest.xml")

    def load_newest_plan(self):
        """The newest OFP: our own download, or any SimBrief XML in Output/FMS plans (TarmacPilot keeps one there)."""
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
                self.plan_source = path
                self.label_dirty = True             # the menu label is written in the flight loop (X-Plane calls only there)
                return True
        return False

    def fetch(self):
        """Download the latest SimBrief OFP (worker thread, no X-Plane calls). A broken download is tried once more."""
        pid = self.pilot_id()
        if not pid.isdigit():
            with self.state.lock:
                self.state.status = "no SimBrief Pilot ID: type it in Plugins > TarmacSync > Settings"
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

    # -- airports (apt.dat in the background)
    def airport(self, icao):
        icao = (icao or "").strip().upper()
        if not icao:
            return None
        if icao not in self.airports:
            self.airports[icao] = "loading"

            def work():
                try:
                    data = aptdata.load(self.root, icao)
                except Exception as exc:            # noqa - a broken apt.dat never stops X-Plane
                    print("TarmacSync: airport %s not read: %s" % (icao, exc))
                    data = None
                self.airports[icao] = data
            threading.Thread(target=work, name="TarmacSync-apt-" + icao, daemon=True).start()
        return self.airports[icao]

    def side_icao(self, side):
        plan = self.state.plan
        own = (self.sel.get(side) or {}).get("icao")
        return own or (plan and plan["origin" if side == "dep" else "destination"]) or ""

    def ready_airport(self, side):
        a = self.airport(self.side_icao(side))
        return a if isinstance(a, dict) else None

    def follow_plan(self):
        """A new flight plan: new choices; the gates from the dispatcher remarks are filled in once the airports are read."""
        plan = self.state.plan
        key = plan.get("generated") or "%s-%s" % (plan["origin"], plan["destination"]) if plan else None
        if key and self.sel.get("key") != key:
            self.sel = empty_selection(key)
            self.alone = standalone.Standalone()
            self.save_sel()
        if plan and not self.sel.get("remarks_done"):
            dep, arr = self.airport(self.side_icao("dep")), self.airport(self.side_icao("arr"))
            if dep == "loading" or arr == "loading":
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
        return None if plan.get("dep_picked") else aptdata.wrong_stand(apt, plan.get("dep_gate"), live["lat"], live["lon"], live["hdg"])

    # -- the taxi route the bars show
    def taxi_now(self, live, local_s):
        t = read_taxi(self.root) if self.cfg.get("tarmacpilot") else None
        if t and t.get("total_m"):
            t = dict(t, source="tarmacpilot")
        else:
            t = self.alone.update(live, self.sel, self.ready_airport("dep"), self.ready_airport("arr"))
        wrong = self.stand_check(live)
        if not t or not t.get("total_m"):
            return None
        if wrong and t.get("kind") == "departure":
            t["wrong_stand"] = wrong
        left = max(0.0, float(t["total_m"]) - float(t.get("progress_m") or 0.0))
        key = (t.get("kind"), t.get("icao"), (t.get("end") or {}).get("label"))
        t["times"] = self.clock.times(key, left, float(live.get("gs_kt") or 0) if live else 0.0, local_s)
        return t

    # -- X-Plane
    def XPluginStart(self):
        self.root = xp.getSystemPath()
        self.state.root = self.root
        self.load_cfg()
        self.load_sel()
        for key, name in (("lat", "sim/flightmodel/position/latitude"), ("lon", "sim/flightmodel/position/longitude"),
                          ("elev", "sim/flightmodel/position/elevation"), ("gs", "sim/flightmodel/position/groundspeed"),
                          ("hdg", "sim/flightmodel/position/true_psi"), ("ias", "sim/flightmodel/position/indicated_airspeed"),
                          ("vs", "sim/flightmodel/position/vh_ind_fpm"), ("gnd", "sim/flightmodel/failures/onground_any"),
                          ("local", "sim/time/local_time_sec"), ("acf", "sim/aircraft/view/acf_ICAO")):
            self.refs[key] = xp.findDataRef(name)
        self.cmd = xp.createCommand("tarmacsync/fetch", "TarmacSync: fetch SimBrief flight plan")
        xp.registerCommandHandler(self.cmd, self.cmd_cb, 1, None)
        self.cmd_set = xp.createCommand("tarmacsync/settings", "TarmacSync: settings window")
        xp.registerCommandHandler(self.cmd_set, self.cmd_cb, 1, None)
        pm = xp.findPluginsMenu()
        self.menu_item = xp.appendMenuItem(pm, NAME, 0)
        self.menu = xp.createMenu(NAME, pm, self.menu_item, self.menu_cb, None)
        xp.appendMenuItem(self.menu, "Settings...", 4)       # everything else is in the settings window
        return self.Name, self.Sig, self.Desc

    def bar_wanted(self):
        return bool(self.cfg.get("sim_bar", True))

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
        setattr(self, p + "_geo_now", "%d %d %d %d" % tuple(geo))

    def bar_remember(self, p):
        """Once a second: a new size or place is saved, so the next flight starts with it. Of a minimised bar only the
        place is new: the size of the square never replaces the size of the bar."""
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
        self.bar_place(p)

    def bar_controls_draw(self, p, imgui):
        """Mouse and buttons, after the bar itself is drawn. The x only switches the setting: the loop hides the window
        (never do that inside its own draw callback)."""
        win, tile = getattr(self, p + "_win"), bool(self.cfg.get(p + "_min"))
        if not tile:
            draw_bar_buttons(imgui, win.windowID)
            draw_bar_grip(imgui)
        grab, action = bar_mouse(imgui, win.windowID, getattr(self, p + "_grab"), tile,
                                 [self.plane_hit] * bool(self.plane_hit) + self.bar_hits if p == "bar" else ())
        setattr(self, p + "_grab", grab)
        if p == "bar" and grab is not None:
            self.pick_press()                       # any click on the bar closes the list
            if self.map_win is not None and not tile:       # the map hangs on the bar while it is dragged or resized
                self.map_win.place(self.map_geo())
        if action == PLANE:
            self.map_toggle()
            return
        if isinstance(action, int):
            self.pick_open(action)
            return
        if p == "bar" and grab is None:
            self.pick_was = None
        if action == "close":
            self.bar_remember(p)
            self.settings_act("sim_bar" if p == "bar" else "flight_bar", False)
        elif action:
            self.bar_minimise(p, action == "min")

    def bar_make(self):
        geo = self.bar_geo_show("bar")
        self.bar_win = make_bar_window(self.bar_draw, geo, "taxi bar")
        self.bar_geo_now = "%d %d %d %d" % tuple(geo)

    # -- flight bar (the sibling of the taxi bar: progress origin > destination; own settings, own place)
    def fbar_geo_default(self):
        """First start: at the top in the middle, so it does not cover the taxi bar at the bottom."""
        return bar_geo_default(xp.getScreenBoundsGlobal(), at_top=True)

    def fbar_make(self):
        geo = self.bar_geo_show("fbar")
        self.fbar_win = make_bar_window(self.fbar_draw, geo, "flight bar")
        self.fbar_geo_now = "%d %d %d %d" % tuple(geo)

    def fbar_draw(self, windowID, refCon):
        if not self.cfg.get("flight_bar"):          # just closed: nothing to see until the loop hides the window
            return
        try:
            import imgui
            opacity = self.cfg.get("fbar_opacity", BAR_OPACITY)
            if self.cfg.get("fbar_min"):
                draw_bar_tile(imgui, opacity)
            else:
                draw_flight_bar(imgui, self.fbar_data, opacity, self.cfg.get("fbar_font", BAR_FONT))
            self.bar_controls_draw("fbar", imgui)
        except Exception as exc:                    # noqa - never break X-Plane over a picture
            print("TarmacSync: flight bar:", exc)
            self.cfg["flight_bar"] = False
            self.fbar_data = None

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

    def fbar_tick(self, live):
        """Once a second: the flight bar's data from the plan and the live position (cached for the draw callback)."""
        now = time.time()
        if now < self.fbar_next:
            return
        self.fbar_next = now + 1.0
        show = bool(self.cfg.get("flight_bar", False)) and self.in_air     # the flight bar: from take-off to touchdown
        if show:
            plan = self.state.plan
            try:
                self.fbar_data = flight_bar_data(plan, live, progress(plan, live["lat"], live["lon"]) if plan and live else None)
            except Exception:                       # noqa
                self.fbar_data = None
        if show and self.fbar_win is None:
            try:
                self.fbar_make()
            except Exception as exc:                # noqa - no ImGui in this XPPython3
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
        if not t or not self.bar_wanted():
            return
        try:
            import imgui
            if self.cfg.get("bar_min"):
                draw_bar_tile(imgui, self.cfg.get("bar_opacity", BAR_OPACITY), bool((self.bar_taxi or {}).get("wrong_stand")))
                self.bar_controls_draw("bar", imgui)
                return
            gs_ms = max(0.0, xp.getDataf(self.refs["gs"]))     # every frame: the bar moves with the aircraft
            extra = 0.0 if t.get("here") else min(30.0, gs_ms * max(0.0, time.time() - float(t.get("t", 0))))
            wid = self.bar_win.windowID
            hits = [self.plane_hit] * bool(self.plane_hit) + self.bar_hits
            over = on_taxiway(xp.getMouseLocationGlobal(), xp.getWindowGeometry(wid), hits) if hits and imgui.is_window_hovered() else None
            hits = draw_taxi_bar(imgui, t, round(gs_ms * 3600 / NM), extra, self.cfg.get("bar_opacity", BAR_OPACITY),
                                 self.cfg.get("bar_font", BAR_FONT), over)
            self.bar_hits, self.plane_hit = hits[:-1], hits[-1]
            self.bar_controls_draw("bar", imgui)
        except Exception as exc:                    # noqa - never break X-Plane over a picture
            print("TarmacSync: taxi bar:", exc)
            self.bar_taxi = None

    # -- the map: a click on the aircraft in the taxi bar unfolds it under the bar, another click closes it
    def map_toggle(self):
        """Only the switch: the loop opens and closes the window (never do that inside a draw callback)."""
        self.cfg["map_open"] = not self.cfg.get("map_open")
        self.save_cfg(map_open="1" if self.cfg["map_open"] else "0")
        try:
            xp.setFlightLoopCallbackInterval(self.loop, -1.0, 1, None)       # now, not half a second later
        except Exception:                           # noqa - then with the next loop
            pass

    def map_geo(self):
        return airmap.window_geo(tuple(xp.getWindowGeometry(self.bar_win.windowID)), xp.getScreenBoundsGlobal())

    def map_size(self):
        """The letters on the map grow with the bar and with its text setting."""
        l, t, r, b = xp.getWindowGeometry(self.bar_win.windowID)
        return (t - b) / 68.0 * self.cfg.get("bar_font", BAR_FONT) / float(BAR_FONT)

    def map_here(self):
        r = self.refs
        return xp.getDatad(r["lat"]), xp.getDatad(r["lon"]), xp.getDataf(r["hdg"])

    def map_zoomed(self, half_m):
        self.cfg["map_zoom"] = int(half_m)          # saved when the map closes, not at every step of the wheel

    def map_close(self):
        win, self.map_win = self.map_win, None
        if win is not None:
            win.close()
            self.save_cfg(map_zoom=str(self.cfg.get("map_zoom", 0)))

    def airport_map(self, icao):
        """The map of an airport (read in the background), "loading", or None when there is nothing to draw."""
        airport = self.airport(icao)
        if not isinstance(airport, dict):
            return airport
        if icao not in self.maps:
            self.maps = {icao: "loading"}           # one airport at a time is enough

            def work():
                try:
                    data = airmap.read(self.root, airport)
                except Exception as exc:            # noqa - a strange apt.dat never stops X-Plane
                    print("TarmacSync: map of %s not read: %r" % (icao, exc))
                    data = None
                if icao in self.maps:
                    self.maps[icao] = data
            threading.Thread(target=work, name="TarmacSync-map-" + icao, daemon=True).start()
        return self.maps.get(icao)

    def map_route(self, t):
        """The line TarmacPilot follows, when it belongs to the route on the bar; read again only when the file is new."""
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
        t = self.bar_taxi
        if not (t and self.cfg.get("map_open") and self.bar_shown and not self.cfg.get("bar_min")):
            self.map_close()
            return
        if self.map_win is None:
            self.map_win = airmap.MapWindow(self.map_geo(), self.map_here, self.map_zoomed, self.cfg.get("map_zoom") or None,
                                            lambda: self.cfg.get("bar_opacity", BAR_OPACITY), self.map_size)
        self.map_win.place(self.map_geo())
        data = self.airport_map((t.get("icao") or "").strip().upper())
        self.map_win.text = "Reading the airport..." if data == "loading" else "No map of this airport"
        rwy = next((str(e.get("label") or "")[4:] for e in (t.get("start") or {}, t.get("end") or {})
                    if str(e.get("label") or "").startswith("RWY ")), "")
        self.map_win.show(data if isinstance(data, dict) else None, self.map_route(t),
                          tuple(str(g.get("name") or "") for g in t.get("segments") or ()), rwy,
                          tuple(sorted(self.map_options[1])) if self.map_options[0] == t.get("route_id") else (),
                          next((str(g.get("name") or "") for g in t.get("segments") or () if is_now(t, g, float(t.get("progress_m") or 0))), ""))

    # -- another taxiway: click it in the taxi bar, pick from the list; TarmacPilot plans the rest of the route again
    def pick_press(self):
        if self.pick:
            self.pick_was, self.pick = (self.pick["route"], self.pick["box"]), None

    def pick_open(self, number):
        """A click on a taxiway: ask TarmacPilot what can be taken there.  A second click on the same one closes the list."""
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
                     "state": "ask", "text": "One moment..."}
        self.pick_send(None)

    def pick_send(self, name):
        self.pick_n = max(self.pick_n + 1, int(time.time() * 10))        # never a number of before a restart
        self.pick.update(n=self.pick_n, since=time.time())
        write_ask(self.root, {"t": time.time(), "n": self.pick_n, "route": self.pick["route"], "box": self.pick["box"], "pick": name})

    def pick_tick(self):
        """Several times a second while a list is open: the answer of TarmacPilot, the window, closing by itself."""
        pick, now = self.pick, time.time()
        if pick and (self.bar_taxi is None or self.cfg.get("bar_min") or not self.bar_shown):
            pick = self.pick = None
        if pick:
            if pick["state"] in ("ask", "busy"):
                got = read_answer(self.root, pick["n"])
                if got and got.get("state") != pick["state"]:
                    pick.pop("width", None)
                    pick.update(state=got.get("state"), text=got.get("text") or "", options=got.get("options") or [], since=now)
                    if self.map_options[0] != pick["route"]:
                        self.map_options = (pick["route"], set())
                    self.map_options[1].update(str(o.get("name") or "") for o in pick["options"])
                elif now - pick["since"] > PICK_WAIT_S:
                    pick.update(state="no", text="No answer from TarmacPilot", since=now)
            geo = pick_geo(pick, xp.getWindowGeometry(self.bar_win.windowID), pick["hit"], xp.getScreenBoundsGlobal())
            seg = next((g for g in self.bar_taxi.get("segments") or () if g["from_m"] == pick["box"]), {})
            stale = pick["state"] == "list" and (self.bar_taxi.get("route_id") != pick["route"] or not seg.get("change"))
            if stale or pick["state"] == "done" or (pick["state"] == "no" and now - pick["since"] > PICK_TEXT_S):
                pick = self.pick = None             # another route, the junction is too near now, or it is done
        shown = bool(pick) and pick["state"] != "busy"       # chosen: the list closes at once; only a refusal shows again
        if shown:
            if self.pick_win is None:
                self.pick_win = make_bar_window(self.pick_draw, geo, "taxiway list")
            if tuple(xp.getWindowGeometry(self.pick_win.windowID)) != tuple(geo):
                xp.setWindowGeometry(self.pick_win.windowID, *geo)
        if self.pick_win is not None and shown != self.pick_shown:
            self.pick_shown = shown
            xp.setWindowIsVisible(self.pick_win.windowID, 1 if shown else 0)
            if shown:
                xp.bringWindowToFront(self.pick_win.windowID)

    def pick_draw(self, windowID, refCon):
        pick = self.pick
        if not pick or pick["state"] == "busy":
            return
        try:
            import imgui
            over = pick_row_at(pick, xp.getMouseLocationGlobal(), xp.getWindowGeometry(windowID)) if imgui.is_window_hovered() else None
            draw_pick(imgui, pick, over)
            if over is not None and imgui.is_mouse_clicked(0):
                name = pick_rows(pick)[over][0]
                pick.pop("width", None)
                pick.update(state="busy", text="New route over %s..." % name)
                self.pick_send(name)
        except Exception as exc:                    # noqa - never break X-Plane over a list
            print("TarmacSync: taxiway list:", exc)
            self.pick = None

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
            seen.update(sim_bar=own.get("sim_bar", "1"), flight_bar=own.get("flight_bar", "0"))
            return
        for key, default in (("sim_bar", "1"), ("flight_bar", "0")):
            value = own.get(key, default)
            if value != seen.get(key):
                seen[key] = value
                self.cfg[key] = (value != "0") if key == "sim_bar" else (value == "1")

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
        try:
            self.follow_plan()
            t = self.taxi_now(live, local_s)
        except Exception as exc:                    # noqa - the taxi bar never stops X-Plane
            if not getattr(self, "taxi_err_logged", False):
                self.taxi_err_logged = True
                import traceback
                print("TarmacSync: taxi route failed:\n" + traceback.format_exc())
            t = None
        with self.state.lock:
            self.state.taxi = t
        self.bar_taxi = t if t and self.bar_wanted() and not self.in_air else None   # the taxi bar: on the ground
        self.bar_gs = live["gs_kt"] if live else None
        show = self.bar_taxi is not None
        if show and self.bar_win is None:
            try:
                self.bar_make()
            except Exception as exc:                # noqa - no ImGui in this XPPython3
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
        """The plan is shown in the settings window; the menu only has Settings..."""
        return

    # -- the settings window
    def open_settings(self):
        if self.set_win is not None:
            closing = self.set_closing
            self.close_settings()
            if not closing:
                return
        try:
            from XPPython3 import xp_imgui
            import imgui
            left, top, right, bottom = xp.getScreenBoundsGlobal()
            w, h = settings_ui.WINDOW_W, settings_ui.WINDOW_H
            x, y = (left + right) // 2 - w // 2, top - 120
            self.imgui = imgui
            self.set_win = imgui_window_class()(left=x, top=y, right=x + w, bottom=y - h, visible=1, draw=self.settings_draw,
                                           refCon=None, decoration=getattr(xp, "WindowDecorationRoundRectangle", 1),
                                           layer=xp.WindowLayerFloatingWindows)
            self.set_win.setTitle("TarmacSync settings")
        except Exception as exc:                    # noqa
            self.set_win = None
            print("TarmacSync: settings window not available:", exc)

    def close_settings(self):
        win, self.set_win, self.set_closing = self.set_win, None, False
        if win is not None:
            try:
                win.delete()
            except Exception:                       # noqa
                pass

    def settings_draw(self, windowID, refCon):
        if self.set_closing:
            return
        try:
            settings_ui.draw(self.imgui, SettingsView(self), self.settings_act)
        except Exception:                           # noqa
            if not getattr(self, "set_err_logged", False):
                self.set_err_logged = True
                import traceback
                print("TarmacSync: settings window failed:\n" + traceback.format_exc())

    def settings_act(self, name, value):
        if name == "close":                         # pressed while ImGui is drawing this window: deleting it here crashes X-Plane
            self.set_closing = True
            try:
                xp.setWindowIsVisible(self.set_win.windowID, 0)
            except Exception:                       # noqa - the flight loop deletes it anyway
                pass
        elif name == "fetch":
            self.start_fetch()
        elif name == "simbrief_id":
            self.cfg["simbrief_id"] = value
            self.save_cfg(simbrief_id=value)
            if value:
                self.start_fetch()
        elif name == "tarmacpilot":
            self.cfg["tarmacpilot"] = bool(value) and os.path.isfile(TP_PLUGIN)
            self.save_cfg(tarmacpilot="1" if self.cfg["tarmacpilot"] else "0")
        elif name == "sim_bar":
            self.cfg["sim_bar"] = bool(value)
            self.save_cfg(sim_bar="1" if value else "0")
            self.bar_next = 0.0
        elif name == "bar_opacity":
            self.cfg["bar_opacity"] = _int(value, BAR_OPACITY, 10, 100)
        elif name == "bar_opacity_save":
            self.save_cfg(bar_opacity=str(self.cfg.get("bar_opacity", BAR_OPACITY)))
        elif name == "bar_font":
            self.cfg["bar_font"] = _int(value, BAR_FONT, BAR_FONT_MIN, BAR_FONT_MAX)
        elif name == "bar_font_save":
            self.save_cfg(bar_font=str(self.cfg.get("bar_font", BAR_FONT)))
        elif name == "bar_reset":
            self.cfg.update(bar_geo="", bar_min=False)
            self.save_cfg(bar_geo="", bar_min="0")
            if self.bar_win is not None:
                self.bar_place("bar")
        elif name == "flight_bar":
            self.cfg["flight_bar"] = bool(value)
            self.save_cfg(flight_bar="1" if value else "0")
            self.fbar_next = 0.0
        elif name == "fbar_opacity":
            self.cfg["fbar_opacity"] = _int(value, BAR_OPACITY, 10, 100)
        elif name == "fbar_opacity_save":
            self.save_cfg(fbar_opacity=str(self.cfg.get("fbar_opacity", BAR_OPACITY)))
        elif name == "fbar_font":
            self.cfg["fbar_font"] = _int(value, BAR_FONT, BAR_FONT_MIN, BAR_FONT_MAX)
        elif name == "fbar_font_save":
            self.save_cfg(fbar_font=str(self.cfg.get("fbar_font", BAR_FONT)))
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
                if field == "icao":
                    for k in ("gate", "rwy", "hp", "exit", "stand"):
                        s.pop(k, None)
                self.alone.reset()
                self.save_sel()

    def XPluginEnable(self):
        Handler.state = self.state
        self.server = None
        for host in dict.fromkeys((self.host(), HOST)):     # configured address first, this computer as fallback
            try:
                self.server = ThreadingHTTPServer((host, self.port()), Handler)
            except OSError as exc:
                print("TarmacSync: web server could not start on %s:%d: %s" % (host, self.port(), exc))
                continue
            self.server.daemon_threads = True
            threading.Thread(target=self.server.serve_forever, name="TarmacSync-web", daemon=True).start()
            print("TarmacSync %s: OBS pages on http://%s:%d/flight and /taxi" % (VERSION, host, self.port()))
            break
        self.load_newest_plan()
        self.set_label()
        self.start_fetch()
        xp.registerFlightLoopCallback(self.loop, LOOP_S, None)
        return 1

    def XPluginDisable(self):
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
        xp.unregisterCommandHandler(self.cmd, self.cmd_cb, 1, None)
        xp.unregisterCommandHandler(self.cmd_set, self.cmd_cb, 1, None)
        if self.menu is not None:
            xp.destroyMenu(self.menu)
            self.menu = None
            try:
                xp.removeMenuItem(xp.findPluginsMenu(), self.menu_item)
            except Exception:                       # noqa - older XPPython3
                pass

    def XPluginReceiveMessage(self, inFrom, inMessage, inParam):
        """Another airport or another aircraft: read the newest SimBrief plan at once."""
        if inMessage == getattr(xp, "MSG_AIRPORT_LOADED", -1) or (inMessage == getattr(xp, "MSG_PLANE_LOADED", -1) and not inParam):
            self.flown = None
            if time.time() - self.last_fetch > 10.0:
                self.start_fetch()

    def cmd_cb(self, cmdRef, phase, refCon):
        if phase == xp.CommandBegin:
            if cmdRef == self.cmd_set:
                self.open_settings()
            else:
                self.start_fetch()
        return 1

    def menu_cb(self, menuRef, itemRef):
        if itemRef == 4:
            self.open_settings()

    def loop(self, since, elapsed, counter, ref):
        if self.set_closing:
            self.close_settings()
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
        with self.state.lock:
            self.state.live = live
        self.in_air = self.phase(live["on_ground"])
        self.bar_tick(live)
        self.fbar_tick(live)
        try:
            self.map_tick()
        except Exception as exc:                    # noqa - the bar goes on without the map
            print("TarmacSync: map:", repr(exc))
            self.cfg["map_open"] = False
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
        return min(LOOP_S, 0.1) if self.pick or self.pick_shown else LOOP_S


class SettingsView:
    """What the settings window shows (settings_ui.draw reads these names)."""

    def __init__(self, pi):
        self.pi = pi
        self.simbrief_id = pi.cfg.get("simbrief_id", "")
        self.tp_available = os.path.isfile(TP_PLUGIN)
        self.tp_simbrief_id = pi.tp_simbrief_id() if pi.cfg.get("tarmacpilot") and not self.simbrief_id else ""
        self.tarmacpilot = bool(pi.cfg.get("tarmacpilot"))
        self.sim_bar = pi.bar_wanted()
        self.bar_opacity = pi.cfg.get("bar_opacity", BAR_OPACITY)
        self.bar_font = pi.cfg.get("bar_font", BAR_FONT)
        self.flight_bar = bool(pi.cfg.get("flight_bar", False))
        self.fbar_opacity = pi.cfg.get("fbar_opacity", BAR_OPACITY)
        self.fbar_font = pi.cfg.get("fbar_font", BAR_FONT)
        self.plan = pi.state.plan
        self.status = pi.state.status
        self.sel = pi.sel
        t = read_taxi(pi.root) if self.tarmacpilot else None
        self.tp_taxi = t if t and t.get("total_m") else None
        base = "http://%s:%d" % (pi.host(), pi.port())
        self.obs_urls = (("Flight bar", base + "/flight"), ("Taxi bar", base + "/taxi"))

    def airport(self, icao):
        return self.pi.airport(icao)

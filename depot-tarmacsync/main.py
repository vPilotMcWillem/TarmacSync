# PI_TarmacSync.py - TarmacSync for XPPython3 (X-Plane 12).
#
# The taxi bar inside X-Plane: while TarmacPilot shows a taxi route, a bar at the bottom of the screen shows it
# as a straight line, live: the blue route still to go, the yellow dashed taxi line already taxied, the taxiway
# you are on, and the distance taxied and to go. Menu: Plugins > TarmacSync > Taxi bar in X-Plane.
# "sim_bar 0" in Output/preferences/TarmacSync.prf: off by default. Nothing here changes TarmacPilot or the flight.
import json
import os
import time

try:
    import xp
except ImportError:                                 # outside X-Plane (tests)
    xp = None

VERSION = "1.1.0"
NAME = "TarmacSync"
LOOP_S = 0.5
NM = 1852.0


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


# -- The taxi bar inside X-Plane (Dear ImGui: its draw lists show in X-Plane 12, plain OpenGL does not)
def _rgba(h, a=1.0):
    return (int(h[1:3], 16) / 255.0, int(h[3:5], 16) / 255.0, int(h[5:7], 16) / 255.0, a)


BAR_NAVY, BAR_EDGE = _rgba("#16243F", 0.92), _rgba("#2C4170")
BAR_YELLOW, BAR_BLUE = _rgba("#FFB323"), _rgba("#3D8BFF")
BAR_INK, BAR_GREY, BAR_SLATE = _rgba("#EDFAFF"), _rgba("#B3BCBD"), _rgba("#4A5568")
BAR_DARK, BAR_GREEN = _rgba("#0A0F1C"), _rgba("#23C16B")
BAR_H, BAR_MARGIN = 118, 36


def metres(m):
    return "%.1f km" % (m / 1000.0) if m >= 1000 else "%d m" % (round(m / 10.0) * 10)


def draw_taxi_bar(imgui, t, gs_kt, extra_m=0.0):
    """TarmacPilot's taxi route as a straight line: blue route still to go, yellow dashed taxi line = taxied, the taxiway you are on is yellow."""
    dl = imgui.get_window_draw_list()
    c = imgui.get_color_u32_rgba
    wx, wy = imgui.get_window_position()
    w, h = imgui.get_window_size()
    dl.add_rect_filled(wx, wy, wx + w, wy + h, c(*BAR_NAVY), 18.0)
    dl.add_rect(wx, wy, wx + w, wy + h, c(*BAR_EDGE), 18.0, 0, 2.0)

    def text(x, y, s, col, scale=1.0):
        imgui.set_window_font_scale(scale)
        imgui.set_cursor_screen_pos((x, y))
        imgui.text_colored(s, *col)
        imgui.set_window_font_scale(1.0)

    def width(s, scale=1.0):
        imgui.set_window_font_scale(scale)
        tw = imgui.calc_text_size(s)[0]
        imgui.set_window_font_scale(1.0)
        return tw

    total = float(t["total_m"])
    prog = min(total, float(t.get("progress_m") or 0) + extra_m)
    head = ("TAXI IN" if t.get("kind") == "arrival" else "TAXI OUT") + (" - " + t["icao"] if t.get("icao") else "")
    text(wx + 22, wy + 10, head, BAR_GREY)
    text(wx + 22 + width(head) + 12, wy + 10, "LIVE", BAR_GREEN)
    right = "TAXIED %s - TO GO %s%s" % (metres(prog), metres(total - prog), " - %d kt" % gs_kt if gs_kt is not None else "")
    text(wx + w - 22 - width(right), wy + 10, right, BAR_GREY)

    x0, x1, ly = wx + 190, wx + w - 190, wy + 56
    x = lambda m: x0 + (x1 - x0) * (m / total)
    px = x(prog)
    dl.add_line(x0, ly, x1, ly, c(*BAR_EDGE), 7.0)
    dl.add_line(px, ly, x1, ly, c(*BAR_BLUE), 7.0)           # the route still to go: solid blue (house style)
    d = x0
    while d < px:                                   # already taxied: the yellow taxi line, dashed
        dl.add_line(d, ly, min(d + 14, px), ly, c(*BAR_YELLOW), 4.0)
        d += 24
    for i, g in enumerate(t.get("segments") or []):
        a, b = x(g["from_m"]), x(g["to_m"])
        cur = g["from_m"] <= prog < g["to_m"]
        done = prog >= g["to_m"]
        if i:
            dl.add_line(a, ly - 12, a, ly + 12, c(*BAR_GREY), 2.0)
        name = str(g.get("name") or "")
        if not name or b - a < 40:
            continue
        tw = width(name, 1.3)
        m = (a + b) / 2.0
        dl.add_rect_filled(m - tw / 2 - 8, ly + 18, m + tw / 2 + 8, ly + 44, c(*(BAR_YELLOW if cur else BAR_DARK)), 5.0)
        if not cur:
            dl.add_rect(m - tw / 2 - 8, ly + 18, m + tw / 2 + 8, ly + 44, c(*BAR_SLATE), 5.0, 0, 2.0)
        text(m - tw / 2, ly + 22, name, BAR_DARK if cur else (BAR_INK if done else BAR_GREY), 1.3)
    dl.add_circle_filled(x0, ly, 9, c(*BAR_YELLOW))
    dl.add_circle_filled(x1, ly, 9, c(*BAR_YELLOW))
    st, en = t.get("start") or {}, t.get("end") or {}
    for lab, sub, xx, right_align in ((st.get("label"), st.get("sub"), x0 - 18, True), (en.get("label"), en.get("sub"), x1 + 18, False)):
        lab, sub = str(lab or ""), str(sub or "")
        text(xx - width(lab, 1.6) if right_align else xx, ly - 14, lab, BAR_INK, 1.6)
        text(xx - width(sub) if right_align else xx, ly + 14, sub, BAR_GREY)
    dl.add_triangle_filled(px + 14, ly, px - 9, ly - 10, px - 9, ly + 10, c(*BAR_INK))     # the aircraft, pointing ahead


class PythonInterface:
    def __init__(self):
        self.Name, self.Sig, self.Desc = NAME, "tarmacxp.tarmacsync", "TarmacSync: the taxi bar inside X-Plane"
        self.root = ""
        self.refs = {}
        self.menu = None
        self.bar_on = None
        self.bar_win = None
        self.bar_taxi = None
        self.bar_shown = False
        self.bar_next = 0.0

    def prefs(self):
        out = {}
        try:
            with open(os.path.join(self.root, "Output", "preferences", "TarmacSync.prf"), encoding="utf-8") as f:
                for line in f:
                    parts = line.split(None, 1)
                    if len(parts) == 2:
                        out[parts[0]] = parts[1].strip()
        except OSError:
            pass
        return out

    def bar_wanted(self):
        return self.bar_on if self.bar_on is not None else self.prefs().get("sim_bar", "1") != "0"

    def bar_make(self):
        from XPPython3 import xp_imgui
        import imgui
        left, top, right, bottom = xp.getScreenBoundsGlobal()
        self.bar_win = xp_imgui.Window(left=left + BAR_MARGIN, top=bottom + BAR_MARGIN + BAR_H, right=right - BAR_MARGIN,
                                       bottom=bottom + BAR_MARGIN, visible=0, draw=self.bar_draw, refCon=None,
                                       decoration=getattr(xp, "WindowDecorationNone", 0), layer=xp.WindowLayerFlightOverlay)
        try:                                        # no ImGui frame or background of its own: only our panel
            imgui.set_current_context(self.bar_win.imgui_context)
            st = imgui.get_style()
            st.window_border_size = st.frame_border_size = st.window_rounding = 0.0
            st.window_padding = (0.0, 0.0)
            st.colors[imgui.COLOR_WINDOW_BACKGROUND] = (0.0, 0.0, 0.0, 0.0)
            st.colors[imgui.COLOR_BORDER] = (0.0, 0.0, 0.0, 0.0)
        except Exception as exc:                    # noqa - only the look
            print("TarmacSync: taxi bar style:", exc)

    def bar_draw(self, windowID, refCon):
        t = self.bar_taxi
        if not t:
            return
        try:
            import imgui
            gs_ms = max(0.0, xp.getDataf(self.refs["gs"]))     # every frame: the bar moves with the aircraft
            extra = min(30.0, gs_ms * max(0.0, time.time() - float(t.get("t", 0))))
            draw_taxi_bar(imgui, t, round(gs_ms * 3600 / NM), extra)
        except Exception as exc:                    # noqa - never break X-Plane over a picture
            print("TarmacSync: taxi bar:", exc)
            self.bar_taxi = None

    def XPluginStart(self):
        self.root = xp.getSystemPath()
        self.refs["gs"] = xp.findDataRef("sim/flightmodel/position/groundspeed")
        pm = xp.findPluginsMenu()
        self.menu_item = xp.appendMenuItem(pm, NAME, 0)
        self.menu = xp.createMenu(NAME, pm, self.menu_item, self.menu_cb, None)
        xp.appendMenuItem(self.menu, "Taxi bar in X-Plane", 1)
        xp.checkMenuItem(self.menu, 0, xp.Menu_Checked if self.bar_wanted() else xp.Menu_Unchecked)
        return self.Name, self.Sig, self.Desc

    def XPluginEnable(self):
        xp.registerFlightLoopCallback(self.loop, LOOP_S, None)
        return 1

    def XPluginDisable(self):
        xp.unregisterFlightLoopCallback(self.loop, None)
        if self.bar_win is not None:
            try:
                self.bar_win.delete()
            except Exception:                       # noqa
                pass
            self.bar_win, self.bar_shown = None, False

    def XPluginStop(self):
        if self.menu is not None:
            xp.destroyMenu(self.menu)
            self.menu = None
            try:
                xp.removeMenuItem(xp.findPluginsMenu(), self.menu_item)
            except Exception:                       # noqa - older XPPython3
                pass

    def XPluginReceiveMessage(self, inFrom, inMessage, inParam):
        pass

    def menu_cb(self, menuRef, itemRef):
        if itemRef == 1:
            self.bar_on = not self.bar_wanted()
            xp.checkMenuItem(self.menu, 0, xp.Menu_Checked if self.bar_on else xp.Menu_Unchecked)
            self.bar_next = 0.0

    def loop(self, since, elapsed, counter, ref):
        """Twice a second: show the bar while TarmacPilot shows a route, hide it otherwise. Drawing itself is every frame."""
        t = read_taxi(self.root) if self.bar_wanted() else None
        self.bar_taxi = t if t and t.get("total_m") else None
        show = self.bar_taxi is not None
        if show and self.bar_win is None:
            try:
                self.bar_make()
            except Exception as exc:                # noqa - no ImGui in this XPPython3
                print("TarmacSync: taxi bar not available:", exc)
                self.bar_on = False
                return LOOP_S
        if self.bar_win is not None and show != self.bar_shown:
            xp.setWindowIsVisible(self.bar_win.windowID, 1 if show else 0)
            self.bar_shown = show
        return LOOP_S

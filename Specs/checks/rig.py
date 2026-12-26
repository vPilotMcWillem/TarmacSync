# -*- coding: utf-8 -*-
"""De echte plugin met een nagemaakte X-Plane: vluchtlus, echte vensters, tekenen, klikken en slepen.
Vliegveld EHAM en het SimBrief-plan komen uit de testhulp van de bron (test_ownroute)."""
import sys
import time as real_time

import test_ownroute as O
import test_tarmacsync as T
from TarmacSync import main as TS
from TarmacSync.TarmacSync_lib import airmap, barcanvas, choices

GATE = O.GATE                                   # op opstelplaats C8
SCREEN = (0, 1440, 2560, 0)


class Clock:
    """De tijd van main.py, die vooruit gezet kan worden."""
    def __init__(self):
        self.ahead = 0.0

    def time(self):
        return real_time.time() + self.ahead

    def __getattr__(self, name):
        return getattr(real_time, name)


class Xp(T.FakeXp):
    """Meer vensters tegelijk, met hun echte teken- en klikfuncties."""
    NAV_NOT_FOUND = -1
    Nav_Airport = 1

    def __init__(self, sim):
        self.sim, self.windows, self.mouse, self.commands, self.ran = sim, {}, (0, 0), set(), []
        self.screen = SCREEN

    def getScreenBoundsGlobal(self):
        return self.screen

    def createWindowEx(self, left, top, right, bottom, visible, draw, click, key, cursor, wheel, ref, deco, layer, right_click):
        wid = len(self.windows) + 1
        self.windows[wid] = {"geo": (left, top, right, bottom), "shown": visible, "draw": draw, "click": click, "wheel": wheel}
        return wid

    def destroyWindow(self, wid):
        self.windows.pop(wid, None)

    def getWindowGeometry(self, wid):
        return self.windows[wid]["geo"]

    def setWindowGeometry(self, wid, *geo):
        self.windows[wid]["geo"] = tuple(geo)

    def setWindowIsVisible(self, wid, on):
        self.windows[wid]["shown"] = on

    def getDatad(self, ref):
        s = self.sim
        return {"lat": s.pos["lat"], "lon": s.pos["lon"], "elev": s.alt_ft * 0.3048}[ref]

    def getDataf(self, ref):
        s = self.sim
        return {"gs": s.pos["gs_kt"] * 1852.0 / 3600.0, "hdg": s.pos["hdg"], "ias": s.pos["gs_kt"], "vs": 0.0,
                "track": s.pos["track"], "local": 45000.0}.get(ref, 0.0)

    def getDatai(self, ref):
        return int(self.sim.pos["on_ground"]) if ref == "gnd" else 0

    def getDatas(self, ref):
        return self.sim.aircraft

    def findCommand(self, name):
        return name if name in self.commands else None

    def commandOnce(self, cmd):
        self.ran.append(cmd)

    def speakString(self, words):
        pass

    def findNavAid(self, *a):
        return self.NAV_NOT_FOUND

    def setFlightLoopCallbackInterval(self, *a):
        pass


class Sim:
    def __init__(self, tmp_path, monkeypatch, plan=None, apt=None, pilot_there=False, cfg=None):
        if apt:
            monkeypatch.setattr(O, "APT", apt)
        self.pos, self.alt_ft, self.aircraft = dict(GATE), 0, ""
        self.xp, self.clock = Xp(self), Clock()
        monkeypatch.setattr(TS, "xp", self.xp)
        monkeypatch.setattr(TS, "time", self.clock)
        monkeypatch.setattr(airmap, "xp", self.xp)
        monkeypatch.setitem(sys.modules, "imgui", T.FakeImgui())
        real_rect = barcanvas.Canvas.add_rect_filled

        def rect(canvas, x0, y0, x1, y1, colour, *a, **k):
            canvas.__dict__.setdefault("background", tuple(colour))      # het eerste vlak = de achtergrond
            return real_rect(canvas, x0, y0, x1, y1, colour, *a, **k)
        monkeypatch.setattr(barcanvas.Canvas, "add_rect_filled", rect)
        T.fake_gl(monkeypatch)
        self.p = p = O.plugin(tmp_path, monkeypatch, plan)
        if pilot_there:                             # TarmacPilot is geinstalleerd en aangezet
            tp = tmp_path / "PI_TarmacPilot.py"
            tp.write_text("", encoding="utf-8")
            monkeypatch.setattr(TS, "TP_PLUGIN", str(tp))
            p.load_cfg()
            self.xp.commands.add(TS.CLEARANCE_CMD)
        p.refs = {k: k for k in ("lat", "lon", "elev", "gs", "hdg", "ias", "vs", "gnd", "track", "local", "acf")}
        p.enabled = True
        p.cfg.update(cfg or {})

    def stop(self):
        self.p.own.stop()

    # -- de vlucht
    def at(self, lat, lon, gs=0.0, hdg=270.0, ground=True):
        self.pos = O.at(lat, lon, gs, hdg, ground)
        return self

    def step(self, n=1, wait=0.0):
        """n keer de vluchtlus; wait = zoveel seconden later per keer. Daarna is al het achtergrondwerk klaar."""
        p = self.p
        for _ in range(n):
            self.clock.ahead += wait
            for _ in range(8):
                p.bar_next = p.fbar_next = p.own.next_at = 0.0
                p.loop(1.0, 1.0, 1, None)
                end = real_time.time() + 20
                while "loading" in p.airports.values() and real_time.time() < end:
                    p.own.poll()
                    real_time.sleep(0.01)
                if not p.own.busy():
                    break
                p.own.wait()
        self.draw()
        return self

    # -- vensters
    def win(self, which):
        return getattr(self.p, which + "_win")

    def wid(self, which):
        win = self.win(which)
        return None if win is None else (win.id if which == "map" else win.windowID)

    def draw(self, which=("bar", "fbar", "pick", "map")):
        for name in which:
            wid = self.wid(name)
            if wid is not None and self.xp.windows[wid]["shown"]:
                self.xp.windows[wid]["draw"](wid, None)

    def shown(self, which):
        wid = self.wid(which)
        return bool(wid and self.xp.windows[wid]["shown"])

    def texts(self, which="bar"):
        self.draw((which,))
        return list(self.win(which).picture.texts) if self.shown(which) else []

    def geo(self, which="bar"):
        return tuple(self.xp.windows[self.wid(which)]["geo"])

    def mouse(self, which, pos, down):
        """Een muisgebeurtenis op het venster, dan tekenen (zoals X-Plane)."""
        win = self.win(which)
        wid = win.windowID
        self.xp.mouse = (int(pos[0]), int(pos[1]))
        self.xp.windows[wid]["click"](wid, int(pos[0]), int(pos[1]), self.xp.MouseDown if down and not win.down else
                                      (self.xp.MouseDrag if down else self.xp.MouseUp), None)
        self.draw((which,))

    def click(self, which, pos):
        self.mouse(which, pos, True)
        self.mouse(which, pos, False)
        self.p.pick_tick()
        self.draw()

    def drag(self, which, start, end):
        self.mouse(which, start, True)
        self.mouse(which, end, True)
        self.mouse(which, end, False)

    def numbers(self, which="bar"):
        """Wat er op de balk aan te klikken is."""
        self.draw((which,))
        hits = self.p.bar_hits if which == "bar" else self.p.fbar_hits
        return [h[4] for h in hits]

    def hit_pos(self, which, number):
        self.draw((which,))
        hits = self.p.bar_hits if which == "bar" else self.p.fbar_hits
        if which == "bar" and self.p.plane_hit:
            hits = [self.p.plane_hit] + hits
        h = next(h for h in hits if h[4] == number)
        l, t, _r, _b = self.geo(which)
        return l + (h[0] + h[2]) / 2.0, t - (h[1] + h[3]) / 2.0

    def press(self, which, number):
        """Klik op een bordje, taxibaan, vliegtuigje of knop van de balk."""
        self.click(which, self.hit_pos(which, number))
        return self.p.pick

    def button(self, which, name):
        """Het kruisje ("close") of het pictogram ("icon") links op de balk."""
        l, t, r, b = self.geo(which)
        q = TS.bar_controls(t - b)[name]
        if name == "icon":
            q = (q[0], q[1], q[0] + q[2], q[1] + q[2])
        return l + (q[0] + q[2]) / 2.0, t - (q[1] + q[3]) / 2.0

    def background(self, which="bar"):
        """De kleur (r, g, b, doorzichtigheid) van de achtergrond van dit venster."""
        self.draw((which,))
        return self.win(which).picture.background

    # -- de lijst
    def wait_list(self):
        """Wacht tot de eigen planner het antwoord op een klik op een taxibaan heeft."""
        for _ in range(8):
            self.p.pick_tick()
            if not self.p.pick or self.p.pick["state"] not in ("ask", "busy"):
                break
            self.p.own.wait()
        self.draw()
        return self.p.pick
    def rows(self):
        pick = self.p.pick
        if not pick:
            return []
        return list(pick["grid"].names) if pick.get("grid") else [r[0] for r in TS.pick_rows(pick)]

    def choose(self, name):
        """Klik in het echte lijstvenster op de regel / het vakje met deze naam."""
        pick = self.p.pick
        self.draw(("pick",))
        l, t, _r, _b = self.geo("pick")
        grid = pick.get("grid")
        if grid:
            i = grid.names.index(name)
            row, col = divmod(i, grid.columns)
            pick["scroll"] = max(0, row - grid.rows + 1)
            x = l + TS.PICK_PAD + (col + 0.5) * grid.cell
            y = t - (TS.PICK_PAD + (row - grid.first(pick["scroll"]) + 1.5) * TS.PICK_ROW)
        else:
            i = self.rows().index(name)
            x, y = l + 20, t - (TS.PICK_PAD + (i + 1.5) * TS.PICK_ROW)
        self.mouse("pick", (x, y), True)
        if self.shown("pick"):
            self.mouse("pick", (x, y), False)
        self.p.pick_tick()
        return self

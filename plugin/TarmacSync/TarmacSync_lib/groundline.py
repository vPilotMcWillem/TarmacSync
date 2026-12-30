# -*- coding: utf-8 -*-
"""The blue line on the ground: one continuous narrow dark blue band along the route line of TarmacSync (the same one it
gives away in Output/TarmacSync/route.json), written as one OBJ8 object for the whole route.  Its pieces of LINE_STEP_M
are shown and hidden inside that object by two datarefs: the distance of the nose wheel along the line, and the distance
along the line where the part shown ends."""
import math
import os
import re
import shutil
import time
import traceback

try:
    import xp
except ImportError:                                 # outside X-Plane (tests)
    xp = None

from .route.centerline import SmoothPath
from .route.config import VIEW_NEAR_M

PACKAGE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # TarmacSync/, wherever it is installed
M_PER_DEG = 111320.0
DATAREF = "tarmacxp/tarmacsync/line_s"              # float: metres along the line of the nose wheel
DATAREF_END = "tarmacxp/tarmacsync/line_end"        # float: metres along the line where the part shown ends
FOLDER = ("Output", "TarmacSync", "line")           # below the X-Plane folder: the object of the route and its texture
TEXTURE = "route_darkblue.png"
OWN_OBJ = re.compile(r"line_\d+\.obj$")             # our own files there: nothing else is ever removed
ORIGIN_REFS = ("sim/flightmodel/position/lat_ref", "sim/flightmodel/position/lon_ref")


class GroundLine:
    LINE_AHEAD_M = 75.0             # the length shown ahead of the nose wheel, while none is given
    LINE_NEAR_M, LINE_PAST_M = 30.0, 60.0    # where a taxiway begins: the first time the line comes this near it
    LINE_STEP_M = 5.0               # the pieces that are shown and hidden
    LINE_GROUP_M = 100.0            # pieces together: X-Plane skips a whole group outside the length shown at once
    LINE_TOL_M = 0.015              # the band leaves the route line by less than this in a bend
    LINE_HALF_M = 0.18
    LINE_LIFT_M = 0.04              # above the ground
    LINE_PROBES = 120               # ground probes in one tick at most

    def __init__(self):
        self.root = ""
        self.gl_inst, self.gl_obj, self.gl_probe, self.gl_ref, self.gl_ref_end = None, None, None, None, None
        self.gl_failed, self.gl_retry_at = False, 0.0
        self.gl_gen, self.gl_pending = 0, {}    # which load is wanted; {generation: file} still being loaded by X-Plane
        self.origin_refs = None
        self.probes = 0
        self._reset()

    def _reset(self):
        self.points, self.path, self.view_i = None, None, 0        # the route line drawn now [[lat, lon]], in metres
        self.s_now, self.s_end, self.sent = 0.0, self.LINE_AHEAD_M, None
        self.starts, self.ends = None, None     # where the taxiways after the first begin: [(lat, lon)], metres along
        self.todo, self.done, self.sim_origin = [], [], None        # distances still to probe, probed local points
        self.anchor, self.loading, self.built = None, False, False

    def log(self, text):
        print("TarmacSync: " + text)

    # -- the route line in metres around its first point
    def proj(self, lat, lon):
        lat0, lon0, kx = self.origin
        return (lon - lon0) * kx, (lat - lat0) * M_PER_DEG

    def unproj(self, x, y):
        lat0, lon0, kx = self.origin
        return lat0 + y / M_PER_DEG, lon0 + x / kx

    def sim_ref(self):
        """(lat_ref, lon_ref): where X-Plane's local axes are upright.  When it moves, all local places move."""
        if self.origin_refs is None:
            self.origin_refs = [xp.findDataRef(name) for name in ORIGIN_REFS]
        return tuple(xp.getDataf(ref) for ref in self.origin_refs)

    def set_line(self, points):
        """A new route line: the old one goes at once, the new one is prepared over the next ticks."""
        self.clear_line()
        self.points = [tuple(p) for p in points]
        lat0, lon0 = self.points[0]
        self.origin = lat0, lon0, M_PER_DEG * math.cos(math.radians(lat0))
        self.path = SmoothPath([self.proj(*p) for p in self.points], None)
        self.sim_origin = self.sim_ref()
        self.todo = self.sections(self.path) if len(self.path.p) > 1 else []
        self.todo.reverse()             # taken from the end

    def view_distance(self, x, y):
        """Metres along the line where the aircraft is: the nose is located on the line, so the line keeps going."""
        sp = self.path
        if len(sp.p) < 2:
            return 0.0
        found = sp.locate(x, y, max(0, self.view_i - 20), min(len(sp.p) - 1, self.view_i + 120))    # near where we were
        if found is None or abs(found[1]) > VIEW_NEAR_M:
            found = sp.locate(x, y)                                                                # lost: the whole line
        if found is not None and abs(found[1]) <= VIEW_NEAR_M:
            self.view_i, self.s_now = int(found[0]), float(found[2])
        return self.s_now

    def along(self, starts):
        """Metres along the line of the places [(lat, lon)], which lie on it in driving order."""
        sp, out, first = self.path, [], 0
        for lat, lon in starts:
            x, y = self.proj(lat, lon)
            best = None                                     # (distance, index, metres along)
            for i in range(first, len(sp.p) - 1):
                (ax, ay), (bx, by) = sp.p[i], sp.p[i + 1]
                dx, dy = bx - ax, by - ay
                size = dx * dx + dy * dy
                f = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / size)) if size > 1e-9 else 0.0
                d = math.hypot(x - ax - f * dx, y - ay - f * dy)
                if best is None or d < best[0]:
                    best = d, i, sp.s[i] + f * (sp.s[i + 1] - sp.s[i])
                elif best[0] <= self.LINE_NEAR_M and d > self.LINE_PAST_M:
                    break                                   # past it: a later part of the route does not count
            if best is not None:
                first = best[1]
                out.append(best[2])
        return out

    def end_of_line(self, ahead):
        """Metres along the line where the part shown ends: where the next taxiway begins, on the last one the end of the
        line; without taxiways the length asked for, from the nose wheel."""
        if self.ends is None:
            return self.s_now + ahead
        return next((m for m in self.ends if m > self.s_now), self.path.s[-1] if self.path.s else 0.0)

    def sections(self, sp):
        """Distances of the cross sections: every LINE_STEP_M, and between them where the line bends."""
        total = sp.s[-1]
        marks = [k * self.LINE_STEP_M for k in range(int(total / self.LINE_STEP_M) + 1)]
        marks = [m for m in marks if m < total - 0.01] + [total]
        out, i = [marks[0]], 0
        for a, b in zip(marks, marks[1:]):
            while i < len(sp.s) and sp.s[i] <= a + 0.01:
                i += 1
            j = i
            while j < len(sp.s) and sp.s[j] < b - 0.01:
                j += 1
            stack = [(a, b, i, j)]                  # the points i .. j-1 of the line lie between a and b
            while stack:
                lo, hi, first, last = stack.pop()
                (ax, ay), (bx, by) = sp.point_at(lo), sp.point_at(hi)
                dx, dy = bx - ax, by - ay
                size = dx * dx + dy * dy
                worst, at = self.LINE_TOL_M, None
                for n in range(first, last):
                    px, py = sp.p[n]
                    f = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / size)) if size > 1e-9 else 0.0
                    off = math.hypot(px - ax - f * dx, py - ay - f * dy)
                    if off > worst:
                        worst, at = off, n
                if at is None:
                    out.append(hi)
                else:                               # the nearer half is taken first: out stays in order
                    stack.append((sp.s[at], hi, at + 1, last))
                    stack.append((lo, sp.s[at], first, at))
        return out

    # -- the object file
    def edges(self):
        """[(left, right)] of every cross section, from the anchor: square to the mean direction of its two sides."""
        pts = [p for _s, p in self.done]
        ax, ay, az = self.anchor
        dirs = []
        for a, b in zip(pts, pts[1:]):
            dx, dz = b[0] - a[0], b[2] - a[2]
            size = math.hypot(dx, dz) or 1.0
            dirs.append((dx / size, dz / size))
        out = []
        for n, (x, y, z) in enumerate(pts):
            before, after = dirs[max(n - 1, 0)], dirs[min(n, len(dirs) - 1)]
            dx, dz = before[0] + after[0], before[1] + after[1]
            size = math.hypot(dx, dz)
            dx, dz = (dx / size, dz / size) if size > 1e-6 else before
            half = self.LINE_HALF_M / max(dx * after[0] + dz * after[1], 0.5)       # as wide in a corner
            rx, rz = -dz * half, dx * half                                          # to the right (x east, z south)
            cx, cy, cz = x - ax, y - ay + self.LINE_LIFT_M, z - az
            out.append(((cx - rx, cy, cz - rz), (cx + rx, cy, cz + rz)))
        return out

    def obj_text(self):
        verts = ["VT %.3f %.3f %.3f 0 1 0 0.5 0.5" % v for pair in self.edges() for v in pair]
        idx, groups, piece_of = [], {}, {}
        for n in range(len(self.done) - 1):
            middle = (self.done[n][0] + self.done[n + 1][0]) / 2.0
            k = int(middle // self.LINE_STEP_M)
            if k not in piece_of:
                piece_of[k] = [len(idx), 0]
                groups.setdefault(int(k * self.LINE_STEP_M // self.LINE_GROUP_M), []).append(k)
            left, right, lf, rf = 2 * n, 2 * n + 1, 2 * n + 2, 2 * n + 3        # f: further along
            idx += [lf, rf, right, lf, right, left]                             # clockwise seen from above
            piece_of[k][1] += 6
        total = self.done[-1][0]

        def hide(begin, end):
            return ["ANIM_begin", "ANIM_hide -1000000 %.3f %s" % (begin, DATAREF_END),
                    "ANIM_hide %.3f 1000000 %s" % (min(end, total), DATAREF)]

        rows = ["I", "800", "OBJ", "", "TEXTURE " + TEXTURE, "", "POINT_COUNTS %d 0 0 %d" % (len(verts), len(idx)), ""]
        rows += verts + [""] + ["IDX %d" % i for i in idx] + [""]
        rows += ["GLOBAL_no_shadow", "ATTR_LOD 0 20000", "ATTR_poly_os 2"]
        for g, ks in groups.items():
            rows += hide(g * self.LINE_GROUP_M, (g + 1) * self.LINE_GROUP_M)
            for k in ks:
                first, count = piece_of[k]
                rows += hide(k * self.LINE_STEP_M, (k + 1) * self.LINE_STEP_M)
                rows += ["TRIS %d %d" % (first, count), "ANIM_end"]
            rows += ["ANIM_end"]
        return "\n".join(rows) + "\n"

    def write_and_load(self):
        """The object of this route under a name of its own (X-Plane keeps objects by name), then loaded by X-Plane."""
        folder = os.path.join(self.root, *FOLDER)
        os.makedirs(folder, exist_ok=True)
        keep = set(self.gl_pending.values())
        for old in os.listdir(folder):
            if OWN_OBJ.match(old) and old not in keep:
                try:
                    os.remove(os.path.join(folder, old))
                except OSError:
                    self.log("old route line file not removed: %s" % old)
        shutil.copyfile(os.path.join(PACKAGE, "line", TEXTURE), os.path.join(folder, TEXTURE))
        name = "line_%d.obj" % time.time_ns()
        with open(os.path.join(folder, name), "w", encoding="ascii", newline="\n") as f:
            f.write(self.obj_text())
        if self.gl_ref is None:             # before the load: the object asks for them
            self.gl_ref = xp.registerDataAccessor(DATAREF, dataType=xp.Type_Float, writable=0, readFloat=self.read_s)
        if self.gl_ref_end is None:
            self.gl_ref_end = xp.registerDataAccessor(DATAREF_END, dataType=xp.Type_Float, writable=0,
                                                      readFloat=self.read_end)
        self.gl_gen += 1
        self.gl_pending[self.gl_gen] = name
        self.loading = True
        xp.loadObjectAsync("/".join(FOLDER + (name,)), self.loaded, self.gl_gen)

    def read_s(self, ref):
        return self.s_now

    def read_end(self, ref):
        return self.s_end

    def loaded(self, obj, gen):
        """X-Plane has the object.  Another route or all cleared since: given back at once."""
        name = self.gl_pending.pop(gen, None)
        try:
            if gen != self.gl_gen or not self.loading:
                if obj:
                    xp.unloadObject(obj)
                return
            self.loading = False
            if not obj:
                self.fail("ground route line OBJ could not be loaded: %s" % name)
                return
            self.gl_obj = obj
            self.gl_inst = xp.createInstance(obj, [DATAREF, DATAREF_END])
            self.show()
            self.log("ground route line loaded: %s" % name)
        except Exception:                           # noqa
            self.fail("route line on the ground failed:\n" + traceback.format_exc())

    def show(self):
        """The object stays where it is; only the two distances along the line go to it."""
        values = [self.s_now, self.s_end]
        if self.gl_inst is not None and values != self.sent:
            xp.instanceSetPosition(self.gl_inst, self.anchor + (0.0, 0.0, 0.0), values)
            self.sent = values

    def fail(self, text):
        self.gl_failed = True
        self.gl_retry_at = time.monotonic() + 15.0
        self.log(text)
        self.clear_line()

    def clear_line(self):
        """The line goes: instance, object, probe and dataref are given back."""
        for name, release in (("gl_inst", "destroyInstance"), ("gl_obj", "unloadObject"),
                              ("gl_probe", "destroyProbe"), ("gl_ref", "unregisterDataAccessor"),
                              ("gl_ref_end", "unregisterDataAccessor")):
            held = getattr(self, name)
            setattr(self, name, None)
            if held is not None:
                try:
                    getattr(xp, release)(held)
                except Exception:                   # noqa
                    self.log("route line release failed (%s): %s" % (release, traceback.format_exc()))
        self.gl_gen += 1                            # a load still on its way is no longer wanted
        self._reset()

    def close(self):
        """Everything loaded into X-Plane's graphics is given back."""
        self.clear_line()
        self.gl_failed, self.gl_retry_at = False, 0.0

    def ground_y(self, lat, lon):
        """Local x, y (height of the ground), z of a point on the ground."""
        h = self.__dict__.get("ground_h", 0.0)      # the local axes are upright only at the origin: far from it x, z
        x, y, z = xp.worldToLocal(lat, lon, h)      # depend on the height, so it takes the ground's own height
        try:
            if self.gl_probe is None:
                self.gl_probe = xp.createProbe(xp.ProbeY)
            for again in range(4):
                self.probes += 1
                info = xp.probeTerrainXYZ(self.gl_probe, x, y, z)
                if info.result != xp.ProbeHitTerrain:
                    break
                self.ground_h = xp.localToWorld(info.locationX, info.locationY, info.locationZ)[2]
                if abs(self.ground_h - h) <= 2.0 or again == 3:
                    return info.locationX, info.locationY, info.locationZ
                h = self.ground_h
                x, y, z = xp.worldToLocal(lat, lon, h)
        except Exception:                           # noqa
            pass
        return x, y, z

    def prepare(self):
        """The ground under the cross sections, a few each tick; when all are known, in a tick of its own, the file."""
        if not self.todo:
            self.write_and_load()
            self.built = True
            return
        self.probes = 0
        while self.todo and self.probes <= self.LINE_PROBES - 4:     # one point takes at most 4 probes
            s = self.todo.pop()
            point = tuple(self.ground_y(*self.unproj(*self.path.point_at(s))))
            if self.anchor is None:
                self.anchor = point
            self.done.append((s, point))

    def line_tick(self, points, nose=None, ahead=LINE_AHEAD_M, starts=None):
        """Keep the one object of the route line in place and tell it which part of the line to show.
        points: the route line [[lat, lon]], None = no line now; nose: (lat, lon) of the nose wheel; ahead: metres
        shown ahead of it; starts: [(lat, lon)] where each next taxiway begins - then shown up to the next one instead."""
        try:
            if not points or len(points) < 2 or nose is None:
                if self.points:
                    self.clear_line()
                return
            if self.gl_failed:                      # try again now and then, not never again
                if time.monotonic() < self.gl_retry_at:
                    return
                self.gl_failed = False
            if self.points != [tuple(p) for p in points] or self.sim_origin != self.sim_ref():
                self.set_line(points)
            self.view_distance(*self.proj(*nose))
            if starts != self.starts:
                self.starts, self.ends = starts, None if starts is None else self.along(starts)
            self.s_end = self.end_of_line(ahead)
            if not self.built and len(self.path.p) > 1:
                self.prepare()
            else:
                self.show()
        except Exception:                           # noqa
            self.fail("route line on the ground failed:\n" + traceback.format_exc())

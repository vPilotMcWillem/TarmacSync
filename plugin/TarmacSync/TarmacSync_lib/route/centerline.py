# -*- coding: utf-8 -*-
import math, time
from bisect import bisect_right
from typing import TYPE_CHECKING
if TYPE_CHECKING:                   # type checkers read XPPython3's xp.pyi
    import xp
else:
    try:
        import xp
    except ImportError:
        xp = None
from . import routememory
from . import routeline
from . import middleline
from .painted import KINK_MAX_DEG, sharpest
from .config import *
from .breathe import breathe
from .common import *
from .common import _poly_len
from .airport import *
from .speed import path_physical_screen
from .apron import apron_map

def green_centerline_path(net, path, wheelbase, bends=True):
    """_build_centerline_path, remembered: the route line is redrawn often with the same route and must cost nothing then."""
    sources = tuple(getattr(net, a, None) for a in ('paint', 'lights', 'scenery_lines'))
    key = (tuple(path), bool(bends), round(wheelbase, 2), tuple((id(s), len(getattr(s, 'lines', ()))) for s in sources))
    cache = getattr(net, '_centerline_cache', None)
    if not isinstance(cache, dict):
        cache = net._centerline_cache = {}
    got = cache.get(key)
    if got is None:
        if len(cache) >= 8:
            cache.pop(next(iter(cache)))
        kept = routememory.recall(net, path, bends, wheelbase)          # the same input was worked out before
        if kept is not None:
            got = cache[key] = (SmoothPath(kept[0], None), kept[1])
        else:
            got = cache[key] = _build_centerline_path(net, path, wheelbase, bends)
            if getattr(net, "memory_dir", None) and got[0] is not None and not getattr(got[0], "s_bends", None):   # they are not on disk
                routememory.remember(net, path, bends, wheelbase, got[0].p, got[1])
    return got


def _valid_edge_geometry(source, t):
    """The geometry that `source` (painted line or green lights) has for the edge `t`, or None when it does not fit the edge:
    both ends within 7 m of the edge and a length between 0.82 and 1.32 times the length of the edge."""
    pts = source.edge_geometry(t)
    if not pts or len(pts) < 2:
        return None
    start = math.hypot(pts[0][0]-t[0], pts[0][1]-t[1])
    end = math.hypot(pts[-1][0]-t[2], pts[-1][1]-t[3])
    plen = _poly_len(pts)
    if start <= 7.0 and end <= 7.0 and 0.82*t[4] <= plen <= 1.32*t[4]:
        return pts
    return None


def _max_apart(a, b):
    """The largest distance from a point of polyline a to polyline b (metres)."""
    far = 0.0
    for px, py in a:
        near = min(seg_dist(px, py, b[i][0], b[i][1], b[i+1][0], b[i+1][1]) for i in range(len(b) - 1))
        far = max(far, near)
    return far


def route_sources(net, path):
    """Where the geometry of a route comes from, and how far the sources are apart (metres), for the log.  The same rule as
    _build_centerline_path uses, but nothing is decided here.  None when there is nothing to tell."""
    if not path or not USE_LIGHT_LINES:
        return None
    paint, lights = getattr(net, 'paint', None), getattr(net, 'lights', None)
    scenery = getattr(net, 'scenery_lines', None)           # the paint of the 3D scenery (FlyTampa EHAM has no apt.dat paint)
    got = {"edges": 0, "paint": 0, "lights": 0, "network": 0, "both": 0}
    apart = {"paint-lights": [], "paint-network": [], "lights-network": []}
    for p in path:
        t = net.trav(*p)
        if t[9]:
            continue                                            # runway edges: never measured
        got["edges"] += 1
        base = [(t[0], t[1]), (t[2], t[3])]
        a = _valid_edge_geometry(paint, t) if paint is not None else None
        if not a and scenery is not None:
            a = _valid_edge_geometry(scenery, t)
        b = _valid_edge_geometry(lights, t) if lights is not None else None
        got["paint" if a else ("lights" if b else "network")] += 1
        if a and b:
            got["both"] += 1
            apart["paint-lights"].append(_max_apart(a, b))
        if a:
            apart["paint-network"].append(_max_apart(a, base))
        if b:
            apart["lights-network"].append(_max_apart(b, base))
    return got, {k: v for k, v in apart.items() if v}


def _at_own_stand(net):
    """at_stand(line, first, last) for routeline.build: does line[first:last + 1] lie on the route's OWN platform (the same
    window that sets the platform speed, apron.route_window), from the stand where it starts or to the stand where it ends?"""
    platform = []                                   # [metres of it from the start, metres of it up to the end]

    def at_stand(line, first, last):
        amap = apron_map(net)
        if amap is None:
            return False
        if not platform:
            whole = SmoothPath(list(line), None)
            start, end = amap.route_window(whole, "departure"), amap.route_window(whole, "arrival")
            platform.extend((start[1] if start else -1.0, whole.s[-1] - end[0] if end else -1.0))
        return (_poly_len(line[:first + 1]) <= platform[0] if first else platform[0] >= 0.0) or (
            _poly_len(line[last:]) <= platform[1])

    return at_stand


def _build_centerline_path(net, path, wheelbase, bends=True):
    """Build one fixed physical taxi path for a chosen ATC route.

    Priority is deliberate: (1) actual PAINTED yellow taxi centreline,
    (2) validated green centreline lights as an independent confirmation /
    fallback, (3) the ATC routing edge only when no measured centreline is
    available.  The ATC graph decides WHERE to go; measured centreline
    geometry decides WHERE the nose wheel drives.  Never use runway/edge
    lights as a shortcut. Return (SmoothPath, measured_edge_count).
    """
    if not path:
        return None,0
    if not USE_LIGHT_LINES or all(getattr(net, a, None) is None for a in ('lights', 'paint', 'scenery_lines')):
        tr=[net.trav(*p) for p in path]
        corners=[(tr[0][0],tr[0][1])]+[(t[2],t[3]) for t in tr]
        return SmoothPath(corners, lambda th: faa_radius(th,wheelbase)),0
    pieces=[]
    green=0
    pav=getattr(net, 'pavement', None)
    middles=[]                                  # centre lines that the middle of the pavement made or confirmed
    total={"agree": 0, "paint": 0, "middle": 0, "network": 0, "disagree": 0}
    for p in path:
        t=net.trav(*p)
        baseline=[(t[0],t[1]),(t[2],t[3])]
        measured=None
        if not t[9]:
            # The painted yellow centreline is the master geometry. Green
            # centreline lights are a second, independent measured source and
            # are used when paint is missing/incomplete. Never infer a centreline
            # from double-yellow edges, blue edge lights or pavement boundaries.
            for source in (getattr(net, 'paint', None), getattr(net, 'scenery_lines', None), net.lights):   # scenery paint too (22-12)
                if source is None:
                    continue
                pts = _valid_edge_geometry(source, t)
                if pts is not None:
                    measured = pts
                    break
            # 22-12 (pilot): teamwork - the paint and the middle between the pavement edges confirm each other; where
            # there is no paint, the middle of the taxiway is the centre line; the network only where neither is known.
            mid = middleline.middle_points(pav, (t[0],t[1]), (t[2],t[3])) if pav is not None else []
            fused, counts = middleline.fuse((t[0],t[1]), (t[2],t[3]), measured, mid)
            for k in total:
                total[k] += counts[k]
            if measured is not None or counts["middle"] > 0:
                baseline = fused
                green += 1
                if counts["middle"] + counts["agree"] > 0:
                    middles.append(fused)
        pieces.append(baseline)
    tr=[net.trav(*p) for p in path]
    corners=[(tr[0][0],tr[0][1])]+[(t[2],t[3]) for t in tr]
    if green:
        base=SmoothPath(join_pieces(pieces, faa_radius(90,wheelbase)),None)
    else:
        base=SmoothPath(corners, lambda th: faa_radius(th,wheelbase))
    if not bends:
        return base,green
    net.centre_counts=total
    chains,index,boxes=routeline.paint_of(net)
    if middles:                                 # the middles reinforce the paint in the drawing too
        chains=chains+middles
        index,boxes=routeline.PaintIndex(chains),routeline._boxes(chains)
    if not chains:
        return base,green
    # THE ROUTE LINE: straight is one line, a bend is the painted arc (else one arc of our own), on the yellow line.
    s_bends=[]
    line=routeline.build(corners, index, chains, boxes, routeline.s_bend_fits(net, corners, wheelbase), s_bends,
                         _at_own_stand(net))
    why=routeline.safe_beside(net, line, base.p, corners)
    if why is not None:                         # a detour cut off beside the pavement or near a runway: with the detour
        s_bends.clear()
        line=routeline.build(corners, index, chains, boxes, routeline.s_bend_fits(net, corners, wheelbase), s_bends,
                             _at_own_stand(net), hooks=True)
        why=routeline.safe_beside(net, line, base.p, corners)
    net.line_repaired=[]
    if why in ('closer to a runway', 'more of it beside the pavement'):
        repaired, places = routeline.repair(net, line, base.p)      # only those places, not the whole design
        if routeline.safe_beside(net, repaired, base.p, corners) is None:
            line, why, net.line_repaired = repaired, None, places
    # 22-12 (pilot): the line IS this design - a straight is a begin and an end point, a bend two points and one arc.
    # It is never swapped for the basic line of short pieces because a bend looks tight; only safety (a runway too
    # close, off the pavement) can refuse it, above.
    if why is not None:
        net.line_refused=why
        return base,green
    net.line_refused=None
    made=SmoothPath(line,None)
    made.s_bends=s_bends
    return made,routeline.on_line_edges(net, path, line, index)


class SmoothPath:
    """Corner points -> straight pieces joined by circular arcs (radius r) -> dense polyline with heading and
    curvature (positive = turning right)."""

    def __init__(self, corners, r):
        pts = []
        for p in corners:
            if not pts or math.hypot(p[0] - pts[-1][0], p[1] - pts[-1][1]) > 0.5:
                pts.append(p)
        self.p = []
        self.k = []
        if r is None:                                       # already smooth: only the bookkeeping
            self.p = list(pts)
            self.k = [0.0] * len(pts)
            self._finish()
            return
        if len(pts) < 2:
            self.p = list(pts)
            self.k = [0.0] * len(pts)
            self._finish()
            return
        cur = pts[0]
        self._add(cur, 0.0)
        for i in range(1, len(pts) - 1):
            a, b, c = pts[i - 1], pts[i], pts[i + 1]
            ab, bc = math.hypot(b[0] - a[0], b[1] - a[1]), math.hypot(c[0] - b[0], c[1] - b[1])
            b1 = brg_of(b[0] - a[0], b[1] - a[1])
            b2 = brg_of(c[0] - b[0], c[1] - b[1])
            th = norm180(b2 - b1)
            ath = abs(th)
            if ath < 14.0:                                  # a gentle bend (a curved light line): keep the points
                self._add(b, 0.0)
                continue
            half = math.radians(ath) / 2.0
            r0 = r(ath) if callable(r) else r
            rr = min(r0, 0.49 * min(ab, bc) / max(math.tan(half), 1e-6))
            if rr < 3.5:                                    # no room for even a tight arc: leave the corner
                self._add(b, 0.0)
                continue
            T = rr * math.tan(half)
            u1 = ((b[0] - a[0]) / ab, (b[1] - a[1]) / ab)
            p1 = (b[0] - u1[0] * T, b[1] - u1[1] * T)
            sign = 1.0 if th > 0 else -1.0                  # right turn = positive
            n = max(2, int(math.radians(ath) * rr / 1.2))
            x, y = p1
            brg = b1
            dstep = math.radians(ath) / n
            ds = rr * dstep
            self._add(p1, 0.0)
            for _ in range(n):
                brg += sign * math.degrees(dstep) / 2.0
                x += ds * math.sin(math.radians(brg))
                y += ds * math.cos(math.radians(brg))
                brg += sign * math.degrees(dstep) / 2.0
                self._add((x, y), sign / rr)
        self._add(pts[-1], 0.0)
        self._finish()

    BEND_REACH_M = 6.6          # at(): tangent chord 2.5 m either side of a point 4 m either side (+0.1 m margin)

    def _bend_pieces(self):
        """Sorted, merged [start, end] stretches of the line where its direction changes, widened by BEND_REACH_M."""
        out = []
        for i in range(1, len(self.p) - 1):
            if abs(norm180(self.hd[i] - self.hd[i - 1])) > 1e-9:
                a, b = self.s[i] - self.BEND_REACH_M, self.s[i] + self.BEND_REACH_M
                if out and a <= out[-1][1]:
                    out[-1][1] = max(out[-1][1], b)
                else:
                    out.append([a, b])
        self._bend_starts = [a for a, _ in out]
        return out

    def _in_bend(self, s):
        i = bisect_right(self._bend_starts, s) - 1
        return i >= 0 and s <= self.bends_at[i][1]

    def _add(self, p, k):
        self.p.append(p)
        self.k.append(k)

    def _finish(self):
        self.hd, self.s = [], [0.0]
        for i in range(len(self.p) - 1):
            dx, dy = self.p[i + 1][0] - self.p[i][0], self.p[i + 1][1] - self.p[i][1]
            self.hd.append(brg_of(dx, dy))
            self.s.append(self.s[-1] + math.hypot(dx, dy))
        if self.hd:
            self.hd.append(self.hd[-1])
        # 09-12 (the pilot): the line in pieces, straight and bend.  The curvature at s only depends on the line within
        # BEND_REACH_M of s; where that is one straight edge direction it is exactly 0, so only the bend pieces are worked.
        self.bends_at = self._bend_pieces()
        # Arc-length based heading/curvature. At a polyline vertex, using only
        # the active segment makes the nose-wheel command jump. A symmetric
        # geometric tangent is continuous even as the nearest segment changes.
        self.k = ([self._curvature_breathing(si) if self._in_bend(si) else 0.0 for si in self.s]
                  if len(self.s) >= 2 else [0.0] * len(self.p))
        # Group the fine rendering/geometry points into stable straight and
        # constant-turn SIGN sections. Steering targets these sections rather
        # than aiming at whichever short polyline edge is currently nearest.
        self.sections = self._build_sections()
        self._section_ends = [sec["end"] for sec in self.sections]
        # Cache real turn sections once per route. Do not derive a speed limit
        # from whichever 1-2 m render edge happens to be nearest this frame.
        self.speed_bends = self._build_speed_bends()

    def _build_sections(self):
        """Fixed arc-length guide sections, independent of individual vertices.

        Sample smoothed curvature every 2 m. Tiny sign/curvature changes are
        merged so a nearly straight polygon zig-zag becomes ONE long straight
        and one continuous turn becomes ONE arc. Each section has a stable
        end point; straight headings do not oscillate at individual vertices.
        """
        if len(self.p) < 2 or self.s[-1] <= 0.1:
            return []
        length = self.s[-1]
        n = max(1, int(math.ceil(length / 2.0)))
        signs = []
        for i in range(n):
            a, b = length * i / n, length * (i + 1) / n
            if not self._in_bend(0.5 * (a + b)):
                signs.append(0)                     # a straight piece: no curvature, nothing to work out
                continue
            _, k = self.at(0.5 * (a + b))
            signs.append(1 if k >= 0.007 else (-1 if k <= -0.007 else 0))
        # Remove isolated 2-4 m classifications introduced by polygon vertices.
        for _ in range(2):
            original = list(signs)
            for i in range(1, n - 1):
                if original[i - 1] == original[i + 1] and original[i] != original[i - 1]:
                    signs[i] = original[i - 1]
        runs = []
        for i, sg in enumerate(signs):
            if not runs or runs[-1][2] != sg:
                runs.append([i, i + 1, sg])
            else:
                runs[-1][1] = i + 1
        sections = []
        for start_i, end_i, sg in runs:
            a0 = length * start_i / n
            b0 = length * end_i / n
            # 09-12 (LEMD, 3.2 km "straight" with gentle bends: its end B lay 24 deg off the line, the aircraft drove beside
            # it): a straight is only straight while the line stays within STRAIGHT_TOL_M of the chord to its end B.
            for a, b in (self._straight_pieces(a0, b0) if sg == 0 else [(a0, b0)]):
                start_pt, end_pt = self.point_at(a), self.point_at(b)
                bearing = brg_of(end_pt[0] - start_pt[0], end_pt[1] - start_pt[1])
                sections.append({"kind": "straight" if sg == 0 else "arc",
                                 "start": a, "end": b, "bearing": bearing,
                                 "turn": sg, "target": end_pt})
        return sections

    STRAIGHT_TOL_M = 0.5

    def _straight_pieces(self, a, b):
        """[(start, end)] of a 'straight' run cut where the line leaves the chord start-end by more than STRAIGHT_TOL_M."""
        pa, pb = self.point_at(a), self.point_at(b)
        dx, dy = pb[0] - pa[0], pb[1] - pa[1]
        chord = math.hypot(dx, dy)
        if b - a < 4.0 or chord < 1e-6:
            return [(a, b)]
        worst, at = 0.0, None
        d = a + 2.0
        while d < b - 1.0:
            q = self.point_at(d)
            off = abs((q[0] - pa[0]) * dy - (q[1] - pa[1]) * dx) / chord
            if off > worst:
                worst, at = off, d
            d += 2.0
        if worst <= self.STRAIGHT_TOL_M or at is None:
            return [(a, b)]
        return self._straight_pieces(a, at) + self._straight_pieces(at, b)

    def _build_speed_bends(self):
        """(start_m, end_m, max_speed_kt) of *real* turns in route coordinates.

        A light-string vertex or an isolated tiny curvature impulse is not a
        taxiway bend. A sustained heading change is; merge nearby arc pieces
        so the limiter never briefly accelerates halfway through a single turn.
        """
        bends = []
        self.speed_bend_turns = []          # degrees of heading change per bend (same order), for the sharp-bend slider
        self.speed_bend_k = []              # typical curvature per bend (same order): the aircraft's own wheelbase decides
        for section in self.sections:
            if section["kind"] != "arc":
                continue
            a, b = section["start"], section["end"]
            length = b - a
            if length < 4.0:
                continue
            count = max(2, int(math.ceil(length / 3.0)))
            dx = length / count
            ks = [abs(self.at(a + (j + .5) * dx)[1]) for j in range(count)]
            kmax = max(ks, default=0.0)
            total_turn = math.degrees(sum(k * dx for k in ks))
            if kmax < 0.010 or total_turn < 9.0:
                continue
            # 10-12 kt is the desired band. For tight radii, lateral
            # acceleration takes priority and can require less than 10 kt.
            # The speed follows the TYPICAL curvature of the bend (75th percentile of the 3 m samples), not one sharp sample: a single
            # spike must not drag a whole bend down to 8 kt. A bend with a radius of 18 m or more keeps at least TURN_CRUISE_MIN_KT;
            # a really tight bend (spikes beyond 1/12 m) still gets the lateral-acceleration speed.
            ks_sorted = sorted(ks)
            kref = ks_sorted[int(0.75 * (len(ks_sorted) - 1))]
            v_acc = math.sqrt(TURN_ACC / max(kref, 1e-6)) * M2KT
            if kref <= 1.0 / 18.0 and kmax <= 1.0 / 12.0:
                v_acc = max(v_acc, TURN_CRUISE_MIN_KT if kref <= 1.0 / TURN_FLOOR_RADIUS_M else TURN_TIGHT_FLOOR_KT)
            vmax = min(TURN_CRUISE_MAX_KT, v_acc)
            if bends and a - bends[-1][1] <= 8.0:
                old_a, _, old_v = bends[-1]
                bends[-1] = (old_a, b, min(old_v, vmax))
                self.speed_bend_turns[-1] += total_turn
                self.speed_bend_k[-1] = max(self.speed_bend_k[-1], kref)
            else:
                bends.append((a, b, vmax))
                self.speed_bend_turns.append(total_turn)
                self.speed_bend_k.append(kref)
        return bends

    def mark_s_bends(self, s_bends):
        """Which speed bends together are one S-bend of the route line.  s_bends: [(what was done, first point, last point)]
        (routeline.build).  speed_bend_s: per speed bend (the S-bend goes on in the next one, the S-bend ends with it)."""
        marks = [[False, False] for _ in self.speed_bends]
        for _what, first, last in s_bends:
            into, out = self.locate(*first), self.locate(*last)
            if into is None or out is None or abs(into[1]) > 3.0 or abs(out[1]) > 3.0:
                continue                            # this part of the route is not on this line
            mine = [j for j, (a, b, _kt) in enumerate(self.speed_bends) if min(b, out[2]) - max(a, into[2]) > 8.0]
            for j in mine[:-1]:
                marks[j][0] = True
            for j in mine[-1:]:
                marks[j][1] = True
        self.speed_bend_s = marks

    def section_at(self, distance):
        """The current long straight or smooth arc; no vertex-to-vertex target."""
        if not self.sections:
            return None
        s = clamp(distance, 0.0, self.s[-1])
        idx = min(bisect_right(self._section_ends, s), len(self.sections) - 1)
        return self.sections[idx]

    def guidance_heading(self, distance):
        """The heading of the map line itself, on straights and arcs alike (pilot 09-12: follow the map line).  A straight
        is split until it is really straight (_straight_pieces), so this is also the heading to its end B."""
        return self.at(distance)[0]

    def point_at(self, distance):
        """Interpolate x/y at arc length without depending on the active edge index."""
        if not self.p:
            return (0.0, 0.0)
        if len(self.p) == 1 or self.s[-1] <= 1e-9:
            return self.p[0]
        distance = clamp(distance, 0.0, self.s[-1])
        i = min(max(bisect_right(self.s, distance) - 1, 0), len(self.p) - 2)
        a, b = self.p[i], self.p[i + 1]
        length = self.s[i + 1] - self.s[i]
        f = clamp((distance - self.s[i]) / max(length, 1e-9), 0.0, 1.0)
        return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)

    def _tangent_at(self, distance):
        """Heading of a symmetric chord spanning 5 m of centerline (one-sided at ends)."""
        if not self.hd:
            return 0.0
        kept = self.__dict__.setdefault("_tangents", {})              # a line does not change: each distance once
        got = kept.get(distance)
        if got is None:
            got = kept[distance] = self._tangent_here(distance)
        return got

    def _tangent_here(self, distance):
        d0 = max(0.0, distance - 2.5)
        d1 = min(self.s[-1], distance + 2.5)
        a, b = self.point_at(d0), self.point_at(d1)
        if math.hypot(b[0] - a[0], b[1] - a[1]) < 1e-6:
            return self.hd[min(max(bisect_right(self.s, distance) - 1, 0), len(self.hd) - 1)]
        return brg_of(b[0] - a[0], b[1] - a[1])

    def locate(self, x, y, first=0, window=None, heading=None):
        breathe(4)
        """(index, cte to the right, distance along the path) of the nearest point of the path.  first/window: look only
        at the segments first .. first+window (the path is driven forwards)."""
        best = None
        last = len(self.p) - 1 if window is None else min(len(self.p) - 1, first + window)
        for i in range(max(0, first), last):
            breathe()
            ax, ay = self.p[i]
            bx, by = self.p[i + 1]
            dx, dy = bx - ax, by - ay
            L2 = dx * dx + dy * dy
            if L2 < 1e-9:
                continue
            t = clamp(((x - ax) * dx + (y - ay) * dy) / L2, 0.0, 1.0)
            d = math.hypot(x - (ax + t * dx), y - (ay + t * dy))
            score = d
            if heading is not None:                     # with a heading: distance AND direction decide
                off = abs(norm180(brg_of(dx, dy) - heading))
                score += SNAP_HEADING_M * max(0.0, off - SNAP_HEADING_FREE_DEG) / (180.0 - SNAP_HEADING_FREE_DEG)
            if best is None or score < best[0]:
                best = (score, i, t)
        if best is None:
            return None
        _score, i, t = best
        ax, ay = self.p[i]
        bx, by = self.p[i + 1]
        L = math.hypot(bx - ax, by - ay)
        ux, uy = (bx - ax) / L, (by - ay) / L
        px, py = ax + t * (bx - ax), ay + t * (by - ay)
        cte = (x - px) * uy - (y - py) * ux
        return i, cte, self.s[i] + t * L

    def _curvature_breathing(self, si):
        breathe(32)                                     # X-Plane gets its turn now and then, as point_at used to give it
        return self.at(si)[1]

    def at(self, s):
        """Continuously varying (heading, signed curvature) at path distance s.

        The heading is a geometric tangent, not the direction of whichever
        individual polyline segment the nearest-point search picked. The
        curvature is a centered change in tangent over 8 m. On an arc, this
        provides an early, smooth feed-forward demand without 20 Hz chatter.
        """
        if not self.hd or self.s[-1] < 1e-6:
            return 0.0, 0.0
        s = clamp(s, 0.0, self.s[-1])
        heading = self._tangent_at(s)
        before = max(0.0, s - 4.0)
        after = min(self.s[-1], s + 4.0)
        span = after - before
        if span < 1.0:
            return heading, 0.0
        h0, h1 = self._tangent_at(before), self._tangent_at(after)
        return heading, math.radians(norm180(h1 - h0)) / span


class Follower:
    """Volgt de taxilijn: weet op welk wegdeel we zitten en wat er voor ons ligt."""

    def __init__(self, net):
        self.net = net
        self.reset()

    def reset(self):
        self.cur = None
        self.pending = None
        self.cleared = set()
        self.hold_node = None
        self.light_line = None
        self.route = None
        self.route_idx = {}
        self.route_pos = None
        self.hold_goal = None
        self.switched_at = -99.0
        self.cte_l_prev = None
        self.fillet_r = 30.0
        self.used_lights = False
        self.blend_n = 0
        self._smooth_sig = None                 # stable fallback when no explicit route is selected
        self._smooth_path = None

    def acquire(self, x, y, heading):
        best = None
        for ei, e in enumerate(self.net.edges):
            if e[3]:                       # alleen taxibanen, geen baan-segmenten
                continue
            if seg_dist(x, y, e[5], e[6], e[7], e[8]) > ACQUIRE_M:
                continue
            for fwd in ((True,) if e[2] else (True, False)):
                t = self.net.trav(ei, fwd)
                dh = abs(norm180(t[5] - heading))
                if dh > ACQUIRE_ANGLE:
                    continue
                score = seg_dist(x, y, t[0], t[1], t[2], t[3]) + 0.2 * dh - (4.0 if (ei, fwd) in self.route_idx else 0.0)
                if best is None or score < best[0]:
                    best = (score, (ei, fwd))
        if best is None:
            return False
        self.cur = best[1]
        return True

    def cands(self, trav):
        net = self.net
        ei, fwd = trav
        t = net.trav(ei, fwd)
        out = []
        for ej, f2 in net.adj.get(t[7], ()):
            if ej == ei:
                continue
            t2 = net.trav(ej, f2)
            turn = norm180(t2[5] - t[5])
            if abs(turn) > 150.0:
                continue
            out.append(((ej, f2), turn, t2[9], t2[8]))
        return out

    def set_route(self, route, hold_goal=None):
        self.route_pos = None
        self.route = list(route) if route else None
        self.route_idx = {tr: i for i, tr in enumerate(route)} if route else {}
        self.hold_goal = tuple(hold_goal) if hold_goal is not None else None

    def choose_next(self, trav, pending=None):
        if self.route:
            i = self.route_idx.get(trav)
            if i is not None:                       # on the planned route: it decides
                if i + 1 >= len(self.route):
                    return None                     # end of the route
                tr2 = self.route[i + 1]
                t, t2 = self.net.trav(*trav), self.net.trav(*tr2)
                return (tr2, norm180(t2[5] - t[5]), t2[9], t2[8])
        cs = self.cands(trav)
        if not cs:
            return None
        pick = None
        if pending and len(cs) > 1:
            if pending == "left":
                pool = [c for c in cs if c[1] < -20.0]
                pick = min(pool, key=lambda c: c[1]) if pool else None
            else:
                pool = [c for c in cs if c[1] > 20.0]
                pick = max(pool, key=lambda c: c[1]) if pool else None
        return pick or min(cs, key=lambda c: abs(c[1]))

    def entry_dist(self, t, s0):
        """Afstand (vanaf s0) tot het punt waar dit wegdeel het baanasfalt raakt, of None."""
        net = self.net
        L = t[4]
        ux, uy = (t[2] - t[0]) / L, (t[3] - t[1]) / L
        d = max(s0, 0.0)
        was_in = net.runway_at(t[0] + ux * d, t[1] + uy * d, None, RUNWAY_HOLD_SIDE_M) is not None
        start = d
        d += 1.0
        while d <= L:
            inside = net.runway_at(t[0] + ux * d, t[1] + uy * d, None, RUNWAY_HOLD_SIDE_M) is not None
            if inside and not was_in:
                return d - start
            was_in = inside
            d += 1.0
        return None

    def hold_line_cross(self, t, s0, s1):
        """Distance (from s0, along edge traversal t) of the LAST painted runway hold line this edge crosses between s0 and s1, or None."""
        segs = getattr(self.net, "hold_lines", None)
        if not segs:
            return None
        L = t[4]
        if L <= 0.0:
            return None
        ux, uy = (t[2] - t[0]) / L, (t[3] - t[1]) / L
        ax, ay = t[0] + ux * s0, t[1] + uy * s0
        bx, by = t[0] + ux * min(s1, L), t[1] + uy * min(s1, L)
        best = None
        for x1, y1, x2, y2 in segs:
            r_x, r_y = bx - ax, by - ay
            q_x, q_y = x2 - x1, y2 - y1
            den = r_x * q_y - r_y * q_x
            if abs(den) < 1e-9:
                continue
            tt = ((x1 - ax) * q_y - (y1 - ay) * q_x) / den
            uu = ((x1 - ax) * r_y - (y1 - ay) * r_x) / den
            if 0.0 <= tt <= 1.0 and 0.0 <= uu <= 1.0:
                d = tt * math.hypot(r_x, r_y)
                if best is None or d > best:
                    best = d
        return best

    def plan(self, trav, s):
        """Loop de route vooruit af: (lijst (trav, s0), stopafstand, reden, hold_node, kruising, bochten)."""
        net = self.net
        pts, dist, stop, reason, hold_node, junction = [], 0.0, None, None, None, None
        corners = []
        cur = trav
        hot = getattr(net, "hot_edges", None) or {}
        has_hold_lines = bool(getattr(net, "hold_lines", None)) or bool(hot)
        max_edges = 12 if has_hold_lines else 8
        look_m = HOLD_LOOKAHEAD_M if has_hold_lines else 150.0
        line_stop = None                                # distance to the hold position (hot zone start, else painted hold line) on the way to a runway
        hot_stop = False
        self.plan_hold_margin = HOLD_MARGIN_M
        # A pilot-selected holding point ends the departure route. Runway stops on the way stay.
        selected_hold = self.hold_goal
        for i in range(max_edges):
            t = net.trav(*cur)
            s0 = s if i == 0 else 0.0
            pts.append((cur, s0))
            before = dist
            dist += t[4] - s0
            if not t[9] and ("rw", cur) not in self.cleared:
                e = self.entry_dist(t, s0)
                if hot and cur[0] in hot and (i > 0 or s0 <= 0.5) and not (pts[:-1] and pts[-2][0][0] in hot):
                    line_stop = before                  # the hold short zone of a runway begins at the start of this edge
                    hot_stop = True
                elif has_hold_lines and not hot_stop:
                    hc = self.hold_line_cross(t, s0, t[4] if e is None else s0 + e)
                    if hc is not None:
                        line_stop = before + hc
                if e is not None:
                    stop, reason, hold_node = before + e, "hold", ("rw", cur)
                    if line_stop is not None and 0.0 <= (before + e) - line_stop <= HOLD_LOOKAHEAD_M:
                        stop = line_stop                # the painted hold line, not 13 m from the pavement
                        self.plan_hold_margin = HOLD_LINE_MARGIN_M
                    break
            if dist >= look_m:
                break
            nxt = self.choose_next(cur, self.pending if i == 0 else None)
            if nxt is None:
                stop, reason = dist, ("hold" if selected_hold is not None and cur == selected_hold else "end")
                if reason == "hold":
                    hold_node = ("selected", cur)
                break
            corners.append((dist, abs(nxt[1])))
            if i == 0 and (abs(nxt[1]) > 25.0 or len(self.cands(cur)) > 1):
                junction = (dist, nxt[1], nxt[3], t[7])
            if nxt[2] and not t[9] and t[7] not in self.cleared:
                stop, reason, hold_node = dist, "hold", t[7]
                break
            cur = nxt[0]
        return pts, stop, reason, hold_node, junction, corners

    def route_locate(self, x, y, heading):
        """ROUTE FIRST: with a planned route the position is found ALONG THE ROUTE and only moves FORWARD along it (never back
        and forth at a junction).  We are on edge i of the route; we go on to edge i+1 (or i+2 ...) when we have driven
        to the end of edge i, or when the next edge clearly fits our position better.  None = not near the route."""
        net = self.net
        if not self.route:
            return None
        n = len(self.route)
        if self.route_pos is None:                  # first time: the edge of the whole route that fits best
            best = None
            for i in range(n):
                t = net.trav(*self.route[i])
                d = seg_dist(x, y, t[0], t[1], t[2], t[3])
                dh = abs(norm180(t[5] - heading))
                if d > 25.0 or dh > 100.0:
                    continue
                sc = d + 0.15 * dh + 0.01 * i
                if best is None or sc < best[0]:
                    best = (sc, i)
            if best is None:
                return None
            self.route_pos = best[1]
            return self.route[self.route_pos]
        i = self.route_pos
        t = net.trav(*self.route[i])
        if seg_dist(x, y, t[0], t[1], t[2], t[3]) > 40.0:
            return None                             # far from where we thought we were: the normal search decides
        for _ in range(3):                          # move forward while the next edge is the better one
            if i + 1 >= n:
                break
            t = net.trav(*self.route[i])
            L = max(t[4], 1.0)
            ux, uy = (t[2] - t[0]) / L, (t[3] - t[1]) / L
            s_along = (x - t[0]) * ux + (y - t[1]) * uy
            tn = net.trav(*self.route[i + 1])
            d_cur = seg_dist(x, y, t[0], t[1], t[2], t[3])
            d_nxt = seg_dist(x, y, tn[0], tn[1], tn[2], tn[3])
            if s_along >= L - 1.0 or (d_nxt + 4.0 < d_cur and s_along >= 0.5 * L):
                i += 1
            else:
                break
        self.route_pos = i
        return self.route[i]

    def update(self, x, y, heading, gs_ms, wheelbase):
        """None = geen lijn.  Anders dict met cte, psi_e, stop, events ..."""
        net = self.net
        ev = []
        if self.route:                              # route first: where are we ON the route?
            rt = self.route_locate(x, y, heading)
            if rt is not None and rt != self.cur and not (self.cur in self.route_idx and self.route_idx[self.cur] > self.route_idx.get(rt, -1)):
                if self.cur is None:
                    ev.append(("found", None))
                self.cur = rt
                ev.append(("edge", net.trav(*rt)[8]))
        if self.cur is None:
            self.cte_l_prev = None
            if not self.acquire(x, y, heading):
                return None
            ev.append(("found", None))
        for _ in range(6):
            t = net.trav(*self.cur)
            L = t[4]
            ux, uy = (t[2] - t[0]) / L, (t[3] - t[1]) / L
            s = (x - t[0]) * ux + (y - t[1]) * uy
            if s < L - 2.0 or seg_dist(x, y, t[0], t[1], t[2], t[3]) > 12.0:       # (only go on to the next edge when we are really on this one)
                break
            nxt = self.choose_next(self.cur, self.pending)
            if nxt is None:
                break
            if nxt[2] and not t[9] and t[7] not in self.cleared:
                break
            if self.pending and len(self.cands(self.cur)) > 1:
                self.pending = None
            self.cur = nxt[0]
            ev.append(("edge", nxt[3]))
        if self.route and self.cur in self.route_idx:               # the position along the route only moves forward
            self.route_pos = max(self.route_pos if self.route_pos is not None else 0, self.route_idx[self.cur])
        t = net.trav(*self.cur)
        d_cur = seg_dist(x, y, t[0], t[1], t[2], t[3])
        if d_cur > REACQ_M and not self.route and time.monotonic() - self.switched_at > 5.0:   # not on this taxiway: another one fits better (not again within 5 s)?
            old = self.cur
            self.cur = None
            if self.acquire(x, y, heading):
                tn = net.trav(*self.cur)
                off_route = bool(self.route) and self.cur not in self.route_idx and d_cur <= 20.0   # overshooting a bend of the route
                if seg_dist(x, y, tn[0], tn[1], tn[2], tn[3]) < d_cur - 4.0 and self.cur != old and not off_route:
                    self.switched_at = time.monotonic()
                    ev.append(("edge", tn[8]))
                else:
                    self.cur = old
            else:
                self.cur = old
        t = net.trav(*self.cur)
        L = t[4]
        ux, uy = (t[2] - t[0]) / L, (t[3] - t[1]) / L
        s = (x - t[0]) * ux + (y - t[1]) * uy
        if seg_dist(x, y, t[0], t[1], t[2], t[3]) > LOST_M:
            self.cur = None
            return {"lost": True, "events": ev}
        cte_right = (x - t[0]) * uy - (y - t[1]) * ux
        pts, stop, reason, hold_node, junction, corners = self.plan(self.cur, clamp(s, 0.0, L))
        self.hold_node = hold_node
        hold_margin = getattr(self, "plan_hold_margin", HOLD_MARGIN_M) if reason == "hold" else HOLD_MARGIN_M
        d = max(6.0, 0.6 * wheelbase + gs_ms * 0.8)
        brg_look = t[5]
        for trv, s0 in pts:
            tt = net.trav(*trv)
            rem = tt[4] - s0
            brg_look = tt[5]
            if d <= rem:
                break
            d -= rem
        psi_e = clamp(norm180(brg_look - heading), -60.0, 60.0)
        on_lights = False
        ff = 0.0
        sp = self.smooth(pts, x, y, wheelbase, gs_ms) if SMOOTH_PATH else None
        local_path, local_s = None, None
        if sp is not None:
            loc = sp.locate(x, y)
            if loc is not None:
                i_, cte_s, s_s = loc
                if abs(cte_s) <= 15.0:
                    local_path, local_s = sp, s_s
                look = max(2.0, gs_ms * 0.5)                # a little ahead: the nose wheel is slow
                hd = sp.guidance_heading(s_s)
                _, k2 = sp.at(s_s + look)
                cte_right = cte_s
                psi_e = clamp(norm180(hd - heading), -60.0, 60.0)
                ff = clamp(math.degrees(math.atan(wheelbase * k2)), -FF_MAX_DEG, FF_MAX_DEG) * FF_WEIGHT
                on_lights = self.used_lights
        elif net.lights is not None:
            only = net.lights.corridor(t)
            hit = net.lights.nearest(x, y, t[5], self.light_line, only, (t[0], t[1], t[2], t[3])) if only else None
            if hit is not None:
                li, si, tt_, fwd = hit
                look = max(6.0, 0.6 * wheelbase + gs_ms * 0.8)
                cte_l, brg_l = net.lights.cte_and_ahead(x, y, li, si, tt_, fwd, look)
                if self.light_line is not None and li != self.light_line and self.cte_l_prev is not None:
                    self.blend_n = 12               # another light line: no jump, blend over 12 updates
                if self.blend_n > 0 and self.cte_l_prev is not None:
                    self.blend_n -= 1
                    cte_l = self.cte_l_prev + clamp(cte_l - self.cte_l_prev, -0.3, 0.3)
                self.cte_l_prev = cte_l
                self.light_line = li
                cte_right = cte_l
                if brg_l is not None:
                    psi_e = clamp(norm180(brg_l - heading), -60.0, 60.0)
                on_lights = True
            else:
                self.light_line = None
                self.cte_l_prev = None
        return {"lost": False, "cte": cte_right, "psi_e": psi_e, "ff": ff, "fillet_r": clamp(self.fillet_r, FILLET_MIN_R, FILLET_MAX_R), "stop": stop, "reason": reason, "hold_margin": hold_margin, "lights": on_lights,
                "name": t[8], "node": t[7], "junction": junction, "corners": corners, "events": ev,
                "local_path": local_path, "local_s": local_s}

    def smooth(self, pts, x, y, wheelbase, gs_ms):
        """Use a fixed taxiway centre path even when no destination was typed.

        Geometry is derived solely from the taxi routing edges in apt.dat.
        Moving the start point forward every 50 ms used to change the arc
        geometry while driving, producing a wandering ("dancing") target.
        Cache by the directed edges ahead, not by aircraft position or speed.
        The short-path cache is replaced when the actual chosen edges change.
        """
        net = self.net
        chosen = tuple(trv for trv, _ in pts[:5])
        if not chosen:
            return None
        signature = (chosen, round(wheelbase, 2), id(net.lights))
        if signature == self._smooth_sig:
            return self._smooth_path
        # In the flight loop, at every new taxiway piece: no bend work here (it cost up to 0.13 s). The route is
        # steered on the drawn route line, which has the painted bends; this short path is only the fallback.
        self._smooth_path, ngreen = green_centerline_path(net, chosen, wheelbase, bends=False)
        self.used_lights = ngreen > 0
        self._smooth_sig = signature
        return self._smooth_path

    def clear_hold(self):
        if self.hold_node is not None:
            self.cleared.add(self.hold_node)
            return True
        return False



# ---------------------------------------------------------------------------
# Measured centreline graph used on taxiways AND aprons.
def measured_centerline_connection(net, start, goal, start_heading=None, goal_heading=None,
                                   start_radius=35.0, goal_radius=22.0,
                                   allow_green=True, max_ratio=4.0, bridge_m=0.0):
    """Connect two local XY points over the airport's measured centreline network.

    Yellow painted centreline is the master source. Green centreline lights are
    added only as a measured fallback/bridge when yellow alone cannot provide a
    connected path. This is intentionally independent of ATC edge boundaries so
    it also works on aprons and stand lead-ins.

    Returns (points, source_label) or (None, reason). The first and last points
    are the supplied *start* and *goal*; no long direct shortcut is invented.
    """
    import heapq

    def bearing(a, b):
        return brg_of(b[0]-a[0], b[1]-a[1])

    def heading_ok(a, b, hdg, limit=75.0):
        if hdg is None:
            return True
        d = abs(norm180(bearing(a, b) - hdg))
        return d <= limit

    def solve(use_green):
        sources = []
        paint = getattr(net, 'paint', None)
        if paint is not None:
            sources += [('yellow', line) for line in getattr(paint, 'lines', ()) if len(line) >= 2]
        if use_green:
            lights = getattr(net, 'lights', None)
            if lights is not None:
                sources += [('green', line) for line in getattr(lights, 'lines', ()) if len(line) >= 2]
        if not sources:
            return None

        # One graph vertex per measured sample. apt.dat curves are already
        # sampled at about 2 m, which is sufficiently fine for route following.
        pts, kind, adj = [], [], []
        line_ranges = []
        # A result longer than this is refused below, so paint farther from start AND goal together can never be on it.
        reach = max(80.0, max_ratio * max(1.0, math.hypot(goal[0]-start[0], goal[1]-start[1])) + 80.0) + start_radius + goal_radius
        same = {}                                   # paint drawn on top of paint is one point (it made 23 million joins at MMQT)
        runs = []
        for src, line in sources:
            ids = []
            for p in line:
                breathe()
                x, y = float(p[0]), float(p[1])
                if math.hypot(x-start[0], y-start[1]) + math.hypot(x-goal[0], y-goal[1]) > reach:
                    if ids:
                        runs.append((src, ids))
                    ids = []
                    continue
                key = (src, int(round(x * 4.0)), int(round(y * 4.0)))
                i = same.get(key)
                if i is None:
                    i = same[key] = len(pts); pts.append((x, y)); kind.append(src); adj.append([])
                if not ids or ids[-1] != i:
                    ids.append(i)
            if ids:
                runs.append((src, ids))
        for src, ids in runs:
            line_ranges.append(ids)
            for a, b in zip(ids, ids[1:]):
                d = math.hypot(pts[b][0]-pts[a][0], pts[b][1]-pts[a][1])
                if 0.05 < d <= 12.0:
                    penalty = 1.0 if src == 'yellow' else 1.08
                    adj[a].append((b, d*penalty)); adj[b].append((a, d*penalty))

        if not pts:
            return None

        # Join separate apt.dat line features only when their measured samples
        # physically meet. This lets apron line fragments form one network while
        # avoiding arbitrary jumps to nearby but separate parallel lanes.
        cell = 3.0
        grid = {}
        for i, p in enumerate(pts):
            breathe(4)
            c = (int(math.floor(p[0]/cell)), int(math.floor(p[1]/cell)))
            for dx in (-1,0,1):
                for dy in (-1,0,1):
                    for j in grid.get((c[0]+dx,c[1]+dy), ()):
                        d = math.hypot(p[0]-pts[j][0], p[1]-pts[j][1])
                        if d <= 2.2:
                            w = d * (1.0 if kind[i] == kind[j] == 'yellow' else 1.06)
                            adj[i].append((j,w)); adj[j].append((i,w))
            grid.setdefault(c, []).append(i)

        if bridge_m > 0.0:
            # apt.dat paints a stand line as a SEPARATE piece that stops short of the taxi line. Join the first / last point of each
            # painted line to the nearest OTHER piece when the gap is small and the bridge continues the line (never sideways).
            parent = list(range(len(pts)))

            def find(a):
                while parent[a] != a:
                    parent[a] = parent[parent[a]]
                    a = parent[a]
                return a

            for i in range(len(pts)):
                for j, _w in adj[i]:
                    ri, rj = find(i), find(j)
                    if ri != rj:
                        parent[ri] = rj
            cell2 = max(bridge_m, 10.0)
            grid2 = {}
            for i, p in enumerate(pts):
                grid2.setdefault((int(math.floor(p[0] / cell2)), int(math.floor(p[1] / cell2))), []).append(i)
            for ids in line_ranges:
                if len(ids) < 3:
                    continue
                if math.hypot(pts[ids[0]][0] - pts[ids[-1]][0], pts[ids[0]][1] - pts[ids[-1]][1]) < 3.0:
                    continue                                # a closed ring has no loose end
                for e, nb in ((ids[0], ids[2]), (ids[-1], ids[-3])):
                    p = pts[e]
                    out = brg_of(p[0] - pts[nb][0], p[1] - pts[nb][1])      # the line continued beyond its end
                    ci = find(e)
                    cx, cy = int(math.floor(p[0] / cell2)), int(math.floor(p[1] / cell2))
                    best = {}
                    for dx in (-1, 0, 1):
                        for dy in (-1, 0, 1):
                            for j in grid2.get((cx + dx, cy + dy), ()):
                                cj = find(j)
                                if cj == ci:
                                    continue
                                d = math.hypot(p[0] - pts[j][0], p[1] - pts[j][1])
                                if d > bridge_m or d < 0.05:
                                    continue
                                if abs(norm180(brg_of(pts[j][0] - p[0], pts[j][1] - p[1]) - out)) > 60.0:
                                    continue
                                if cj not in best or d < best[cj][0]:
                                    best[cj] = (d, j)
                    for d, j in best.values():
                        adj[e].append((j, d * 3.0))
                        adj[j].append((e, d * 3.0))

        def candidates(point, radius, heading, outbound):
            cand=[]
            for i,p in enumerate(pts):
                d=math.hypot(point[0]-p[0], point[1]-p[1])
                if d>radius:
                    continue
                # Find a local line tangent from graph neighbours.
                ok = heading is None
                if heading is not None:
                    for j,_ in adj[i]:
                        if outbound:
                            if heading_ok(point, pts[j], heading): ok=True; break
                        else:
                            if heading_ok(pts[j], point, heading): ok=True; break
                if ok:
                    source_bias = 0.0 if kind[i]=='yellow' else 2.5
                    cand.append((d+source_bias,i))
            cand.sort()
            return cand[:20]

        starts=candidates(start,start_radius,start_heading,True)
        goals=candidates(goal,goal_radius,goal_heading,False)
        if not starts or not goals:
            return None
        goal_cost={i:c for c,i in goals}
        dist={}; prev={}; heap=[]
        for c,i in starts:
            dist[i]=c; prev[i]=None; heapq.heappush(heap,(c,i))
        best=None
        while heap:
            breathe(4)
            c,i=heapq.heappop(heap)
            if c!=dist.get(i): continue
            if i in goal_cost:
                total=c+goal_cost[i]
                if best is None or total<best[0]: best=(total,i)
            if best is not None and c>=best[0]: break
            for j,w in adj[i]:
                nc=c+w
                if nc<dist.get(j,1e100):
                    dist[j]=nc; prev[j]=i; heapq.heappush(heap,(nc,j))
        if best is None:
            return None
        ids=[]; i=best[1]
        while i is not None:
            ids.append(i); i=prev[i]
        ids.reverse()
        route=[start]
        for i in ids:
            p=pts[i]
            if math.hypot(p[0]-route[-1][0],p[1]-route[-1][1])>0.15:
                route.append(p)
        if math.hypot(goal[0]-route[-1][0],goal[1]-route[-1][1])>0.15:
            route.append(goal)
        direct=max(1.0,math.hypot(goal[0]-start[0],goal[1]-start[1]))
        plen=_poly_len(route)
        if plen > max(80.0, max_ratio*direct + 80.0):
            return None
        used_green=any(kind[i]=='green' for i in ids)
        return route, ('yellow+green measured centreline' if used_green else 'yellow measured centreline')

    # Strong preference: solve on yellow alone. Only then permit measured green
    # centreline lights to bridge/confirm missing geometry.
    got=solve(False)
    if got is not None:
        return got
    if allow_green:
        got=solve(True)
        if got is not None:
            return got
    return None, 'no connected measured yellow/green centreline'

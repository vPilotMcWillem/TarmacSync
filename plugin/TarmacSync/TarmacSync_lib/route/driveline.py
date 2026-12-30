# -*- coding: utf-8 -*-
# The line that is driven, made once per plan.  No X-Plane calls.
import math
import traceback
from bisect import bisect_right

from .centerline import SmoothPath, green_centerline_path, measured_centerline_connection, route_sources
from .common import (_poly_len, clamp, dubins_capture, faa_radius, hermite_curve, merge_short_edges, norm180,
                     remove_backtracks, seg_dist)
from .config import DELTA_CAP_DEG, FAA_ROUND_MAX_DEV_M, FUNNEL_FIX_MAX_DEV_M, USE_LIGHT_LINES
from .speed import path_physical_screen
from .standjoin import complete_stand_route


HEAD_REPAIR_M, STAND_REPAIR_M = 60.0, 250.0   # the repairs reach this far past the lead-in / before the stand


def split_after(pts, metres):
    """(the points up to `metres` along the line, the rest)."""
    walked = 0.0
    for i in range(1, len(pts)):
        walked += math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
        if walked >= metres:
            return list(pts[:i + 1]), list(pts[i + 1:])
    return list(pts), []


class Maker:
    """What one line is made with: the aircraft and where it goes."""

    def __init__(self, kind, stand, wheelbase, nose_off, steer_max, log):
        self.route_kind, self.sel_stand, self.log = kind, stand, log
        self.wheelbase, self.nose_off, self.steer_max, self.steer_gain = wheelbase, nose_off, steer_max, 1.0

    @staticmethod
    def simplify_polyline(pts, tol=1.0):
        """Ramer-Douglas-Peucker: the corner points of a dense painted line, the line kept within `tol` metres."""
        pts = list(pts)
        if len(pts) < 3:
            return pts
        keep = [False] * len(pts)
        keep[0] = keep[-1] = True
        stack = [(0, len(pts) - 1)]
        while stack:
            a, b = stack.pop()
            ax, ay = pts[a]
            bx, by = pts[b]
            dx, dy = bx - ax, by - ay
            L2 = dx * dx + dy * dy
            worst, wi = -1.0, -1
            for i in range(a + 1, b):
                px, py = pts[i]
                if L2 <= 1e-12:
                    d = math.hypot(px - ax, py - ay)
                else:
                    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
                    d = math.hypot(px - (ax + t * dx), py - (ay + t * dy))
                if d > worst:
                    worst, wi = d, i
            if worst > tol and wi > 0:
                keep[wi] = True
                stack.append((a, wi))
                stack.append((wi, b))
        return [p for p, k in zip(pts, keep) if k]

    def funnel_fix_bends(self, pts):
        """Replace each section of the line that is tighter than the nose wheel can steer by a funnel: leave the line earlier and
        rejoin it later with a Dubins arc-straight-arc of a constant radius (the FAA bend radius first, then smaller).
        A section is only changed when the funnel passes the drivable screen and stays within FUNNEL_FIX_MAX_DEV_M of the line."""
        try:
            sp0 = SmoothPath(list(pts), None)
            k_thr = max(0.075, 2.15 * math.tan(math.radians(min(40.0, max(15.0, DELTA_CAP_DEG)))) / max(3.0, self.wheelbase))
            r_floor = 1.1 / k_thr
            runs, cur = [], None
            for i in range(int(math.ceil(sp0.s[-1]))):
                if abs(sp0.at(min(sp0.s[-1], i + 0.5))[1]) > k_thr:
                    cur = [i, i] if cur is None else [cur[0], i]
                elif cur is not None:
                    runs.append(tuple(cur))
                    cur = None
            if cur is not None:
                runs.append(tuple(cur))
            runs = [r_ for r_ in runs if r_[1] - r_[0] >= 4]
            if not runs or len(runs) > 4:
                return pts
            work = list(pts)
            for a_m, b_m in reversed(runs):                  # from the end, so the distances of the earlier sections stay valid
                sp = SmoothPath(list(work), None)
                done = False
                for w1 in (30.0, 60.0, 100.0, 150.0):
                    for w2 in (30.0, 60.0, 100.0, 150.0):
                        sA, sB = max(0.0, a_m - w1), min(sp.s[-1], b_m + w2)
                        if sB - sA < 20.0:
                            continue
                        A, B = sp.point_at(sA), sp.point_at(sB)
                        hA, hB = sp.at(sA)[0], sp.at(sB)[0]
                        r_faa = faa_radius(abs(norm180(hB - hA)), self.wheelbase)
                        for R in [r_ for r_ in (r_faa, 0.85 * r_faa, 0.7 * r_faa, 0.55 * r_faa, 0.45 * r_faa) if r_ >= r_floor] + [r_floor]:
                            dub = dubins_capture(A, hA, B, hB, R)
                            if not dub:
                                continue
                            before = [p for p, s_ in zip(sp.p, sp.s) if s_ < sA - 0.5]
                            after = [p for p, s_ in zip(sp.p, sp.s) if s_ > sB + 0.5]
                            cand = before + list(dub) + after
                            win = [p for p, s_ in zip(sp.p, sp.s) if sA - 30.0 <= s_ < sA - 0.5] + list(dub) + \
                                  [p for p, s_ in zip(sp.p, sp.s) if sB + 0.5 < s_ <= sB + 30.0]
                            if len(win) < 3 or not path_physical_screen(SmoothPath(win, None), self.wheelbase, DELTA_CAP_DEG)[0]:
                                continue
                            segs = [(sp.p[i][0], sp.p[i][1], sp.p[i + 1][0], sp.p[i + 1][1]) for i in range(len(sp.p) - 1)]
                            dev = max(min(seg_dist(px, py, *sg) for sg in segs) for px, py in dub)
                            if dev > FUNNEL_FIX_MAX_DEV_M:
                                continue
                            work, done = cand, True
                            self.log("bend funnel: %.0f m section rebuilt with radius %.0f m (FAA %.0f m), %.0f m from the line at most" %
                                     (sB - sA, R, r_faa, dev))
                            break
                        if done:
                            break
                    if done:
                        break
                if not done:
                    return pts                               # one section could not be fixed: leave the line as it was
            return work
        except Exception:                                    # noqa
            return pts

    def faa_round_corners(self, pts, nx, ny):
        """The measured yellow line is followed as it is painted, but its sharp corners (stand line meeting the taxiway
        line, splices) are rounded with the FAA bend radius (AC 150/5300-13B, faa_radius: 33.5-41 m, never tighter than the nose
        wheel allows).  The rounded line replaces the original only when it passes the drivable screen AND stays within
        FAA_ROUND_MAX_DEV_M of the painted line; otherwise the original is kept - never worse than before."""
        try:
            if len(pts) < 3:
                return pts
            fr = lambda th, _w=self.wheelbase: faa_radius(th, _w)
            orig_ok = path_physical_screen(SmoothPath(list(pts), None), self.wheelbase, DELTA_CAP_DEG)[0]
            if orig_ok:
                return pts                                  # already drivable: leave it untouched
            segs = [(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]) for i in range(len(pts) - 1)]
            rounded, dev = None, 0.0
            for corners in (merge_short_edges(list(pts), 14.0), self.simplify_polyline(pts, 1.0), self.simplify_polyline(pts, 3.0)):
                cand = list(SmoothPath(corners, fr).p)
                if len(cand) < 2 or math.hypot(cand[0][0] - nx, cand[0][1] - ny) > 0.001:
                    continue                                # must still start exactly at the nose wheel
                if not path_physical_screen(SmoothPath(list(cand), None), self.wheelbase, DELTA_CAP_DEG)[0]:
                    continue
                d = max(min(seg_dist(px, py, *sg) for sg in segs) for px, py in cand)
                if d > FAA_ROUND_MAX_DEV_M:
                    continue
                rounded, dev = cand, d
                break
            if rounded is None:
                return self.funnel_fix_bends(pts)
            self.log("FAA corner rounding applied: max %.1f m from the painted line" % dev)
            return rounded
        except Exception:                                   # noqa
            return pts

    def funnel_lead_in(self, base, pts, nx, ny, psi, lead, good_head):
        """The 'funnel': pull the aircraft onto the route line with a Dubins path (arc, straight, arc) of constant radius.
        The largest radius first (the FAA bend radius for that turn, then smaller down to what the nose wheel can still steer);
        the first funnel that passes the drivable screen and stays in the taxi corridor wins.  Falls back to the line as it was."""
        try:
            k_thr = max(0.075, 2.15 * math.tan(math.radians(min(40.0, max(15.0, DELTA_CAP_DEG)))) / max(3.0, self.wheelbase))
            r_floor = 1.1 / k_thr
            hd0, _ = base.at(0.0)
            r_faa = faa_radius(abs(norm180(hd0 - psi)), self.wheelbase)
            radii = [r for r in (r_faa, 0.85 * r_faa, 0.7 * r_faa, 0.55 * r_faa, 0.45 * r_faa) if r >= r_floor] + [r_floor]
            seen = set()
            for R in radii:
                key = round(R, 1)
                if key in seen:
                    continue
                seen.add(key)
                for mult in (1.0, 1.25, 1.6, 2.0, 2.6, 3.4, 4.5):
                    ld = min(lead * mult, 500.0)
                    j = next((i for i in range(len(base.s)) if base.s[i] >= ld), len(base.s) - 1)
                    hj, _ = base.at(base.s[j])
                    curve = dubins_capture((nx, ny), psi, base.p[j], hj, R)
                    if not curve:
                        continue
                    cand = remove_backtracks(list(curve) + list(base.p[j + 1:]))
                    if not cand or math.hypot(cand[0][0] - nx, cand[0][1] - ny) > 0.001:
                        continue
                    if good_head(cand, base.s[j] + 60.0):
                        self.log("lead-in funnel: radius %.0f m (FAA %.0f m), joins the route after %.0f m" % (R, r_faa, base.s[j]))
                        return cand
            return pts
        except Exception:                                   # noqa
            return pts

    def lead_fits_aircraft(self, pts, psi):
        """The way from the nose wheel onto the route fits THIS aircraft: it starts the way the nose points and is nowhere
        tighter than its wheelbase can steer with margin (07-12 ENGM A330: a 26 m S-bend, the aircraft went 7 m beside it).
        Every aircraft: the limit comes from its own wheelbase."""
        try:
            sp = SmoothPath(list(pts), None)
            if sp.s[-1] < 2.0:
                return True
            if abs(norm180(sp.at(min(3.0, sp.s[-1]))[0] - psi)) > 8.0:
                return False
            r_ok = clamp(self.wheelbase / math.tan(math.radians(DELTA_CAP_DEG)) * 1.15, 15.0, 60.0)
            s = 0.0
            while s <= sp.s[-1]:
                if abs(sp.at(s)[1]) > 1.0 / r_ok:
                    return False
                s += 2.0
            return True
        except Exception:                                   # noqa
            return True

    def lead_in_fallback(self, net, path, base, pts, nx, ny, psi, gs, off, herr):
        """When the line (even with FAA-rounded corners) is not drivable, or leaves the taxi corridor, replace ONLY the lead-in
        by the smooth curve from the nose wheel to the route (a Hermite curve, FAA bend radius preferred).
        The replacement is used only when it passes the drivable screen AND the corridor check; otherwise the line stays as it was."""
        try:
            segs = [self.net_edge_xy(net, tr) for tr in path]

            def good(p):
                try:
                    sp = SmoothPath(list(p), None)
                    if not path_physical_screen(sp, self.wheelbase, DELTA_CAP_DEG)[0]:
                        return False
                    joined = False
                    for px, py in sp.p:
                        d = min(seg_dist(px, py, *sg) for sg in segs)
                        if not joined:
                            joined = d <= 14.0
                            continue
                        if d > 24.0:
                            return False
                    return True
                except Exception:                           # noqa
                    return False

            def good_head(p, head_len):
                """Like good(), but only the first head_len metres of the line (the funnel is judged where it matters; the rest is the route)."""
                try:
                    q, acc = [p[0]], 0.0
                    for a_, b_ in zip(p, p[1:]):
                        acc += math.hypot(b_[0] - a_[0], b_[1] - a_[1])
                        q.append(b_)
                        if acc >= head_len:
                            break
                    if len(q) < 3:
                        return False
                    sp = SmoothPath(q, None)
                    if not path_physical_screen(sp, self.wheelbase, DELTA_CAP_DEG)[0]:
                        return False
                    joined = False
                    for px, py in sp.p:
                        d = min(seg_dist(px, py, *sg) for sg in segs)
                        if not joined:
                            joined = d <= 14.0
                            continue
                        if d > 24.0:
                            return False
                    return True
                except Exception:                           # noqa
                    return False

            if good(pts):
                return pts
            lead = clamp(max(18.0, 3.0 * gs + 1.8 * off + 1.5 * herr), 18.0, 300.0)
            A = (nx, ny)
            ta = (math.sin(math.radians(psi)), math.cos(math.radians(psi)))
            r_ok = clamp(self.wheelbase / math.tan(math.radians(DELTA_CAP_DEG)) * 1.15, 15.0, 60.0)
            found = []
            for mult in (1.0, 1.25, 1.6, 2.0, 2.6, 3.4):
                ld = min(lead * mult, 400.0)
                j = next((i for i in range(len(base.s)) if base.s[i] >= ld), len(base.s) - 1)
                hj, _ = base.at(base.s[j])
                tb = (math.sin(math.radians(hj)), math.cos(math.radians(hj)))
                curve, kmax = hermite_curve(A, ta, base.p[j], tb)
                cand = remove_backtracks(list(curve) + list(base.p[j + 1:]))
                if cand and math.hypot(cand[0][0] - nx, cand[0][1] - ny) < 0.001 and good(cand):
                    r_need = max(r_ok, faa_radius(abs(norm180(hj - psi)), self.wheelbase))
                    found.append((kmax > 1.0 / r_need, kmax, cand, base.s[j]))
            if not found:
                return self.funnel_lead_in(base, pts, nx, ny, psi, lead, good_head)
            _, kmax, cand, ld = min(found, key=lambda c: (c[0], c[1]))
            self.log("lead-in replaced by the smooth curve (FAA radius rule): %.0f m, min radius %.0f m" % (ld, 1.0 / max(kmax, 1e-9)))
            return cand
        except Exception:                                   # noqa
            return pts

    def _build_route_line(self, net, path, nx, ny, psi=None, gs=0.0):
        """Draw the route line, ONCE, on the yellow line (the pilot's order 02-12: the painted yellow line is the route; the
        line is straight pieces and arcs between the begin and the end of each bend).  The painted bends are NEVER swapped for
        the plain taxiway corners because they are kinky or tight: a bend tighter than the aircraft can steer stays on the
        yellow line and the pilot steers that bend (said, see the route check).  Only when the painted version gives no line
        at all, the plain version is drawn."""
        bends = bool(self._bends_change_the_route(net, path))
        result = self._draw_route_line(net, path, nx, ny, psi, gs, bends)
        if not bends or self.route_line is not None:
            return result
        self.log("painted bends gave no line: the plain taxiway line is drawn")
        return self._draw_route_line(net, path, nx, ny, psi, gs, False)

    def _bends_change_the_route(self, net, path):
        if not any(getattr(net, a, None) is not None for a in ("paint", "lights", "scenery_lines")):
            return False
        try:
            with_bends = green_centerline_path(net, path, self.wheelbase, bends=True)[0]
            without = green_centerline_path(net, path, self.wheelbase, bends=False)[0]
            return list(with_bends.p) != list(without.p)
        except Exception:                           # noqa
            return False

    def _draw_route_line(self, net, path, nx, ny, psi, gs, bends):
        """One smooth line over the whole route, drawn ONCE: it starts at the nose of the aircraft, in the direction the aircraft
        points, joins the route with a smooth curve and then runs over the route (straight pieces and round arcs in the
        bends).  It is not redrawn while driving."""
        self.route_line, self.rl_i = None, 0
        self._route_track_s = None
        self.apron_route_ready = False
        self._route_origin_nose = (float(nx), float(ny))
        self._route_origin_heading = float(psi) if psi is not None else None
        self._guide_ff, self._guide_fb = None, None
        try:
            first = net.trav(*path[0])
            L0 = max(first[4], 1.0)
            ux, uy = (first[2] - first[0]) / L0, (first[3] - first[1]) / L0
            s_foot = clamp((nx - first[0]) * ux + (ny - first[1]) * uy, 0.0, L0)
            foot = (first[0] + ux * s_foot, first[1] + uy * s_foot)          # where we are on the first edge
            fr = lambda th, _w=self.wheelbase, _k=getattr(self, 'route_radius_scale', 1.0): faa_radius(th, _w) * _k
            if USE_LIGHT_LINES and any(getattr(net, a, None) is not None for a in ('lights', 'paint', 'scenery_lines')):
                base_full, green_edges = green_centerline_path(net, path, self.wheelbase, bends=bends)
                self.log_route_sources(net, path)
            else:
                base_full, green_edges = None, 0
            self.route_s_bends = getattr(base_full, "s_bends", None) or []
            for what, _first, _last in self.route_s_bends:
                self.log("route line: " + what)
            if getattr(net, "line_repaired", None):
                self.log("route line: basic line used only near %s m (runway or pavement), the design elsewhere" %
                         ", ".join(str(m) for m in net.line_repaired[:8]))
            if green_edges:
                # Crop only within the FIRST traversed taxiway. A number of
                # vertices is not a distance: WED curves have uneven samples.
                n0 = min(len(base_full.p)-1,
                         bisect_right(base_full.s, L0 + 5.0))
                near = base_full.locate(nx, ny, 0, n0)
                if near is not None:
                    i0, _, s0 = near
                    foot = base_full.point_at(s0)
                    pts0 = [foot] + base_full.p[i0+1:]
                else:
                    pts0 = list(base_full.p)
                base = SmoothPath(pts0,None)
                self.log("measured yellow/green centerline geometry: %d/%d route edges" % (green_edges, len(path)))
                cc = getattr(net, "centre_counts", None)
                if cc:
                    self.log("CENTRE LINE (paint + middle of the taxiway): agree %d, paint only %d, middle only %d, "
                             "network %d, paint and middle disagree %d (stations of %.0f m)" % (
                                 cc["agree"], cc["paint"], cc["middle"], cc["network"], cc["disagree"], 5.0))
            else:
                corners = [foot] + [(net.trav(*tr)[2], net.trav(*tr)[3]) for tr in path]
                if len(corners)>2 and math.hypot(corners[1][0]-foot[0],corners[1][1]-foot[1])<1.0:
                    corners.pop(1)
                corners = merge_short_edges(corners, 14.0)
                base = SmoothPath(corners, fr)
            pts = list(base.p)
            lead = 0.0
            painted_lead = False                    # the way from the nose wheel is the painted yellow line
            # Even when this function is called without an aircraft heading,
            # the *origin* is the measured NOSE WHEEL, never the closest edge
            # node. Infer only the tangent of the first taxiway segment.
            if psi is None:
                psi = base.at(0.0)[0]
            if psi is not None:
                off = math.hypot(nx - foot[0], ny - foot[1])
                hd0, _ = base.at(0.0)
                herr = abs(norm180(hd0 - psi))
                if off > 0.8 or herr > 6.0:                          # not on the line, or not pointing along it
                    # FIRST try the real measured centreline network from the
                    # live GPS/nosewheel position. This is the same rule on an
                    # apron as on a taxiway: nearest valid yellow line, green
                    # measured lights only as bridge/confirmation, then join the
                    # already chosen ATC-route corridor. Do not invent a curve
                    # while real centreline geometry is available.
                    join_s = min(max(25.0, 2.5 * gs + 20.0), base.s[-1])
                    j_meas = max(0, min(bisect_right(base.s, join_s)-1, len(base.p)-2))
                    join_pt = base.point_at(join_s)
                    join_hdg, _ = base.at(join_s)
                    measured_pts, measured_why = measured_centerline_connection(
                        net, (nx, ny), join_pt, start_heading=psi,
                        goal_heading=join_hdg, start_radius=45.0,
                        goal_radius=18.0, allow_green=True, max_ratio=5.0)
                    if measured_pts is not None and len(measured_pts) >= 2 and not self.lead_fits_aircraft(measured_pts, psi):
                        self.log('painted way from the nose wheel is too tight for this aircraft (wheelbase %.1f m): a wider curve onto the route' % self.wheelbase)
                        measured_pts = None
                    if measured_pts is not None and len(measured_pts) >= 2:
                        pts = list(measured_pts)
                        painted_lead = True
                        # append the canonical route after the measured join
                        while j_meas + 1 < len(base.s) and base.s[j_meas+1] <= join_s + 0.5:
                            j_meas += 1
                        pts.extend(base.p[j_meas+1:])
                        lead = _poly_len(measured_pts)
                        self.log('GPS/nosewheel apron acquisition via %s: %.0f m to planned route' %
                                 (measured_why, lead))
                    else:
                        # No measured line from here: only then use a bounded
                        # physically feasible local curve to the planned route.
                        lead = clamp(max(18.0, 3.0 * gs + 1.8 * off + 1.5 * herr), 18.0, 300.0)
                        A = (nx, ny)
                        ta = (math.sin(math.radians(psi)), math.cos(math.radians(psi)))
                        r_ok = clamp(self.wheelbase / math.tan(math.radians(DELTA_CAP_DEG)) * 1.15, 15.0, 60.0)
                        best_c = None
                        for mult in (1.0, 1.25, 1.6, 2.0, 2.6, 3.4):
                            ld = min(lead * mult, 400.0)
                            j = next((i for i in range(len(base.s)) if base.s[i] >= ld), len(base.s) - 1)
                            hj, _ = base.at(base.s[j])
                            tb = (math.sin(math.radians(hj)), math.cos(math.radians(hj)))
                            curve, kmax = hermite_curve(A, ta, base.p[j], tb)
                            if best_c is None or kmax < best_c[0]:
                                best_c = (kmax, curve, j)
                            if kmax <= 1.0 / r_ok:
                                break
                        kmax, curve, j = best_c
                        lead = base.s[j]
                        pts = curve + base.p[j + 1:]
                elif pts:
                    # When already well aligned, still start at the measured
                    # nose wheel rather than at a slightly offset taxi node.
                    pts[0] = (nx, ny)
            if not pts:
                raise ValueError('empty centerline; cannot route from nose wheel')
            # Guarantee exact coordinates of the front gear at the moment of
            # route creation. The smooth lead-in already begins at this point;
            # do not draw an extra straight connector to a network vertex.
            if math.hypot(pts[0][0] - nx, pts[0][1] - ny) > 0.001:
                raise ValueError('route lead-in does not start at nose wheel')
            pts[0] = (float(nx), float(ny))
            # THE ROUTE LINE IS THE DESIGN (straights and one arc per bend): the repairs below may only touch the way
            # from the nose wheel onto it, never the route behind that.
            head, tail = pts, []
            if bends and green_edges and getattr(net, "line_refused", None) is None:
                head, tail = split_after(pts, lead + HEAD_REPAIR_M)
            n_before = len(head)
            head = remove_backtracks(head)          # V3.4.17: no splice hooks in the blue line
            if len(head) != n_before:
                self.log('route line: %d splice zig-zag point(s) removed' % (n_before - len(head)))
            if bends and green_edges and getattr(net, "line_refused", None) is None:
                pts = head + tail                    # THE YELLOW LINE AS PAINTED (straights, one arc per bend): never rounded away from it
            else:
                pts = self.faa_round_corners(head, nx, ny) + tail
            if psi is not None and not painted_lead:      # painted yellow is never swapped for a curve of our own
                pts = self.lead_in_fallback(net, path, base, pts, nx, ny, psi, gs, off, herr)
            self.route_line = SmoothPath(pts, None)
            if bends and green_edges and getattr(net, "line_refused", None):
                self.log("route line design not used on this route: %s" % net.line_refused)
            # Route geometry must stay inside the selected taxi-route corridor.
            # A lead-in may begin off-network on the apron, but once it joins
            # the route a smoothing curve may not cut far outside the taxiway
            # graph just to make a visually pretty bend.
            segs = [self.net_edge_xy(net, tr) for tr in path]
            joined = False
            worst = 0.0
            offs = [min(seg_dist(px, py, *seg) for seg in segs) for px, py in self.route_line.p]
            last_on = max([k for k, o in enumerate(offs) if o <= 14.0] or [len(offs) - 1])
            for k, off_route in enumerate(offs):
                if not joined:
                    joined = off_route <= 14.0
                    continue
                if k > last_on:                      # the way from the network to the stand: off the network by nature
                    break
                if self.route_line.s[k] <= lead + HEAD_REPAIR_M:     # still the turn from the nose wheel onto the route
                    continue
                worst = max(worst, off_route)
                if off_route > 24.0:
                    self.corridor_fail_xy = tuple(self.route_line.p[k])     # where: the turn there is avoided next (07-12)
                    raise ValueError("smoothed route leaves taxiway corridor by %.1f m (point %d of %d, %.0f m of %.0f m)" % (off_route, k, len(offs), self.route_line.s[k], self.route_line.s[-1]))
            if joined and worst > 16.0:
                self.log('route corridor check: max %.1f m from selected taxiway centreline' % worst)
            if getattr(self, 'route_kind', None) == 'arrival' and getattr(self, 'sel_stand', None) in net.stands:
                last = net.trav(*path[-1])
                completed, reason = complete_stand_route(
                    net, self.route_line, last, net.stands[self.sel_stand],
                    self.wheelbase, self.steer_max, self.steer_gain,
                    getattr(self, 'nose_off', 0.0))
                if completed is not None:
                    done = list(completed.p)
                    if bends and green_edges and getattr(net, "line_refused", None) is None:
                        keep, end = split_after(done, max(0.0, completed.s[-1] - STAND_REPAIR_M))
                        if "painted" in str(reason):        # the way onto the stand IS the painted yellow line: kept as it is painted
                            done = keep + end                              # the yellow line as it is painted: straights and the arc of each bend, no rounding
                        else:
                            done = keep + self.faa_round_corners(end, end[0][0], end[0][1])
                    else:
                        done = self.faa_round_corners(done, nx, ny)
                    self.route_line = SmoothPath(done, None)
                    self.apron_route_ready = True
                    self.log('complete planned blue route to stand %s: %s; same path for steering' %
                             (self.sel_stand, reason))
                else:
                    self.log('NO FULL ARRIVAL PATH to stand %s: %s; auto-park will not guess a shortcut' %
                             (self.sel_stand, reason))
            self.route_r = fr(90.0)
            self.log("route line drawn from the aircraft (%.1f m from the line, %.0f deg off): %d points, %.0f m, lead-in %.0f m" % (
                math.hypot(nx - foot[0], ny - foot[1]), abs(norm180(base.at(0.0)[0] - psi)) if psi is not None else 0.0,
                len(self.route_line.p), self.route_line.s[-1], lead))
        except Exception:                                           # noqa
            self.route_line = None
            self.log("route line not drawn:\n" + traceback.format_exc())

    def log_route_sources(self, net, path):
        """One line per route: how many taxiway pieces got their line from the paint, the lights or the network, and how far these
        geometries are apart (issue #3).  Only a log line: nothing is decided here, and it never raises."""
        try:
            key = (id(net), tuple(path))
            if self.__dict__.get("route_sources_logged") == key:
                return
            self.route_sources_logged = key
            found = route_sources(net, path)
            if found is None:
                return
            got, apart = found
            far = "; ".join("%s: max %.1f m, mean %.1f m (%d)" % (k, max(v), sum(v) / len(v), len(v)) for k, v in apart.items())
            self.log("ROUTE SOURCES %d pieces: paint %d, lights %d, network %d%s%s" % (
                got["edges"], got["paint"], got["lights"], got["network"],
                (", both %d" % got["both"]) if got["both"] else "", (" | apart - " + far) if far else ""))
        except Exception:                                       # noqa
            self.log("route sources log failed:\n" + traceback.format_exc())

    @staticmethod
    def net_edge_xy(net, tr):
        t = net.trav(*tr)
        return (t[0], t[1], t[2], t[3])


def make(net, path, nose, heading, gs_ms, kind, stand, wheelbase, nose_off, steer_max, log=lambda text: None):
    """The line from the nose wheel over the route: {"points", "s_bends", "ready" (the line reaches the stand)}, or None."""
    maker = Maker(kind, stand, wheelbase, nose_off, steer_max, log)
    maker.corridor_fail_xy, maker.route_s_bends = None, []
    maker._build_route_line(net, path, nose[0], nose[1], heading, gs_ms)
    if maker.route_line is None:
        return None
    return {"points": [tuple(p) for p in maker.route_line.p], "ready": bool(maker.apron_route_ready),
            "s_bends": [tuple(bend) for bend in maker.route_s_bends]}


def repair(points, wheelbase, log=lambda text: None):
    """The line with only the bends the nose wheel cannot steer replaced by a wider arc; as it was when that fails."""
    maker = Maker(None, None, wheelbase, 0.0, 0.0, log)
    return [tuple(p) for p in maker.funnel_fix_bends(list(points))]

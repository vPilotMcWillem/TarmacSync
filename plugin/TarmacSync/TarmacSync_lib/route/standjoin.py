# -*- coding: utf-8 -*-
# The line that is driven, made once per plan.  No X-Plane calls.
import math
from bisect import bisect_right

from .config import *
from .common import *
from .airport import *
from .centerline import *
from . import standpath
from .speed import path_physical_screen

def _painted_stand_connection(net, start, goal, max_end_m=35.0, max_goal_m=22.0,
                              start_heading=None, goal_heading=None):
    """Measured apron/stand connection over connected yellow centreline pieces.

    Unlike the old single-feature test this follows a graph of adjoining apt.dat
    painted centrelines. Green centreline lights may bridge a measured gap only
    when yellow alone is not connected. No long direct apron shortcut is made.
    """
    pts, why = measured_centerline_connection(
        net, start, goal, start_heading=start_heading, goal_heading=goal_heading,
        start_radius=max_end_m, goal_radius=max_goal_m, allow_green=True, bridge_m=STAND_BRIDGE_M)
    return pts


def _smooth_gap_jumps(pts, wheelbase):
    """apt.dat leaves GAPS in the paint (where the stand lane meets the taxiway, between the dashes of a lane).  The measured way jumps over
    each gap with a straight piece, and the line turns hard at both ends of it: no aircraft can steer that (LFPG F20).  Over a gap there
    is no yellow, so ONE curve replaces the jump: it begins on the line before the jump and ends on the line after it, with the tangent of
    the line there.  The way back and forward is the smallest for which the aircraft can steer the curve.  A way without such a jump, or
    a jump with no steerable curve, stays as it is."""
    try:
        if len(pts) < 4:
            return pts
        sp = SmoothPath(list(pts), None)
        total = sp.s[-1]

        def turn(i):
            if i <= 0 or i >= len(pts) - 1:
                return 0.0
            h1 = math.degrees(math.atan2(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
            h2 = math.degrees(math.atan2(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]))
            return abs(norm180(h2 - h1))
        legs = [(sp.s[i], sp.s[i + 1]) for i in range(len(pts) - 1)
                if sp.s[i + 1] - sp.s[i] >= 8.0 and (turn(i) > 40.0 or turn(i + 1) > 40.0)]
        for i in range(1, len(pts) - 1):                  # a corner of the painted line itself: the same curve round it
            if turn(i) > 40.0 and not any(a - 1.0 <= sp.s[i] <= b + 1.0 for a, b in legs):
                legs.append((sp.s[i], sp.s[i]))
        legs.sort()
        if not legs:
            return pts
        r_ok = clamp(wheelbase / math.tan(math.radians(DELTA_CAP_DEG)) * 1.15, 15.0, 60.0)
        out, cursor = [], 0.0
        for s_i, s_j in legs:
            best = None
            for back, fwd in ((0, 0), (6, 0), (6, 6), (12, 6), (12, 12), (20, 12), (20, 20), (30, 20), (30, 30), (45, 30), (60, 40), (90, 40)):
                s_a, s_b = s_i - back, s_j + fwd
                if s_a < cursor + 1.0 or s_b > total - 1.0:
                    continue
                a, b = sp.point_at(s_a), sp.point_at(s_b)
                if math.hypot(b[0] - a[0], b[1] - a[1]) < 0.5 * r_ok:        # begin and end too close: no real curve
                    continue
                ha, hb = math.radians(sp._tangent_at(s_a)), math.radians(sp._tangent_at(s_b))
                curve, kmax = hermite_curve(a, (math.sin(ha), math.cos(ha)), b, (math.sin(hb), math.cos(hb)))
                if best is None or kmax < best[0]:
                    best = (kmax, s_a, s_b, curve)
                if kmax <= 1.0 / r_ok:
                    break
            if best is None or best[0] > 1.0 / 12.0:
                continue
            _k, s_a, s_b, curve = best
            out += [pt for pt, sv in zip(pts, sp.s) if cursor <= sv < s_a - 0.01] + list(curve)
            cursor = s_b
        if cursor == 0.0:
            return pts
        return out + [pt for pt, sv in zip(pts, sp.s) if sv > cursor + 0.01]
    except Exception:                                       # noqa  - the way as it was
        return pts


def _straight_to_stand(net, spline, goal):
    """The last way onto a stand when the airport data gives no lane and no room for a turn: straight from the end of the
    taxiway to the stand, never over a runway.  Never halfway: the pilot can always take over (07-12)."""
    pav = getattr(net, "pavement", None)
    if pav is None or not len(pav):                  # nothing known of the surroundings: no way of our own
        return None
    ex, ey = spline.p[-1]
    gap = math.hypot(goal[0] - ex, goal[1] - ey)
    n = max(1, int(gap // 5.0))
    way = [(ex + (goal[0] - ex) * k / n, ey + (goal[1] - ey) * k / n) for k in range(1, n + 1)]
    if any(net.runway_at(q[0], q[1], None, 6.0) is not None for q in way):
        return None
    return SmoothPath(list(spline.p) + way, None), 'straight to the stand %.0f m (no lane and no room for a turn in the airport data)' % gap


def complete_stand_route(net, spline, last_edge, stand, wheelbase, steer_max, steer_gain, nose_offset_m=0.0):
    """Complete a *planned* arrival spline from the taxiway to the stand.

    The SAME resulting spline is drawn on the map / ground and steered.  The
    connector is anchored on the final taxiway approach and enters the stand
    from the heading recorded in apt.dat (1300), not from an arbitrary line to
    the stand.  A Hermite curve is C1 continuous at both joins.  Reject curves
    crossing runway pavement or demanding an unachievable turn radius.  The
    airport map does not encode all apron obstacles: this remains an estimated
    apron guidance line, not certified ground clearance.
    """
    if spline is None or not getattr(spline, 'p', None) or len(spline.p) < 2 or not stand:
        return None, 'missing taxiway route or stand'
    px, py = net.proj(stand[0], stand[1])
    # The apt.dat ramp position is the AIRCRAFT location, while guidance
    # explicitly tracks its NOSE WHEEL. Never drive the nosewheel all the
    # way to the stand aircraft reference point: that parks the aircraft
    # too far forward and may collide with jetways or VDGS infrastructure.
    heading = math.radians(stand[2] % 360.0)
    u = (math.sin(heading), math.cos(heading))
    # V3.4.17: the NOSE WHEEL stops ON the apt.dat stand point - exactly where
    # openSAM's VDGS shows STOP (dgs/airport.cpp). The old +nose_offset target
    # drove the nose ~12 m beyond the openSAM STOP position.
    goal = (px, py)
    gap = math.hypot(px - spline.p[-1][0], py - spline.p[-1][1])
    if STAND_PATH_ON and gap > 12.0:                  # the yellow line from the taxiway onto the stand, when it checks out
        try:
            painted_way, text = standpath.find(net, spline, stand, wheelbase)
        except Exception:                             # noqa  - then as before
            painted_way = None
        if painted_way is not None:
            return painted_way, text
    measured = _painted_stand_connection(net, spline.p[-1], goal, start_heading=spline._tangent_at(spline.s[-1]), goal_heading=stand[2] % 360.0)
    undrivable = None
    if measured is not None:
        pts = _smooth_gap_jumps(list(spline.p) + measured[1:], wheelbase)
        painted = SmoothPath(pts, None), 'measured painted yellow/green apron/stand centreline graph'
        return painted              # THE YELLOW LINE IS THE ROUTE (02-12): a bend the aircraft cannot steer stays, the pilot steers it
    if gap <= 1.0:
        if gap <= 0.05:
            return spline, 'stand coincides with taxiway endpoint'
        return SmoothPath(list(spline.p) + [goal], None), 'short stand connection'
    if gap > 400.0:
        return undrivable or _straight_to_stand(net, spline, goal) or (None, 'stand is %.0fm from last taxiway node (no verified apron link)' % gap)
    # Do NOT invent a long apron shortcut through scenery we cannot prove clear.
    # Buildings/static aircraft are not fully represented by apt.dat. If no
    # measured painted lead-in reaches the stand, only a tiny local closure is
    # accepted; otherwise hand control back to the pilot.
    pav = getattr(net, 'pavement', None)
    paved_ok = pav is not None and len(pav) > 0
    if gap > 12.0 and not (paved_ok and gap <= STAND_CONNECT_MAX_M):
        return undrivable or _straight_to_stand(net, spline, goal) or (None, 'no measured painted apron/stand centreline for %.0fm off-network gap' % gap)
    # Do not enter the final taxiway any further backwards than its length.
    # For a green-centerline spline use measured arc length, not vertex indices.
    last_len = max(0.0, float(last_edge[4]))
    s_total = spline.s[-1]
    min_s = max(0.0, s_total - last_len + 3.0)
    min_r = clamp(wheelbase / math.tan(math.radians(
        max(12.0, min(50.0, 0.70 * steer_max * max(steer_gain, 0.3))))), 18.0, 65.0)
    gate = standpath.gate_line_m(net, stand) if STAND_PATH_ON else 0.0
    leads = (20.0, 30.0, 45.0, 60.0, 85.0, 115.0, 155.0, 205.0)
    if gate >= 10.0:
        leads = tuple(sorted(set(leads) | {round(gate, 1)}))
    scored = []
    for back in (0.0, 8.0, 16.0, 25.0, 36.0, 50.0, 70.0, 90.0, 120.0):
        s_attach = max(min_s, s_total - back)
        a = spline.point_at(s_attach)
        angle = math.radians(spline._tangent_at(s_attach))
        t = (math.sin(angle), math.cos(angle))
        for lead in leads:
            b = (px - lead*u[0], py - lead*u[1])
            if math.hypot(a[0]-b[0], a[1]-b[1]) < 10.0:
                continue
            curve, kmax = hermite_curve(a, t, b, u)
            if not curve or kmax > 1.0/min_r:
                # the Hermite curve peaks too sharply: a Dubins path (arc, straight, arc) has a CONSTANT radius, so min_r is guaranteed
                curve = dubins_capture(a, math.degrees(angle), b, stand[2] % 360.0, min_r)
                if not curve or len(curve) < 2:
                    continue
                kmax = 1.0 / min_r
            # Long detours and needless backwards loops are not useful.
            track_len = sum(math.hypot(q[0]-r[0], q[1]-r[1])
                            for r,q in zip(curve,curve[1:])) + lead
            if track_len > max(2.8 * gap + 90.0, 220.0):
                continue
            # Prefer real taxiway until close to its end, then a gentle turn.
            # A 2km route still has a single deterministic connector.
            score = 1000.0*kmax + 0.055*track_len + 0.10*back
            if gate >= 10.0:                          # THE PAINTED GATE LINE: join it where it begins and follow all of it
                score += GATE_LINE_MISSED * max(0.0, gate - lead) + 0.2 * max(0.0, lead - gate)
            scored.append((score, s_attach, a, curve, lead, kmax))
    # The expensive checks (runway clearance, pavement probe) run on the best candidates only, best first, until one passes:
    # the result is the same as checking all of them, at a fraction of the time on X-Plane's main thread.
    valid, near_edge = [], []
    for rank, cand in enumerate(sorted(scored, key=lambda q: q[0])):
        _, _sa, _a, curve, lead, _k = cand
        # Enforce clearance from runway pavement for the apron part.
        # The taxiway route before s_attach has its own hold/crossing rules.
        if any(net.runway_at(pt[0], pt[1], None, 6.0) is not None
               for pt in (curve[1:] + [goal])):
            continue
        # V3.4.17: a longer apron connector is only allowed fully on apt.dat
        # pavement (curve + straight lead-in along the stand heading).
        if gap > 12.0:
            probe = list(curve[1:]) + [(px - f * lead * u[0], py - f * lead * u[1]) for f in (0.75, 0.5, 0.25, 0.0)]
            dense = []
            for q0, q1 in zip(probe, probe[1:]):
                n_s = max(1, int(math.hypot(q1[0]-q0[0], q1[1]-q0[1]) // 3.0))
                dense.extend((q0[0] + (q1[0]-q0[0]) * j / n_s, q0[1] + (q1[1]-q0[1]) * j / n_s) for j in range(n_s))
            unpaved = sum(1 for q in dense if not pav.on_pavement(q[0], q[1])) * 3.0
            if unpaved > 3.0:
                if rank < STAND_EDGE_CANDIDATES:
                    near_edge.append((unpaved, len(dense) * 3.0, cand))
                continue
        valid.append(cand)
        break
    if not valid and near_edge:                    # apt.dat pavement edges are approximate and many stands lie at the edge:
        unpaved, length, cand = min(near_edge, key=lambda q: (q[0], q[2][0]))     # the least unpaved turn, never halfway
        if unpaved <= max(STAND_UNPAVED_MIN_M, STAND_UNPAVED_FRAC * length):
            valid.append(cand)
    scored = valid
    if not scored:
        return undrivable or _straight_to_stand(net, spline, goal) or (None, 'no runway-clear, feasible apron turn to stand')
    _, s_attach, a, curve, lead, kmax = min(scored, key=lambda q:q[0])
    i = max(0, min(bisect_right(spline.s,s_attach)-1,len(spline.p)-2))
    prefix = list(spline.p[:i+1])
    if math.hypot(prefix[-1][0]-a[0],prefix[-1][1]-a[1]) > 0.02:
        prefix.append(a)
    tail = curve[1:]
    n = max(1,int(math.ceil(lead/3.0)))
    for j in range(1,n+1):
        f = j/n
        tail.append((curve[-1][0] + f*(px-curve[-1][0]),
                     curve[-1][1] + f*(py-curve[-1][1])))
    joined = SmoothPath(prefix + tail, None)
    if math.hypot(joined.p[-1][0]-px, joined.p[-1][1]-py) > .1:
        return undrivable or (None, 'stand-geometry discontinuity')
    if undrivable is not None and not _stand_end_drivable(joined, spline, wheelbase):
        return undrivable
    return joined, 'paved apron connector %.0fm; bend radius >= %.0fm; lead-in %.0fm along the stand heading%s' % (
        gap, 1/max(kmax,1e-9), lead, ' (painted gate line %.0fm, %.0fm of it followed)' % (gate, min(gate, lead)) if gate >= 10.0 else '')


def _stand_end_drivable(path, taxi, wheelbase):
    """Can the part that goes from the taxiway onto the stand be driven by this aircraft?"""
    start = max(0.0, taxi.s[-1] - 30.0)
    tail = [path.point_at(start + 2.0 * k) for k in range(int((path.s[-1] - start) // 2.0) + 1)] + [path.p[-1]]
    return bool(path_physical_screen(SmoothPath(tail, None), wheelbase, DELTA_CAP_DEG)[0])

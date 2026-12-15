# -*- coding: utf-8 -*-
import math, re
from .geo import point_segment
from typing import TYPE_CHECKING
if TYPE_CHECKING:                   # type checkers read XPPython3's xp.pyi
    import xp
else:
    try:
        import xp
    except ImportError:
        xp = None
from .config import *
from .breathe import breathe

def norm180(a):
    return (a + 180.0) % 360.0 - 180.0


def brg_of(dx, dy):
    return math.degrees(math.atan2(dx, dy)) % 360.0


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def rdp(pts, tol):
    """Douglas-Peucker: fewer points, the same line within tol."""
    if len(pts) < 3:
        return list(pts)
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = pts[a]
        bx, by = pts[b]
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy)
        best, bi = -1.0, None
        for i in range(a + 1, b):
            px, py = pts[i]
            d = (math.hypot(px - ax, py - ay) if L < 1e-6 else abs((px - ax) * dy - (py - ay) * dx) / L)
            if d > best:
                best, bi = d, i
        if bi is not None and best > tol:
            keep[bi] = True
            stack.append((a, bi))
            stack.append((bi, b))
    return [p for p, k in zip(pts, keep) if k]


def _poly_len(pts):
    return sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1))


def _cut_end(pts, d):
    """The polyline without its last d metres: (points up to the cut, cut point, direction there)."""
    left = d
    i = len(pts) - 1
    while i > 0:
        seg = math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
        if left <= seg and seg > 1e-9:
            f = left / seg
            cut = (pts[i][0] + (pts[i - 1][0] - pts[i][0]) * f, pts[i][1] + (pts[i - 1][1] - pts[i][1]) * f)
            u = ((pts[i][0] - pts[i - 1][0]) / seg, (pts[i][1] - pts[i - 1][1]) / seg)
            return pts[:i] + [cut], cut, u
        left -= seg
        i -= 1
    u = (pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
    n = math.hypot(*u) or 1.0
    return [pts[0]], pts[0], (u[0] / n, u[1] / n)


def _cut_start(pts, d):
    rev, cut, u = _cut_end(pts[::-1], d)
    return rev[::-1], cut, (-u[0], -u[1])


def join_pieces(pieces, radius):
    """Pieces (polylines in travel direction, one per edge) -> one smooth polyline.  Where two pieces meet, both
    are trimmed and a Hermite curve with the right direction at both ends connects them."""
    pieces = [p for p in pieces if len(p) >= 2]
    if not pieces:
        return []
    out = []
    pend = list(pieces[0])
    own = _poly_len(pend)
    for B in pieces[1:]:
        lenB = _poly_len(B)
        uA = (pend[-1][0] - pend[-2][0], pend[-1][1] - pend[-2][1])
        uB = (B[1][0] - B[0][0], B[1][1] - B[0][1])
        th = abs(norm180(brg_of(uB[0], uB[1]) - brg_of(uA[0], uA[1])))
        gap = math.hypot(B[0][0] - pend[-1][0], B[0][1] - pend[-1][1])
        d = radius * math.tan(math.radians(min(th, 150.0)) / 2.0) if th >= 6.0 else 0.0
        if gap > 0.7:
            d = max(d, min(10.0, 3.0 * gap))
        d = min(d, 0.45 * own, 0.45 * lenB)
        if d < 1.0:
            out.extend(pend[:-1])
            pend = list(B)
            own = lenB
            continue
        A_trim, PA, tA = _cut_end(pend, d)
        B_trim, PB, tB = _cut_start(B, d)
        S = math.hypot(PB[0] - PA[0], PB[1] - PA[1]) * 1.1
        n = max(3, int(S / 1.5))
        con = []
        for k in range(1, n):
            t = k / n
            h00, h10, h01, h11 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t, -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
            con.append((h00 * PA[0] + h10 * tA[0] * S + h01 * PB[0] + h11 * tB[0] * S,
                        h00 * PA[1] + h10 * tA[1] * S + h01 * PB[1] + h11 * tB[1] * S))
        out.extend(A_trim)
        out.extend(con)
        pend = B_trim
        own = _poly_len(B_trim)
    out.extend(pend)
    return out


def hermite_curve(a, ta, b, tb, n=48):
    """Cubic Hermite from point a (unit direction ta) to point b (unit direction tb): (points, max curvature 1/m)."""
    S = 1.2 * math.hypot(b[0] - a[0], b[1] - a[1])
    pts = []
    for k in range(n + 1):
        t = k / n
        h00, h10, h01, h11 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t, -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
        pts.append((h00 * a[0] + h10 * ta[0] * S + h01 * b[0] + h11 * tb[0] * S,
                    h00 * a[1] + h10 * ta[1] * S + h01 * b[1] + h11 * tb[1] * S))
    kmax = 0.0
    for i in range(1, len(pts) - 1):
        x1, y1 = pts[i - 1]
        x2, y2 = pts[i]
        x3, y3 = pts[i + 1]
        d1, d2 = math.hypot(x2 - x1, y2 - y1), math.hypot(x3 - x2, y3 - y2)
        if d1 < 1e-6 or d2 < 1e-6:
            continue
        dh = math.radians(norm180(brg_of(x3 - x2, y3 - y2) - brg_of(x2 - x1, y2 - y1)))
        kmax = max(kmax, abs(dh) / (0.5 * (d1 + d2)))
    return pts, kmax


def faa_radius(turn_deg, wheelbase=0.0):
    """Centreline radius of a taxiway bend as the FAA designs it (AC 150/5300-13B and its Taxiway Fillet Design Tool): about
    33.5 m (110 ft) for a 50 degree turn up to 41 m (135 ft) for a 100 degree turn; for turns of 90 degrees or more the radius
    is the one that keeps the nose wheel angle at 50 degrees at most.  The real painted yellow line has this radius."""
    r = 33.5 + 7.5 * clamp((abs(turn_deg) - 50.0) / 50.0, 0.0, 1.0)
    if wheelbase > 0.0:
        r = max(r, wheelbase / math.tan(math.radians(50.0)) * 1.15)       # never tighter than a 50 degree nose wheel angle allows
    return r


def merge_short_edges(pts, min_len):
    """Corner points of a route: two neighbours closer than min_len (a zig-zag of short taxi network edges, e.g. on an apron) are replaced by
    their middle point, so the fillet arcs get room and the bend stays drivable.  First and last point stay."""
    pts = list(pts)
    changed = True
    while changed and len(pts) > 3:
        changed = False
        for i in range(1, len(pts) - 2):
            if math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) < min_len:
                mid = ((pts[i][0] + pts[i + 1][0]) / 2.0, (pts[i][1] + pts[i + 1][1]) / 2.0)
                pts[i:i + 2] = [mid]
                changed = True
                break
    return pts


def remove_backtracks(pts, max_seg_m=30.0, max_turn_deg=100.0):
    """V3.4.17: remove splice zig-zags from a route polyline.

    Where a measured (painted) centreline is spliced onto the apt.dat graph,
    the painted line can run a few metres past the junction node, after which
    the route doubles back: a 4-m-radius hook that no aircraft can drive, so
    the whole blue route was rejected. A point is dropped when the route turns
    back by more than max_turn_deg there AND one of its two segments is shorter
    than max_seg_m (a real taxiway corner never reverses on such a short leg).
    First and last point are always kept.
    """
    pts = [tuple(p) for p in pts]
    # drop exact duplicates first
    out = [pts[0]] if pts else []
    for p in pts[1:]:
        if math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > 0.05:
            out.append(p)
    pts = out
    changed = True
    while changed and len(pts) > 2:
        changed = False
        for i in range(1, len(pts) - 1):
            ax, ay = pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]
            bx, by = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
            la, lb = math.hypot(ax, ay), math.hypot(bx, by)
            if la < 1e-6 or lb < 1e-6:
                del pts[i]
                changed = True
                break
            cosang = max(-1.0, min(1.0, (ax * bx + ay * by) / (la * lb)))
            if math.degrees(math.acos(cosang)) > max_turn_deg and min(la, lb) < max_seg_m:
                del pts[i]
                changed = True
                break
    return pts


def seg_dist(x, y, sx, sy, ex, ey):
    breathe()
    return point_segment(x, y, sx, sy, ex, ey)


def fmt_dist(m):
    m = max(0.0, m)
    if m >= 1000.0:
        return "%.1f km" % (m / 1000.0)
    return "%d m" % (int(round(m / 10.0)) * 10 if m >= 100.0 else int(round(m / 5.0)) * 5)


def _norm_text(t):
    return re.sub(r"[^A-Z0-9]", "", (t or "").upper())


def _stand_suffixes(name):
    """Possible abbreviated stand labels, preserving the full apt.dat name.

    Example: 'Ramp 7A' -> '7A'; 'Fedex Cargo 1' -> 'Cargo 1', '1'.
    A short name is accepted ONLY when it uniquely identifies a stand.
    """
    words = re.findall(r"[A-Z0-9]+", name.upper())
    return [" ".join(words[i:]) for i in range(1, len(words))]


def zeg_naam(name):
    out = []
    for ch in name.upper():
        if ch in NATO:
            out.append(NATO[ch])
        elif ch.isdigit():
            out.append(CIJFER[int(ch)])
    return " ".join(out)




def clean_callsign(raw):
    """Aircraft call sign / tail number as typed in the aircraft file: letters and digits only, upper case, max 10 characters."""
    return "".join(ch for ch in str(raw or "").upper() if ch.isalnum() and ch.isascii())[:10]


def atc_readback(items, via_names=(), callsign=""):
    """Spoken ATC-style readback of a typed taxi instruction.

    items: [(kind, value)] as produced by parse_destination_input: ("stand", name) | ("rwy", end) |
    ("hp", (runway_end, (label, traversal))).  via_names: taxiway names after VIA, in order.
    Returns '' when there is nothing to read back.
    """
    parts = []
    for kind, val in items:
        if kind == "stand":
            parts.append("stand " + zeg_naam(val))
        elif kind == "rwy":
            parts.append("runway %s, hold short" % zeg_naam(val))
        else:
            rwy, hp = val
            label = str(hp[0]).split(" (")[0]
            parts.append("holding point %s runway %s, hold short" % (zeg_naam(label), zeg_naam(rwy)))
    if not parts:
        return ""
    text = "Taxi to " + " and ".join(parts)
    if via_names:
        text += " via " + ", ".join(zeg_naam(v) for v in via_names)
    cs = clean_callsign(callsign)
    if cs:
        text += ", " + zeg_naam(cs)                     # FAA: the readback ends with the aircraft call sign
    return text



def dubins_capture(a_xy, a_hdg_deg, b_xy, b_hdg_deg, radius, step=1.0):
    """Shortest 'funnel' from the aircraft pose A to the pose B on the route line: an arc, a straight piece and an arc
    (Dubins CSC path) with a constant turn radius `radius` - so the curvature never exceeds 1/radius.

    Coordinates in metres (x east, y north); headings are compass degrees (0 = north, clockwise).
    Returns a list of (x, y) points every `step` m starting exactly at A and ending exactly at B, or None when no such path
    exists (the poses are too close for this radius)."""
    try:
        R = float(radius)
        if not (R > 0.5) or not all(math.isfinite(v) for v in (a_xy[0], a_xy[1], b_xy[0], b_xy[1], a_hdg_deg, b_hdg_deg)):
            return None
        th0 = math.radians(90.0 - a_hdg_deg)
        th1 = math.radians(90.0 - b_hdg_deg)
        two_pi = 2.0 * math.pi

        def centre(p, th, s):                       # s = +1: turning left (counter clockwise), -1: right
            return (p[0] - s * R * math.sin(th), p[1] + s * R * math.cos(th))

        best = None
        for s1 in (1, -1):
            for s2 in (1, -1):
                c1, c2 = centre(a_xy, th0, s1), centre(b_xy, th1, s2)
                dx, dy = c2[0] - c1[0], c2[1] - c1[1]
                D = math.hypot(dx, dy)
                phi = math.atan2(dy, dx)
                cands = []
                if s1 == s2:
                    cands.append(phi)
                else:
                    if D < 2.0 * R:
                        continue
                    base = math.asin(max(-1.0, min(1.0, -R * (s2 - s1) / D)))
                    cands += [phi + base, phi + math.pi - base]
                for hs in cands:
                    p1 = (c1[0] + s1 * R * math.sin(hs), c1[1] - s1 * R * math.cos(hs))
                    p2 = (c2[0] + s2 * R * math.sin(hs), c2[1] - s2 * R * math.cos(hs))
                    ux, uy = math.cos(hs), math.sin(hs)
                    straight = (p2[0] - p1[0]) * ux + (p2[1] - p1[1]) * uy
                    if straight < -1e-6:
                        continue
                    if abs((p2[0] - p1[0]) * uy - (p2[1] - p1[1]) * ux) > 1e-3 * max(1.0, R):
                        continue
                    arc1 = (s1 * (hs - th0)) % two_pi
                    arc2 = (s2 * (th1 - hs)) % two_pi
                    total = R * (arc1 + arc2) + max(straight, 0.0)
                    if best is None or total < best[0]:
                        best = (total, s1, s2, c1, c2, hs, p1, p2, arc1, arc2, max(straight, 0.0))
        if best is None:
            return None
        _, s1, s2, c1, c2, hs, p1, p2, arc1, arc2, straight = best
        pts = [(float(a_xy[0]), float(a_xy[1]))]
        n1 = max(1, int(math.ceil(R * arc1 / step)))
        for i in range(1, n1 + 1):
            h = th0 + s1 * arc1 * i / n1
            pts.append((c1[0] + s1 * R * math.sin(h), c1[1] - s1 * R * math.cos(h)))
        n2 = max(1, int(math.ceil(straight / step))) if straight > 1e-6 else 0
        for i in range(1, n2 + 1):
            f = i / n2
            pts.append((p1[0] + (p2[0] - p1[0]) * f, p1[1] + (p2[1] - p1[1]) * f))
        m2 = max(1, int(math.ceil(R * arc2 / step)))
        for i in range(1, m2 + 1):
            h = hs + s2 * arc2 * i / m2
            pts.append((c2[0] + s2 * R * math.sin(h), c2[1] - s2 * R * math.cos(h)))
        pts[-1] = (float(b_xy[0]), float(b_xy[1]))
        return pts
    except Exception:                               # noqa
        return None

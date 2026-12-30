# -*- coding: utf-8 -*-
"""Panels, lines, circles, letters and icons straight in OpenGL, in a plain X-Plane window.

A Canvas answers the few calls of Dear ImGui that the bars use and keeps the corners in arrays; they are made again only
when something shown changes, and every frame only the kept arrays are drawn (some 20x faster than ImGui)."""
import math
import time
from array import array
from ctypes import c_float, c_ubyte

from . import airmap, gldirect, letters


def rgba(h, a=1.0):
    return (int(h[1:3], 16) / 255.0, int(h[3:5], 16) / 255.0, int(h[5:7], 16) / 255.0, a)


NAVY, EDGE = rgba("#16243F", 0.92), rgba("#2C4170")
YELLOW, BLUE = rgba("#FFB323"), rgba("#3D8BFF")
INK, GREY, SLATE = rgba("#EDFAFF"), rgba("#B3BCBD"), rgba("#4A5568")
SIGN_BLUE = rgba("#0F5FD6")                 # the runway sign: yellow letters on blue
DARK, GREEN, RED = rgba("#0A0F1C"), rgba("#23C16B"), rgba("#FF3B30")

# the letters stand where ImGui's own letters (7 x 13 at size 1) stood, so every width and place of the layout stays
CHAR_W, LINE_H = 7.0, 13.0                          # from one letter to the next, and the height of a line
LEFT, BASE, CAP, GLYPH_W = 1.5, 10.5, 7.0, 5.0      # inside that cell: left side, base line, height and width of a capital
STROKE, STROKE_MIN = 1.05, 0.85                     # thickness of the letters at size 1, and at least (in pixels)
BOLD = 1.35                         # bold letters: the lines this much thicker
SNAP_FROM = 0.8                                     # letters at least this big (size per pixel) stand on whole pixels
SMALL_EDGE = 0.7                                    # the soft edge of very small letters, in pixels
RETRY_S = 5.0                                       # a failed picture is tried again after this long
_TEXTS = {}                                         # (text, size, pixel) -> corners and alphas, round (0, 0)
_PLACED, _PLACED_MAX = {}, 500                   # words already moved and coloured
_TEXTS_MAX = 1500
_SHAPES, _SHAPES_MAX = {}, 600                      # the same for panels, boxes, lines and circles: a new picture is mostly old parts


# -- the icons and the aircraft: on anything with ImGui's draw list calls; c() makes its colour
def draw_sync_icon(dl, c, ix, iy, size, background_only=False):
    """The TarmacSync icon (TarmacSync_web/TarmacSync_icon.svg, 512 x 512) drawn with lines: no texture needed."""
    k = size / 512.0
    P = lambda x, y: (ix + x * k, iy + y * k)
    try:
        dl.push_clip_rect(ix, iy, ix + size, iy + size, True)
    except Exception:                               # noqa
        pass
    dl.add_rect_filled(ix, iy, ix + size, iy + size, c(*DARK), 112 * k)
    try:                                            # the two yellow taxi lines behind
        for a, b, cc, d in (((0, 560), (140, 288), (265, 145), (560, 110)), ((140, 560), (140, 372), (335, 285), (560, 250))):
            dl.add_bezier_cubic(*(P(*a) + P(*b) + P(*cc) + P(*d)), c(*YELLOW), max(1.0, 8 * k))
    except Exception:                               # noqa - a draw list without curves, the icon stays readable
        pass
    try:
        dl.pop_clip_rect()
    except Exception:                               # noqa
        pass
    if background_only:
        return
    dl.add_rect(*(P(140, 100) + P(372, 430)), c(*INK), 30 * k, 0, max(1.0, 26 * k))          # the clipboard
    dl.add_rect_filled(*(P(196, 74) + P(316, 130)), c(*INK), 18 * k)
    pts = ((200, 370), (236, 286), (296, 250), (312, 170))                                    # the route on it
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        dl.add_line(*(P(x1, y1) + P(x2, y2)), c(*BLUE), max(1.0, 18 * k))
    for (x, y), r, col in zip(pts, (17, 12, 12, 17), (YELLOW, INK, INK, YELLOW)):
        dl.add_circle_filled(*P(x, y), r * k, c(*col))


def draw_warning_icon(dl, c, ix, iy, size):
    """The warning icon (TarmacXP: TarmacSync/features/sync_wrong_stand.svg), in place of the TarmacSync icon."""
    k = size / 512.0
    P = lambda x, y: (ix + x * k, iy + y * k)
    dl.add_rect_filled(ix, iy, ix + size, iy + size, c(*DARK), 112 * k)
    dl.add_rect(ix, iy, ix + size, iy + size, c(*RED), 112 * k, 0, max(1.5, 20 * k))
    corners, th = ((256, 104), (420, 392), (92, 392)), max(1.5, 34 * k)
    for (x1, y1), (x2, y2) in zip(corners, corners[1:] + corners[:1]):
        dl.add_line(*(P(x1, y1) + P(x2, y2)), c(*INK), th)
        dl.add_circle_filled(*P(x1, y1), th / 2.0, c(*INK))
    dl.add_line(*(P(256, 208) + P(256, 290)), c(*RED), max(2.0, 40 * k))
    dl.add_circle_filled(*P(256, 340), max(1.2, 22 * k), c(*RED))


def draw_xp_icon(dl, c, ix, iy, size):
    """The TarmacXP icon (TarmacSync_web/TarmacXP_icon.svg): the same background as TarmacSync, then < / > ."""
    k = size / 512.0
    P = lambda x, y: (ix + x * k, iy + y * k)
    draw_sync_icon(dl, c, ix, iy, size, background_only=True)
    th = max(1.0, 34 * k)
    for pts in (((196, 166), (106, 256), (196, 346)), ((316, 166), (406, 256), (316, 346))):
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            dl.add_line(*(P(x1, y1) + P(x2, y2)), c(*INK), th)
        dl.add_circle_filled(*P(*pts[1]), th / 2.0, c(*INK))         # round corner, as stroke-linejoin round
    dl.add_line(*(P(284, 140) + P(228, 372)), c(*BLUE), th)


def draw_aircraft(dl, col, x, y, r):
    """The aircraft from above with its nose to the right, r = half its length."""
    k = r / 62.0
    for part in airmap.AIRCRAFT:
        pts = [(x - py * k, y + px * k) for px, py in part]
        for a, b in zip(pts[1:], pts[2:]):
            dl.add_triangle_filled(*(pts[0] + a + b), col)


# -- the corners
def _bytes(col):
    return bytes(int(max(0.0, min(1.0, v)) * 255.0 + 0.5) for v in (tuple(col) + (1.0,))[:4])


def _kept(draw):
    """A shape drawn before with the same numbers is copied, not worked out again."""
    def call(self, *args):
        key = (draw.__name__, args, self.pixel, self._clip)
        got = _SHAPES.get(key)
        if got is None:
            v, c = len(self._v), len(self._c)
            draw(self, *args)
            if len(_SHAPES) >= _SHAPES_MAX:
                _SHAPES.clear()
            _SHAPES[key] = (self._v[v:], self._c[c:])
        else:
            self._v += got[0]
            self._c += got[1]
    return call


def _round_rect(x0, y0, x1, y1, r):
    r = min(r, abs(x1 - x0) / 2.0, abs(y1 - y0) / 2.0)
    if r < 0.5:
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    n = max(3, min(12, int(r / 2.0) + 2))
    out = []
    for cx, cy, first in ((x0 + r, y0 + r, 2), (x1 - r, y0 + r, 3), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 1)):
        for i in range(n + 1):
            a = (first + i / float(n)) * math.pi / 2.0
            out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return [p for i, p in enumerate(out) if abs(p[0] - out[i - 1][0]) + abs(p[1] - out[i - 1][1]) > 1e-4]


def _normals(pts, closed):
    """At every point the direction across the outline, long enough for a sharp corner (as ImGui)."""
    n = len(pts)
    edges = []
    for i in range(n if closed else n - 1):
        dx, dy = pts[(i + 1) % n][0] - pts[i][0], pts[(i + 1) % n][1] - pts[i][1]
        d = math.hypot(dx, dy) or 1.0
        edges.append((dy / d, -dx / d))
    out = []
    for i in range(n):
        a = edges[i - 1] if closed or i else edges[0]
        b = edges[i] if closed or i < n - 1 else edges[-1]
        x, y = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
        k = 1.0 / max(0.25, x * x + y * y)
        out.append((x * k, y * k))
    return out


def held(px, stops):
    """Where the aircraft on its line is drawn: stops = [(x of a holding point, furthest centre before it)], from left to right."""
    for at, stop in stops:
        if px <= at + 0.01:
            return min(px, stop)
    return px


class Canvas:
    """One picture of a window w x h: coordinates from its top left corner, y down, as ImGui had them.
    pixel = one screen pixel in these units (the soft edge is that wide)."""

    bold = False                                    # the next letters are drawn thicker

    def __init__(self, w=0.0, h=0.0, hovered=False, pixel=1.0):
        self.w, self.h, self.hovered, self.pixel = float(w), float(h), hovered, pixel
        self.items, self.texts = [], []             # items: what paint() draws, in order; texts: what is written
        self.plane_box = None                       # (x0, x1, y, r) of the aircraft on its line
        self.plane_stops = ()                       # see held()
        self._v, self._c = array("f"), bytearray()
        self._scale, self._cursor, self._clip = 1.0, (0.0, 0.0), None

    # -- ImGui's window calls, as far as the bars use them
    def get_window_draw_list(self):
        return self

    def get_window_position(self):
        return 0.0, 0.0

    def get_window_size(self):
        return self.w, self.h

    def is_window_hovered(self):
        return self.hovered

    def get_color_u32_rgba(self, *col):
        return col

    def set_window_font_scale(self, k):
        self._scale = k

    def calc_text_size(self, txt):
        return float(int(CHAR_W * self._scale * len(txt) + 0.99999)), LINE_H * self._scale

    def set_cursor_screen_pos(self, p):
        self._cursor = p

    def text_colored(self, txt, *col):
        self.texts.append(txt)
        x, y = math.floor(self._cursor[0]), math.floor(self._cursor[1])
        # the same words at the same place (most of them, when a window is laid out again) are a plain copy
        key = (txt, self._scale, self.pixel, col, x, y, self.bold)
        got = _PLACED.get(key)
        if got is None:
            v, c = len(self._v), len(self._c)
            self._put(*self._text(txt, self._scale, self.bold), col, float(x), float(y))
            if len(_PLACED) >= _PLACED_MAX:
                _PLACED.clear()
            _PLACED[key] = (self._v[v:], self._c[c:])
        else:
            self._v += got[0]
            self._c += got[1]

    def text_turned(self, cx, cy, txt, col, scale):
        """Text turned 90 degrees clockwise (read top to bottom), centred on (cx, cy)."""
        self.texts.append(txt)
        xy, alpha, n = self._text(txt, scale)
        hw, hh = CHAR_W * scale * len(txt) / 2.0, LINE_H * scale / 2.0
        turned = array("f", xy)
        turned[0::2] = array("f", [cx + hh - y for y in xy[1::2]])
        turned[1::2] = array("f", [cy - hw + x for x in xy[0::2]])
        self._put(turned, alpha, n, col, 0.0, 0.0)
        return True

    def _text(self, txt, scale, bold=False):
        key = (txt, round(scale, 4), round(self.pixel, 4), bold)
        got = _TEXTS.get(key)
        if got is None:
            if len(_TEXTS) >= _TEXTS_MAX:
                _TEXTS.clear()
            sub = Canvas(pixel=self.pixel)
            th = max(STROKE_MIN * self.pixel, STROKE * scale) * (BOLD if bold else 1.0)
            x = LEFT * scale
            sharp = scale >= SNAP_FROM * self.pixel     # on screen pixels: sharp; very small letters keep their shape
            snap = lambda v: (math.floor(v / self.pixel + 1e-6) + 0.5) * self.pixel if sharp else v
            if not sharp:
                sub.pixel = self.pixel * SMALL_EDGE     # a narrower soft edge, or small letters run shut
            for ch in txt:
                for (a0, b0), (a1, b1) in ((not sharp and letters.SMALL_SHAPES.get(ch)) or letters.strokes(ch)):
                    sub._stroke_piece(snap(x + a0 * GLYPH_W * 1.5 * scale), snap((BASE - b0 * CAP) * scale),
                                      snap(x + a1 * GLYPH_W * 1.5 * scale), snap((BASE - b1 * CAP) * scale), th)
                x += CHAR_W * scale
            got = _TEXTS[key] = (sub._v, sub._c[3::4], len(sub._v) // 2)      # drawn in white: only the alpha counts
        return got

    def _put(self, xy, alpha, n, col, dx, dy):
        if not n:
            return
        moved = array("f", xy)
        if dx or dy:
            moved[0::2] = array("f", map(dx.__add__, xy[0::2]))
            moved[1::2] = array("f", map(dy.__add__, xy[1::2]))
        self._v += moved
        r, g, b, a = _bytes(col)
        start = len(self._c)
        self._c += bytes((r, g, b, a)) * n
        self._c[start + 3::4] = alpha if a == 255 else alpha.translate(bytes(v * a // 255 for v in range(256)))

    def _stroke_piece(self, x0, y0, x1, y1, th):
        """One stroke of a letter (white): square ends half the thickness longer, soft sides."""
        dx, dy = x1 - x0, y1 - y0
        d = math.hypot(dx, dy)
        ux, uy = (dx / d, dy / d) if d > 1e-6 else (1.0, 0.0)
        if d <= 1e-6:
            th *= 1.4                               # a dot is seen better a little bigger
        end = th / 2.0
        x0, y0, x1, y1 = x0 - ux * end, y0 - uy * end, x1 + ux * end, y1 + uy * end
        f = self.pixel
        core = max(0.0, (th - f) / 2.0)
        white, clear = b"\xff\xff\xff\xff", b"\xff\xff\xff\x00"
        bands = [(core + f, clear, core, white), (-core, white, -core - f, clear)]
        if core:
            bands.insert(1, (core, white, -core, white))
        for a, ca, b, cb in bands:
            self._quad((x0 - uy * a, y0 + ux * a), (x1 - uy * a, y1 + ux * a), (x1 - uy * b, y1 + ux * b),
                       (x0 - uy * b, y0 + ux * b), ca, ca, cb, cb)

    def _quad(self, p, q, r, s, cp, cq, cr, cs):
        self._v.extend((p[0], p[1], q[0], q[1], r[0], r[1], p[0], p[1], r[0], r[1], s[0], s[1]))
        self._c += cp + cq + cr + cp + cr + cs

    def _fill(self, pts, col):
        """A convex area with a soft edge."""
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))
        if len(pts) < 3 or not area:
            return
        full = _bytes(col)
        clear = full[:3] + b"\x00"
        half = self.pixel / 2.0 * (1.0 if area > 0 else -1.0)
        norms = _normals(pts, True)
        inner = [(x - nx * half, y - ny * half) for (x, y), (nx, ny) in zip(pts, norms)]
        outer = [(x + nx * half, y + ny * half) for (x, y), (nx, ny) in zip(pts, norms)]
        a = inner[0]
        for b, c in zip(inner[1:], inner[2:]):
            self._v.extend((a[0], a[1], b[0], b[1], c[0], c[1]))
        self._c += full * (3 * (len(pts) - 2))
        for i in range(len(pts)):
            self._quad(inner[i - 1], outer[i - 1], outer[i], inner[i], full, clear, clear, full)

    def _stroke(self, pts, col, th, closed=False):
        if len(pts) < 2:
            return
        full = _bytes(col)
        f = self.pixel
        if th < f:                                  # thinner than a pixel: fainter, not narrower
            full = full[:3] + bytes((int(full[3] * th / f),))
        clear = full[:3] + b"\x00"
        core = max(0.0, (th - f) / 2.0)
        bands = [(core + f, clear, core, full), (-core, full, -core - f, clear)]
        if core:
            bands.insert(1, (core, full, -core, full))
        norms = _normals(pts, closed)
        n = len(pts)
        for i in range(n if closed else n - 1):
            (x0, y0), (x1, y1), (a0, b0), (a1, b1) = pts[i], pts[(i + 1) % n], norms[i], norms[(i + 1) % n]
            for a, ca, b, cb in bands:
                self._quad((x0 + a0 * a, y0 + b0 * a), (x1 + a1 * a, y1 + b1 * a), (x1 + a1 * b, y1 + b1 * b),
                           (x0 + a0 * b, y0 + b0 * b), ca, ca, cb, cb)

    # -- ImGui's draw list calls
    @_kept
    def add_rect_filled(self, x0, y0, x1, y1, col, rounding=0.0, *flags):
        self._fill(_round_rect(x0, y0, x1, y1, rounding), col)

    @_kept
    def add_rect(self, x0, y0, x1, y1, col, rounding=0.0, flags=0, thickness=1.0):
        self._stroke(_round_rect(x0 + 0.5, y0 + 0.5, x1 - 0.5, y1 - 0.5, rounding), col, thickness, True)

    @_kept
    def add_line(self, x0, y0, x1, y1, col, thickness=1.0):
        self._stroke([(x0 + 0.5, y0 + 0.5), (x1 + 0.5, y1 + 0.5)], col, thickness)

    @_kept
    def add_triangle_filled(self, x0, y0, x1, y1, x2, y2, col):
        self._fill([(x0, y0), (x1, y1), (x2, y2)], col)

    @_kept
    def add_circle_filled(self, x, y, r, col, *segments):
        n = max(12, min(48, int(8 + r * 1.5)))
        self._fill([(x + r * math.cos(i * 2 * math.pi / n), y + r * math.sin(i * 2 * math.pi / n)) for i in range(n)], col)

    def push_clip_rect(self, x0, y0, x1, y1, *intersect):
        self._clip = (x0, y0, x1, y1)

    def pop_clip_rect(self):
        self._clip = None

    @_kept
    def add_bezier_cubic(self, x0, y0, x1, y1, x2, y2, x3, y3, col, thickness, *segments):
        pts = []
        for i in range(25):
            t = i / 24.0
            u = 1.0 - t
            a, b, c, d = u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t
            pts.append((a * x0 + b * x1 + c * x2 + d * x3, a * y0 + b * y1 + c * y2 + d * y3))
        run = []
        for p, q in zip(pts, pts[1:]):              # only the part inside the clip
            cut = _clip_line(p, q, self._clip) if self._clip else (p, q)
            if cut is None or (run and run[-1] != cut[0]):
                self._stroke(run, col, thickness)
                run = []
            if cut:
                run = run + [cut[1]] if run else list(cut)
        self._stroke(run, col, thickness)

    # -- the parts that move smoothly, f = how far along their line (0..1); a stand-in for ImGui ignores these
    def _close(self):
        if self._v:
            self.items.append(("kept", _packed(self._v, self._c)))
            self._v, self._c = array("f"), bytearray()

    def _part(self, draw):
        sub = Canvas(pixel=self.pixel)
        draw(sub)
        return _packed(sub._v, sub._c)

    def live_line(self, x0, x1, y, s, dashed):
        """The progress line: still to go blue, behind the aircraft yellow (taxi: the dashed yellow taxi line)."""
        self._close()
        if not dashed:
            def both(dl, px):
                dl.add_line(px, y, x1, y, BLUE, 7.0 * s)
                dl.add_line(x0, y, px, y, YELLOW, 7.0 * s)
            self.items.append(("redraw", both, x0, x1, [None, None]))
            return
        dash, step = 14 * s, 24 * s
        self.items.append(("redraw", lambda dl, px: dl.add_line(px, y, x1, y, BLUE, 7.0 * s), x0, x1, [None, None]))
        starts = [x0 + i * step for i in range(int(max(0.0, x1 - x0) / step) + 1)]
        whole = self._part(lambda dl: [dl.add_line(d, y, d + dash, y, YELLOW, 4.0 * s) for d in starts])
        each = whole[2] // len(starts)

        def full(px):
            return max(0, min(len(starts), int((px - x0 - dash) // step) + 1))

        def rest(dl, px):
            d = x0 + full(px) * step
            if d < px:
                dl.add_line(d, y, min(d + dash, px), y, YELLOW, 4.0 * s)
        self.items.append(("cut", whole, x0, x1, lambda px: full(px) * each))
        self.items.append(("redraw", rest, x0, x1, [None, None]))

    def live_plane(self, x0, x1, y, r, hot, stops=()):
        """The aircraft on the line: drawn once, then only moved."""
        self._close()
        self.plane_box = (x0, x1, y, r)
        self.plane_stops = stops

        def draw(dl):
            if hot:
                dl.add_circle_filled(0.0, y, r * 1.25, SLATE)
            draw_aircraft(dl, INK, 0.0, y, r)
        self.items.append(("move", self._part(draw), x0, x1))

    def plane_at(self, f):
        """(x0, y0, x1, y1) of the aircraft now, or None."""
        if self.plane_box is None:
            return None
        x0, x1, y, r = self.plane_box
        x = held(x0 + (x1 - x0) * f, self.plane_stops)
        return x - r, y - r, x + r, y + r

    def draws(self, f):
        """[(packed, how many corners, moved this far)] at f: the kept arrays; only the moving line is made again,
        and only when its end moved a quarter of a pixel."""
        out = []
        for item in self.items:
            kind = item[0]
            if kind == "kept":
                out.append((item[1], item[1][2], 0.0))
                continue
            x0, x1 = item[2], item[3]
            px = x0 + (x1 - x0) * f
            if kind == "move":
                out.append((item[1], item[1][2], held(px, self.plane_stops)))
            elif kind == "cut":
                out.append((item[1], item[4](px), 0.0))
            else:
                cache, q = item[4], round(px * 4.0 / self.pixel)
                if cache[0] != q:
                    cache[1] = self._part(lambda dl: item[1](dl, q * self.pixel / 4.0))
                    cache[0] = q
                out.append((cache[1], cache[1][2], 0.0))
        return out


def _packed(v, c):
    """(corners, colours, how many, the arrays they lie in)."""
    n = len(v) // 2
    if not n:
        return None, None, 0, None
    return (c_float * len(v)).from_buffer(v), (c_ubyte * len(c)).from_buffer(c), n, (v, c)


def _clip_line(p, q, box):
    """The part of the line inside the box, or None."""
    x0, y0, x1, y1 = box
    dx, dy = q[0] - p[0], q[1] - p[1]
    lo, hi = 0.0, 1.0
    for d, room in ((-dx, p[0] - x0), (dx, x1 - p[0]), (-dy, p[1] - y0), (dy, y1 - p[1])):
        if not d:
            if room < 0:
                return None
        elif d < 0:
            lo = max(lo, room / d)
        else:
            hi = min(hi, room / d)
    if lo > hi:
        return None
    at = lambda t: q if t == 1.0 else p if t == 0.0 else (p[0] + dx * t, p[1] + dy * t)
    return at(lo), at(hi)


def paint(GL, xp, layers):
    """Kept arrays on the screen.  layers = [(draws, left, top, box)]: draws = Canvas.draws(), (left, top) = where the
    picture's top left corner goes, box = (x, y, width, height) in screen pixels, nothing is drawn outside it.
    Everything that is changed is put back, also when drawing fails."""
    xp.setGraphicsState(0, 0, 0, 0, 1, 0, 0)
    GL.glPushClientAttrib(GL.GL_CLIENT_VERTEX_ARRAY_BIT)
    try:
        GL.glPushAttrib(GL.GL_ENABLE_BIT | GL.GL_SCISSOR_BIT | GL.GL_TRANSFORM_BIT | GL.GL_CURRENT_BIT)
        try:
            GL.glDisable(GL.GL_CULL_FACE)           # X-Plane leaves it on
            GL.glDisableClientState(GL.GL_TEXTURE_COORD_ARRAY)
            GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
            GL.glEnableClientState(GL.GL_COLOR_ARRAY)
            GL.glEnable(GL.GL_SCISSOR_TEST)
            GL.glMatrixMode(GL.GL_MODELVIEW)
            for draws, left, top, box in layers:
                GL.glScissor(*box)
                GL.glPushMatrix()
                try:
                    GL.glTranslatef(left, top, 0.0)
                    GL.glScalef(1.0, -1.0, 1.0)     # our y runs down
                    for packed, count, dx in draws:
                        if not count:
                            continue
                        if dx:
                            GL.glTranslatef(dx, 0.0, 0.0)
                        GL.glColorPointer(4, GL.GL_UNSIGNED_BYTE, 0, packed[1])
                        GL.glVertexPointer(2, GL.GL_FLOAT, 0, packed[0])
                        GL.glDrawArrays(GL.GL_TRIANGLES, 0, count)
                        if dx:
                            GL.glTranslatef(-dx, 0.0, 0.0)
                finally:
                    GL.glPopMatrix()
        finally:
            GL.glPopAttrib()
    finally:
        GL.glPopClientAttrib()


class Window:
    """A plain X-Plane window, without frame in the flight overlay layer unless asked otherwise.  It keeps its picture, and it answers ImGui's
    three mouse questions, asked once a frame from the draw callback.  The wheel, the right button and the cursor do what
    they did on XPPython3's ImGui windows."""

    def __init__(self, xp, geo, draw, what, visible=0, key=None, decoration=None, layer=None):
        self.xp, self.what = xp, what
        self.down = self.clicked = self.drawn = self.told = False
        self.scrolled = 0                           # clicks of the wheel since the last look (up is more)
        self.picture, self.key, self.result, self.quick, self.retry = None, None, None, None, 0.0
        self.refs = [xp.findDataRef("sim/graphics/view/" + n) for n in ("modelview_matrix", "projection_matrix", "viewport")]
        self.windowID = xp.createWindowEx(*geo, visible, draw, self.click, key, self.cursor, self.wheel, None,
                                          xp.WindowDecorationNone if decoration is None else decoration,
                                          xp.WindowLayerFlightOverlay if layer is None else layer, self.right_click)
        xp.bringWindowToFront(self.windowID)

    def delete(self):
        wid, self.windowID = self.windowID, None
        if wid is not None:
            self.xp.destroyWindow(wid)

    # -- mouse
    def click(self, wid, x, y, status, ref):
        if status == self.xp.MouseDown:
            self.down = self.clicked = True
        elif status != self.xp.MouseDrag:
            self.down = False
        return 1

    def right_click(self, *a):
        return 1

    def wheel(self, wid, x, y, wheel, clicks, ref):
        if wheel == 0:
            self.scrolled += clicks
        return 1

    def cursor(self, *a):
        return self.xp.CursorDefault

    def is_mouse_clicked(self, button):
        return self.clicked

    def is_mouse_down(self, button):
        return self.down

    def is_window_hovered(self):
        if self.clicked:
            return True
        x, y = self.xp.getMouseLocationGlobal()
        left, top, right, bottom = self.xp.getWindowGeometry(self.windowID)
        return left <= x <= right and bottom <= y <= top

    # -- picture
    def ready(self):
        return time.time() >= self.retry

    def pixel(self, geo):
        """One screen pixel in window units (UI scaling, HiDPI), and the window in pixels."""
        left, top, right, bottom = geo
        box = airmap.native_box(self.refs, (left, bottom, right, top))
        return ((right - left) / float(box[2]) if box[2] > 0 else 1.0), box

    def show(self, geo, key, build, f=lambda result, picture: 0.0):
        """Draw this frame: build(canvas) only when key, the size or the pixel size changed; f(result, picture) = how far
        along the line the moving parts are now."""
        GL = gldirect.load()
        if self.quick is None or self.quick.GL is not GL:
            self.quick = airmap.Quick(GL)
        pixel, box = self.pixel(geo)
        w, h = geo[2] - geo[0], geo[1] - geo[3]
        key = (w, h, round(pixel, 4), key)
        if key != self.key or self.picture is None:
            canvas = Canvas(w, h, self.is_window_hovered(), pixel)
            result = build(canvas)
            canvas._close()
            self.picture, self.result, self.key = canvas, result, key
        draws = self.picture.draws(f(self.result, self.picture))
        paint(self.quick, self.xp, [(draws, geo[0], geo[1], box)])
        self.drawn = True

    def failed(self, exc):
        """Never a crash, one line in the log, and the window is tried again a little later."""
        if not self.told:
            self.told = True
            print("TarmacSync: %s: %r" % (self.what, exc))
        self.retry = time.time() + RETRY_S
        self.picture = self.key = None
        self.down = self.clicked = False

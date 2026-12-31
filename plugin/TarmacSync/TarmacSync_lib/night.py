# -*- coding: utf-8 -*-
"""The line on the ground: instead of one long line a small glowing wheel that crawls over the route line, ahead of
the nose wheel (with Speed dependent: the faster you taxi, the further ahead); in its own colour by day and at night.  Of the wheel only its
flat top shows, 4 cm above the ground: a narrow stripe with round ends along the route, longer the further ahead it is
(from the cockpit it then still looks longer than wide), with a narrow glow beside it.
It is made the same way as the blue line was: an OBJ8 object, on ground that is probed, so the cockpit, the nose and
other aircraft are in front of it by themselves.  It is laid down in short pieces, one instance each, whose ends are cut
on the slant in a bend, so they meet without a chink or an overlap.  The object holds every piece, look and size;
datarefs of an instance show the one wanted."""
import hashlib
import math
import os
import re
import struct
import time
import traceback
import zlib
from bisect import bisect_right
from operator import itemgetter

from . import groundline

# the colours to choose from: those of the line (blue, green) and of the bars (yellow, white), as sRGB
COLOURS = {"blue": (15, 181, 232), "green": (26, 168, 92), "yellow": (255, 179, 35), "white": (237, 250, 255),
           "dark blue": (0, 51, 102), "orange": (255, 122, 0)}
DAY_COLOUR, NIGHT_COLOUR = "blue", "green"
# Colour vision: the colours (by day, at night) to choose from: three for everyone, three for the colour-blind
VISION = {"standard": (DAY_COLOUR, NIGHT_COLOUR), "blue and white": ("blue", "white"), "yellow and white": ("yellow", "white"),
          "red-green blind": ("dark blue", "yellow"), "blue-yellow blind": ("dark blue", "orange"),
          "colour-blind": ("dark blue", "white")}
# settings: name -> (default, lowest, highest); size in cm, distance in m from the nose wheel when standing (any
# fraction), brightness (above 100: more light) and strength of the glow in %
RANGES = {"ball_size": (79, 20, 500), "ball_dist": (32.0, 10.0, 100.0), "ball_bright": (64, 50, 200),
          "ball_glow": (10, 10, 100)}
AHEAD_END_M = 100.0             # the distance at top speed
TOP_KT = 30.0                   # top speed of the aircraft taxiing by itself (also TarmacPilot's ATD)
TOP_TAXIBOT_KT = 22.0           # ... and while TarmacPilot's TaxiBot pulls
AHEAD_EASE_S = 1.5              # how calmly the distance follows the speed, the slider and the TaxiBot
KT_PER_MS = 3600.0 / 1852.0
VIS_CLEAR_M, VIS_FULL_M = 5000.0, 200.0     # visibility: below the first brighter than the slider, full at the second
M_PER_SM = 1609.344
SUN_DATAREF = "sim/graphics/scenery/sun_pitch_degrees"
TIME_DATAREF = "sim/time/total_flight_time_sec"                 # sim time: stands still in pause
SPEED_DATAREF = "sim/flightmodel/position/groundspeed"          # m/s
VIS_DATAREF = "sim/weather/aircraft/visibility_reported_sm"
SKY_DATAREFS = tuple("sim/graphics/misc/outside_light_level_" + c for c in "rgb")  # the light of the world, 0..1
NIGHT_BELOW, DAY_ABOVE = -4.0, -2.0         # degrees of the sun; in between it stays what it was
# our own files of earlier versions: nothing else is ever removed
OWN_FILES = re.compile(r"(ball_\d+_\d+\.obj|route_ball(_day)?\.obj|route_night(_lit)?\.png|route_darkblue_lit\.png|"
                       r"ball_(blue|green|yellow|white)(_lit)?\.png)$")
NEW_FILES = re.compile(r"wheel_[0-9a-f]{12}(\.obj|\.png|_lit\.png)$")        # those of the wheel as it is now
BRIGHT_FAINT, BRIGHT_FULL = 10, 100     # brightness (%) of the faintest picture and of the full one; above: only light
FAINTEST = 0.7                  # how much of the colour comes through at BRIGHT_FAINT; all of it at BRIGHT_FULL
# the picture, all of it in radii of the wheel around its middle: so the size slider makes all of it larger or smaller
GLOW_R = 1.6                    # the glow around the middle of the wheel, out to nothing: narrow
GLOW_STOPS = ((0.0, 0.85), (0.35, 0.35), (1.0, 0.0))    # (part of GLOW_R, how much of the colour) at power 1
# the object: OBJ8 cannot scale or recolour, so it holds a flat square for every size and look
SIZES = 42                      # radii from RADIUS_MIN to RADIUS_MAX, each the same factor (1.16) above the last
RADIUS_MIN, RADIUS_MAX = 0.005, 2.5
LIFTS = 2                       # steps of what the brightness adds to the colour
POWERS = 10                     # steps of the strength of the glow: one for every 10% of the Glow slider, each the same factor
POWER_MIN, POWER_MAX = 0.5, 11.0            # Glow 10 (hardly any glow) .. Glow 100 (a strong one)
LOOKS = len(COLOURS) * LIFTS * POWERS
# the shape along the route: a straight middle and two round ends
LOOKS_LONG = 5.5                # metres ahead for each time it is longer than wide, glow and all: the height of the eye
MIDDLE = 4.0                    # half the length of the middle at its shortest, in radii: LENGTH 5 times the width
PIECE = 8.0 / 3.0               # length of a piece of the middle, in radii
END_R = GLOW_R * (32 / 30.0)    # length of an end with its glow and the margin of its cell, in radii
BENDS = (0.0, 1 / 80.0, 1 / 40.0, 1 / 25.0, 1 / 17.0, 1 / 12.0)    # curves (1 / radius of the bend) of a slanted piece
MIDDLES_MAX = int(round(2.0 * (100.0 / LOOKS_LONG * GLOW_R - GLOW_R) / PIECE))
INSTANCES = MIDDLES_MAX + 2
GRID_M = 0.75                   # the ground under the wheel is probed this often along the route, once
TANGENT_M = 0.5                 # the direction of the route at a joint is taken over this far to both sides
TEX = 1024                      # the texture, square; one CELL square of it for every look
CELL, EDGE = 64, 2              # ... with a margin of EDGE pixels around the glow
PIECE_REF, SIZE_REF, LOOK_REF, LIGHT_REF = ("tarmacxp/tarmacsync/wheel_" + n for n in ("piece", "size", "look", "light"))
REFS = (PIECE_REF, SIZE_REF, LOOK_REF, LIGHT_REF)
DAY_NITS = 5000.0               # light of the wheel at brightness BRIGHT_FULL by day; above it evenly more
NIGHT_PART = 0.06               # ... and this part of it at night (300 nits at BRIGHT_FULL)
LIGHT_PER = 0.01375             # light for every % of brightness: 0.7 at 50, 0.9 at 64, 2.75 at 200
LIGHT_MOST = 3       # the most light the object can give, in parts of DAY_NITS


def opacity(bright):
    """From FAINTEST at BRIGHT_FAINT evenly to 1 at BRIGHT_FULL and above."""
    lo, hi = BRIGHT_FAINT, BRIGHT_FULL
    return FAINTEST + (1.0 - FAINTEST) * (max(lo, min(hi, bright)) - lo) / float(hi - lo)


def light(bright):
    """The light by day, in parts of DAY_NITS: in proportion to the slider."""
    return max(0.0, min(RANGES["ball_bright"][2], bright)) * LIGHT_PER


def glow_alphas(glow, boost=1.0):
    """The GLOW_STOPS at this strength of the Glow slider: as they are at 50, evenly stronger above and weaker below,
    never more than all of the colour.  boost: what the brightness slider makes of that strength."""
    _start, lo, hi = RANGES["ball_glow"]
    power = max(lo, min(hi, glow)) / 50.0 * boost
    return tuple(1.0 - (1.0 - a) ** power for _at, a in GLOW_STOPS)


def lift(bright):
    """0 at BRIGHT_FAINT, evenly to 1 at BRIGHT_FULL and above."""
    return (opacity(bright) - FAINTEST) / (1.0 - FAINTEST)


def mix(a, b, part):
    """The colour this part of the way from a to b."""
    return tuple(int(round(x + (y - x) * part)) for x, y in zip(a, b))


def size_index(radius_m):
    """The size of the object nearest to this radius; -1: too small to show at all."""
    if not radius_m >= RADIUS_MIN / 2.0:
        return -1
    at = math.log(max(radius_m, RADIUS_MIN) / RADIUS_MIN) / math.log(RADIUS_MAX / RADIUS_MIN)
    return min(SIZES - 1, int(round(at * (SIZES - 1))))


def size_radius(k):
    return RADIUS_MIN * (RADIUS_MAX / RADIUS_MIN) ** (k / float(SIZES - 1))


def power_of(k):
    return POWER_MIN * (POWER_MAX / POWER_MIN) ** (k / float(POWERS - 1))


def look_index(colour, bright, glow):
    """The look of the object for these: its colour, what the brightness adds and the strength of the glow."""
    _start, lo, hi = RANGES["ball_glow"]
    p = int(round((max(lo, min(hi, glow)) - lo) / float(hi - lo) * (POWERS - 1)))
    return (list(COLOURS).index(colour) * LIFTS + int(round(lift(bright) * (LIFTS - 1)))) * POWERS + p


def look_parts(k):
    """(colour, lift 0..1, strength of the glow) of one look."""
    n, p = divmod(k, POWERS)
    c, u = divmod(n, LIFTS)
    return list(COLOURS)[c], u / float(LIFTS - 1), power_of(p)


def glow_alpha(part, power):
    """The alpha of the glow at this part of its radius: GLOW_STOPS as they are at power 1, evenly stronger above and
    weaker below, never more than all of the colour."""
    for (a, va), (b, vb) in zip(GLOW_STOPS, GLOW_STOPS[1:]):
        if part <= b:
            return 1.0 - (1.0 - (va + (vb - va) * (part - a) / (b - a))) ** power
    return 0.0


def texel(look, r):
    """(r, g, b, a) of a look at r radii from the middle: the glow and the wheel on it, all in the one colour."""
    colour, up, power = look
    full = tuple(c * 255.0 / max(COLOURS[colour]) for c in COLOURS[colour])        # the same hue, as light as it gets
    rgb = COLOURS[colour] if colour == "dark blue" else mix(COLOURS[colour], full, up)      # dark blue stays dark
    strong = FAINTEST + (1.0 - FAINTEST) * up
    soft = 1.0 / ((CELL / 2 - EDGE) / GLOW_R)               # one pixel of the cell, in radii: smooth edges
    glow = glow_alpha(r / GLOW_R, power)
    disc = max(0.0, min(1.0, (1.0 - r) / soft + 0.5))
    return rgb + (int(round(255 * (glow + max(0.0, strong - glow) * disc))),)


def png(width, height, rows):
    """RGBA rows (bytes, top first) as the bytes of a PNG file."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(b"\x00" + row for row in rows), 6)) + chunk(b"IEND", b""))


def textures():
    """(the picture by day, the lit picture) as PNG bytes.  The lit one is already dimmed by the alpha."""
    per = TEX // CELL
    step = GLOW_R / (CELL / 2 - EDGE) / 4.0                 # radii between two radii that are worked out
    near = [[int(round(math.hypot(x + 0.5 - CELL / 2, y + 0.5 - CELL / 2) * GLOW_R / (CELL / 2 - EDGE) / step))
             for x in range(CELL)] for y in range(CELL)]
    most = max(max(row) for row in near)
    day, lit = [bytearray(TEX * 4) for _ in range(TEX)], [bytearray(b"\0\0\0\xff" * TEX) for _ in range(TEX)]
    for k in range(LOOKS):
        look = look_parts(k)
        ramp = [texel(look, n * step) for n in range(most + 1)]
        a_ = [bytes(t) for t in ramp]
        b_ = [bytes([(c * t[3] + 127) // 255 for c in t[:3]] + [255]) for t in ramp]
        row0, x0 = (k // per) * CELL, (k % per) * CELL * 4
        for y in range(CELL):
            day[row0 + y][x0:x0 + CELL * 4] = b"".join([a_[n] for n in near[y]])
            lit[row0 + y][x0:x0 + CELL * 4] = b"".join([b_[n] for n in near[y]])
    return png(TEX, TEX, map(bytes, day)), png(TEX, TEX, map(bytes, lit))


def middles(gap, r_index):
    """The number of pieces of the middle for a wheel this far ahead of the nose wheel: total length, glow and all, is
    gap / LOOKS_LONG times the total width, and never shorter than MIDDLE; in whole pieces."""
    half = max(MIDDLE, gap / LOOKS_LONG * GLOW_R - GLOW_R)
    return 0 if r_index < 0 else max(1, min(MIDDLES_MAX, int(round(2.0 * half / PIECE))))


def bend_index(curve):
    return min(range(len(BENDS)), key=lambda n: abs(BENDS[n] - abs(curve)))


def outline(piece, r):
    """[(x, z)] of the corners of a piece in metres, its front to the north (-z): front left, front right, back right,
    back left.  Piece 0 is an end; 1 and on the middle for a bend of BENDS[piece - 1] to the right (longer left)."""
    wide = r * END_R                                    # half the width, to the edge of the cell
    if piece == 0:
        long_ = END_R * r / 2.0
        return [(-wide, -long_), (wide, -long_), (wide, long_), (-wide, long_)]
    long_ = PIECE * r / 2.0
    slant = math.tan(math.asin(min(1.0, long_ * BENDS[piece - 1])))
    left, right = long_ + wide * slant, long_ - wide * slant
    return [(-wide, -left), (wide, -right), (wide, right), (-wide, left)]


def obj_text(day_png, lit_png):
    """The object: for every kind of piece, size and look one flat shape, its top at the height of the instance.  An
    end shows the round half of a look, the middle the line across its middle.  Datarefs hide all but one; nested, so
    X-Plane skips a whole hidden group at once."""
    per = TEX // CELL
    verts, idx, rows = [], [], []

    def only(k, ref, first=0, many=1):
        """A group shown only while the dataref is k (for a group of many: one of its values)."""
        low = first + k * many
        return ["ANIM_begin", "ANIM_hide -1000000 %.1f %s" % (low - 0.5, ref),
                "ANIM_hide %.1f 1000000 %s" % (low + many - 0.5, ref)]

    for piece in range(len(BENDS) + 1):
        rows += only(piece, PIECE_REF)
        for size in range(SIZES):
            corners = outline(piece, size_radius(size))
            rows += only(size, SIZE_REF)
            for c in range(len(COLOURS)):
                rows += only(c, LOOK_REF, 0, LIFTS * POWERS)
                for u in range(LIFTS):
                    rows += only(u, LOOK_REF, c * LIFTS * POWERS, POWERS)
                    for p in range(POWERS):
                        k = (c * LIFTS + u) * POWERS + p
                        u0, u1 = (k % per) / float(per), (k % per + 1) / float(per)
                        top = 1.0 - (k // per) / float(per)
                        middle = top - 0.5 / per
                        front = top if piece == 0 else middle
                        n = len(verts)
                        verts += ["VT %.4f 0 %.4f 0 1 0 %.6f %.6f" % (x, z, s, t)
                                  for (x, z), s, t in zip(corners, (u0, u1, u1, u0), (front, front, middle, middle))]
                        rows += only(k, LOOK_REF)
                        rows += ["TRIS %d 6" % len(idx), "ANIM_end"]
                        idx += [n, n + 1, n + 2, n, n + 2, n + 3]        # clockwise seen from above
                    rows += ["ANIM_end"]
                rows += ["ANIM_end"]
            rows += ["ANIM_end"]
        rows += ["ANIM_end"]
    head = ["I", "800", "OBJ", "", "TEXTURE " + day_png, "TEXTURE_LIT " + lit_png, "",
            "POINT_COUNTS %d 0 0 %d" % (len(verts), len(idx)), ""]
    state = ["GLOBAL_no_shadow", "ATTR_LOD 0 20000", "ATTR_poly_os 2",
             "ATTR_light_level 0 %d %s %d" % (LIGHT_MOST, LIGHT_REF, DAY_NITS * LIGHT_MOST)]
    return "\n".join(head + verts + [""] + ["IDX %d" % i for i in idx] + [""] + state + rows) + "\n"


def files():
    """(name of the object, {name: bytes}).  The names hold what is in them: X-Plane keeps objects by name."""
    day, lit = textures()
    mark = hashlib.sha1(day + lit + obj_text("", "").encode("ascii")).hexdigest()[:12]
    names = "wheel_%s.obj" % mark, "wheel_%s.png" % mark, "wheel_%s_lit.png" % mark
    return names[0], {names[0]: obj_text(names[1], names[2]).encode("ascii"), names[1]: day, names[2]: lit}


def write_if_new(path, data):
    try:
        with open(path, "rb") as f:
            if f.read() == data:
                return
    except OSError:
        pass
    with open(path, "wb") as f:
        f.write(data)


def ahead_m(start, kt, top_kt):
    """The distance ahead of the nose wheel at this ground speed: from start (standing) to AHEAD_END_M (top speed),
    eased in and out."""
    u = max(0.0, min(1.0, kt / top_kt))
    return start + (AHEAD_END_M - start) * u * u * (3.0 - 2.0 * u)


def bright_for(slider, vis_m):
    """The brightness (%) at this visibility: the slider when clear, evenly up to 100 as it closes in (a slider above
    100 stays as it is); not known or not sensible: the slider."""
    if vis_m is None or not vis_m >= 0.0:
        return float(slider)
    part = max(0.0, min(1.0, (VIS_CLEAR_M - vis_m) / (VIS_CLEAR_M - VIS_FULL_M)))
    return slider + max(0.0, BRIGHT_FULL - slider) * part


def day_part(level):
    """The part of the day's light at this outside light (0..1): NIGHT_PART in the dark, all of it in full light; in
    steps of 0.01, so that the wheel is not laid anew for every tiny change."""
    return round(NIGHT_PART + (1.0 - NIGHT_PART) * level, 2)


class Wheel(groundline.GroundLine):
    """The one wheel, in the colour of the day or of the night."""
    PULL_S = 0.5                    # how calmly the wheel is drawn to where it was measured to be
    ROLL_MS = 100.0                 # ... never faster than this on top of the aircraft's own speed (m/s)
    STEP_MAX_S = 0.5                # a longer frame counts as this much
    SINCE_MAX_S = 1.0               # the nose is taken to roll on this long after it was last measured
    MOVED_M = 0.002                 # less than this: not placed again
    DRIVING_M = 0.01                # less than this between two ticks: the nose did not move along the line
    FORWARD_MS = 2.0                # faster than this (m/s) is no pushback: a new route starts rolling forward
    # the top of the wheel is LINE_LIFT_M (4 cm) above the ground, as the blue line was

    def __init__(self, ground):
        self.ground = ground                # main's GroundLine: it knows the X-Plane folder; its long line is not drawn
        self.day_colour, self.night_colour = DAY_COLOUR, NIGHT_COLOUR
        self.size_cm, self.slider = RANGES["ball_size"][0], RANGES["ball_bright"][0]
        self.glow = RANGES["ball_glow"][0]
        self.by_speed = True                # Speed dependent: further ahead the faster you taxi
        self.vis_m, self.bright = None, float(self.slider)      # the weather; the brightness shown
        self.tug = False                    # TarmacPilot's TaxiBot pulls: a lower top speed
        self.dark, self.sun, self.vis = False, None, None
        self.sky, self.level = None, None              # the datarefs of the outside light; its level now
        self.start_m, self.top_kt = RANGES["ball_dist"][0], TOP_KT     # the slider, and the top speed of now
        self.ref_time, self.ref_speed = None, None
        self.gl_loop = None
        self.obj, self.obj_loading, self.obj_gen = None, False, 0       # loaded once, kept from route to route
        self.insts, self.refs = [], []
        self.values = [0.0, -1.0, 0.0, 0.0]     # piece, size, look, light: as last given to an instance
        super().__init__()

    def _reset(self):
        super()._reset()
        self.ball_s, self.ball_sent, self.ahead = None, None, 0.0     # metres along the line; of the wheel to the nose
        self.ball_t, self.way = 0.0, 0                  # way: 1 forward, -1 back, 0 not (yet) known
        self.nose_s, self.nose_t = None, None           # the nose wheel at the last tick, and the sim time then
        self.at = None                                  # local x, y, z of the top of the middle of the wheel
        self.gap = 0.0                                  # metres along the line from the nose wheel to the wheel
        self.placed = None                              # what the instances were last laid down with
        self.ground_at, self.sent_to = {}, {}           # probed grid points; what each instance was given

    # -- the settings, the time of day, the weather
    def look(self, day_colour, night_colour, size_cm, bright, glow, by_speed=True):
        """The colours, diameter, brightness, glow and Speed dependent chosen in the settings."""
        self.by_speed = by_speed
        self.day_colour, self.night_colour, self.size_cm, self.glow = day_colour, night_colour, size_cm, glow
        self.slider, self.bright = bright, bright_for(bright, self.vis_m)
        # X-Plane is not touched here: this comes from the settings window while it draws, where placing an
        # instance is refused; the next tick of the flight loop sends it (also in pause).

    def is_night(self):
        """By the height of the sun; not known: day."""
        try:
            if self.sun is None:
                self.sun = groundline.xp.findDataRef(SUN_DATAREF)
            pitch = float(groundline.xp.getDataf(self.sun))
            if pitch < NIGHT_BELOW:
                self.dark = True
            elif not pitch <= DAY_ABOVE:                    # also "not a number": day
                self.dark = False
        except Exception:                                   # noqa
            self.dark = False
        return self.dark

    def visibility_m(self):
        """Metres, as X-Plane reports it; None: not known."""
        try:
            if self.vis is None:
                self.vis = groundline.xp.findDataRef(VIS_DATAREF)
            return float(groundline.xp.getDataf(self.vis)) * M_PER_SM
        except Exception:                                   # noqa
            return None

    def light_level(self):
        """The luminance (Rec. 709) of the outside light, 0..1; None: not known."""
        try:
            if self.sky is None:
                refs = [groundline.xp.findDataRef(n) for n in SKY_DATAREFS]
                if None in refs:
                    return None
                self.sky = refs
            r, g, b = (float(groundline.xp.getDataf(ref)) for ref in self.sky)
            level = 0.2126 * r + 0.7152 * g + 0.0722 * b
            return None if math.isnan(level) else max(0.0, min(1.0, level))
        except Exception:                                   # noqa
            return None

    def line_tick(self, points, nose=None, ahead=RANGES["ball_dist"][0]):
        """As GroundLine.line_tick; ahead: the distance of the ball when the aircraft stands."""
        self.root = self.ground.root
        self.start_m, self.top_kt = ahead, TOP_TAXIBOT_KT if self.tug else TOP_KT
        self.is_night()
        self.vis_m = self.visibility_m()
        self.level = self.light_level()
        self.bright = bright_for(self.slider, self.vis_m)
        if self.gl_failed and self.gl_loop is not None:     # a frame failed: the loop could not do this itself
            self.clear_line()
        super().line_tick(points, nose, ahead)

    # -- the wheel: an object with one instance, a flight loop rolls it
    def write_and_load(self):
        """Called when the ground along the whole route is known."""
        self.tidy(os.path.join(self.root, *groundline.FOLDER))
        self.attach()

    def tidy(self, folder, keep=()):
        """Our files of earlier versions go; with keep, also those of another look of the wheel as it is now."""
        try:
            names = os.listdir(folder)
        except OSError:
            return
        for old in names:
            if OWN_FILES.match(old) or (keep and NEW_FILES.match(old) and old not in keep):
                try:
                    os.remove(os.path.join(folder, old))
                except OSError:
                    self.log("old route ball file not removed: %s" % old)

    def load(self):
        """Once: the object and its textures written (if not there yet), then loaded by X-Plane."""
        xp = groundline.xp
        folder = os.path.join(self.root, *groundline.FOLDER)
        os.makedirs(folder, exist_ok=True)
        name, content = files()
        self.tidy(folder, content)
        for part, data in content.items():
            write_if_new(os.path.join(folder, part), data)
        if not self.refs:                       # before the load: the object asks for them
            for ref, read in zip(REFS, (self.read_piece, self.read_size, self.read_look, self.read_light)):
                self.refs.append(xp.registerDataAccessor(ref, dataType=xp.Type_Float, writable=0, readFloat=read))
        self.obj_gen += 1
        self.obj_loading = True
        xp.loadObjectAsync("/".join(groundline.FOLDER + (name,)), self.loaded, self.obj_gen)

    # the datarefs also answer what an instance was given, as those of the blue line did
    def read_piece(self, ref):
        return self.values[0]

    def read_size(self, ref):
        return self.values[1]

    def read_look(self, ref):
        return self.values[2]

    def read_light(self, ref):
        return self.values[3]

    def loaded(self, obj, gen):
        """X-Plane has the object.  All closed since: given back at once."""
        try:
            if gen != self.obj_gen or not self.obj_loading:
                if obj:
                    groundline.xp.unloadObject(obj)
                return
            self.obj_loading = False
            if not obj:
                self.fail("TarmacRabbit OBJ could not be loaded")
                return
            self.obj = obj
            if self.gl_loop is not None and self.done and not self.todo:        # a route is waiting for it
                self.make_instance()
            self.log("TarmacRabbit loaded")
        except Exception:                           # noqa
            self.fail("route ball on the ground failed:\n" + traceback.format_exc())

    def make_instance(self):
        if not self.insts and self.obj is not None:
            for _ in range(INSTANCES):
                self.insts.append(groundline.xp.createInstance(self.obj, list(REFS)))
            self.placed, self.sent_to = None, {}
            self.send()

    def attach(self):
        xp = groundline.xp
        if self.ref_time is None:
            self.ref_time, self.ref_speed = xp.findDataRef(TIME_DATAREF), xp.findDataRef(SPEED_DATAREF)
        if self.gl_loop is None:
            self.gl_loop = xp.createFlightLoop(self.roll, xp.FlightLoop_Phase_AfterFlightModel)
        if self.ball_s is None:
            self.show()
        if self.obj is None and not self.obj_loading:
            self.load()
        self.make_instance()
        xp.scheduleFlightLoop(self.gl_loop, -1.0)

    # -- rolling
    def goal_ahead(self, ms):
        """The distance ahead of the nose wheel to go to at this ground speed (m/s)."""
        return ahead_m(self.start_m, ms * KT_PER_MS, self.top_kt) if self.by_speed else self.start_m

    def show(self):
        """Every tick: where the ball has to be by the measured place of the nose wheel."""
        if self.gl_loop is None:
            return
        now = groundline.xp.getDataf(self.ref_time)
        if self.ball_s is None:                     # a new route: there at once
            speed = groundline.xp.getDataf(self.ref_speed)
            self.ahead = self.goal_ahead(speed)
            self.ball_s, self.ball_t = self.s_now + self.ahead, now
            self.way = 1 if speed > self.FORWARD_MS else 0
        elif now != self.nose_t:                    # in pause nothing is learned
            moved = self.s_now - self.nose_s
            # standing: 0, so it does not roll off the wrong way before the direction has been seen
            self.way = (moved > self.DRIVING_M) - (moved < -self.DRIVING_M)
        self.nose_s, self.nose_t = self.s_now, now
        self.measure(self.s_now)
        self.send()

    def roll(self, since_last, since_loop, counter, refcon):
        """Every frame: on with the aircraft, and calmly towards the goal.  Never destroys its own flight loop."""
        try:
            if self.ball_s is None:
                return 0                            # asleep until attach()
            now = groundline.xp.getDataf(self.ref_time)
            dt, self.ball_t = min(now - self.ball_t, self.STEP_MAX_S), now
            if dt <= 0.0:                           # pause, or the sim time started again
                return -1.0
            gs = groundline.xp.getDataf(self.ref_speed)
            most = self.ROLL_MS * dt
            step = (self.goal_ahead(gs) - self.ahead) * (1.0 - math.exp(-dt / AHEAD_EASE_S))
            step = max(-most, min(step, most))
            self.ahead += step
            speed = self.way * gs
            since = min(now - self.nose_t, self.SINCE_MAX_S)        # the nose has gone on since it was measured
            goal = self.nose_s + speed * since + self.ahead
            ball = self.ball_s + speed * dt + step
            pull = (goal - ball) * (1.0 - math.exp(-dt / self.PULL_S))
            self.ball_s = ball + max(-most, min(pull, most))        # it may pass the end; on_route() holds it
            self.measure(self.nose_s + speed * since)
            self.send()
            return -1.0
        except Exception:                           # noqa
            # not fail(): that destroys this very loop.  The next tick gives everything back.
            self.gl_failed, self.at = True, None
            self.drop_instances()
            self.gl_retry_at = time.monotonic() + 15.0
            self.log("route ball on the ground failed:\n" + traceback.format_exc())
            return 0

    def form(self):
        """(size of the object, its radius, pieces of the middle) as the wheel is now."""
        k = size_index(self.radius_m())
        return k, size_radius(k) if k >= 0 else 0.0, middles(self.gap, k)

    def half(self):
        """Metres from the middle of the wheel to its tips."""
        _k, r, n = self.form()
        return r * (n * PIECE / 2.0 + END_R)

    def on_route(self):
        """The middle of the wheel: ball_s, held so that all of it lies between the start and the end of the route."""
        total = self.done[-1][0]
        half = min(self.half(), total / 2.0)
        return max(half, min(self.ball_s, total - half))

    def measure(self, nose_s):
        """The gap for the size of the wheel: the eased distance, or what is left of the route."""
        self.gap = max(0.0, min(self.ahead, self.done[-1][0] - nose_s))

    def radius_m(self):
        """The Size of the slider at AHEAD_END_M from the nose wheel, evenly smaller towards it."""
        return self.size_cm / 200.0 * min(1.0, self.gap / AHEAD_END_M)

    def grid(self, i):
        """(x, height, z, normal) of the ground i * GRID_M along the route: probed once, then remembered."""
        got = self.ground_at.get(i)
        if got is None:
            xp = groundline.xp
            x, y, z = self.ground_y(*self.unproj(*self.path.point_at(max(0.0, min(i * GRID_M, self.done[-1][0])))))
            normal = (0.0, 1.0, 0.0)
            info = xp.probeTerrainXYZ(self.gl_probe, x, y, z)
            if info.result == xp.ProbeHitTerrain and info.normalY > 0.5:
                y, normal = info.locationY, (info.normalX, info.normalY, info.normalZ)
            got = self.ground_at[i] = (x, y, z) + normal
        return got

    def spot(self, s):
        """(x, height, z, normal x, y, z) of the ground s metres along the route, between two points of the grid."""
        total = self.done[-1][0]
        s = max(0.0, min(s, total))
        i = int(s // GRID_M)
        a, b = i * GRID_M, min((i + 1) * GRID_M, total)
        here = self.grid(i)
        if b - a < 1e-6 or s - a < 1e-6:
            return here
        f = (s - a) / (b - a)
        return tuple(u + f * (v - u) for u, v in zip(here, self.grid(i + 1)))

    def heading(self, s):
        """The direction of the route s metres along it (radians, clockwise from north)."""
        a = self.spot(max(0.0, min(s - TANGENT_M, self.done[-1][0] - 2 * TANGENT_M)))
        b = self.spot(min(self.done[-1][0], max(s + TANGENT_M, 2 * TANGENT_M)))
        return math.atan2(b[0] - a[0], a[2] - b[2])

    def lay(self, inst, data, back, front, heading, long_):
        """One instance from the ground at its back to the ground at its front, its top LINE_LIFT_M above that."""
        rise = front[1] - back[1]
        nx, ny, nz = (back[n] + front[n] for n in (3, 4, 5))            # across: how far the ground leans
        pose = ((back[0] + front[0]) / 2.0, (back[1] + front[1]) / 2.0 + self.LINE_LIFT_M, (back[2] + front[2]) / 2.0,
                math.degrees(math.atan2(rise, long_)), math.degrees(heading),
                math.degrees(math.atan2(nx * math.cos(heading) + nz * math.sin(heading), ny)))
        self.give(inst, pose, data)

    def give(self, inst, pose, data):
        if self.sent_to.get(inst) != (pose, data):
            self.sent_to[inst] = pose, data
            groundline.xp.instanceSetPosition(inst, pose, data)

    def place(self, s, values, n):
        """The wheel around s on the route line: n pieces of the middle, each cut to the bend it lies in, and its two
        round ends, each straight on from the joint where it begins.  Instances not needed are hidden."""
        k = int(values[0])
        r = size_radius(k) if k >= 0 else 0.0
        if self.gl_probe is None:
            self.gl_probe = groundline.xp.createProbe(groundline.xp.ProbeY)
        used = 0
        if n:
            step = PIECE * r
            ats = [s + (j - n / 2.0) * step for j in range(n + 1)]
            joints = [self.spot(a) for a in ats]
            turns = [self.heading(a) for a in ats]
            for j in range(n):
                back, front = joints[j], joints[j + 1]
                east, south = front[0] - back[0], front[2] - back[2]
                long_ = math.hypot(east, south) or step
                heading = math.atan2(east, -south) if east or south else turns[j]
                turn = math.remainder(turns[j + 1] - turns[j], 2.0 * math.pi)
                bend = bend_index(2.0 * math.sin(turn / 2.0) / step)
                if turn < 0.0:                  # to the left: the same shape turned round
                    back, front, heading = front, back, heading + math.pi
                self.lay(self.insts[used], [1.0 + bend] + values, back, front, heading, long_)
                used += 1
            end = END_R * r
            for joint, turn, a, way in ((joints[0], turns[0], ats[0], -1.0), (joints[-1], turns[-1], ats[-1], 1.0)):
                heading = turn if way > 0 else turn + math.pi
                tip = self.spot(a + way * end)
                out = (joint[0] + end * math.sin(heading), tip[1], joint[2] - end * math.cos(heading)) + tip[3:]
                self.lay(self.insts[used], [0.0] + values, joint, out, heading, end)
                used += 1
        for inst in self.insts[used:]:
            if self.sent_to.get(inst, (None, [0, 0]))[1][1] != -1.0:
                self.give(inst, (0.0, 0.0, 0.0, 0.0, 0.0, 0.0), [0.0, -1.0] + values[1:])
        self.values = [0.0] + values
        x, y, z = self.spot(s)[:3]
        self.at, self.ball_sent = (x, y + self.LINE_LIFT_M, z), s

    def send(self):
        """The wheel laid down anew when it moved MOVED_M or its size, length, look or light changed; else nothing."""
        if not self.insts or self.ball_s is None or not self.done:
            return
        colour = self.night_colour if self.dark else self.day_colour
        size, _r, n = self.form()
        part = day_part(self.level) if self.level is not None else NIGHT_PART if self.dark else 1.0
        values = [float(size), float(look_index(colour, self.bright, self.glow)), light(self.bright) * part]
        s = self.on_route()
        if self.placed is None or (values, n) != self.placed[1:] or abs(s - self.placed[0]) >= self.MOVED_M:
            self.place(s, values, n)
            self.placed = s, values, n

    # -- giving back
    def clear_line(self):
        """The wheel goes: instance, flight loop and probe are given back; the object stays for the next route."""
        self.drop_instances()
        loop, self.gl_loop = self.gl_loop, None
        if loop is not None:
            self.release("destroyFlightLoop", loop)
        super().clear_line()

    def drop_instances(self):
        insts, self.insts = self.insts, []
        for inst in insts:
            self.release("destroyInstance", inst)

    def release(self, how, *held):
        try:
            getattr(groundline.xp, how)(*held)
        except Exception:                           # noqa
            self.log("route ball release failed (%s): %s" % (how, traceback.format_exc()))

    def close(self):
        """Also the object and its datarefs are given back."""
        super().close()
        self.obj_gen += 1                           # a load still on its way is no longer wanted
        self.obj_loading = False
        obj, self.obj = self.obj, None
        if obj is not None:
            self.release("unloadObject", obj)
        refs, self.refs = self.refs, []
        for ref in refs:
            self.release("unregisterDataAccessor", ref)

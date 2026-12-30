# -*- coding: utf-8 -*-
"""The taxi network checked against what else is known of the airport: the yellow lines and taxiway names of the scenery
that X-Plane shows, then those of its Global Airports, then the taxiways of OpenStreetMap (as osm.py last saved them).

The shown scenery always comes first: a line of a later source is only used where no earlier one runs beside it, a name
only where the shown scenery has none.  The taxiways the route takes are not touched: only the drawn line may move, and
only when the moved line is in no way worse than the one without (accepted()).  Anything that fails: the route as without
this file.  Runs in the route planner's process.  The last part (without OpenStreetMap: the lines behind a stand for the list under
GO) is read in a background thread of the plugin.  No X-Plane calls, no network."""
import contextlib
import copy
import hashlib
import io
import math
import os
import threading
import time

from . import aptdata, store
from .route import centerline, routeline
from .route.airport import LightLines, find_airport_block, parse_block, parse_painted_centerlines
from .route.breathe import breathe
from .route.config import ARC_NO_PAINT_M, DELTA_CAP_DEG, LIGHT_MAX_M, LINE_FAR_M, LINE_SNAP_M
from .route.geo import point_segment
from .route.painted import KINK_MAX_DEG, _angle, _diff, sharpest
from .route.speed import path_physical_screen

SAME_LINE_M = 2.0 * LINE_SNAP_M     # two lines this close may both pull the same straight: the earlier source wins
SAME_DEG, NAME_DEG = 25.0, 15.0     # running the same way (as OWN_DEG, OWN_ON_DEG of ownroute.py)
LOOSE_M = 40.0                      # a shorter rest of a line is no line (as PAINT_MIN_M of ownroute.py)
STEP_M = 2.0
ENDS_M = 1.0                        # where the line starts, and ends on a stand, stays
ACROSS_DEG = 45.0                   # yellow paint this far off the axis of a stand runs across behind it (less: a lead-in)
NET_WAIT_S = 10.0                   # the planner has not saved its network yet: looked for again
MOST_LINES = 5                      # as many as the list under GO has places for (ownroute.PLACES)

_plain_paint_of = routeline.paint_of


def _paint_of(net):
    return net.__dict__.get("_cross_now") or _plain_paint_of(net)


routeline.paint_of = _paint_of


def _global_apt(root):
    return os.path.join(root, "Global Scenery", "Global Airports", "Earth nav data", "apt.dat")


def stamp(root, icao):
    """What the check is made of; another answer of OpenStreetMap or another Global Airports: another stamp."""
    try:
        with open(os.path.join(store.folder(root), "%s.osm" % icao), "rb") as f:
            seen = hashlib.sha1(f.read()).hexdigest()[:12]
    except OSError:
        seen = ""
    return [seen, store.file_signature(_global_apt(root))]


def _osm_lines(root, icao):
    found = store.load(root, icao, "osm")
    try:
        return [(str(name), [(float(a), float(b)) for a, b in points]) for name, points in found[1]] if found else []
    except (TypeError, ValueError):
        return []


def _global(root, icao):
    """(yellow lines, named taxi network pieces) of Global Airports when another scenery is shown, else nothing."""
    path, airport = _global_apt(root), aptdata.load(root, icao)
    if not airport or not os.path.isfile(path) or os.path.abspath(airport.get("source") or "") == os.path.abspath(path):
        return [], []
    block = find_airport_block(path, icao)
    if not block:
        return [], []
    nodes, edges, _runways = parse_block(block)
    named = [(name.strip(), [nodes[a], nodes[b]]) for a, b, _one, typ, name in edges
             if typ.startswith("taxiway") and name.strip() and a in nodes and b in nodes]
    return parse_painted_centerlines(block) or [], named


def _rest(line, known, shortest=LOOSE_M, reach=SAME_LINE_M):
    """The parts of `line` (metres) beside which no line of `known` (routeline.PaintIndex) runs."""
    out, part = [], []
    for p, q in zip(line, line[1:]):
        length = math.dist(p, q)
        if length < 0.05:
            continue
        breathe(4)
        u = ((q[0] - p[0]) / length, (q[1] - p[1]) / length)
        n = max(1, int(math.ceil(length / STEP_M)))
        for k in range(n + 1):
            at = (p[0] + u[0] * length * k / n, p[1] + u[1] * length * k / n)
            if any(abs(u[0] * v[0] + u[1] * v[1]) >= math.cos(math.radians(SAME_DEG)) and math.dist(at, o) <= reach
                   for o, v in known.near(at, reach)):
                out.append(part)
                part = []
            elif not part or math.dist(part[-1], at) > 0.05:
                part.append(at)
    out.append(part)
    return [c for c in out if len(c) > 1 and sum(math.dist(a, b) for a, b in zip(c, c[1:])) >= shortest]


def _names(net, sources):
    """{edge number: name} for the taxiway pieces the shown scenery gives no name."""
    boxed = []
    for lines in sources:
        pieces = []
        for name, points in lines:
            if name and " " not in name:
                xy = [net.proj(a, b) for a, b in points]
                pieces += [(name, a, b, _angle(a, b)) for a, b in zip(xy, xy[1:]) if math.dist(a, b) >= 0.05]
        boxed.append(pieces)
    out = {}
    for i, e in enumerate(net.edges):
        if e[3] or e[4]:
            continue
        breathe()
        at = [(e[5] + (e[7] - e[5]) * f, e[6] + (e[8] - e[6]) * f) for f in (0.25, 0.5, 0.75)]
        way = _angle((e[5], e[6]), (e[7], e[8]))
        for pieces in boxed:
            near = [s for s in pieces if min(s[1][0], s[2][0]) - LINE_FAR_M <= at[1][0] <= max(s[1][0], s[2][0]) + LINE_FAR_M
                    and min(s[1][1], s[2][1]) - LINE_FAR_M <= at[1][1] <= max(s[1][1], s[2][1]) + LINE_FAR_M
                    and min(abs(_diff(s[3], way)), abs(_diff(s[3] + 180.0, way))) <= NAME_DEG]
            found = set()
            for p in at:
                best = min(((point_segment(p[0], p[1], a[0], a[1], b[0], b[1]), name) for name, a, b, _h in near), default=None)
                found.add(best[1] if best and best[0] <= LIGHT_MAX_M else None)
            if len(found) == 1 and None not in found:
                out[i] = found.pop()
                break
    return out


def prepare(root, net):
    """Kept with the airport's network until the stamp changes: the extra lines and the names."""
    now = stamp(root, net.icao)
    kept = net.__dict__.get("_cross")
    if kept and kept["stamp"] == now:
        return kept
    kept = net._cross = {"stamp": now, "paint": None, "extra": None, "names": {}}
    net.__dict__.pop("_cross_named", None)
    try:
        yellow, named = _global(root, net.icao)
        osm = _osm_lines(root, net.icao)
        shown = routeline.own_chains(net)
        extra = []
        for chains in (yellow, [points for _name, points in osm]):
            known = routeline.PaintIndex(shown + extra)
            for points in chains:
                extra += _rest([net.proj(a, b) for a, b in points], known)
        if extra:
            chains = shown + extra
            kept["paint"] = (chains, routeline.PaintIndex(chains), routeline._boxes(chains))
            kept["extra"] = routeline.PaintIndex(extra)
            kept["more"] = extra
        kept["names"] = _names(net, (named, osm))
    except Exception:                               # noqa - no check then
        pass
    return kept


TWICE_M = 2.5                       # this close all along: one line that is in two sources (OWN_SIDE_M of ownroute.py)


def all_lines(net):
    """Every line of the check, added up and in metres, a line that is in two sources once: the scenery shown (painted,
    drawn, lights), then what prepare() found more."""
    kept = net.__dict__.get("_cross") or {}
    if kept.get("all") is not None:
        return kept["all"]
    groups = [[c for c in getattr(getattr(net, name, None), "lines", None) or [] if len(c) > 1]
              for name in ("paint", "scenery_lines", "lights", "stand_paint")]
    if sum(map(len, groups[:3])) >= 50:                 # as routeline.own_chains
        groups.pop()
    out = []
    for chains in groups + [kept.get("more") or []]:
        known = routeline.PaintIndex(out)
        for line in chains:         # left out only when all of it is there already; never cut up, so it still goes on
            if not out or any(sum(math.dist(a, b) for a, b in zip(c, c[1:])) > TWICE_M
                              for c in _rest(line, known, 0.0, TWICE_M)):
                out.append(line)
    if kept:
        kept["all"] = out
    return out


def names_of(net):
    return (net.__dict__.get("_cross") or {}).get("names") or {}


def named(net):
    """The network with the missing names filled in, for what is shown and picked; the route is not planned on it."""
    names = names_of(net)
    if not names:
        return net
    if "_cross_named" not in net.__dict__:
        other = copy.copy(net)
        for key in ("_choice_leaving", "_cross_named"):
            other.__dict__.pop(key, None)
        other.edges = [e[:4] + (names[i],) + e[5:] if i in names else e for i, e in enumerate(net.edges)]
        net._cross_named = other
    return net._cross_named


def beside(net, points):
    """True when an extra line runs beside this route line and the line is not on it: only then can the line differ."""
    extra = (net.__dict__.get("_cross") or {}).get("extra")
    if extra is None:
        return False
    found, line = 0, routeline.resample([tuple(p) for p in points], 6.0)
    for p, q in zip(line, line[1:]):
        length = math.dist(p, q)
        if length < 0.05:
            continue
        breathe(8)
        u = ((q[0] - p[0]) / length, (q[1] - p[1]) / length)
        off = min((math.dist(p, o) for o, v in extra.near(p, ARC_NO_PAINT_M)
                   if abs(u[0] * v[0] + u[1] * v[1]) >= math.cos(math.radians(SAME_DEG))), default=None)
        if off is not None and 1.0 < off <= ARC_NO_PAINT_M:
            found += 1
            if found >= 3:                          # as many as lay a straight onto a line (routeline._straight)
                return True
    return False


@contextlib.contextmanager
def corrected(net):
    """Within: the route line is drawn with the extra lines too."""
    had = dict(net.__dict__)
    net._cross_now = net._cross["paint"]
    net._centerline_cache = {}                      # its own: the lines of the two are not mixed up
    if all(getattr(net, a, None) is None for a in ("paint", "lights", "scenery_lines")):
        net.scenery_lines = LightLines(net, [])     # no line at all shown: the extra ones are still drawn on
    try:
        yield
    finally:
        for key in ("_cross_now", "_centerline_cache", "scenery_lines"):
            if key in had:
                net.__dict__[key] = had[key]
            else:
                net.__dict__.pop(key, None)


def _within(points, line, reach):
    boxes = [(min(a[0], b[0]) - reach, max(a[0], b[0]) + reach, min(a[1], b[1]) - reach, max(a[1], b[1]) + reach, a, b)
             for a, b in zip(line, line[1:])]
    for p in points:
        breathe(4)
        if not any(x0 <= p[0] <= x1 and y0 <= p[1] <= y1 and point_segment(p[0], p[1], a[0], a[1], b[0], b[1]) <= reach
                   for x0, x1, y0, y1, a, b in boxes):
            return False
    return True


def accepted(net, old, new, wheelbase):
    """May the corrected plan `new` replace `old`?  In doubt: no."""
    if not new or new["path"] != old["path"]:
        return False
    a, b = old.get("drive") or {}, new.get("drive") or {}
    if a.get("how") != b.get("how") or a.get("ready") != b.get("ready"):
        return False
    was, now = old.get("marks") or {}, new.get("marks") or {}
    if [r for r, _m in was.get("xrwy", ())] != [r for r, _m in now.get("xrwy", ())] or len(was.get("hard", ())) != len(now.get("hard", ())):
        return False
    one, two = [tuple(p) for p in old["points"]], [tuple(p) for p in new["points"]]
    if math.dist(one[0], two[0]) > ENDS_M or (old["kind"] == "arrival" and math.dist(one[-1], two[-1]) > ENDS_M):
        return False
    fine, then = routeline.resample(one, 3.0), routeline.resample(two, 3.0)
    if not (_within(then, one, SAME_LINE_M) and _within(fine, two, SAME_LINE_M)):
        return False                                # a jump, another way round or a turning point
    if sharpest(two) > max(sharpest(one), KINK_MAX_DEG):
        return False
    drivable = lambda line: path_physical_screen(centerline.SmoothPath(list(line), None), wheelbase, DELTA_CAP_DEG)[0]
    if drivable(one) and not drivable(two):
        return False
    paved = getattr(net, "pavement", None)
    paved = paved if paved is not None and getattr(paved, "polys", None) else None

    def wrong(points):
        return (sum(net.runway_at(p[0], p[1], None, 10.0) is not None for p in points),
                sum(not paved.on_pavement(p[0], p[1]) for p in points) if paved else 0)
    if any(n > o for n, o in zip(wrong(then), wrong(fine))):
        return False
    index = net._cross["paint"][1]                  # and it does lie better on the lines that are known

    def off(points):
        return sum(min((math.dist(p, q) for q, _v in index.near(p, ARC_NO_PAINT_M)), default=ARC_NO_PAINT_M)
                   for p in points) / max(1, len(points))
    return off(then) < off(fine)


# -- OpenStreetMap not there: the list under GO from the scenery shown, then from Global Airports
def _of_scenery(root, path, icao, at=None):
    """(named taxiway pieces, yellow lines) of the airport in this apt.dat, as [(name, [(lat, lon), ...])]."""
    found = aptdata.locate(path, icao, store.folder(root), at)
    if not found:
        return [], []
    block = found[0].decode("utf-8", "replace")
    nodes, edges, _runways = parse_block(block)
    taxi = [(name.strip(), [nodes[a], nodes[b]]) for a, b, _one, typ, name in edges
            if typ.startswith("taxiway") and a in nodes and b in nodes]
    return taxi, [("", points) for points in parse_painted_centerlines(block) or []      # no short pieces (stop lines)
                  if sum(aptdata.distance_m(*a, *b) for a, b in zip(points, points[1:])) >= LOOSE_M]


def stand_sources(root, airport):
    """[(taxiway pieces, yellow lines)]: the scenery shown first, then Global Airports when that is another one."""
    icao, shown, other = airport["icao"], airport.get("source") or "", _global_apt(root)
    out = [_of_scenery(root, shown, icao, airport.get("at"))] if os.path.isfile(shown) else []
    if os.path.isfile(other) and os.path.abspath(shown) != os.path.abspath(other):
        out.append(_of_scenery(root, other, icao))
    return out


class _PlannerSource(tuple):
    """The source of the lines the route planner reads: what is painted in the scenery shown."""


class _NetReader(store._Reader):
    """The network is saved by the planner process, which knows this package by another name than the plugin does."""
    def find_class(self, module, name):
        _head, mark, rest = module.partition("TarmacSync_lib.route.")
        return super().find_class(__package__ + ".route." + rest if mark else module, name)


def _planner_lines(root, airport):
    """([], the lines the route planner reads of the scenery: painted, drawn and lights) from its saved network, without
    the short pieces (stop lines); None while there is none of this airport."""
    try:
        with open(os.path.join(store.folder(root), "%s.net" % airport["icao"]), "rb") as f:
            made, net = _NetReader(io.BytesIO(f.read(store.MAX_BYTES))).load()
        if made[:2] != [airport.get("signature"), store.file_signature(_global_apt(root))]:
            return None                             # of another scenery
        return _PlannerSource(([], [("", [net.unproj(*p) for p in chain]) for chain in routeline.own_chains(net)
                                    if sum(math.dist(a, b) for a, b in zip(chain, chain[1:])) >= LOOSE_M]))
    except Exception:                               # noqa - not there or not readable
        return None


def load_in_background(root, airport, into, log):
    """into[icao] = stand_sources(), when read; None until then, and when the scenery cannot be read.  The lines of
    the route planner are added as one more source, as soon as it has saved them."""
    icao = airport["icao"]
    into[icao] = None

    def work():
        try:
            sources = into[icao] = stand_sources(root, airport)
            while into.get(icao) is sources:        # not loaded anew meanwhile
                lines = _planner_lines(root, airport)
                if lines:
                    into[icao] = sources + [lines]
                else:
                    time.sleep(NET_WAIT_S)          # only this background thread waits
        except Exception as exc:                    # noqa
            log("lines behind the stands %s: scenery not read (%s)" % (icao, exc))

    threading.Thread(target=work, name="TarmacSync-lines", daemon=True).start()


def _near(source, stand):
    """The pieces of one source that can lie behind this stand (lat, lon, heading); of the paint only what runs across."""
    from . import ownroute                      # not at the top: ownroute imports this file
    lat, lon, way = stand
    east = math.cos(math.radians(lat))
    reach = (ownroute.PAINT_PUSH_M + LOOSE_M) / 111000.0
    taxi, paint = source
    out = []
    for lines, across in ((taxi, 0.0), (paint, ACROSS_DEG)):
        for name, points in lines:
            for p, q in zip(points, points[1:]):
                if abs(p[0] - lat) > reach or abs(p[1] - lon) * east > reach:
                    continue
                run = math.degrees(math.atan2((q[1] - p[1]) * east, q[0] - p[0]))
                if abs((run - way + 90.0) % 180.0 - 90.0) >= across:
                    out.append((name, [p, q]))
    return out


def behind(sources, stand):
    """(pieces, found) as ownroute.lines_behind gives them for OpenStreetMap.  A line of a later source only where no
    earlier one is, a name of it only where the earlier one has none."""
    from . import ownroute
    pieces, found = [], []
    for source in sources:
        near = _near(source, stand)
        pieces += near
        for name, d, at in ownroute.lines_behind(near, stand):
            same = next((i for i, line in enumerate(found) if abs(line[1] - d) <= ownroute.OWN_GAP_M), None)
            if same is None:
                if not name or all(line[0] != name for line in found):
                    found.append((name, d, at))
            elif name and not found[same][0]:
                found[same] = (name, found[same][1], found[same][2])
                pieces += [(name, points) for n, points in near if n == name]
    if len(found) > MOST_LINES:                 # no room for all: those the planner sees in the scenery go first
        seen = [d for source in sources if isinstance(source, _PlannerSource)
                for _name, d, _at in ownroute.lines_behind(_near(source, stand), stand)]
        found = sorted(found, key=lambda line: (all(abs(line[1] - d) > ownroute.OWN_GAP_M for d in seen), line[1]))
    return pieces, sorted(found[:MOST_LINES], key=lambda line: line[1])

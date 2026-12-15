# -*- coding: utf-8 -*-
"""Before landing: the arrival is prepared from the flight plan.  For the planned arrival runway, the route from every
runway exit to the planned stand is worked out while still in the air.  That shows early whether the stand can be reached
and over which taxiways, and the work of the airport's route data is done before it is needed.  The route that is driven
is still made from where the aircraft really leaves the runway.  Only real airport data.  No X-Plane calls."""
import re
import time

from . import ivao, opensky, vatsim
from .breathe import breathe
from .router import Router

EXIT_MIN_M = 900.0          # nobody has left the runway this close behind the threshold
EXIT_MAX = 12
TRAFFIC_EVERY_S = 90.0      # in flight the destination's real traffic is looked at this often (OpenSky has a daily budget)
TRAFFIC_MAX_S = 3 * 3600.0
REFUSED_PAUSE_S = 900.0     # after "too many requests"


def source_for(choice, online, opensky_on):
    """The live traffic of the destination, in the pilot's order: the network the pilot is online on (VATSIM before IVAO);
    then LiveTraffic (real life) as soon as the simulator shows it there; until then, and where it does not reach, OpenSky.
    "live" = LiveTraffic only.  None: manual, or nothing is switched on."""
    if choice == "manual":
        return None
    if choice == "live":
        return "live"
    if choice in ("vatsim", "ivao"):
        return choice
    if choice != "opensky" and online in ("vatsim", "ivao"):
        return online
    return "opensky" if opensky_on else None


def look(net, source, own_ids=None, now=None):
    """One look at the real traffic of this airport, laid on its taxiways (net.flow, kept for the arrival).
    -> (aircraft taxiing, placed on a taxiway, runways the ATIS names)."""
    if getattr(net, "flow_source", None) != source:
        net.flow, net.runways_in_use, net.flow_source = {}, [], source       # never mix two worlds of traffic
    bounds = opensky.box(net)
    runways = []
    if source == "opensky":
        found = opensky.observations(opensky.fetch(bounds))
    else:
        feed = vatsim if source == "vatsim" else ivao
        data = feed.fetch()
        found = feed.observations(data, bounds, (own_ids or {}).get(source, ""))
        ends = [n for r in net.runways for n in str(r[7]).split("/")]
        runways = net.runways_in_use = feed.runways_in_use(data, net.icao, ends)
    placed = opensky.add(net, found, time.time() if now is None else now)
    return len(found), placed, runways


def signature(results):
    return tuple((r["exit"], tuple(r["path"] or ())) for r in results)


def match_stand(net, wanted):
    """The airport's stand for the name in the flight plan ("D24", or "7A" for "Gate 7A"), or None."""
    want = re.sub(r"\s+", "", wanted or "").upper()
    if not want:
        return None
    exact = next((n for n in net.stands if re.sub(r"\s+", "", n).upper() == want), None)
    if exact:
        return exact
    found = [n for n in net.stands if want in re.split(r"[\s/_-]+", n.upper())]
    return sorted(found, key=len)[0] if found else None


FITS = {"heavy": {"heavy"}, "jets": {"jets", "heavy"}, "turboprops": {"turboprops", "jets", "heavy"},
        "props": {"props", "turboprops", "jets", "heavy"}}


def proposed_stand(net, router, rwy, size="jets"):
    """The flight plan gives no stand: the real apt.dat stand nearest to the runway that the taxiways reach AND that is made for
    this aircraft class (the categories of apt.dat row 1300; gates before tie-downs).  A proposal; the stand the pilot prepares
    or the plan names goes before it.  None when no stand fits."""
    import math
    want = str(rwy or "").upper().lstrip("0")
    ends = [r for r in net.runways if want in [n.upper().lstrip("0") for n in str(r[7]).split("/")]] or list(net.runways)
    if not ends or not net.stands:
        return None
    x1, y1, x2, y2 = ends[0][:4]
    mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
    cats, ok = getattr(net, "stand_cats", {}), FITS.get(size, FITS["jets"])
    fit = [n for n in net.stands if (not cats.get(n) or set(cats[n]) & ok)]
    for gates_only in (True, False):
        pool = [n for n in fit if not gates_only or net.stands[n][3] == "gate"]
        pool.sort(key=lambda n: math.dist(net.proj(net.stands[n][0], net.stands[n][1]), (mx, my)))
        for name in pool[:40]:
            goals, d = router.stand_goals(name)
            if goals and d is not None and d <= 150.0:
                return name
    return None


def exits(net, router, rwy_end, min_m=EXIT_MIN_M):
    """[(metres from the threshold, taxiway name, traversal leaving the runway)] in landing order, one per name."""
    axis = router.runway_axis(rwy_end)
    if axis is None:
        return []
    (tx, ty), (ux, uy), _length = axis

    def on_runway(x, y):
        return rwy_end in str(net.runway_at(x, y, None, 0.0) or "").split("/")

    found = []
    for ei, e in enumerate(net.edges):
        breathe()
        if e[3]:
            continue
        for forward in ((True,) if e[2] else (True, False)):
            t = net.trav(ei, forward)
            if not on_runway(t[0], t[1]) or on_runway(t[2], t[3]):
                continue
            along = (t[0] - tx) * ux + (t[1] - ty) * uy
            if along < min_m or (t[2] - t[0]) * ux + (t[3] - t[1]) * uy < -0.5 * t[4]:
                continue                        # too early, or an exit that points back to the threshold
            found.append((along, (t[8] or "").strip() or "unnamed", (ei, forward)))
    out, seen = [], set()
    for item in sorted(found):
        if item[1] not in seen:
            seen.add(item[1])
            out.append(item)
    return out[:EXIT_MAX]


def prepare(net, rwy_end, stand, solve):
    """[{"exit", "along", "via", "length", "path"}] per runway exit; "path" is None when the stand cannot be reached from
    it.  solve(starts, goals) -> a list of routes (best first) or nothing."""
    router = Router(net)
    goals = router.stand_goals(stand)[0]
    out = []
    if not goals:
        return out
    for along, name, trav in exits(net, router, rwy_end):
        breathe()
        got = solve([(trav, 0.0)], goals)
        path = got[0] if got else None
        via, length = [], 0.0
        if path:
            for tr in path:
                t = net.trav(*tr)
                length += t[4]
                label = (t[8] or "").strip()
                if label and (not via or via[-1] != label):
                    via.append(label)
        out.append({"exit": name, "along": along, "via": via, "length": length, "path": path})
    return out


def pick(prepared, icao, stand, starts):
    """The route prepared before landing, from where we are now: of the exits whose route runs over one of our starting
    pieces, the one with the shortest way left.  None when nothing prepared fits this airport, stand and place."""
    if not prepared or prepared.get("icao") != icao or prepared.get("stand") != stand:
        return None
    ours = {tuple(tr): cost for tr, cost in starts}
    best = None
    for result in prepared.get("exits") or ():
        path = [tuple(step) for step in result.get("path") or ()]
        for i, step in enumerate(path):
            if step in ours:
                left = len(path) - i, ours[step]
                if best is None or left < best[0]:
                    best = left, path[i:], result.get("exit")
                break
    return None if best is None else (best[1], best[2])


def summary(icao, rwy_end, stand, results):
    """The log lines about a prepared arrival."""
    good = [r for r in results if r["path"]]
    lines = ["ARRIVAL PRE-PLAN %s: runway %s to stand %s, %d of %d exits reach the stand" % (
        icao, rwy_end, stand, len(good), len(results))]
    for r in results:
        lines.append("ARRIVAL PRE-PLAN   exit %s at %.0f m: %s" % (
            r["exit"], r["along"], "%.0f m via %s" % (r["length"], " ".join(r["via"]) or "-") if r["path"] else "no route"))
    return lines

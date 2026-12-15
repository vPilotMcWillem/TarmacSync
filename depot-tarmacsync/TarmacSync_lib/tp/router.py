# -*- coding: utf-8 -*-
import math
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
from .common import *
from .common import _norm_text
from .simbrief import resolve_runway, resolve_stand
from .semantic import resolve_destination_semantic
from .opentaxi_astar import astar_traversals
from . import rightlane
from . import opensky

def _seg_distance(px, py, ax, ay, bx, by):
    return point_segment(px, py, ax, ay, bx, by)


class Router:
    """Turn-aware A* route over the taxi network (directed traversal state)."""

    def __init__(self, net):
        self.net = net

    def taxiway_uturns(self, path):
        """Turning back (more than 150 degrees) from one taxiway piece onto the next, off the runways: an aircraft cannot do
        that on a taxiway (08-12 ENGM A330: 79 m along J, back over J, onto R - the bend lay behind it)."""
        n = 0
        for a, b in zip(path or (), (path or ())[1:]):
            t, t2 = self.net.trav(*a), self.net.trav(*b)
            if not t[9] and not t2[9] and abs(norm180(t2[5] - t[5])) > 150.0:
                n += 1
        return n

    def route(self, starts, goals, max_cost=30000.0, distance_first=False, prefer_right=True):
        """The route (see _route); one that turns back on a taxiway is only taken when no route without that exists."""
        path = self._route(starts, goals, max_cost, distance_first, prefer_right)
        if not path or not self.taxiway_uturns(path):
            return path
        base = self.shortest_step_cost if distance_first else self.step_cost

        def no_uturn(t, t2, turn):
            if turn > 150.0 and not t[9] and not t2[9]:
                return float("inf")
            return base(t, t2, turn)

        other = astar_traversals(self.net, starts, goals, no_uturn, lambda t, t2: norm180(t2[5] - t[5]),
                                 max_cost=max_cost + 10000.0, first_left_penalty=RIGHT_ENTRY_LEFT_PENALTY,
                                 prefer_right=bool(prefer_right), fork_left_penalty=LEFT_FORK_PENALTY,
                                 h_weight=1.0 if distance_first else DISTANCE_WEIGHT)
        return other if other else path

    def _route(self, starts, goals, max_cost=30000.0, distance_first=False, prefer_right=True):
        """OpenTaxi-style A* over TarmacPilot's directed apt.dat traversals.

        The state is already direction-aware, so heading/turn cost is preserved
        without networkx.  TarmacPilot safety costs remain authoritative.  At the
        first ambiguous split the pilot-requested default is the right/direct
        branch; after that, distance + turns + runway/size constraints decide.
        """
        cost_fn = self.shortest_step_cost if distance_first else self.step_cost

        def search(cost, limit, right_default):
            return astar_traversals(
                self.net, starts, goals, cost,
                lambda t, t2: norm180(t2[5] - t[5]),
                max_cost=limit,
                first_left_penalty=RIGHT_ENTRY_LEFT_PENALTY,
                prefer_right=bool(right_default),
                fork_left_penalty=LEFT_FORK_PENALTY,
                h_weight=1.0 if distance_first else DISTANCE_WEIGHT,
            )

        if prefer_right and not distance_first and STREAM_IS_ROUTE:
            stream = self._stream(search, max_cost)       # THE TRAFFIC STREAM IS THE ROUTE
            if stream:
                return stream
        usual = search(cost_fn, max_cost, prefer_right)
        if not (prefer_right and not distance_first and usual):
            return usual
        chosen = usual
        if RIGHT_LANE_ON:
            try:
                chosen = self._right_lane(usual, cost_fn, max_cost, search)
            except Exception:                       # noqa  - then the usual route
                chosen = usual
        if getattr(self.net, "flow", None):         # only filled while OPENSKY_ON
            try:
                chosen = self._with_flow(chosen, cost_fn, max_cost, search)
            except Exception:                       # noqa
                pass
        return chosen

    def route_without_turns(self, starts, goals, banned, max_cost=30000.0):
        """The same search, but the turns in banned ((from node, via node, to node)) are never taken: the route via the next
        turn-off, when the line of a turn does not fit the taxiway corridor (07-12)."""
        base = self.step_cost

        def cost(t, t2, turn):
            if (t[6], t[7], t2[7]) in banned:
                return float("inf")
            return base(t, t2, turn)

        return astar_traversals(self.net, starts, goals, cost, lambda t, t2: norm180(t2[5] - t[5]), max_cost=max_cost,
                                first_left_penalty=RIGHT_ENTRY_LEFT_PENALTY, prefer_right=True,
                                fork_left_penalty=LEFT_FORK_PENALTY, h_weight=DISTANCE_WEIGHT)

    @staticmethod
    def turn_near(net, path, x, y):
        """The turn (from node, via node, to node) of the route nearest to (x, y), or None."""
        best = None
        for i in range(len(path) - 1):
            t, t2 = net.trav(*path[i]), net.trav(*path[i + 1])
            d = math.hypot(t[2] - x, t[3] - y)
            if best is None or d < best[0]:
                best = (d, (t[6], t[7], t2[7]))
        return None if best is None else best[1]

    def _right_lane(self, usual, cost_fn, max_cost, search):
        """The same search with the left one of two side-by-side taxiways made dearer.  Taken only when it really keeps
        more to the right, is not much longer and crosses no extra runway."""
        if not rightlane.penalty_metres(self.net, usual):
            return usual
        lanes, which = rightlane.left_lanes(self.net), self._which()

        def search_cost(t, t2, turn):
            extra = RIGHT_LANE_COST * DISTANCE_WEIGHT * t2[4] if which.get(t2) in lanes else 0.0   # as strong against the distance as before
            return cost_fn(t, t2, turn) + extra

        right = search(search_cost, max_cost + 10000.0, True)
        if not right or right == usual:
            return usual
        length = lambda path: sum(self.net.trav(*tr)[4] for tr in path)
        if rightlane.penalty_metres(self.net, right) >= rightlane.penalty_metres(self.net, usual):
            return usual
        if length(right) > length(usual) + RIGHT_LANE_MAX_DETOUR_M:
            return usual
        if self.crossings_on_route(right) > self.crossings_on_route(usual):
            return usual
        return right

    def _with_flow(self, usual, cost_fn, max_cost, search):
        """Real traffic seen the other way on part of the route: try a route that goes with it."""
        wrong = opensky.against_metres(self.net, usual)
        follow = len(getattr(self.net, "flow", None) or ()) >= FLOW_FOLLOW_MIN_PIECES
        if not wrong and not follow:
            return usual
        which = self._which()

        def search_cost(t, t2, turn):
            tr = which.get(t2)
            extra = OPENSKY_COST * t2[4] if tr and opensky.against(self.net, tr) else 0.0
            if follow and not (tr and opensky.used(self.net, tr)):
                extra += FLOW_FOLLOW_COST * t2[4]            # nobody seen driving here this way
            return cost_fn(t, t2, turn) + extra

        other = search(search_cost, max_cost + 60000.0, True)
        if not other or other == usual:
            return usual
        less_wrong = opensky.against_metres(self.net, other) < wrong
        more_used = follow and opensky.used_metres(self.net, other) > opensky.used_metres(self.net, usual)
        if opensky.against_metres(self.net, other) > wrong or not (less_wrong or more_used):
            return usual
        return other

    def _stream(self, search, max_cost):
        """The route made from the live traffic stream: the way from here to there over the pieces the traffic is
        driving, in its direction.  The airport map only fills the gaps.  No map preference weighs here (shortest way,
        right lane, runway crossings).  None when the traffic does not carry most of a way to the destination."""
        flow = getattr(self.net, "flow", None)
        if not flow or len(flow) < FLOW_FOLLOW_MIN_PIECES:
            return None
        which = self._which()

        def stream_cost(t, t2, turn):
            tr = which.get(t2)
            cost = t2[4] if tr and opensky.used(self.net, tr) else t2[4] * STREAM_GAP_COST
            if tr and opensky.against(self.net, tr):
                cost *= STREAM_GAP_COST                         # the traffic drives this one the other way
            if tr and opensky.against(self.net, tr):
                cost *= STREAM_GAP_COST                         # the traffic drives this one the other way
            if turn > 150.0:
                cost += UTURN_COST                              # an aircraft cannot turn back on the spot
            return cost
        path = search(stream_cost, max_cost * STREAM_GAP_COST, False)
        if not path:
            return None
        total = sum(self.net.trav(*tr)[4] for tr in path)
        carried = opensky.used_metres(self.net, path) / total if total else 0.0
        if carried < STREAM_MIN_SHARE or opensky.against_metres(self.net, path):
            return None
        self.net.stream_used = (tuple(path), carried)
        known = getattr(self.net, "stream_paths", None)
        if known is None:
            known = self.net.stream_paths = set()
        known.add(tuple(path))
        return path

    def _which(self):
        """{traversal tuple: (edge, forward)} of this airport, built once: the cost function only gets the tuple."""
        known = getattr(self.net, "_trav_keys", None)
        if known is None:
            known = self.net._trav_keys = {self.net.trav(i, f): (i, f)
                                           for i in range(len(self.net.edges)) for f in (True, False)}
        return known

    def named_traversals(self, name):
        """All permitted directed traversals whose apt.dat taxiway name matches."""
        want = _norm_text(name)
        out = []
        for ei, e in enumerate(self.net.edges):
            if e[3]:
                continue
            for fwd in ((True,) if e[2] else (True, False)):
                tr = (ei, fwd)
                try:
                    if _norm_text(self.net.trav(*tr)[8] or '') == want:
                        out.append(tr)
                except Exception:
                    pass
        return out

    def route_via(self, starts, via_names, goals, max_cost=30000.0):
        """Constrained ATC route through named taxiways in order.

        Explicit VIA instructions disable the default right-first preference;
        the named taxiways are authoritative, while each segment still uses
        the same OpenTaxi-derived A* safety/turn cost model.
        """
        if not via_names:
            return self.route(starts, goals, max_cost=max_cost, prefer_right=True)
        plain = self.route(starts, goals, max_cost=max_cost, prefer_right=True)
        # 08-12 EHAM: after a new line from the nose wheel the VIA still began with V1, already behind us: the route went back
        # over runway 18R/36L, 14.5 km.  Names already passed are dropped: the first remaining VIA that adds no runway
        # crossing to the normal route is taken; otherwise the full VIA as given (None when it is not possible at all).
        names, first = list(via_names), None
        for k in range(len(names)):
            got = self._route_via_exact(starts, names[k:], goals, max_cost)
            if got is None:
                if k == 0:
                    return None                         # the VIA as given cannot be driven: no route, no readback
                continue
            if plain is None or self.path_crossings(got) <= self.path_crossings(plain):
                return got
            first = first or got
        return first

    def path_crossings(self, path):
        """Runway centre lines a whole route goes onto or over (runway edges counted once per runway)."""
        n, on = 0, set()
        for tr in path or ():
            t = self.net.trav(*tr)
            if t[9]:
                on.add(t[8])
            else:
                n += self.runway_crossings(t)
        return n + len(on)

    def _route_via_exact(self, starts, via_names, goals, max_cost=30000.0):
        """The route through exactly these named taxiways, in order (None when not possible)."""
        # The normal route already passes these taxiways in this order: take it, no detour to "reach" a name first.
        plain = self.route(starts, goals, max_cost=max_cost, prefer_right=True)
        if plain:
            passed = iter([_norm_text(self.net.trav(*tr)[8] or '') for tr in plain])
            if all(_norm_text(name) in passed for name in via_names):
                return plain
        full = []
        current_starts = list(starts)
        for name in via_names:
            targets = set(self.named_traversals(name))
            if not targets:
                return None
            seg = self.route(current_starts, targets, max_cost=max_cost, prefer_right=False)
            if not seg:
                return None
            if full and seg[0] == full[-1]:
                full.extend(seg[1:])
            else:
                full.extend(seg)
            current_starts = [(full[-1], 0.0)]
        seg = self.route(current_starts, goals, max_cost=max_cost, prefer_right=False)
        if not seg:
            return None
        if full and seg[0] == full[-1]:
            full.extend(seg[1:])
        else:
            full.extend(seg)
        return full

    def runway_crossings(self, t2):
        """How many runway centre lines this taxi piece goes onto or over (t2 = traversal tuple)."""
        return len(self.crossed_by(t2))

    def crossed_by(self, t2):
        """The runways ("18C/36C") whose centre line this taxi piece goes onto or over, one entry per time."""
        ax, ay, bx, by = t2[0], t2[1], t2[2], t2[3]
        found = []
        for x1, y1, x2, y2, length, _half, _hdg, name in getattr(self.net, "runways", ()):
            if length <= 1.0:
                continue
            ux, uy = (x2 - x1) / math.hypot(x2 - x1, y2 - y1), (y2 - y1) / math.hypot(x2 - x1, y2 - y1)
            side_a = (ax - x1) * -uy + (ay - y1) * ux
            side_b = (bx - x1) * -uy + (by - y1) * ux
            if abs(side_a) <= 1.5 or not (abs(side_b) <= 1.5 or side_a * side_b < 0):
                continue                                    # starts on the line, or stays on its own side
            f = side_a / (side_a - side_b) if abs(side_a - side_b) > 1e-9 else 1.0
            cx, cy = ax + (bx - ax) * min(max(f, 0.0), 1.0), ay + (by - ay) * min(max(f, 0.0), 1.0)
            if -5.0 <= (cx - x1) * ux + (cy - y1) * uy <= length + 5.0:
                found.append(name)
        return found

    def idle_runways(self):
        """Runways that REAL traffic data shows not in use, while it does show the others busy: enough take-offs and
        landings seen on at least two other runways (LiveTraffic), or an ATIS that names the runways in use.  Nothing
        known = empty.  This only weighs the route; the stop before every runway and the pilot's clearance stay."""
        net = self.net
        names = [str(r[7]) for r in getattr(net, "runways", ())]
        atis = set(getattr(net, "runways_in_use", None) or ())
        uses = getattr(net, "runway_use", None) or {}
        seen = {end for end, _what in uses}
        events = sum(len(who) for who in uses.values())
        busy_seen = {n for n in names if seen & set(n.split("/"))}
        if not atis and (events < IDLE_MIN_EVENTS or len(busy_seen) < IDLE_MIN_RUNWAYS):
            return set()
        busy = seen | atis
        return {n for n in names if not busy & set(n.split("/"))}

    def crossings_on_route(self, path):
        """Runway crossings on the way; the last piece (onto the departure runway) is not a crossing."""
        return sum(self.runway_crossings(self.net.trav(*tr)) for tr in path[:-1])

    def crossing_cost(self, t2, metre=1.0):
        """Metres of taxiing a crossing is worth (times what a metre costs in this search, so it weighs exactly as before
        against the distance): a runway in use RUNWAY_CROSSING_COST, one the traffic crosses now or that is idle
        IDLE_RUNWAY_CROSSING_COST."""
        if t2[9]:
            return 0.0
        crossed = self.crossed_by(t2)
        if not crossed:
            return 0.0
        if self.crossed_now(t2):                  # real traffic is driving across right here: that is the way now
            return IDLE_RUNWAY_CROSSING_COST * metre * len(crossed)
        idle = self.idle_runways()
        return sum(IDLE_RUNWAY_CROSSING_COST * metre if name in idle else RUNWAY_CROSSING_COST * metre + self.crossing_bends(metre)
                   for name in crossed)

    @staticmethod
    def crossing_bends(metre):
        """Fewer bends never buys a crossing of a runway in use: when the distance counts less, a crossing also weighs as
        CROSSING_AS_BENDS bends (07-12: the order is crossing, direction, bends, distance)."""
        return CROSSING_AS_BENDS * TURN_EVENT_COST if metre < 1.0 else 0.0

    def crossed_now(self, t2):
        """True when the live traffic scan sees aircraft driving this piece, this way."""
        if not getattr(self.net, "flow", None):
            return False
        tr = self._which().get(t2)
        return bool(tr) and opensky.used(self.net, tr)



    def route_cost(self, path):
        cost = sum(self.net.trav(*tr)[4] for tr in path)
        for a, b in zip(path, path[1:]):
            t, t2 = self.net.trav(*a), self.net.trav(*b)
            turn = abs(norm180(t2[5] - t[5]))
            cost += self.step_cost(t, t2, turn) - DISTANCE_WEIGHT * t2[4]
        return cost

    def shortest_step_cost(self, t, t2, turn):
        """Distance-dominant routing with only validity/safety penalties."""
        cost = t2[4] + self.crossing_cost(t2)
        if t2[9]:
            cost += 150.0 + 3.0 * t2[4]
        if turn > 150.0:
            cost += UTURN_COST
        cls = t2[10] if len(t2) > 10 else ""
        if cls and cls < self.ac_class:
            cost += 2.5 * t2[4]
        return cost

    ac_class = "C"                                  # size class of our aircraft (A..F), set by the plugin

    def step_cost(self, t, t2, turn):
        """What it costs to go from traversal t to t2: the length, plus what ATC dislikes: sharp turns, hairpins,
        driving along a runway (crossing one is much cheaper than back-tracking over it), changing taxiway all
        the time, and taxiways that are too small for this aircraft."""
        cost = DISTANCE_WEIGHT * t2[4] + self.crossing_cost(t2, DISTANCE_WEIGHT)
        # Two priorities: stay on the physically connected, safe ATC network;
        # amongst valid alternatives, prefer long straights with FEWER bends.
        # Explicitly NO left-vs-right preference: a direct left turn must not
        # lose against three right turns. Small polygon-node heading changes
        # are not real bends and must not be charged as separate events.
        if turn > 35.0:
            cost += TURN_EVENT_COST + TURN_ANGLE_COST * (turn - 35.0)
        elif turn > 15.0:
            cost += 0.4 * (turn - 15.0)
        if turn > 150.0:
            cost += UTURN_COST
        elif turn > 130.0:
            cost += 150.0
        elif turn > 100.0:
            cost += 40.0
        w = DISTANCE_WEIGHT                             # what was counted in metres keeps its weight against the distance
        if t2[9]:
            cost += w * (150.0 + 3.0 * t2[4])
        if turn > 20.0 and t2[8] and t[8] and t2[8] != t[8]:
            cost += 8.0
        cls = t2[10] if len(t2) > 10 else ""
        if cls and cls < self.ac_class:
            cost += w * 2.5 * t2[4]
        cost += self.circulation_cost(t2)
        return cost

    kind = None                                     # 'departure' / 'arrival', set by the plugin before a search

    def circulation_cost(self, t2):
        """To the runway counterclockwise round the airport, to the gate clockwise (the pilot's rule): a piece driven the
        other way round costs CIRCULATION_COST per metre, by how much it goes round (radial pieces cost nothing)."""
        sense = 1.0 if self.kind == "departure" else (-1.0 if self.kind == "arrival" else 0.0)
        if not sense or t2[9]:
            return 0.0
        c = self.__dict__.get("_centre")
        if c is None:
            rw = getattr(self.net, "runways", None) or ()
            pts = [(r[0], r[1]) for r in rw] + [(r[2], r[3]) for r in rw]
            c = self._centre = ((sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)) if pts else False)
        if not c or len(getattr(self.net, "runways", None) or ()) < 2:
            return 0.0                                  # one runway: no round to drive
        rx, ry = (t2[0] + t2[2]) / 2.0 - c[0], (t2[1] + t2[3]) / 2.0 - c[1]
        r, L = math.hypot(rx, ry), t2[4]
        if r < CIRCULATION_MIN_R_M or L <= 0.0:
            return 0.0
        dx, dy = (t2[2] - t2[0]) / L, (t2[3] - t2[1]) / L
        ccw = (rx * dy - ry * dx) / r                   # +1: counterclockwise, -1: clockwise
        return CIRCULATION_COST * L * max(0.0, -sense * ccw)          # 2: direction weighs above bends

    def entry_geometry(self, x, y, traversal):
        """Nose-wheel projection onto a permitted directed taxiway edge.

        Returns (entry point, lateral distance, remaining travel distance). The
        entry is the closest point ON the edge, not an arbitrary earlier node.
        From there TarmacPilot follows the edge in its permitted direction to its
        end node. This avoids steering backwards along an already-passed edge.
        """
        t = self.net.trav(*traversal)
        length = max(t[4], 1e-9)
        ux, uy = (t[2] - t[0]) / length, (t[3] - t[1]) / length
        along = clamp((x - t[0]) * ux + (y - t[1]) * uy, 0.0, length)
        point = (t[0] + along * ux, t[1] + along * uy)
        off = math.hypot(x - point[0], y - point[1])
        return point, off, max(0.0, length - along)

    def entry_cost(self, x, y, heading, traversal):
        """Cost from the actual nose wheel through the entry to edge end.

        The original route planner treated the ENTIRE first taxiway edge as
        free. On a long edge it could therefore choose a distant or backwards
        start and report the wrong distance. Never penalize an already-travelled
        part of the edge, but do account for the remaining part and lead-in.
        """
        _, off, remaining = self.entry_geometry(x, y, traversal)
        t = self.net.trav(*traversal)
        dh = abs(norm180(t[5] - heading)) if heading is not None else 0.0
        return (remaining + 1.5 * off + 0.3 * dh +
                (UTURN_COST if dh > 120.0 else (40.0 if dh > 60.0 else 0.0)))

    def near_trav(self, x, y, heading=None, max_d=150.0):
        """Nearest reachable directed taxiway edges and accurate start costs.

        The selected first edge is connected via a lead-in from the nose wheel
        to its closest point. The actual route continues towards its END node.
        Keep a tight physical corridor, not a random taxiway across an apron.
        """
        net = self.net
        ds = {ei: seg_dist(x, y, e[5], e[6], e[7], e[8])
              for ei, e in enumerate(net.edges) if not e[3]}
        if not ds:
            return []
        dmin = min(ds.values())
        if dmin > max_d:                            # far from every taxi line (tie-downs, helipads): never stop halfway
            return self._far_start(x, y, ds, dmin)
        raw = []
        # On a taxiway keep acquisition tight. Off-network/apron, consider all
        # nearby valid taxiways, but when two usable lanes split left/right from
        # the nose TarmacPilot deliberately chooses the RIGHT/direct lane by default.
        # This is an entry-lane rule only; invalid/unconnected right candidates
        # can never beat a valid route.
        corridor = 12.0 if dmin <= 8.0 else None
        h = math.radians(heading) if heading is not None else None
        right_vec = ((math.cos(h), -math.sin(h)) if h is not None else None)
        for ei, d in ds.items():
            if d > max_d or (corridor is not None and d > dmin + corridor):
                continue
            e = net.edges[ei]
            for fwd in ((True,) if e[2] else (True, False)):
                tr = (ei, fwd)
                point, off, _ = self.entry_geometry(x, y, tr)
                t = net.trav(*tr)
                dh = abs(norm180(t[5] - heading)) if heading is not None else 0.0
                side = 0.0
                if right_vec is not None:
                    side = (point[0] - x) * right_vec[0] + (point[1] - y) * right_vec[1]
                raw.append([tr, self.entry_cost(x, y, heading, tr), side, dh])
        if heading is not None:                     # an aircraft cannot drive back: a start against the driving direction is no start
            ahead = [r for r in raw if r[3] <= 100.0]
            if ahead:
                raw = ahead
        if corridor is None:
            right_ok = any(side >= RIGHT_ENTRY_MIN_SIDE_M and dh <= 75.0 for _, _, side, dh in raw)
            if right_ok:
                for item in raw:
                    if item[2] <= -RIGHT_ENTRY_MIN_SIDE_M and item[3] <= 75.0:
                        item[1] += RIGHT_ENTRY_LEFT_PENALTY
        best = [(tr, cost) for tr, cost, _, _ in raw]
        best.sort(key=lambda b: b[1])
        return best[:10 if dmin <= 8.0 else 64]

    def _far_start(self, x, y, ds, dmin):
        """Starts for a place further than max_d from every taxi line: the nearest taxi lines (up to FAR_START_SPAN_M
        further than the nearest), the way to them judged on the airport surface: every metre that is not paved
        counts FAR_OFF_PAVEMENT_COST extra, so the route crosses the platform and not the grass when there is a choice."""
        net = self.net
        pav = getattr(net, "pavement", None)
        raw = []
        for ei, d in ds.items():
            if d > dmin + FAR_START_SPAN_M:
                continue
            e = net.edges[ei]
            for fwd in ((True,) if e[2] else (True, False)):
                tr = (ei, fwd)
                point, _off, _ = self.entry_geometry(x, y, tr)
                length = math.hypot(point[0] - x, point[1] - y)
                unpaved = 0.0
                if pav is not None and len(pav):
                    n = max(1, int(length // 5.0))
                    unpaved = sum(5.0 for k in range(n + 1)
                                  if not pav.on_pavement(x + (point[0] - x) * k / n, y + (point[1] - y) * k / n))
                raw.append((tr, self.entry_cost(x, y, None, tr) + FAR_OFF_PAVEMENT_COST * unpaved))
        raw.sort(key=lambda b: b[1])
        return raw[:16]

    def stand_goals(self, name):
        """{traversal: extra cost} for all traversals that end at a node near the stand: the extra cost is the
        distance from that node to the stand (x1.5, we have to leave the network), plus the distance of the
        nearest node.  The second value is the distance of the nearest node."""
        net = self.net
        st = net.stands.get(name)
        if not st:
            return {}, None
        sx, sy = net.proj(st[0], st[1])
        usable = set()
        for ei, e in enumerate(net.edges):
            if not e[3]:
                usable.add(e[0])
                usable.add(e[1])
        dn = {}
        for nid in usable:
            nx_, ny_ = net.xy[nid]
            dn[nid] = math.hypot(nx_ - sx, ny_ - sy)
        if not dn:
            return {}, None
        nearest = min(dn.values())
        limit = max(nearest * 2.0, nearest + 60.0)          # nodes that are a reasonable way to the stand
        hd = math.radians(st[2])
        u = (math.sin(hd), math.cos(hd))

        def front_extra(nid):
            """A stand is entered along its heading: a node beside or behind it costs extra (we would have to circle round)."""
            wx, wy = net.xy[nid][0] - sx, net.xy[nid][1] - sy
            wn = math.hypot(wx, wy)
            if wn < 1.0:
                return 0.0
            return 0.0 if (-(wx * u[0] + wy * u[1]) / wn) > math.cos(math.radians(70.0)) else 700.0

        limit = max(limit, nearest + 120.0)
        goals = {}
        for ei, e in enumerate(net.edges):
            if e[3]:
                continue
            if dn.get(e[1], 1e9) <= limit:
                goals[(ei, True)] = 1.5 * dn[e[1]] + front_extra(e[1])
            if not e[2] and dn.get(e[0], 1e9) <= limit:
                goals[(ei, False)] = 1.5 * dn[e[0]] + front_extra(e[0])
        return goals, nearest

    def stand_line_distance(self, name):
        """Metres from the stand to the nearest taxiway LINE of the network (long taxiways have their nodes far apart)."""
        st = self.net.stands.get(name)
        if not st:
            return None
        sx, sy = self.net.proj(st[0], st[1])
        best = None
        for e in self.net.edges:
            if e[3]:
                continue
            dx, dy = e[7] - e[5], e[8] - e[6]
            length2 = dx * dx + dy * dy
            t = 0.0 if length2 <= 0.0 else max(0.0, min(1.0, ((sx - e[5]) * dx + (sy - e[6]) * dy) / length2))
            d = math.hypot(sx - e[5] - t * dx, sy - e[6] - t * dy)
            if best is None or d < best:
                best = d
        return best

    def runway_ends(self):
        out = []
        for r in self.net.runways:
            for n in str(r[7]).split("/"):
                if n and n not in out:
                    out.append(n)
        return sorted(out)

    def sign_name(self, net, a, b):
        """Name of an unnamed holding point edge a->b (b on the runway) from the closest taxiway sign within 60 m of the hold-short end."""
        bx, by = net.xy[a]
        best = None
        for sx, sy, ids in getattr(net, "signs", ()):
            d = math.hypot(sx - bx, sy - by)
            if d <= 60.0 and (best is None or d < best[0]):
                best = (d, ids)
        return best[1][0] if best else None

    def holds(self, rwy_end, near_threshold=False):
        """Named/marked runway-entry candidates for a selected runway DESIGNATION.

        06 means the takeoff direction, not only the physical 06 threshold.
        All entry/hold approaches along that physical runway remain candidates,
        including intersections. The 'nearest' choice is made by Dijkstra from
        the aircraft, not by proximity to a threshold or runway midpoint.
        The near_threshold argument is retained for API compatibility; it no
        longer removes valid entries elsewhere along the runway.
        """
        net = self.net
        rnodes = set()
        for e in net.edges:
            if e[3] and rwy_end in e[4].split("/"):
                rnodes.add(e[0])
                rnodes.add(e[1])
        out, seen = [], {}
        for ei, e in enumerate(net.edges):
            if e[3]:
                continue
            for fwd in ((True,) if e[2] else (True, False)):
                a, b = (e[0], e[1]) if fwd else (e[1], e[0])
                if b in rnodes and a not in rnodes:
                    nm = (e[4] or "").strip()
                    # A / B / C are valid taxiway identifiers even without digits.
                    # Only genuine missing/placeholder names require a nearby sign.
                    # Never fabricate a holding-point identifier: an unlabeled entry
                    # is not evidence of a published hold-short position.
                    if not nm or not nm.strip("?._- "):
                        nm = self.sign_name(net, a, b)
                        if not nm:
                            continue
                    seen[nm] = seen.get(nm, 0) + 1
                    out.append((nm if seen[nm] == 1 else "%s (%d)" % (nm, seen[nm]), (ei, fwd), b))
        # The runway number is a direction; it does NOT restrict entry locations
        # to the first 45 percent of the pavement. Auto-selection chooses from
        # *all* identified approaches using actual travel cost from the aircraft.
        # Unnamed edges with no nearby sign are NOT called holding points.
        return [(lab, tr) for lab, tr, bn in out]

    def unnamed_entries(self, rwy_end):
        """Traversals onto this runway whose taxiway has no name and no sign.  Never called by a name: only for a route
        to 'runway 22' where the airport data names no entry at all (small airports all over the world)."""
        net = self.net
        rnodes = set()
        for e in net.edges:
            if e[3] and rwy_end in e[4].split("/"):
                rnodes.update((e[0], e[1]))
        out = []
        for ei, e in enumerate(net.edges):
            if e[3]:
                continue
            for fwd in ((True,) if e[2] else (True, False)):
                a, b = (e[0], e[1]) if fwd else (e[1], e[0])
                if b in rnodes and a not in rnodes:
                    out.append((ei, fwd))
        return out

    def runway_axis(self, rwy_end):
        """(threshold_xy, unit_vector_along_takeoff, length) for a runway END, or None."""
        for x1, y1, x2, y2, L, half, hdg, name in self.net.runways:
            n1, _, n2 = str(name).partition("/")
            if rwy_end == n1:
                T, O = (x1, y1), (x2, y2)
            elif rwy_end == n2:
                T, O = (x2, y2), (x1, y1)
            else:
                continue
            d = math.hypot(O[0] - T[0], O[1] - T[1])
            if d <= 1.0:
                return None
            return T, ((O[0] - T[0]) / d, (O[1] - T[1]) / d), d
        return None

    def backtrack_points(self, rwy_end, entry_xy, min_m=BACKTRACK_MIN_M):
        """Runway centreline from the entry point back to the takeoff threshold.

        Returns [entry_on_centreline, ..., threshold] when the entry lies more
        than min_m down the runway from the threshold of rwy_end (no taxiway to
        the threshold: the aircraft must backtrack), otherwise None.
        """
        ax = self.runway_axis(rwy_end)
        if ax is None or entry_xy is None:
            return None
        (tx, ty), (ux, uy), L = ax
        along = (entry_xy[0] - tx) * ux + (entry_xy[1] - ty) * uy
        if along <= min_m or along > L:
            return None
        P = (tx + ux * along, ty + uy * along)
        n = max(1, int(along // 50.0))
        return [(P[0] - ux * along * k / n, P[1] - uy * along * k / n) for k in range(n + 1)]

    def intersection_info(self, rwy_end, entry_xy, min_m=BACKTRACK_MIN_M):
        """(distance from the threshold, runway left) when the entry lies more than min_m down the runway of rwy_end: that
        is an intersection departure (a hold the pilot chose on the runway), no backtrack. None: at / near the threshold."""
        ax = self.runway_axis(rwy_end)
        if ax is None or entry_xy is None:
            return None
        (tx, ty), (ux, uy), L = ax
        along = (entry_xy[0] - tx) * ux + (entry_xy[1] - ty) * uy
        if along <= min_m or along > L:
            return None
        return along, L - along

    def departure_goals(self, rwy_end, holds):
        """{hold traversal: extra cost}: the backtrack distance counts (x BACKTRACK_COST),
        so an entry near the takeoff threshold beats a closer intersection when
        that would mean a long backtrack on the runway."""
        goals = {}
        ax = self.runway_axis(rwy_end)
        for tr in holds:
            extra = 0.0
            if ax is not None:
                t = self.net.trav(*tr)
                (tx, ty), (ux, uy), L = ax
                along = (t[2] - tx) * ux + (t[3] - ty) * uy
                if along > BACKTRACK_MIN_M:
                    extra = BACKTRACK_COST * along
            goals[tr] = extra
        return goals

    def runway_of_goals(self, goals):
        """The runway end these departure goals belong to: the end whose start the free goals lie at."""
        free = [g for g, extra in goals.items() if float(extra) <= 0.0]
        if not free:
            return None
        best = None
        for rwy in self.runway_ends():
            axis = self.runway_axis(rwy)
            if axis is None:
                continue
            (tx, ty), (ux, uy), length = axis
            cost = 0
            for tr, extra in goals.items():
                t = self.net.trav(*tr)
                along = (t[2] - tx) * ux + (t[3] - ty) * uy
                want = BACKTRACK_COST * along if along > BACKTRACK_MIN_M else 0.0
                cost += abs(want - float(extra))
            if best is None or cost < best[0]:
                best = (cost, rwy)
        return best[1] if best and best[0] < 1.0 * len(goals) else None

    def full_length_routes(self, rwy_end, starts, goals, solve):
        """Routes to an entry at the START of the runway (the goals without backtrack cost).  While one of those can be
        reached over the taxiways, a backtrack is never an answer.  Best first: fewest runway crossings, then the cheapest
        (length and bends); never one that drives along a runway.  [] = no such route."""
        start_goals = [g for g, extra in goals.items() if float(extra) <= 0.0]
        if not start_goals:
            return []
        found = []
        for goal in start_goals[:12]:
            path = solve(starts, {goal: 0.0})
            if not path or any(self.net.trav(*tr)[9] for tr in path):
                continue
            found.append(path)
        found.sort(key=lambda p: (self.crossings_on_route(p), self.route_cost(p)))     # crossings only when needed; then short, few bends
        return found

    def holding_position_entries(self, rwy_end):
        """[(name, traversal)] for the named taxiway pieces that carry a holding position of this runway in the airport
        data but do not lead onto the runway themselves.  The traversal points at the runway."""
        net = self.net
        out, seen = [], set()
        for gate in getattr(net, "hold_gates", ()) or ():
            if rwy_end not in str(gate.runway).split("/"):
                continue
            for ei, e in enumerate(net.edges):
                name = (e[4] or "").strip() if not e[3] else ""
                if not name or not name.strip("?._- ") or name in seen:
                    continue
                if _seg_distance(gate.x, gate.y, e[5], e[6], e[7], e[8]) > GATE_ON_EDGE_M:
                    continue
                for fwd in ((True,) if e[2] else (True, False)):
                    t = net.trav(ei, fwd)
                    if (t[2] - t[0]) * gate.ix + (t[3] - t[1]) * gate.iy > 0:
                        seen.add(name)
                        out.append((name, (ei, fwd)))
                        break
        return out

    def entries(self, rwy_end):
        """Everything the pilot can name as a holding point of this runway: the entries onto it, then the other taxiway
        pieces with a holding position for it."""
        found = list(self.holds(rwy_end))
        have = {label.split(" (")[0] for label, _tr in found}
        return found + [(n, tr) for n, tr in self.holding_position_entries(rwy_end) if n not in have]

    def all_holding_points(self, rwy_end):
        """Every named entry of a runway, for the direction rwy_end, the one nearest the start of the runway first."""
        axis = self.runway_axis(rwy_end)
        found = {}
        for label, tr in self.entries(rwy_end):
            name = label.split(" (")[0]
            along = 0.0
            if axis is not None:
                (tx, ty), (ux, uy), _length = axis
                t = self.net.trav(*tr)
                along = (t[2] - tx) * ux + (t[3] - ty) * uy
            if name not in found or along < found[name]:
                found[name] = along
        return [name for name, _along in sorted(found.items(), key=lambda q: (q[1], q[0]))]

    def preferred_holding_points(self):
        """Canonical runway-end + hold pairs inferred from apt.dat geometry.

        A physical runway exposes the same hold edge under both runway names.
        For a bare hold such as V3, pair it with the runway threshold end that
        is geometrically closest. Explicit input like ``18R V3`` remains valid.
        """
        thresholds = {}
        for x1, y1, x2, y2, L, half, hdg, name in self.net.runways:
            ends = str(name).split('/')
            if len(ends) > 0 and ends[0]:
                thresholds[ends[0]] = (x1, y1)
            if len(ends) > 1 and ends[1]:
                thresholds[ends[1]] = (x2, y2)
        grouped = {}
        for rwy in self.runway_ends():
            for lab, tr in self.holds(rwy, near_threshold=True):
                key = (_norm_text(lab.split(' (')[0]), tr)
                grouped.setdefault(key, []).append((rwy, lab, tr))
        out = []
        for vals in grouped.values():
            if len(vals) == 1:
                rwy, lab, tr = vals[0]
            else:
                t = self.net.trav(*vals[0][2])
                hx, hy = t[2], t[3]
                rwy, lab, tr = min(vals, key=lambda q: math.hypot(
                    thresholds.get(q[0], (hx, hy))[0] - hx,
                    thresholds.get(q[0], (hx, hy))[1] - hy))
            out.append((rwy, (lab, tr)))
        return sorted(out, key=lambda q: (q[0], _norm_text(q[1][0])))


def build_instructions(net, route):
    """(cum, total, steps) for a route (list of traversals).
    cum[i]  = distance from the start of the route to the start of traversal i (m)
    total   = length of the route (m)
    steps   = [{"at": distance from the start (m), "turn": degrees (right +), "name": taxiway after the turn,
                "kind": start | turn | continue | end}, ...]"""
    cum, d = [], 0.0
    for tr in route:
        cum.append(d)
        d += net.trav(*tr)[4]
    steps = [{"at": 0.0, "turn": 0.0, "name": net.trav(*route[0])[8], "kind": "start"}]
    for i in range(1, len(route)):
        a, b = net.trav(*route[i - 1]), net.trav(*route[i])
        turn = norm180(b[5] - a[5])
        changed = (b[8] or "") != (a[8] or "")
        if abs(turn) >= 25.0:
            steps.append({"at": cum[i], "turn": turn, "name": b[8] or "", "kind": "turn"})
        elif changed and b[8]:
            steps.append({"at": cum[i], "turn": turn, "name": b[8], "kind": "continue"})
    steps.append({"at": d, "turn": 0.0, "name": "", "kind": "end"})
    return cum, d, steps


def fmt_step(step, goal_text):
    """'turn left onto A2', 'continue on A', 'arrive at stand D24' ..."""
    k = step["kind"]
    if k == "end":
        return goal_text
    name = (" onto " + step["name"]) if step["name"] else ""
    if k == "continue":
        return "continue on " + step["name"]
    t = step["turn"]
    a = abs(t)
    if a > 150.0:
        return "turn around" + name
    side = "left" if t < 0 else "right"
    if a < 45.0:
        return "bear " + side + name
    if a > 120.0:
        return "sharp " + side + name
    return "turn " + side + name


def classify_input(net, router, text, current_rwy=None):
    """What did the pilot type?  ('stand', name) | ('rwy', end) | ('hp', (rwy, (label, traversal))) | None.
    A runway end is checked first (09, 9, 18R), then a stand (D24), then a holding point (N2): of the runway that
    is chosen, otherwise of the first runway that has it."""
    t = _norm_text(text)
    if not t:
        return None
    # A bare ONE-digit number means a stand when the apt.dat name yields
    # exactly one match (e.g. '4' -> 'Gate 4'). Explicit '04' means runway 04.
    # This removes the stand/runway ambiguity without inventing stand names.
    if t.isdigit() and len(t) == 1:
        stand = resolve_stand(net, t)
        if stand is not None:
            return ("stand", stand)
    rw = resolve_runway(router, t)
    if rw is not None:
        return ("rwy", rw)
    if current_rwy:                                 # a name that is a holding point of the chosen runway (E6 is also a stand)
        hp = resolve_hp(router, current_rwy, t)
        if hp is not None:
            return ("hp", (current_rwy, hp))
    st = resolve_stand(net, t)
    if st is not None:
        return ("stand", st)
    if current_rwy is None:
        for e, hp in router.preferred_holding_points():
            if _norm_text(hp[0]) == t or _norm_text(hp[0].split(" (")[0]) == t:
                return ("hp", (e, hp))
    ends = [current_rwy] if current_rwy else []
    ends += [e for e in router.runway_ends() if e != current_rwy]
    for e in ends:
        hp = resolve_hp(router, e, t)
        if hp is not None:
            return ("hp", (e, hp))
    return None


def parse_destination_input(net, router, text, current_rwy=None):
    """Parse route input, including multi-word stands such as 'Ramp 7A'.

    Preserves multiple selections in a single line: 'Ramp 7A 24 N2'.
    Returns (items, unrecognized_token); short aliases must be unique.
    """
    words = (text or "").split()
    if len(words) >= 2:                             # "RUNWAY NAME": the whole rest is one holding point name ("27L Link 41")
        rwy = resolve_runway(router, _norm_text(words[0]))
        if rwy is not None:
            hp = resolve_hp(router, rwy, " ".join(words[1:]))
            if hp is not None:
                return [("rwy", rwy), ("hp", (rwy, hp))], None
    tokens = text.split()
    # A previous runway selection is not an explicit qualifier for a new input.
    # Only a runway typed/scrolled in THIS line qualifies the following hold.
    items, cur_rwy, i = [], None, 0
    while i < len(tokens):
        choice, consumed = None, 1
        # Prefer a complete stand name when several words were entered.
        for n in range(min(6, len(tokens) - i), 1, -1):
            matched = resolve_stand(net, " ".join(tokens[i:i + n]))
            if matched is not None:
                choice, consumed = ("stand", matched), n
                break
        if choice is None:
            choice = classify_input(net, router, tokens[i], cur_rwy)
        if choice is None:
            # V3.4.4: only after strict airport identifiers fail, try the
            # optional MiniLM semantic resolver on the remaining phrase.
            sem, score, method = resolve_destination_semantic(net, router, " ".join(tokens[i:]), cur_rwy)
            if sem is None:
                return None, tokens[i]
            choice, consumed = sem, len(tokens)-i
        items.append(choice)
        if choice[0] == "rwy":
            cur_rwy = choice[1]
        elif choice[0] == "hp":
            cur_rwy = choice[1][0]
        i += consumed
    return items, None


def resolve_hp(router, rwy, text):
    """(label, traversal) of the holding point that was typed ('n2' ...) for this runway, or None."""
    want = _norm_text(text)
    if not want or not rwy:
        return None
    found = list(router.entries(rwy) if hasattr(router, "entries") else router.holds(rwy))
    # the real taxiway name first: "S2" is taxiway S2, not the second entry of taxiway S, written "S (2)"
    for label, tr in found:
        if _norm_text(label.split(" (")[0]) == want:
            return (label, tr)
    for label, tr in found:
        if _norm_text(label) == want:
            return (label, tr)
    return None



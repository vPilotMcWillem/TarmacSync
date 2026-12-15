# -*- coding: utf-8 -*-
"""Which way is real traffic taxiing right now?  Live ground positions from the OpenSky Network, laid on the taxiways.

Only an extra PREFERENCE for the route search.  It knows no clearances, taxiway names or holding points and changes no
stop.  Real-world traffic: not the traffic in the simulator.  Kept in memory only, forgotten after FLOW_KEEP_S.
Only the rectangle around the airport is sent.  No X-Plane calls.  Off unless OPENSKY_ON.
The OpenSky terms of use apply to whoever switches this on."""
import json
import math
import threading
import time
import urllib.error
import urllib.request

from . import ivao
from . import vatsim

from .breathe import breathe

URL = "https://opensky-network.org/api/states/all?lamin=%.4f&lamax=%.4f&lomin=%.4f&lomax=%.4f"
POLL_S = 45.0              # anonymous use has a daily budget of requests
MAX_AGE_S = 30.0           # an older position says nothing
MIN_SPEED, MAX_SPEED = 2.0, 22.0       # m/s: rolling like a taxiing aircraft
NEAR_M, ALIGNED_DEG = 25.0, 30.0
FLOW_KEEP_S = 3600.0
MIN_AIRCRAFT = 2           # so many different aircraft the other way before it counts


def observations(data, now=None):
    """[(aircraft id, lat, lon, track)] of aircraft really taxiing, from an /states/all answer."""
    stamp = data.get("time") or now or time.time()
    out = []
    for s in data.get("states") or ():
        try:
            ident, seen, lon, lat, on_ground, speed, track = s[0], s[3], s[5], s[6], s[8], s[9], s[10]
        except (IndexError, TypeError):
            continue
        if not on_ground or None in (seen, lon, lat, speed, track):
            continue
        if stamp - seen > MAX_AGE_S or not MIN_SPEED <= speed <= MAX_SPEED:
            continue
        out.append((ident, float(lat), float(lon), float(track)))
    return out


def on_taxiway(net, x, y, track):
    """The directed taxiway piece (edge, forward) a rolling aircraft is on, or None when that is not clear."""
    best = None
    for i, e in enumerate(net.edges):
        breathe()
        if e[3]:
            continue
        ax, ay, bx, by = e[5], e[6], e[7], e[8]
        if min(ax, bx) - NEAR_M > x or max(ax, bx) + NEAR_M < x or min(ay, by) - NEAR_M > y or max(ay, by) + NEAR_M < y:
            continue
        dx, dy = bx - ax, by - ay
        length2 = dx * dx + dy * dy
        if length2 < 1.0:
            continue
        t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / length2))
        d = math.hypot(x - ax - t * dx, y - ay - t * dy)
        if d > NEAR_M:
            continue
        bearing = math.degrees(math.atan2(dx, dy))
        for forward, heading in ((True, bearing), (False, bearing + 180.0)):
            off = abs((track - heading + 180.0) % 360.0 - 180.0)
            if off <= ALIGNED_DEG and (best is None or d < best[0]):
                best = (d, (i, forward))
    return best[1] if best else None


def add(net, found, now):
    """Lay the observations on the taxiways; returns how many could be placed."""
    flow = getattr(net, "flow", None)
    if flow is None:
        flow = {}
    flow = {k: {a: t for a, t in v.items() if now - t <= FLOW_KEEP_S} for k, v in flow.items()}
    placed = 0
    for ident, lat, lon, track in found:
        x, y = net.proj(lat, lon)
        piece = on_taxiway(net, x, y, track)
        if piece:
            flow.setdefault(piece, {})[ident] = now
            placed += 1
    net.flow = {k: v for k, v in flow.items() if v}       # replaced as a whole: readers never see half an update
    return placed


def against(net, tr):
    """True when real traffic was seen driving this piece the OTHER way, and not this way."""
    flow = getattr(net, "flow", None)
    if not flow:
        return False
    return len(flow.get((tr[0], not tr[1]), ())) >= MIN_AIRCRAFT and not flow.get((tr[0], tr[1]))


def used(net, tr):
    """True when traffic was seen driving this piece this way."""
    flow = getattr(net, "flow", None)
    return bool(flow and flow.get(tuple(tr)))


def used_metres(net, path):
    return sum(net.trav(*tr)[4] for tr in path or () if used(net, tr))


def against_metres(net, path):
    return sum(net.trav(*tr)[4] for tr in path or () if against(net, tr))


def box(net, margin=0.01):
    lats = [net.lat0 + y / net.ky for _x, y in net.xy.values()]
    lons = [net.lon0 + x / net.kx for x, _y in net.xy.values()]
    return min(lats) - margin, max(lats) + margin, min(lons) - margin, max(lons) + margin


def fetch(bounds, timeout=20.0):
    request = urllib.request.Request(URL % bounds, headers={"User-Agent": "taxi-route-client"})
    with urllib.request.urlopen(request, timeout=timeout) as answer:
        return json.load(answer)


def placed_line(name, net, found, placed):
    return "%s %s: %d taxiing, %d placed on a taxiway, %d directed pieces known" % (
        name, net.icao, len(found), placed, len(net.flow))


class Watcher:
    """Asks in a background thread, never more often than POLL_S; a refusal (429) pauses it."""

    def __init__(self, log=lambda *a: None):
        self.log, self.next, self.thread, self.said = log, 0.0, None, None
        self.source = None

    def tick(self, net, now=None, source="opensky"):
        now = time.monotonic() if now is None else now
        if source != self.source:                    # never mix two worlds of traffic
            self.source, self.next = source, 0.0
            if getattr(net, "flow_source", None) != source:      # what was gathered from THIS source stays
                net.flow, net.runways_in_use, net.flow_source = {}, [], source
        if now < self.next or (self.thread is not None and self.thread.is_alive()):
            return False
        self.next = now + POLL_S
        self.thread = threading.Thread(target=self.work, args=(net,), name="TarmacPilot-opensky", daemon=True)
        self.thread.start()
        return True

    def work(self, net):
        if self.source in ("vatsim", "ivao"):
            self.work_network(net, self.source)
            return
        try:
            data = fetch(box(net))
            found = observations(data)
            placed = add(net, found, time.time())
            line = "OPENSKY %s: %d taxiing, %d placed on a taxiway, %d directed pieces known" % (
                net.icao, len(found), placed, len(net.flow))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                self.next = time.monotonic() + max(900.0, float(e.headers.get("X-Rate-Limit-Retry-After-Seconds") or 900))
            line = "OPENSKY: not available (HTTP %s)" % e.code
        except Exception as e:                        # noqa  - without it the route is planned as usual
            line = "OPENSKY: not available (%s)" % type(e).__name__
        if line != self.said:
            self.said = line
            self.log(line)

    def work_network(self, net, source):
        """An online network: its taxiing pilots and the runways its ATIS names."""
        feed = vatsim if source == "vatsim" else ivao
        try:
            data = feed.fetch()
            if self.source != source:
                return
            found = feed.observations(data, box(net), (getattr(self, "own_ids", None) or {}).get(source, ""))
            placed = add(net, found, time.time())
            ends = [n for r in net.runways for n in str(r[7]).split("/")]
            net.runways_in_use = feed.runways_in_use(data, net.icao, ends)
            line = placed_line(source.upper(), net, found, placed) + "; ATIS runways: %s" % (
                ", ".join(net.runways_in_use) or "unknown")
        except Exception as e:                        # noqa  - without it the route is planned as usual
            line = "%s: not available (%s)" % (source.upper(), type(e).__name__)
        if line != self.said:
            self.said = line
            self.log(line)

# -*- coding: utf-8 -*-
"""Real traffic for our own route: TarmacPilot's sources, in TarmacPilot's order (its pi_traffic.opensky_tick).

1 the network you fly on (VATSIM before IVAO: your pilot ID in the public list, or xPilot connected),
2 the real traffic of now (adsb.fi, adsb.lol), 3 where that gives nothing: the traffic in the simulator (LiveTraffic),
else nothing: the airport data alone.

The fetching, laying on the taxiways and the time-outs are TarmacPilot's own code (route/opensky, livemap, vatsim,
ivao, presence: generated copies).  It runs in the planner's process (ownroute.handle), where each look is done in a
thread of its own, so a slow service never holds up the route.  No X-Plane calls; the simulator's traffic is read by the
plugin and handed in."""
import time

from .route import arrivalplan, livemap, opensky, presence
from .route.airport import Net
from .route.config import LOCAL_TRAFFIC_HOLD_S

_WATCHERS = {}              # ICAO -> the looks at this airport
_PRESENCE = []              # one: is the pilot online
_LINES = []                 # for X-Plane's log, taken along with the next answer


class Frame:
    """What the plugin needs of an airport to read the simulator's traffic (route/localtraffic.py)."""
    proj, contains = Net.proj, Net.contains

    def __init__(self, data):
        self.icao, self.lat0, self.lon0, self.kx, self.ky, self.bbox = data


class _Looks:
    def __init__(self):
        self.watcher = opensky.Watcher(_LINES.append)
        self.local_seen, self.local_first, self.ticked = -1e9, None, -1e9


def clear(net):
    """Back to the airport data alone (switched off, or no source any more)."""
    if getattr(net, "flow", None) or getattr(net, "flow_source", None):
        net.flow, net.runways_in_use, net.flow_source = {}, [], None


def reset():
    _WATCHERS.clear()
    del _PRESENCE[:], _LINES[:]


def _online(ids, now):
    if not any(ids.values()):
        return None
    if not _PRESENCE:
        _PRESENCE.append(presence.Presence(_LINES.append))
    _PRESENCE[0].tick(ids, now)
    return _PRESENCE[0].online


def _local(net, looks, job, now):
    """True while the traffic in the simulator is the source (TarmacPilot's local_flow)."""
    found = job.get("local")
    if found:
        looks.local_seen = now
    if job.get("livetraffic") and looks.local_first is None:
        looks.local_first = now                             # installed: it goes first and gets time to fill the sky
    if now - max(looks.local_seen, -1e9 if looks.local_first is None else looks.local_first) > LOCAL_TRAFFIC_HOLD_S:
        return False
    if found and getattr(net, "flow_source", None) != "local":
        net.flow, net.runways_in_use, net.flow_source = {}, [], "local"      # never mix two worlds of traffic
    looks.watcher.source = "local"
    if found:
        opensky.add(net, found, time.time())
    return True


def tick(net, job, now=None):
    """One turn.  job: {"ids": {"vatsim", "ivao"}, "xpilot": bool, "livetraffic": bool, "local": [(id, lat, lon, track)]
    or None, "airborne": bool}.  -> what the plugin shows and decides with."""
    now = time.monotonic() if now is None else now
    looks = _WATCHERS.get(net.icao)
    if looks is None:
        looks = _WATCHERS[net.icao] = _Looks()
    watcher = looks.watcher
    ids = job.get("ids") or {}
    source = _online(ids, now) or ("vatsim" if job.get("xpilot") else None)
    if source is None and watcher.real_ok(now):
        source = livemap.SOURCE
    wants_local = source is None
    if source is None and not _local(net, looks, job, now):
        watcher.source = None
        clear(net)
    if source is not None:
        watcher.own_ids = ids
        # in the air the destination is looked at only now and then, as TarmacPilot does
        if not job.get("airborne") or source != watcher.source or now - looks.ticked >= arrivalplan.TRAFFIC_EVERY_S:
            if watcher.tick(net, now, source=source):
                looks.ticked = now
    flow = getattr(net, "flow", None) or {}
    lines = list(_LINES)
    del _LINES[:]
    return {"icao": net.icao, "source": watcher.source, "pieces": len(flow), "stamp": hash(frozenset(flow)),
            "wants_local": wants_local, "lines": lines, "online": list(getattr(net, "runways_in_use", None) or ()),
            "takeoffs": {end: len(who) for (end, what), who in (getattr(net, "runway_use", None) or {}).items() if what == "take-off"},
            "frame": (net.icao, net.lat0, net.lon0, net.kx, net.ky, tuple(net.bbox))}

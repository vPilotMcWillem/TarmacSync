# -*- coding: utf-8 -*-
"""The IVAO public live feed: who is taxiing which way, and which runways the ATIS names.

Chosen by the pilot as the traffic source.  Only call sign, position, speed, heading and the on-ground flag are read;
user numbers and names are never touched.  Kept in memory only.  No clearances come from here.  No X-Plane calls."""
import json
import urllib.request

from . import vatsim

URL = "https://api.ivao.aero/v2/tracker/whazzup"


def fetch(timeout=20.0):
    request = urllib.request.Request(URL, headers={"User-Agent": "taxi-route-client"})
    with urllib.request.urlopen(request, timeout=timeout) as answer:
        return json.load(answer)


def observations(data, bounds, own_id=""):
    """[(call sign, lat, lon, heading)] of pilots rolling on the ground inside bounds."""
    lat0, lat1, lon0, lon1 = bounds
    out = []
    for p in (data.get("clients") or {}).get("pilots") or ():
        if own_id and str(p.get("userId")) == own_id:
            continue
        track = p.get("lastTrack") or {}
        lat, lon, speed, heading = (track.get("latitude"), track.get("longitude"), track.get("groundSpeed"),
                                    track.get("heading"))
        if not track.get("onGround") or None in (lat, lon, speed, heading):
            continue
        if not (lat0 <= lat <= lat1 and lon0 <= lon <= lon1) or not vatsim.MIN_KT <= speed <= vatsim.MAX_KT:
            continue
        out.append((p.get("callsign") or "?", float(lat), float(lon), float(heading)))
    return out


def runways_in_use(data, icao, ends):
    """The runway ends named by the airport's ATIS on the network; [] when there is none or it is unclear."""
    found = []
    for station in (data.get("clients") or {}).get("atcs") or ():
        if not str(station.get("callsign", "")).upper().startswith(icao.upper() + "_"):
            continue
        lines = ((station.get("atis") or {}).get("lines")) or ()
        for end in vatsim.runways_in_text(" ".join(str(x) for x in lines), ends):
            if end not in found:
                found.append(end)
    return found

# -*- coding: utf-8 -*-
"""The VATSIM public data feed: who is taxiing which way, and which runways the ATIS names.

Used while the pilot is connected to VATSIM (then it goes before real-world traffic).  Only position, speed, heading and
call sign are read; names and member numbers are never touched.  Kept in memory only.  No clearances come from here and
no stop changes.  No X-Plane calls."""
import json
import re
import urllib.request

URL = "https://data.vatsim.net/v3/vatsim-data.json"
MIN_KT, MAX_KT = 4.0, 40.0          # rolling like a taxiing aircraft; nothing flies this slowly


def fetch(timeout=20.0):
    request = urllib.request.Request(URL, headers={"User-Agent": "taxi-route-client"})
    with urllib.request.urlopen(request, timeout=timeout) as answer:
        return json.load(answer)


def observations(data, bounds, own_id=""):
    """[(call sign, lat, lon, heading)] of pilots taxiing inside bounds = (lat min, lat max, lon min, lon max)."""
    lat0, lat1, lon0, lon1 = bounds
    out = []
    for p in data.get("pilots") or ():
        lat, lon, speed, heading = p.get("latitude"), p.get("longitude"), p.get("groundspeed"), p.get("heading")
        if own_id and str(p.get("cid")) == own_id:
            continue
        if None in (lat, lon, speed, heading) or not (lat0 <= lat <= lat1 and lon0 <= lon <= lon1):
            continue
        if not MIN_KT <= speed <= MAX_KT:
            continue
        out.append((p.get("callsign") or "?", float(lat), float(lon), float(heading)))
    return out


_DESIGNATOR = r"(?:0?[1-9]|[12]\d|3[0-6])(?:\s?(?:LEFT|RIGHT|CENT(?:ER|RE)|[LRC])(?![A-Z]))?(?!\d)"
_LIST = re.compile(r"\b(?:RWYS?|RUNWAYS?(?:\s+IN\s+USE)?)\s*:?\s*(%s(?:(?:\s*(?:,|AND|\+|/)?\s*)%s)*)" % (_DESIGNATOR, _DESIGNATOR))


def runways_in_text(text, ends):
    """Runway ends of this airport that the ATIS text names right after RWY / RUNWAY."""
    have = {e.lstrip("0"): e for e in ends}
    found = []
    for match in _LIST.finditer(re.sub(r"\.+", " ", text.upper())):
        for part in re.findall(_DESIGNATOR, match.group(1)):
            number = re.match(r"\d+", part).group(0).lstrip("0")
            side = part[len(re.match(r"\d+", part).group(0)):].strip()[:1]
            end = have.get(number + side)
            if end and end not in found:
                found.append(end)
    return found


def runways_in_use(data, icao, ends):
    """The runway ends named by the airport's ATIS stations on the network; [] when there is none or it is unclear."""
    found = []
    for station in data.get("atis") or ():
        if not str(station.get("callsign", "")).upper().startswith(icao.upper() + "_"):
            continue
        for end in runways_in_text(" ".join(station.get("text_atis") or ()), ends):
            if end not in found:
                found.append(end)
    return found

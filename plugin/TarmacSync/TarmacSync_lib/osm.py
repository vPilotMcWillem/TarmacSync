# -*- coding: utf-8 -*-
"""The taxiways of OpenStreetMap (aeroway=taxiway / taxilane, with their ref or name), for the list under GO.

(c) OpenStreetMap contributors, data under the Open Database License - https://www.openstreetmap.org/copyright
No internet or no answer: no list, all else as before. Only the rectangle around the airport is sent. No X-Plane calls:
this runs in its own background thread (as TarmacPilot's osm_holds.py)."""
import json
import threading
import time
import urllib.parse
import urllib.request

from . import store

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
CACHE_DAYS = 30
TIMEOUT_S = 25.0
RETRY_AFTER_S = (60.0, 180.0)  # the public server is often busy: two more tries later, then no list
MARGIN_DEG = 0.01


def query(bbox):
    south, west, north, east = bbox
    return ('[out:json][timeout:20];way["aeroway"~"^(taxiway|taxilane)$"]'
            "(%.5f,%.5f,%.5f,%.5f);out geom;" % (south, west, north, east))


def lines_from_json(text):
    """[(name, [(lat, lon), ...])] of the ways; the name is the ref or the name, "" for a way without."""
    out = []
    for el in json.loads(text).get("elements", []):
        try:
            tags = el.get("tags") or {}
            name = str(tags.get("ref") or tags.get("name") or "").strip()
            points = [(float(p["lat"]), float(p["lon"])) for p in el.get("geometry") or ()]
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
        if len(points) > 1:
            out.append((name, points))
    return out


def airport_bbox(airport):
    at = [(s["lat"], s["lon"]) for s in airport.get("stands") or ()]
    lats, lons = [p[0] for p in at], [p[1] for p in at]
    return (min(lats) - MARGIN_DEG, min(lons) - MARGIN_DEG, max(lats) + MARGIN_DEG, max(lons) + MARGIN_DEG)


def load_lines(root, icao, bbox, opener=urllib.request.urlopen):
    """The lines from the cache when fresh, else from OpenStreetMap (and cached). An old cache beats no answer."""
    cached = store.load(root, icao, "osm")
    made = store.code("osm.py")
    if cached and not (isinstance(cached[0], tuple) and cached[0][0] == made):
        cached = None                               # of another version (only the named ways): fetched again
    if cached and time.time() - cached[0][1] < CACHE_DAYS * 86400:
        return cached[1]
    try:
        request = urllib.request.Request(OVERPASS_URL, data=urllib.parse.urlencode({"data": query(bbox)}).encode("ascii"),
                                         headers={"User-Agent": "taxi-route-client"})
        with opener(request, timeout=TIMEOUT_S) as answer:
            lines = lines_from_json(answer.read().decode("utf-8", "replace"))
    except Exception:                               # noqa
        if cached:
            return cached[1]
        raise
    store.save(root, icao, "osm", (made, time.time()), lines)
    return lines


def load_in_background(root, airport, into, log):
    """into[icao] = the lines, when they come; None until then, and when there are none to be had."""
    icao = airport["icao"]
    into[icao] = None
    if not airport.get("stands"):
        return

    def work():
        try:
            for pause in RETRY_AFTER_S + (None,):
                try:
                    into[icao] = load_lines(root, icao, airport_bbox(airport))
                    break
                except Exception:                   # noqa
                    if pause is None:
                        raise
                    time.sleep(pause)               # only this background thread waits
            log("taxiway names %s: %d ways (c) OpenStreetMap contributors" % (icao, len(into[icao])))
        except Exception as exc:                    # noqa
            log("taxiway names %s: OpenStreetMap not available (%s)" % (icao, exc))

    threading.Thread(target=work, name="TarmacSync-osm", daemon=True).start()

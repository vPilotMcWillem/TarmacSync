# -*- coding: utf-8 -*-
"""The map for the /bar page: the same data and rules as the map in X-Plane (airmap.py), sent as JSON.

The flight loop only hands over references (publish); everything else happens on the web server's thread, and the
airport's own shapes are made into JSON once.  No X-Plane calls here."""
import json
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from . import airmap

WANTED_S = 5.0          # without a request for this long the flight loop does nothing for the page
UNIT = 10               # the coordinates are whole decimetres from the middle of the airport
LINE_LOD = 3.0          # the detail level of the painted lines
Shape = Dict[str, Any]


def _ints(values: Any) -> List[int]:
    return [int(round(v * UNIT)) for v in values]


def _xy(p: Any) -> List[int]:
    return _ints(p[:2])


def _css(c: Tuple[float, ...]) -> str:
    return "rgba(%d,%d,%d,%g)" % (round(c[0] * 255), round(c[1] * 255), round(c[2] * 255), c[3] if len(c) > 3 else 1.0)


def style() -> Shape:
    """Colours, sizes and the aircraft, straight from the map in X-Plane."""
    colours = ("ASPHALT", "UNPAVED", "RUNWAY", "NETWORK", "YELLOW", "ROUTE", "ROUTE_EDGE", "WHITE", "GREY", "SIGN_RUNWAY",
               "SIGN", "SIGN_NOW", "LETTERS_NOW", "STRIPES")
    sizes = ("MIN_M", "MAX_M", "START_M", "COARSE_FROM_M", "NAMES_AGAIN_S", "NAMES_TURN", "NAMES_MOVE_PX", "NAME_APART_PX",
             "STAND_FROM", "LETTER_PX", "LETTER_MIN", "LETTER_MAX", "ZOOM_FROM_M", "ZOOM_MAX", "HEAD_PX", "FOOT_PX", "SIDE_PX",
             "AIRCRAFT_HALF_M", "AIRCRAFT_PX", "STRIPE_PX", "STRIPE_APART_PX", "RUNWAY_STEPS", "RUNWAY_EDGE_PX",
             "RUNWAY_MIN_PX", "RUNWAY_RIM_PX", "RUNWAY_DASH_M", "RUNWAY_DASH_PX")
    out: Shape = {name: getattr(airmap, name) for name in sizes}
    out.update({name: _css(getattr(airmap, name)) for name in colours})
    out["AIRCRAFT"] = airmap.AIRCRAFT
    return out


def _polylines(flat: Any) -> List[List[int]]:
    """Pieces (x0, y0, x1, y1, ...) joined again where one starts where the other ends."""
    out: List[List[int]] = []
    v = _ints(flat)
    for i in range(0, len(v), 4):
        if out and out[-1][-2:] == v[i:i + 2]:
            out[-1] += v[i + 2:i + 4]
        else:
            out.append(v[i:i + 4])
    return out


def ground(data: Shape) -> Shape:
    """Everything that is fixed on the airport."""
    def tri(part: Any) -> List[Any]:
        return [_ints(q[:4]) + [_ints(q[4])] for q in part]

    def lines(key: str) -> List[Any]:
        return [_ints(q[:4]) + [_polylines(q[4])] for q in data[key][LINE_LOD]]
    return {"icao": data["icao"], "unit": UNIT, "style": style(),
            "fine": [tri(part) for part in data["layers"]["fine"]], "coarse": [tri(part) for part in data["layers"]["coarse"]],
            "lines": lines("lines"), "network": lines("network"),
            "runways": [_xy(a) + _xy(b) + [w] for a, b, w in data["runways"]],
            "stands": [_xy(p) for p in data["stands"]]}


def route(data: Shape, line: Optional[Shape], names: Any, runway: str, options: Any, holds: Any, hold: str) -> Shape:
    """The blue line, the names and the holding points, by the rules of the map in X-Plane."""
    pts, end, held, stripes, found = airmap.route_view(data, line, names, runway, options, holds, hold)
    ends = dict(data["ends"])
    signs = []
    for name, p, kind in found:
        other = ends.get(airmap.other_end(name)) if kind == "runway" else None
        signs.append([name, _xy(p), kind, _xy(other) if other else None])
    return {"line": [[v for p in part for v in _xy(p)] for part in pts], "names": signs,
            "holds": [_xy(p) for p in held.values()], "stripes": [_xy(p) + [u[0], u[1]] for p, u in stripes],
            "end": _xy(end) if end is not None and end not in held.values() else None}


def _json(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"))


class WebMap:
    """Between the flight loop (wanted, publish) and the web server (answer)."""

    def __init__(self) -> None:
        self.asked = -WANTED_S                      # when the page last asked
        self.snap: Optional[Shape] = None           # what publish() handed over: never changed afterwards
        self.lock = threading.Lock()                # the caches below
        self.number = int(time.time()) % 100000 * 1000     # keys of before a reload of the plugin are never met again
        self.ground: Tuple[Any, int, str] = (None, 0, "")
        self.route: Tuple[Any, int, str, int] = (None, 0, "", 0)
        self.line: Tuple[Any, int] = (None, 0)

    def wanted(self) -> bool:
        return time.monotonic() - self.asked < WANTED_S

    def publish(self, snap: Optional[Shape]) -> None:
        self.snap = snap

    def _next(self) -> int:
        self.number += 1
        return self.number

    def answer(self, live: Optional[Shape], have: str = "", have_route: str = "") -> str:
        """The JSON of /map.json.  have / have_route: the keys the page holds already; those shapes are not sent again."""
        self.asked = time.monotonic()
        s = self.snap
        if s is None or not live:
            return '{"key":null}'
        data = s["data"]
        with self.lock:
            if self.ground[0] is not data:
                made = _json(ground(data))
                self.ground = (data, self._next(), made)
            _data, key, ground_json = self.ground
            if self.line[0] is not s["line"]:
                self.line = (s["line"], self._next())
            line_key = self.line[1]
            mark = (line_key, key, s["names"], s["runway"], s["options"], s["holds"], s["hold"])
            if self.route[0] != mark:
                made = _json(route(data, s["line"], s["names"], s["runway"], s["options"], s["holds"], s["hold"]))
                self.route = (mark, self._next(), made, line_key)
            _mark, route_key, route_json, line_key = self.route
        x, y = data["proj"](live["lat"], live["lon"])
        here = airmap.own_terminal(list(zip(data["stand_names"], data["stands"], data["stand_keys"])), (x, y))
        out = _json({"key": key, "route_key": route_key, "line_key": line_key,
                     "live": {"x": round(x, 2), "y": round(y, 2), "hdg": live["hdg"]},
                     "stands": [[name] + _xy(p) for name, p in here], "current": s["current"].upper(),
                     "weather": list(s["weather"]), "imperial": s["imperial"], "zoom": s["zoom"], "font": s["font"],
                     "opacity": s["opacity"]})
        if have != str(key):
            out = out[:-1] + ',"ground":' + ground_json + "}"
        if have_route != str(route_key) or have != str(key):
            out = out[:-1] + ',"route":' + route_json + "}"
        return out

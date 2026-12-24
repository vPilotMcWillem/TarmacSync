# -*- coding: utf-8 -*-
"""The taxi bar without TarmacPilot: Gate -> VIA -> HP -> RWY (taxi out) or RWY -> exit -> VIA -> stand (taxi in), from
what the pilot chose in the TarmacSync settings and the real airport data (aptdata).

It makes the same dict TarmacPilot's taxiexport writes (kind, start, end, segments, total_m, progress_m, t), plus
"here" (the taxiway the aircraft is on now, from the apt.dat centre lines) and "times".

Without TarmacPilot there is no planned route, so:
  - the taxiways get equal widths on the bar (their real lengths are not known);
  - progress is the straight distance to the end point (the holding point, else the runway threshold, or the stand),
    kept inside the taxiway the aircraft is on when that taxiway is one of the VIA steps.
Pure logic, no X-Plane calls."""
import math
import time
from typing import NamedTuple

from . import aptdata

NEAR_FIELD_M = 6000.0       # "at the airport": this close to its runways
HP_REACHED_M = 30.0         # taxi out ends this close to the holding point (or threshold)
ARR_MAX_KT = 40.0           # taxi in starts after the landing below this speed
STAND_REACHED_M = 20.0      # taxi in ends standing still this close to the stand
FLYING_KT = 40.0            # off the ground and this fast: we have flown
TAXI_KT = 11.0              # the usual taxi speed for the time to go (as TarmacPilot's wayfinder)
RUNWAY_WIDTH_M = 45.0       # an airport read before the width was kept
ON_RUNWAY_M = 5.0           # this far beside the edge still counts as on the runway
END_MARGIN_M = 30.0         # ... and this far beyond its ends
LINE_UP_DEG = 30.0          # lined up: the nose this close to the runway direction
HOLD_IN_M = 10.0            # past the holding point: this much closer to the centre line than where one waits
HOLD_OUT_M = 5.0            # back behind it: this much further
NO_HOLD_M = 50.0            # no holding point known: off the runway this far beside its edge


def fmt_clock(seconds, hours=False):
    """m:ss (chrono, time to go) or hh:mm (a time of day) - as the TarmacPilot wayfinder writes them."""
    seconds = max(0, int(round(seconds or 0)))
    if hours:
        return "%02d:%02d" % ((seconds // 3600) % 24, (seconds // 60) % 60)
    return "%d:%02d" % (seconds // 60, seconds % 60)


def time_to_go_s(left_m, gs_kt):
    """Seconds to the end: the speed now when it is a taxi speed, else the usual taxi speed (as the wayfinder)."""
    v = gs_kt if 6.0 <= gs_kt <= 30.0 else TAXI_KT
    return max(0.0, left_m) / max(v * 0.514444, 0.5)


class Clock:
    """Chrono since the aircraft moved off on this route, time to go and arrival time (X-Plane local time)."""

    def __init__(self):
        self.key, self.start = None, None

    def times(self, key, left_m, gs_kt, local_s, now=None):
        now = time.monotonic() if now is None else now
        if key != self.key:
            self.key, self.start = key, None
        if self.start is None and gs_kt > 1.0:
            self.start = now
        ttg = time_to_go_s(left_m, gs_kt)
        out = {"chrono": fmt_clock(now - self.start if self.start else 0.0), "ttg": fmt_clock(ttg), "eta": ""}
        if local_s is not None:
            out["eta"] = fmt_clock(local_s + ttg, hours=True)
        return out


def _segments(names, total):
    names = [n for n in names if n]
    out, seen = [], None
    for n in names:
        if n != seen:
            out.append(n)
        seen = n
    if not out:
        return []
    w = total / len(out)
    return [{"name": n, "from_m": round(i * w, 1), "to_m": round((i + 1) * w, 1)} for i, n in enumerate(out)]


class Runway(NamedTuple):
    """The departure runway: its threshold, the other end (lat, lon) and half its width in metres."""
    thr: tuple[float, float]
    other: tuple[float, float]
    half_m: float

    def off_along(self, lat: float, lon: float) -> tuple[float, float]:
        """(metres beside the centre line, metres along it from the threshold)."""
        return aptdata._off_axis(self.thr, self.other, (lat, lon))

    @property
    def length_m(self) -> float:
        return math.hypot(*aptdata._m(self.thr[0], self.thr, self.other))

    @property
    def heading(self) -> float:
        east, north = aptdata._m(self.thr[0], self.thr, self.other)
        return math.degrees(math.atan2(east, north)) % 360.0


def departure_runway(apt: dict | None, name: str) -> Runway | None:
    """The runway `name` of an aptdata airport; its other end is the reciprocal name (24 - 06, 18L - 36R)."""
    digits = name.rstrip("LRC")
    if not apt or not digits.isdigit():
        return None
    side = {"L": "R", "R": "L"}.get(name[len(digits):], name[len(digits):])
    far = (int(digits) + 17) % 36 + 1
    ends = {r["name"]: r for r in apt.get("runways") or ()}
    this = ends.get(name)
    other = ends.get("%02d%s" % (far, side)) or ends.get("%d%s" % (far, side))
    if not this or not other:
        return None
    return Runway((this["lat"], this["lon"]), (other["lat"], other["lon"]), this.get("width", RUNWAY_WIDTH_M) / 2.0)


def lined_up(was: bool, live: dict, flown: bool, runway: Runway | None, hold_m: float | None, hold_reached: bool) -> bool:
    """Past the holding point of the departure runway, on the ground before the take-off: the flight bar's turn.

    was: the answer of the last time (kept while off the ground, and until the holding point is behind again);
    flown: we have been in the air; hold_m: metres from the holding point to the centre line, None when not known;
    hold_reached: our own route has reached its holding point.
    Without that, only standing on the runway and pointing along it counts: crossing it does not."""
    if not live.get("on_ground"):
        return was
    if flown and not (was and float(live.get("gs_kt") or 0.0) > FLYING_KT):     # a bounce in the take-off run
        return False
    if runway is None:
        return False
    off, along = runway.off_along(live["lat"], live["lon"])
    edge = runway.half_m + ON_RUNWAY_M
    hold = max(edge, hold_m if hold_m is not None else runway.half_m + NO_HOLD_M)
    if was:
        return off <= hold + HOLD_OUT_M
    between = -END_MARGIN_M <= along <= runway.length_m + END_MARGIN_M
    turn = abs((float(live.get("hdg") or 0.0) - runway.heading + 180.0) % 360.0 - 180.0)
    if between and off <= edge and turn <= LINE_UP_DEG:
        return True
    if not hold_reached:
        return False
    near = -200.0 <= along <= runway.length_m + 200.0
    return near and (off <= edge and between or hold_m is not None and off <= hold_m - HOLD_IN_M)


def via_list(text):
    """'A, B  c' -> ['A', 'B', 'C']"""
    return [w for w in str(text or "").replace(",", " ").upper().split() if w]


class Standalone:
    """State of the stand-alone taxi bar.  update() once a second; it returns the taxi dict or None."""

    def __init__(self):
        self.mode = None            # None, "departure", "arrival"
        self.key = None             # what the active bar belongs to
        self.done = set()           # keys of bars that ended (not shown again for the same choice)
        self.total = 0.0
        self.airborne_seen = False

    def reset(self):
        self.mode, self.key, self.total = None, None, 0.0

    def update(self, live, sel, dep_apt, arr_apt):
        """live: {lat, lon, gs_kt, on_ground}; sel: the settings choice {"dep": {...}, "arr": {...}};
        dep_apt / arr_apt: aptdata airports (or None).  -> taxi dict or None."""
        if not live:
            return None
        if not live.get("on_ground"):
            if float(live.get("gs_kt") or 0.0) > FLYING_KT:     # not while the aircraft settles on its wheels
                self.airborne_seen = True
            if self.mode == "departure":
                self.done.add(self.key)
            self.reset()
            return None
        lat, lon, gs = live["lat"], live["lon"], float(live.get("gs_kt") or 0.0)
        dep = aptdata.saved_choice(dep_apt, (sel or {}).get("dep"), "departure")
        arr = aptdata.saved_choice(arr_apt, (sel or {}).get("arr"), "arrival")
        if self.mode is None:
            self._maybe_start(lat, lon, gs, dep, arr, dep_apt, arr_apt)
        if self.mode is None:
            return None
        apt = dep_apt if self.mode == "departure" else arr_apt
        side = dep if self.mode == "departure" else arr
        target = self._target(self.mode, side, apt)
        if target is None:
            self.reset()
            return None
        dist = aptdata.distance_m(lat, lon, target[0], target[1])
        if (self.mode == "departure" and dist <= HP_REACHED_M) or \
                (self.mode == "arrival" and dist <= STAND_REACHED_M and gs < 1.0):
            self.done.add(self.key)
            self.reset()
            return None
        self.total = max(self.total, dist, 1.0)
        return self._model(self.mode, side, apt, lat, lon, dist)

    # -- when a bar starts
    def _maybe_start(self, lat, lon, gs, dep, arr, dep_apt, arr_apt):
        if self.airborne_seen and arr_apt and arr.get("stand") and gs < ARR_MAX_KT and self._at(arr_apt, lat, lon):
            key = ("arrival", arr_apt.get("icao"), arr.get("stand"))
            if key not in self.done and self._target("arrival", arr, arr_apt):
                self.mode, self.key = "arrival", key
                return
        if dep_apt and (dep.get("hp") or dep.get("rwy")) and self._at(dep_apt, lat, lon):
            key = ("departure", dep_apt.get("icao"), dep.get("gate"), dep.get("rwy"), dep.get("hp"))
            if key not in self.done and self._target("departure", dep, dep_apt):
                self.mode, self.key = "departure", key

    @staticmethod
    def _at(apt, lat, lon):
        c = aptdata.centre(apt)
        return c is not None and aptdata.distance_m(lat, lon, c[0], c[1]) <= NEAR_FIELD_M

    @staticmethod
    def _target(mode, side, apt):
        """(lat, lon) where this taxi ends: the holding point, else the runway threshold; or the stand."""
        if not apt:
            return None
        if mode == "arrival":
            s = aptdata.item(apt.get("stands"), side.get("stand"))
            return (s["lat"], s["lon"]) if s else None
        hp = aptdata.item((apt.get("holds") or {}).get(side.get("rwy") or "", ()), side.get("hp"))
        if hp:
            return (hp["lat"], hp["lon"])
        r = aptdata.item(apt.get("runways"), side.get("rwy"))
        return (r["lat"], r["lon"]) if r else None

    # -- the dict the bars draw
    def _model(self, mode, side, apt, lat, lon, dist):
        total = self.total
        here = aptdata.nearest_taxiway(apt, lat, lon)
        if mode == "departure":
            names = via_list(side.get("via")) + ([side["hp"]] if side.get("hp") else [])
            start = {"label": side.get("gate") or "", "sub": "STAND" if side.get("gate") else "START"}
            end = {"label": ("RWY " + (side.get("rwy") or "")).strip(), "sub": ("HOLD " + side["hp"]) if side.get("hp") else ""}
        else:
            names = ([side["exit"]] if side.get("exit") else []) + via_list(side.get("via"))
            start = {"label": ("RWY " + (side.get("rwy") or "")).strip(), "sub": ("EXIT " + side["exit"]) if side.get("exit") else ""}
            end = {"label": side.get("stand") or "", "sub": "STAND"}
        segs = _segments(names, total)
        prog = max(0.0, min(total, total - dist))
        cur = next((g for g in segs if g["name"] == here), None)
        if cur:                                     # the bar follows the taxiway the aircraft is really on
            prog = max(cur["from_m"], min(cur["to_m"] - 0.1, prog))
        return {"version": 1, "t": time.time(), "icao": apt.get("icao", ""), "kind": mode, "start": start, "end": end,
                "total_m": round(total, 1), "progress_m": round(prog, 1), "segments": segs, "here": here,
                "source": "tarmacsync"}

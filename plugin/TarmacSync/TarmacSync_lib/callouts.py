# -*- coding: utf-8 -*-
"""The spoken call-outs of TarmacSync: only what matters now, each said once per flight, also when the plugins are
reloaded.  The route is TarmacSync's to tell, also with TarmacPilot there, which says what concerns the driving."""
from __future__ import annotations

import json
import os

from . import collin

HOLD_CALL_M = 80.0                  # 'Holding point ... ahead' this far before a holding point of the route
END_HOLD_M = 100.0                  # a holding point this close before the end of a departure route is its last one
ARRIVAL_CALL_NM = 80.0              # the arrival stand and runway are told this close to the destination, in the air
LETTERS = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", (
    "Alpha Bravo Charlie Delta Echo Foxtrot Golf Hotel India Juliett Kilo Lima Mike November Oscar Papa Quebec Romeo "
    "Sierra Tango Uniform Victor Whiskey X-ray Yankee Zulu").split()))
DIGITS = "zero one two three four five six seven eight nine".split()
SIDES = {"L": "left", "R": "right", "C": "center"}


def spell(name) -> str:
    """S7 -> 'Sierra seven'."""
    return " ".join(LETTERS.get(c) or DIGITS[int(c)] for c in str(name).upper() if c in LETTERS or c in "0123456789")


def runway(name) -> str:
    """26L -> 'two six left'."""
    name = str(name).upper()
    side = SIDES.get(name[-1:], "")
    return (spell(name[:-1]) + " " + side) if side else spell(name)


def _stand(name):
    """"Stand 1B" and "1B" are both said as 'one Bravo'."""
    name = str(name)
    return spell(name[6:] if name.lower().startswith("stand ") else name)


def wanted(taxi, arrival, flying, togo_nm):
    """What is worth saying at this moment: a list of (name to remember it by, the words)."""
    if flying:
        stand, rwy = arrival.get("stand"), arrival.get("rwy")
        if togo_nm is None or togo_nm > ARRIVAL_CALL_NM:
            return []
        out, r, s = [], "arrival runway %s" % rwy, "arrival stand %s" % stand
        if rwy and stand:                           # "a+b": only when neither was told yet
            out.append((r + "+" + s, "Arrival runway %s, stand %s" % (runway(rwy), _stand(stand))))
        if rwy:
            out.append((r, "Arrival runway " + runway(rwy)))
        if stand:
            out.append((s, ("Arrival stand %s" if rwy else "Arrival, stand %s") % _stand(stand)))
        return out
    if not taxi or taxi.get("bare") or not taxi.get("segments"):
        return []
    departure = taxi.get("kind") == "departure"
    end = taxi.get("end") or {}
    rwy = str(end.get("label") or "").removeprefix("RWY ").strip() if departure else ""
    out = [("route " + rwy, "Taxi route ready, runway " + runway(rwy))] if rwy else []
    if taxi.get("kind") == "arrival" and end.get("sub") == "STAND" and end.get("label"):     # after landing
        out.append(("route stand %s" % end["label"], "Taxi route ready, stand " + _stand(end["label"])))
    prog, total = float(taxi.get("progress_m") or 0.0), float(taxi.get("total_m") or 0.0)
    if prog <= 0.0:
        return out
    hard = list(taxi.get("hard") or ())             # our own route's holding points before a runway, metres along it
    final = bool(rwy and hard and total - hard[-1] <= END_HOLD_M)
    sub = str(end.get("sub") or "")
    hold = sub[5:].strip() if sub.startswith("HOLD ") else ""
    if rwy:                                         # the departure's own: at the holding point, else the route's end
        left = (hard[-1] if final else total) - prog
        if 0.0 <= left <= HOLD_CALL_M:
            out.append(("hold %s %s" % (rwy, hold), _holding(hold)))
    if taxi.get("turns") is not None:               # on the route: those before a runway we cross
        pieces, places = _names(taxi["segments"]), taxi.get("hard_map") or ()
        for i, at in enumerate(hard[:-1] if final else hard):
            if 0.0 <= at - prog <= HOLD_CALL_M:
                name = next((n for start, n in reversed(pieces) if start <= at), "")
                place = "%.4f %.4f" % tuple(places[i][:2]) if i < len(places) else "%d" % at
                out.append(("hold at " + place, _holding(name)))
    return out


def _holding(name):
    return "Holding point %s ahead" % spell(name) if spell(name) else "Holding point ahead"



TURN_CALL_M = 80.0                  # a turn is told this close before it
TAXIWAY_QUIET_S = 12.0              # no taxiway name this soon after the last name or route call
GAP_S = 1.5                         # and no guidance this soon after any call-out


CROSSING_M = 60.0                   # as on the taxi bar: a piece this short between two of one name is only crossed


def _names(segments):
    """[(from_metres, name)] of the taxiways of the route, without those that are only crossed (A3, 20 m of A, A3)."""
    short = lambda s: str(s.get("name") or "").split(" (")[0].strip()
    out = []
    for i, s in enumerate(segments):
        crossed = (0 < i < len(segments) - 1 and s.get("to_m", 1e9) - s["from_m"] <= CROSSING_M
                   and short(segments[i - 1]) == short(segments[i + 1]) != "")
        out.append((s["from_m"], short(segments[i - 1]) if crossed else short(s)))
    return out


def guidance(taxi, gs_kt, now, new, last):
    """The words of the route guidance now: the taxiway we are on and the turn ahead, from our own route.  `new(name)`: not
    yet told on this flight (and now it is); `last`: {"name": when, "any": when} of what was said.  What is held back is
    not said later.  Nothing when standing or off the route (the route has no "turns" then)."""
    if not taxi or taxi.get("turns") is None or gs_kt < 1.0:
        return []
    prog, out = float(taxi.get("progress_m") or 0.0), []
    pieces = _names(taxi.get("segments") or ())
    at_m = lambda m: next((name for start, name in reversed(pieces) if start <= m), "")
    name = at_m(prog + 0.5)
    if name and new("taxiway " + name) and now - last.get("name", -999.0) >= TAXIWAY_QUIET_S \
            and now - last.get("any", -999.0) >= GAP_S:
        out.append("Taxiway " + spell(name))
        last["name"] = last["any"] = now
    at, angle, where = next((t for t in taxi["turns"] if t[0] > prog), (None, 0, ""))
    if at is None or at - prog >= TURN_CALL_M or now - last.get("any", -999.0) < GAP_S or not new("turn " + where):
        return out                                  # too soon after another call: asked again while still ahead
    onto = at_m(at + 3.0)
    if abs(angle) > 150.0:
        out.append("Turn around ahead")
    else:
        out.append("Turn %s ahead%s" % ("left" if angle < 0 else "right", ", taxiway " + spell(onto) if onto else ""))
        if onto:
            new("taxiway " + onto)                  # named with the turn: not named again
    last["any"] = now
    return out


class Once:
    """Remembers what was said on this flight, in a small file, so that a reload of the plugins says nothing twice."""

    def __init__(self, path):
        self.path, self.flight, self.said = path, None, []

    def new(self, flight, name) -> bool:
        flight = "%d %s" % (os.getpid(), flight)    # another start of X-Plane is another flight
        if flight != self.flight:
            self.flight, self.said = flight, []
            try:
                with open(self.path, encoding="utf-8") as f:
                    kept = json.load(f)
                if kept["flight"] == flight:
                    self.said = [str(x) for x in kept["said"]]
            except (OSError, ValueError, KeyError, TypeError):
                pass
        parts = name.split("+")
        if any(part in self.said for part in parts):
            return False
        self.said += parts
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump({"flight": flight, "said": self.said}, f)
        except OSError:
            pass                                    # then only remembered until the next reload
        return True


class Voice(collin.Collin):
    """The package's own voice (collin.py): say() only queues, tick() from the flight loop plays."""

# -*- coding: utf-8 -*-
"""Metric or imperial: how TarmacSync writes what it shows.  The data stays in metres, hPa and degrees C; only the text
changes.  Wind is knots in both.  No X-Plane calls."""
import re

FEET, MILE_FT, INHG_HPA = 3.280839895, 5280.0, 33.8638866667
NAMES = ("metric", "imperial")
_system = ["metric"]


def use(name):
    _system[0] = name if name in NAMES else "metric"
    return _system[0]


def imperial():
    return _system[0] == "imperial"


def long_unit():
    return "mi" if imperial() else "km"


def distance(m, step=10, down=False):
    """'430 m' / '1.2 km', or '1410 ft' / '1.5 mi'; step: the small unit is rounded to this (down=True: never up)."""
    value, small, per = (m * FEET, "ft", MILE_FT) if imperial() else (m, "m", 1000.0)
    if value >= per:
        return "%.1f %s" % (value / per, long_unit())
    return "%d %s" % (int(value // step * step) if down else round(value / step) * step, small)


def runway_left(m):
    """The runway left from a holding point: metres / feet rounded down, feet from a mile on as miles."""
    if imperial():
        return distance(m, down=True)
    return "%d m" % (int(m) // 10 * 10)


def extra(text):
    """The extra distance of a taxiway choice as TarmacPilot's taxichoice writes it ('+170 m', '-1.2 km', 'same length')."""
    hit = re.match(r"^([+-])(\d+(?:\.\d+)?) (m|km)$", str(text or ""))
    if not imperial() or not hit:
        return text
    return hit.group(1) + distance(float(hit.group(2)) * (1000.0 if hit.group(3) == "km" else 1.0))


def temperature(c):
    return str(int((c * 9.0 / 5.0 + 32.0) // 1 + (1 if (c * 9.0 / 5.0 + 32.0) % 1 >= 0.5 else 0))) if imperial() else str(c)


def pressure(value, unit):
    """value in hPa (unit "Q") or hundredths of inHg ("A").  hPa is a whole number rounded down, as QNH is."""
    if imperial():
        return "%.2f" % (value / 100.0 if unit == "A" else value / INHG_HPA)
    return str(int(value / 100.0 * INHG_HPA) if unit == "A" else value)

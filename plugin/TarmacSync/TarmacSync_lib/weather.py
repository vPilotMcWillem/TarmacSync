# -*- coding: utf-8 -*-
"""Wind, temperature and QNH of an airport from its real METAR, for the foot of the map.  Only what the report says: a group
that is missing or unreadable is left out, of several reports the newest counts, however old.  No X-Plane calls, no network."""
import datetime
import glob
import os
import re

from . import units

MAX_AGE_S = 2 * 3600.0
KNOTS = {"KT": 1.0, "MPS": 1.943844, "KMH": 0.539957}
WIND = re.compile(r"^(\d{3}|VRB|///)(\d{2,3}|//)(?:G(\d{2,3}))?(KT|MPS|KMH)$")
TEMP = re.compile(r"^(M?\d{2})/(M?\d{2}|//)?$")
FILES = os.path.join("Output", "real weather")
NEWEST_FILES = 4                # an airport can be late: these are all read, older files only while none has it


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


def when(metar, now=None):
    """The moment of the report's own time (ddhhmmZ), the last one that is not ahead of now; None without one."""
    hit = re.search(r"\b(\d{2})(\d{2})(\d{2})Z\b", metar or "")
    if not hit:
        return None
    now = now or _now()
    day, hour, minute = (int(v) for v in hit.groups())
    for back in (0, 1, 2):                          # this month, else an earlier one (just after the first)
        year, month = divmod(now.year * 12 + now.month - 1 - back, 12)
        month += 1
        try:
            then = datetime.datetime(year, month, day, hour, minute, tzinfo=datetime.timezone.utc)
        except ValueError:
            continue
        if (now - then).total_seconds() >= -600.0:  # a report stamped a few minutes ahead is of now
            return then
    return None


def fresh(metar, now=None):
    """True when the report's own time is at most two hours old."""
    now = now or _now()
    then = when(metar, now)
    return then is not None and (now - then).total_seconds() <= MAX_AGE_S


def newest(reports, now=None):
    """The report with the latest time of its own (the first of equal ones), or ""."""
    now = now or _now()
    timed = [(when(r, now), r) for r in reports if isinstance(r, str)]
    return max((t for t in timed if t[0]), key=lambda t: t[0], default=(None, ""))[1]


def parse(metar):
    """The items that the report has: {"wind": "230/15", "temp": 10 (C), "qnh": (1015, "Q") or (3026, "A")}."""
    out = {}
    for word in str(metar or "").split():
        word = word.rstrip("=")
        if word in ("RMK", "TEMPO", "BECMG"):
            break
        wind, temp = WIND.match(word), TEMP.match(word)
        if wind and "wind" not in out:
            direction, speed, gust, unit = wind.groups()
            if direction == "///" or speed == "//":
                continue
            knots = lambda v: int(int(v) * KNOTS[unit] + 0.5)
            if direction == "000" and not knots(speed) and not gust:
                out["wind"] = "CALM"
            else:
                out["wind"] = "%s/%d%s" % (direction, knots(speed), "G%d" % knots(gust) if gust else "")
        elif temp and "temp" not in out:
            text = temp.group(1)
            out["temp"] = -int(text[1:]) if text.startswith("M") else int(text)
        elif re.match(r"^[QA]\d{4}$", word) and "qnh" not in out:
            out["qnh"] = (int(word[1:]), word[0])
    return out


def texts(items):
    """The line for the foot of the map, longest first: with all words, then fewer words, then fewer values."""
    items = items or {}
    wind = "WIND " + items["wind"] if "wind" in items else None
    temp = units.temperature(items["temp"]) if "temp" in items else None
    qnh = units.pressure(*items["qnh"]) if "qnh" in items else None
    out = []
    for parts in ((qnh and "QNH " + qnh, temp and "TEMP " + temp, wind), (qnh, temp, wind), (qnh, wind), (wind,)):
        line = "  ".join(p for p in parts if p)
        if line and line not in out:
            out.append(line)
    return tuple(out)


def from_files(root, icao, now=None):
    """The last known report of this airport in X-Plane's own real-weather files, or ""."""
    head = re.compile(r"^(?:METAR |SPECI )?%s \d{6}Z .*$" % re.escape(icao or "-"), re.M)
    files = sorted(glob.glob(os.path.join(glob.escape(root), FILES, "metar-*.txt")), reverse=True)
    found = []
    for number, path in enumerate(files):
        if found and number >= NEWEST_FILES:
            break
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        if "%s " % icao in text:
            found += [line.strip() for line in head.findall(text)]
    return newest(found, now)

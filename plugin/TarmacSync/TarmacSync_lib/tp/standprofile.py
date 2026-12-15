# -*- coding: utf-8 -*-
"""Optional "GSI stand profiles" (JSON, one per airport): which airline / aircraft size a scenery's stands are meant for.
Pure python (no xp).  The profile only RANKS or FILTERS the stands TarmacPilot / TarmacSync propose; it never changes
scenery or apt.dat, and the stand the pilot or the flight plan names always goes before it.  The files are untrusted:
everything is parsed defensively, unknown fields are ignored, a bad file is simply no profile.

Folder: <plugin folder>/stand_profiles/<ICAO>.json (any *.json whose airport.icao matches is accepted too)."""
import json
import os
import re

_NAME_JUNK = re.compile(r"^(GATE|STAND|STAND NO\.?|PARKING|RAMP|POS(ITION)?)\s+", re.I)
_CACHE = {}
MAX_BYTES = 8 * 1024 * 1024
ORDER = {"Regional": 0, "Narrowbody": 1, "Widebody": 2}
SIZE_OF = {"props": "Regional", "turboprops": "Regional", "jets": "Narrowbody", "heavy": "Widebody"}
NO_STAND = ("Excluded", "Maintenance")


HEAVY = frozenset("A306 A30B A310 A332 A333 A338 A339 A342 A343 A345 A346 A359 A35K A388 B741 B742 B743 B744 B748 B74D B74R B74S "
                  "B762 B763 B764 B772 B773 B77L B77W B778 B779 B788 B789 B78X MD11 DC10 IL96 A124 AN22 C5M".split())
PROP = frozenset("AT43 AT44 AT45 AT46 AT72 AT73 AT75 AT76 DH8A DH8B DH8C DH8D SF34 SB20 E120 JS31 JS32 JS41 D328 F50 F27 "
                 "B190 BE20 BE99 C208 PC12 DHC6 SW4 L410".split())


def size_from_type(ac_type):
    """'heavy' / 'turboprops' / 'jets' from an ICAO type code, for a caller that has only the plan (a rough list, widebodies
    and turboprops by name, anything else is a narrowbody jet)."""
    t = str(ac_type or "").strip().upper()
    return "heavy" if t in HEAVY else "turboprops" if t in PROP else "jets"


def default_folder():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "stand_profiles")


def norm(text):
    """A stand name the way apt.dat and the profile write it: 'Gate D 7' == 'D7' == 'd-7'."""
    t = _NAME_JUNK.sub("", str(text or "").strip())
    return re.sub(r"[\s\-_]+", "", t).upper()


def _codes(v):
    return frozenset(str(x).strip().upper() for x in v if isinstance(x, (str, int)) and str(x).strip()) if isinstance(v, list) else frozenset()


def _rule(stand):
    ident = stand.get("identity") if isinstance(stand.get("identity"), dict) else {}
    key = norm(ident.get("designator"))
    if not key:
        return None, None
    usage = stand.get("usage") if isinstance(stand.get("usage"), dict) else {}
    sizes = frozenset(s for s in (stand.get("sizeCategories") or ()) if s in ORDER) if isinstance(stand.get("sizeCategories"), list) else frozenset()
    return key, {"usage": str(usage.get("primary") or ""), "airlines": _codes(stand.get("airlines")),
                 "only": bool(stand.get("onlyListedAirlines")), "blocked": _codes(stand.get("blockedAirlines")),
                 "sizes": sizes, "types": _codes(stand.get("aircraftTypes")), "btypes": _codes(stand.get("blockedAircraftTypes"))}


def _read(path, icao):
    try:
        if os.path.getsize(path) > MAX_BYTES:
            return None
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
            data = json.load(f)
        if not isinstance(data, dict) or not isinstance(data.get("stands"), list):
            return None
        apt = data.get("airport") if isinstance(data.get("airport"), dict) else {}
        if str(apt.get("icao") or "").strip().upper() != icao:
            return None
        out = {}
        for s in data["stands"]:
            if isinstance(s, dict):
                key, rule = _rule(s)
                if key:
                    out[key] = rule
        return out or None
    except Exception:                               # noqa
        return None


def load_profile(folder, icao):
    """-> {normalised designator: rules} for the airport, or {} (no profile).  folder: a path or a list of paths.
    Read once per airport and cached (call it from the plan / list build, never from a draw callback)."""
    icao = str(icao or "").strip().upper()
    folders = [folder] if isinstance(folder, str) else [f for f in (folder or ()) if isinstance(f, str)]
    key = (tuple(folders), icao)
    if key in _CACHE:
        return _CACHE[key]
    found = {}
    if icao:
        for fol in folders:
            try:
                names = sorted(os.listdir(fol), key=lambda n: (n.upper() != icao + ".JSON", n.lower()))
            except Exception:                       # noqa
                continue
            for n in names:
                if n.lower().endswith(".json"):
                    found = _read(os.path.join(fol, n), icao)
                    if found:
                        break
            if found:
                break
    _CACHE[key] = found or {}
    return _CACHE[key]


def clear_cache():
    _CACHE.clear()


def score(rules, airline, size_class, ac_type=None, is_cargo=False):
    """None = not allowed here; otherwise a number, higher = better suited.  rules None (stand not in the profile) = 0."""
    if not rules:
        return 0.0
    airline = str(airline or "").strip().upper()
    ac_type = str(ac_type or "").strip().upper()
    use = rules["usage"]
    if use in NO_STAND or (use == "Cargo" and not is_cargo):
        return None
    if use == "GeneralAviation" and (airline or size_class not in ("props", "turboprops")):
        return None
    if airline and airline in rules["blocked"]:
        return None
    if ac_type and ac_type in rules["btypes"]:
        return None
    if rules["only"] and airline not in rules["airlines"]:
        return None
    if rules["types"] and ac_type and ac_type not in rules["types"]:
        return None
    pts = 0.0
    if airline and airline in rules["airlines"]:
        pts += 100.0
    if ac_type and ac_type in rules["types"]:
        pts += 20.0
    need = ORDER.get(SIZE_OF.get(size_class, "Narrowbody"), 1)
    if rules["sizes"]:
        have = [ORDER[s] for s in rules["sizes"]]
        if max(have) < need:
            return None                             # too small for this aircraft
        pts += 10.0 if need in have else 3.0
    return pts


def allowed(rules, airline, size_class, ac_type=None, is_cargo=False):
    return score(rules, airline, size_class, ac_type, is_cargo) is not None


def reason(rules, airline, size_class):
    """Short text for the log: 'KLM stand, Narrowbody'."""
    if not rules:
        return "not in the profile"
    bits = []
    if airline and str(airline).upper() in rules["airlines"]:
        bits.append("%s stand" % str(airline).upper())
    bits.append(SIZE_OF.get(size_class, "Narrowbody"))
    return ", ".join(bits)


def rank(profile, names, airline, size_class, ac_type=None, is_cargo=False):
    """names (apt.dat stand names) -> [(name, score)] of the allowed ones, best first, input order kept for equal scores."""
    out = []
    for i, n in enumerate(names):
        s = score(profile.get(norm(n)), airline, size_class, ac_type, is_cargo)
        if s is not None:
            out.append((-s, i, n, s))
    out.sort(key=lambda t: t[:2])
    return [(n, s) for _a, _b, n, s in out]

# -*- coding: utf-8 -*-
import os, re, time
from typing import TYPE_CHECKING
if TYPE_CHECKING:                   # type checkers read XPPython3's xp.pyi
    import xp
else:
    try:
        import xp
    except ImportError:
        xp = None
from .common import _norm_text, _stand_suffixes

def similar_stands(wanted, stands, most=4):
    """Stands that share the number of the wanted one: SimBrief 'PBY4' -> '4C', '4L', '4R'."""
    number = re.findall(r"\d+", str(wanted or ""))
    if not number:
        return []
    n = int(number[-1])
    hits = [s for s in stands if [int(x) for x in re.findall(r"\d+", s)][-1:] == [n]]
    return sorted(hits)[:most]


def read_ofp_weights(folder, icao):
    """Planned weights (kg) of the load sheet in the newest SimBrief OFP that starts or ends at icao.
    -> {"planned_kg": ramp weight at the origin / landing weight at the destination, "which": 'ramp' | 'landing'} or None."""
    try:
        files = [os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(".xml")]
        files.sort(key=os.path.getmtime, reverse=True)
        for path in files[:8]:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                x = f.read()

            def block(tag):
                m = re.search(r"<%s>(.*?)</%s>" % (tag, tag), x, re.S)
                return m.group(1) if m else ""

            def code(tag):
                m = re.search(r"<icao_code>\s*([A-Za-z0-9]+)\s*</icao_code>", block(tag))
                return m.group(1).upper() if m else None

            if icao == code("origin"):
                tag, which = "est_ramp", "ramp"
            elif icao == code("destination"):
                tag, which = "est_ldw", "landing"
            else:
                continue
            m = re.search(r"<%s>\s*([0-9]+(?:\.[0-9]+)?)\s*</%s>" % (tag, tag), block("weights"))
            if not m:
                return None
            units = re.search(r"<units>\s*([A-Za-z]+)\s*</units>", block("params") or x)
            factor = 0.45359237 if units and units.group(1).lower().startswith("lb") else 1.0
            kg = float(m.group(1)) * factor
            return {"planned_kg": kg, "which": which} if 300.0 <= kg <= 700000.0 else None
    except Exception:                               # noqa
        return None
    return None


def read_ofp(folder, icao):
    """The newest SimBrief OFP (xml) in the folder that starts or ends at icao.
    -> {"arr_stand": 'A31' or None (ARRIVAL_STAND=<stand>; in the dispatch remarks), "dep_rwy": '09' or None
        (planned runway at the origin), "arr_rwy": '27' or None (planned runway at the destination)}"""
    res = {"arr_stand": None, "dep_rwy": None, "arr_rwy": None, "dep_gate": None}
    try:
        # V3.4.17: the NEWEST SimBrief OFP, whatever its name (SimBrief
        # "XXXXYYYY_XML_<t>.xml", Zibo "b738x.xml", ...). Non-OFP xml is skipped.
        files = [os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(".xml")]
        files.sort(key=os.path.getmtime, reverse=True)
        for path in files[:8]:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                x = f.read()
            if "<origin>" not in x or "<destination>" not in x:
                continue
            org = re.search(r"<origin>(.*?)</origin>", x, re.S)
            dst = re.search(r"<destination>(.*?)</destination>", x, re.S)

            def code(b):
                m = re.search(r"<icao_code>\s*([A-Za-z0-9]+)\s*</icao_code>", b.group(1)) if b else None
                return m.group(1).upper() if m else None

            if code(dst) == icao and not res["arr_rwy"]:
                m = re.search(r"<plan_rwy>\s*([0-9]{2}[LRC]?)\s*</plan_rwy>", dst.group(1))
                if m:
                    res["arr_rwy"] = m.group(1)
            if code(dst) == icao and not res["arr_stand"]:
                m = re.search(r"ARRIVAL_STAND\s*=\s*([A-Za-z0-9_\- ]+?)\s*(?:;|<|&lt;|\r|\n|$)", x)      # ends at ; or at the end of the remark / line
                if m:
                    res["arr_stand"] = m.group(1).strip()
            if code(org) == icao and not res["dep_gate"]:        # remarks "DEPGATE: B20": the gate at this field
                m = re.search(r"DEPGATE:\s*([A-Za-z0-9]+)(?=\s|;|<|&)", x)
                if m:
                    res["dep_gate"] = m.group(1)
            if code(org) == icao and not res["dep_rwy"]:
                m = re.search(r"<plan_rwy>\s*([0-9]{2}[LRC]?)\s*</plan_rwy>", org.group(1))
                if m:
                    res["dep_rwy"] = m.group(1)
            if res["arr_stand"] or res["dep_rwy"] or res["arr_rwy"] or res["dep_gate"]:
                break                               # the newest OFP that concerns this airport is the one
    except Exception:                               # noqa
        pass
    return res


def newest_ofp_mtime(folder):
    """mtime of the newest .xml in the FMS plans folder (0 if none) - cheap change detector."""
    try:
        return max((os.path.getmtime(os.path.join(folder, f)) for f in os.listdir(folder)
                    if f.lower().endswith(".xml")), default=0.0)
    except Exception:                               # noqa
        return 0.0


def resolve_stand(net, text):
    """Resolve a full or unambiguous short stand name from the airport apt.dat.

    Full names always win. Never silently pick a stand when a short label is
    ambiguous (for example both 'Ramp 7A' and 'Gate 7A' exist).
    """
    want = _norm_text(text)
    if not want:
        return None
    exact = [name for name in net.stands if _norm_text(name) == want]
    if len(exact) == 1:
        return exact[0]
    if exact:
        return None
    candidates = [name for name in net.stands
                  if any(_norm_text(suffix) == want for suffix in _stand_suffixes(name))]
    return candidates[0] if len(candidates) == 1 else None


def resolve_runway(router, text):
    """The runway end that was typed ('9', '09', '18r' ...) or None."""
    want = _norm_text(text)
    if not want:
        return None
    ends = router.runway_ends()
    if want in ends:
        return want
    if want[0].isdigit() and (len(want) == 1 or not want[1].isdigit()):
        want = "0" + want                           # '9' = '09', '9R' = '09R'
    return want if want in ends else None




# ------------------------------------------------------------------ V3.4.17 SimBrief dispatch integration
SIMBRIEF_API = "https://www.simbrief.com/api/xml.fetcher.php?%s=%s"
SIMBRIEF_FILE = "TarmacPilot_simbrief_latest.xml"


def valid_simbrief_account(text):
    """SimBrief numerical Pilot ID only (asked once at first setup)."""
    s = str(text or "").strip()
    return s.isdigit() and 1 <= len(s) <= 9


def simbrief_pilot_id(xp_root, own_id=None):
    """The Pilot ID the pilot gave TarmacPilot, or None."""
    if own_id and valid_simbrief_account(own_id):
        return str(own_id).strip()
    return None


def same_plan(path, text):
    """True when the stored file holds the plan SimBrief made at the same moment."""
    made = re.compile(r"<time_generated>(\d+)</time_generated>")
    new = made.search(text)
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            old = made.search(f.read())
    except OSError:
        return False
    return bool(new and old and new.group(1) == old.group(1))


def fetch_simbrief_ofp(pilot_id, fms_folder, timeout=20.0):
    """Download the latest OFP (XML) from SimBrief dispatch into the FMS plans
    folder. Runs in a worker thread (no X-Plane calls). -> (ok, message)."""
    import urllib.request
    if not pilot_id:
        return False, "no SimBrief pilot ID"
    try:
        import urllib.parse
        url = SIMBRIEF_API % ("userid", urllib.parse.quote(str(pilot_id)))
        req = urllib.request.Request(url, headers={"User-Agent": "TarmacPilot", "Accept-Encoding": "gzip"})
        started = time.monotonic()
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
            if data[:2] == bytes((31, 139)):                    # gzip answer: about 9 times less to download
                import gzip
                data = gzip.decompress(data)
        took = time.monotonic() - started
        text = data.decode("utf-8", "ignore")
        if "<origin>" not in text or "<destination>" not in text:
            m = re.search(r"<status>(.*?)</status>", text, re.S)
            return False, "SimBrief: %s" % (m.group(1).strip() if m else "no OFP in answer")
        org = re.search(r"<origin>.*?<icao_code>(\w+)</icao_code>", text, re.S)
        dst = re.search(r"<destination>.*?<icao_code>(\w+)</icao_code>", text, re.S)
        names = "%s-%s" % (org.group(1) if org else "?", dst.group(1) if dst else "?")
        if same_plan(os.path.join(fms_folder, SIMBRIEF_FILE), text):
            return True, "SimBrief OFP %s unchanged" % names
        os.makedirs(fms_folder, exist_ok=True)
        tmp = os.path.join(fms_folder, SIMBRIEF_FILE + ".tmp")
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, os.path.join(fms_folder, SIMBRIEF_FILE))
        return True, "SimBrief OFP %s downloaded in %.1f s" % (names, took)
    except Exception as exc:                        # noqa
        return False, "SimBrief download failed: %s" % exc


def ofp_airports(folder):
    """[origin, destination] ICAO codes of the newest SimBrief OFP xml in the folder; [] when there is none."""
    try:
        files = [os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(".xml")]
        files.sort(key=os.path.getmtime, reverse=True)
        for path in files[:8]:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                x = f.read()
            found = []
            for tag in ("origin", "destination"):
                block = re.search(r"<%s>(.*?)</%s>" % (tag, tag), x, re.S)
                code = re.search(r"<icao_code>\s*([A-Za-z0-9]+)\s*</icao_code>", block.group(1)) if block else None
                if code:
                    found.append(code.group(1).upper())
            if found:
                return found
    except Exception:                               # noqa
        pass
    return []


def ofp_destination(folder):
    """ICAO of the destination in the newest SimBrief OFP xml (or None)."""
    try:
        files = [os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(".xml")]
        files.sort(key=os.path.getmtime, reverse=True)
        for path in files[:8]:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                x = f.read()
            m = re.search(r"<destination>.*?<icao_code>\s*([A-Za-z0-9]+)\s*</icao_code>", x, re.S)
            if m:
                return m.group(1).upper()
    except Exception:                               # noqa
        pass
    return None

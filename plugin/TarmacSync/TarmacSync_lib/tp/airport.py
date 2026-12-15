# -*- coding: utf-8 -*-
import itertools, math, os, re, struct, mmap, json
from typing import TYPE_CHECKING, Any
if TYPE_CHECKING:                   # type checkers read XPPython3's xp.pyi
    import xp
else:
    try:
        import xp
    except ImportError:
        xp = None
from .config import *
from .common import *
from .breathe import breathe
from . import sevenzip

def apt_files(root):
    """apt.dat-bestanden in de volgorde waarin X-Plane ze gebruikt."""
    files = []
    ini = os.path.join(root, "Custom Scenery", "scenery_packs.ini")
    try:
        with open(ini, encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("SCENERY_PACK "):
                    rel = line[len("SCENERY_PACK "):].strip().replace("\\", "/")
                    base = rel if os.path.isabs(rel) else os.path.join(root, *rel.strip("/").split("/"))
                    p = os.path.join(base, "Earth nav data", "apt.dat")
                    if os.path.isfile(p):
                        files.append(p)
    except OSError:
        pass
    files.append(os.path.join(root, "Global Scenery", "Global Airports", "Earth nav data", "apt.dat"))
    files.append(os.path.join(root, "Resources", "default scenery", "default apt dat", "Earth nav data", "apt.dat"))
    return [p for p in files if os.path.isfile(p)]



def _apt_signature(paths):
    out=[]
    for path in paths:
        try:
            st=os.stat(path)
            out.append([os.path.abspath(path), int(st.st_size), int(getattr(st, 'st_mtime_ns', int(st.st_mtime*1e9)))])
        except OSError:
            out.append([os.path.abspath(path), -1, -1])
    return out

def load_airport_cache(root, icao, paths):
    """Read a derived airport block cache from Output/TarmacPilot/cache.

    The whole active apt.dat search list (path/order/size/mtime) is part of the
    fingerprint, so scenery_packs.ini changes and X-Plane/scenery updates
    invalidate the cache automatically. The cache is never a source of truth.
    """
    fn=os.path.join(root,'Output','TarmacPilot','cache',re.sub(r'[^A-Za-z0-9_.-]','_',icao.upper())+'.json')
    try:
        with open(fn,'r',encoding='utf-8') as f:                 # plain text: no unzipping, no extra work for the sim
            d=json.load(f)
        if d.get('signature') != _apt_signature(paths):
            return None, None
        source=d.get('source')
        block=d.get('block')
        if source not in paths or not isinstance(block,str) or not block:
            return None, None
        return source, block
    except (OSError,ValueError,TypeError,json.JSONDecodeError):
        return None, None

def save_airport_cache(root, icao, paths, source, block):
    """Atomically save only derived airport text; never modify X-Plane scenery."""
    try:
        folder=os.path.join(root,'Output','TarmacPilot','cache')
        os.makedirs(folder,exist_ok=True)
        fn=os.path.join(folder,re.sub(r'[^A-Za-z0-9_.-]','_',icao.upper())+'.json')
        tmp=fn+'.tmp'
        payload={'version':1,'icao':icao.upper(),'signature':_apt_signature(paths),
                 'source':source,'block':block}
        with open(tmp,'w',encoding='utf-8') as f:
            json.dump(payload,f,separators=(',',':'))
        os.replace(tmp,fn)
        return fn
    except OSError:
        return None

def find_airport_block(path, icao):
    """Tekst van een luchthaven uit een (groot) apt.dat-bestand, of None."""
    start_pat = re.compile(rb"^1[ \t]+-?\d+[ \t]+\d+[ \t]+\d+[ \t]+" + re.escape(icao.encode()) + rb"(?=[ \t\r\n]|$)", re.M)
    end_pat = re.compile(rb"^(?:1|16|17)[ \t]", re.M)
    with open(path, "rb") as f:
        if os.fstat(f.fileno()).st_size == 0:
            return None
        mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        try:
            m = start_pat.search(mm)
            if not m:
                return None
            e = end_pat.search(mm, m.end())
            return mm[m.start(): e.start() if e else len(mm)].decode("utf-8", "replace")
        finally:
            mm.close()


def parse_signs(text):
    """Taxiway signs of an airport (apt.dat row 20): [(lat, lon, [ids])], ids like 'A4' or 'B3' (taxiway letter + number)."""
    out = []
    for line in text.splitlines():
        if not line.startswith("20 "):
            continue
        p = line.split(None, 6)
        if len(p) < 7:
            continue
        try:
            lat, lon = float(p[1]), float(p[2])
        except ValueError:
            continue
        txt = re.sub(r"\{[^}]*\}", " ", p[6].replace("|", " "))
        ids = [t for t in re.findall(r"[A-Z]{1,2}\d{1,2}", txt.upper()) if not re.fullmatch(r"\d+[LRC]?", t)]
        if ids:
            out.append((lat, lon, ids))
    return out


def parse_runway_signs(text):
    """Mandatory runway signs (apt.dat row 20 with a red field naming a runway, e.g. {@R}12-30): they stand at the holding
    position. -> [(lat, lon, {runway ends})]"""
    out = []
    for line in text.splitlines():
        if not line.startswith("20 ") or "{@R}" not in line:
            continue
        p = line.split(None, 6)
        if len(p) < 7:
            continue
        ends = set()
        for red in re.findall(r"\{@R\}([^{]*)", p[6]):
            ends.update(re.findall(r"(?<![0-9])((?:0[1-9]|[12][0-9]|3[0-6])[LRC]?)(?![0-9])", red.upper()))
        if ends:
            try:
                out.append((float(p[1]), float(p[2]), ends))
            except ValueError:
                continue
    return out


def parse_block(text):
    nodes, edges, runways = {}, [], []
    for line in text.splitlines():
        p = line.split()
        if not p:
            continue
        c = p[0]
        try:
            if c == "1201" and len(p) >= 5:
                nodes[p[4]] = (float(p[1]), float(p[2]))
            elif c == "1202" and len(p) >= 5:
                edges.append((p[1], p[2], p[3] == "oneway", p[4], " ".join(p[5:])))
            elif c == "100" and len(p) >= 20:
                runways.append((float(p[1]), (float(p[9]), float(p[10])), (float(p[18]), float(p[19])), p[8], p[17]))
        except ValueError:
            continue
    return nodes, _runway_edge_names(edges, runways), runways


def _end_key(name):
    return name.strip().upper().lstrip("0")


def _runway_edge_names(edges, runways):
    """Runway pieces of the taxi network named the way the runway itself is named (row 100): '01/19' -> '1/19' when
    the runway is '1'/'19'.  Without this the runway end and its own network do not find each other."""
    rows = {}
    for r in runways:
        rows[frozenset((_end_key(r[3]), _end_key(r[4])))] = r[3] + "/" + r[4]
    out = []
    for a, b, oneway, typ, name in edges:
        if typ == "runway":
            parts = [q for q in name.split("/") if q.strip()]
            fixed = rows.get(frozenset(_end_key(q) for q in parts)) if len(parts) == 2 else None
            if fixed and fixed != name.strip():
                name = fixed
        out.append((a, b, oneway, typ, name))
    return out


def _parse_linear_centerlines(text, painted=False):
    """Return measured centerline polylines from apt.dat row 120 features.

    Painted: ONLY confirmed centerlines 1/51 (solid yellow) and 7/57
    (yellow centerline with runway safety-side dashes). All other stripes,
    edges, and hold positions are excluded.
    Green: ONLY green centreline light code 101. Edge lights/paint and
    hold-short bars are excluded; the airport network still defines connectivity.


    For green lights only segments explicitly marked 101 are usable. Styling
    belongs to the START node; unlit segments, blue edge lights (102), hold
    bars and alternating green/amber runway-protected zones are excluded.
    Handles in 112/114/116 are the forward controls; the incoming control
    point is reflected through the end node (X-Plane's mirrored Beziers).
    No airport-specific filename or aircraft selection is involved.
    """
    result, nodes, in_feature = [], [], False

    def flush():
        if len(nodes) < 2:
            return
        chain = []
        count = len(nodes)
        closed = nodes[-1][0] in (113, 114)
        for i in range(count if closed else count - 1):
            a = nodes[i]
            b = nodes[(i + 1) % count]
            if not (a[5] in PAINTED_CENTERLINE_TYPES if painted else a[4] == GREEN_LIGHT_CODE):
                if len(chain) > 1:
                    result.append(chain)
                chain = []
                continue
            p0, p3 = (a[1], a[2]), (b[1], b[2])
            chord = math.hypot((p3[0] - p0[0])*111194.9,
                               (p3[1] - p0[1])*111194.9*math.cos(math.radians(p0[0])))
            if chord < 0.15 or chord > 2500.0:
                if len(chain) > 1:
                    result.append(chain)
                chain = []
                continue
            # Sampling every ~2 m, with sufficient resolution for Bezier arcs.
            h0 = a[3] if a[3] is not None else p0
            h1 = (2*p3[0]-b[3][0], 2*p3[1]-b[3][1]) if b[3] is not None else p3
            n = max(2, min(160, int(math.ceil(chord / 2.0))))
            if not chain:
                chain = [p0]
            for k in range(1,n+1):
                t = k/n
                u = 1.0-t
                pt = ((u**3)*p0[0]+3*(u**2)*t*h0[0]+3*u*(t**2)*h1[0]+(t**3)*p3[0],
                      (u**3)*p0[1]+3*(u**2)*t*h0[1]+3*u*(t**2)*h1[1]+(t**3)*p3[1])
                step = math.hypot((pt[0]-chain[-1][0])*111194.9,
                                  (pt[1]-chain[-1][1])*111194.9*math.cos(math.radians(pt[0])))
                if step > 0.05:
                    chain.append(pt)
        if len(chain)>1:
            result.append(chain)

    for line in text.splitlines():
        p=line.split()
        if not p:
            continue
        typ=p[0]
        if typ=='120':
            if in_feature:
                flush()
            in_feature=True
            nodes=[]
            continue
        if not in_feature:
            continue
        if typ in ('111','112','113','114','115','116'):
            try:
                curved=typ in ('112','114','116')
                min_count=5 if curved else 3
                if len(p)<min_count:
                    continue
                la,lo=float(p[1]),float(p[2])
                h=(float(p[3]),float(p[4])) if curved else None
                tail=p[5:] if curved else p[3:]
                # Style is assigned to the outgoing segment, not the ending node.
                # A single numeric style >= 100 is a LIGHT code.
                style = int(tail[0]) if tail and int(tail[0]) < 100 else 0
                light = int(tail[1]) if len(tail) > 1 else (
                    int(tail[0]) if tail and int(tail[0]) >= 100 else 0)
                nodes.append((int(typ), la, lo, h, light, style))
            except (ValueError,IndexError):
                continue
            if typ in ('113','114','115','116'):
                flush()
                in_feature=False
                nodes=[]
            continue
        # Any non-node row terminates the feature, so coordinates from
        # unrelated pavement polygons can NEVER be mixed into the lights.
        flush()
        in_feature=False
        nodes=[]
    if in_feature:
        flush()
    return result


def parse_hot_zones(text, kind="departure"):
    """ATC 'active zones' of the taxi route network: {(node_a, node_b): {runway, ...}} for every edge that lies INSIDE the hold short
    lines of a runway (apt.dat row 1204 'departure' directly after its row 1202 edge).  The node where such a zone begins is the
    hold position, as authored by the scenery (X-Plane aligns these zones with the painted hold short lines)."""
    out, cur = {}, None
    for line in text.splitlines():
        q = line.split()
        if not q:
            continue
        c = q[0]
        if c == "1202" and len(q) >= 3:
            cur = (q[1], q[2])
        elif c == "1204" and cur is not None and len(q) >= 3:
            if q[1] == kind:
                out.setdefault(cur, set()).update(q[2].split(","))
        elif c not in ("1202", "1204"):
            cur = None
    return out


def parse_ils_zones(text):
    """Edges inside an ILS critical area (apt.dat row 1204 'ils'), as parse_hot_zones does for 'departure'."""
    return parse_hot_zones(text, "ils")


def parse_hold_lines(text):
    """Painted RUNWAY HOLD POSITION lines (apt.dat linear feature, line type 4) as lists of (lat, lon).

    Row 111 lat lon type light | 112 lat lon bez_lat bez_lon type light (113/114 close a ring, 115/116 end a chain).
    Types: see HOLD_LINE_TYPES. ILS hold (6) and 'other hold' (5) are not runway entries. Net.set_hold_lines() then keeps only the
    chains that really behave like a runway hold line (short, across a taxiway, near a runway)."""
    out, chain, inlin = [], [], False
    for line in text.splitlines():
        p = line.split()
        if not p:
            continue
        c = p[0]
        if c == "120":
            inlin, chain = True, []
            continue
        if inlin and c in ("111", "112", "113", "114", "115", "116") and len(p) >= 3:
            try:
                la, lo = float(p[1]), float(p[2])
            except ValueError:
                continue
            rest = p[3:]
            if c in ("112", "114", "116"):
                rest = rest[2:]
            ty = int(rest[0]) if rest and rest[0].isdigit() else None
            chain.append((la, lo, ty))
            if c in ("113", "114", "115", "116"):
                if any(t in HOLD_LINE_TYPES for _, _, t in chain) and 2 <= len(chain) <= 6:
                    out.append([(a, b) for a, b, _ in chain])
                chain = []
            continue
        if c in ("110", "130", "1201", "1300", "100", "14", "15", "18", "19", "20", "21", "1000"):
            inlin = False
    return out


def parse_green_centerlines(text):
    """Verified green taxiway centreline light strings only (never blue edges)."""
    return _parse_linear_centerlines(text, painted=False)


def parse_painted_centerlines(text):
    """Painted taxi centreline geometry 1/51 and runway-side 7/57 Bézier arcs."""
    return _parse_linear_centerlines(text, painted=True)


def _dsf_atoms(d, p, end):
    while p + 8 <= end:
        aid = d[p:p + 4]
        ln = struct.unpack("<I", d[p + 4:p + 8])[0]
        if ln < 8:
            return
        yield aid, p + 8, p + ln
        p += ln


def _dsf_strings(d, p, e):
    out, cur = [], bytearray()
    for b in d[p:e]:
        if b == 0:
            out.append(cur.decode("utf-8", "ignore"))
            cur = bytearray()
        else:
            cur.append(b)
    return out


def _dsf_plane(d, p, n, bits):
    fmt, sz, mask = ("<H", 2, 0xFFFF) if bits == 16 else ("<I", 4, 0xFFFFFFFF)
    enc = d[p]
    p += 1
    vals = []
    code = fmt[1]
    if enc & 2:
        while len(vals) < n:
            h = d[p]
            p += 1
            cnt = h & 0x7F
            if h & 0x80:
                v = struct.unpack_from(fmt, d, p)[0]
                p += sz
                vals.extend([v] * cnt)
            else:                                   # a run of raw values: unpacked in one call
                vals.extend(struct.unpack_from("<%d%s" % (cnt, code), d, p))
                p += sz * cnt
    else:
        vals = list(struct.unpack_from("<%d%s" % (n, code), d, p))
        p += sz * n
    if enc & 1:                                     # running sum, wrapped like the stored integers
        vals = [v & mask for v in itertools.accumulate(vals)]
    return vals[:n], p


def read_dsf_polygons(path, name_filter, curves=False):
    """curves=True keeps the extra values of curved line points: (lat, lon, control lon, control lat).

    Polygon instances of an (uncompressed) DSF whose definition name contains name_filter:
    [(definition name, [(lat, lon), ...]), ...].  Anything unexpected = empty list."""
    try:
        d = sevenzip.read_dsf_bytes(path)                 # plain, or packed in 7z
        if d is None:
            return []
        top = {aid: (a, b) for aid, a, b in _dsf_atoms(d, 12, len(d) - 16)}
        names = []
        for aid, a, b in _dsf_atoms(d, *top[b"NFED"]):
            if aid == b"YLOP":
                names = _dsf_strings(d, a, b)
        pools, scales = [], []
        for aid, a, b in _dsf_atoms(d, *top[b"DOEG"]):
            if aid in (b"LOOP", b"23OP"):
                bits = 16 if aid == b"LOOP" else 32
                p = a
                n, planes = struct.unpack_from("<IB", d, p)
                p += 5
                pl = []
                for _ in range(planes):
                    v, p = _dsf_plane(d, p, n, bits)
                    pl.append(v)
                pools.append((bits, pl))
            elif aid in (b"LACS", b"23CS"):
                sc, p = [], a
                while p + 8 <= b:
                    sc.append(struct.unpack_from("<ff", d, p))
                    p += 8
                scales.append(sc)
        coords = []
        for (bits, pl), sc in zip(pools, scales):
            if len(pl) < 2 or len(sc) < 2:
                coords.append([])
                continue
            full = (1 << bits) - 1
            lon = [sc[0][1] + sc[0][0] * v / full for v in pl[0]]
            lat = [sc[1][1] + sc[1][0] * v / full for v in pl[1]]
            extra = [[sc[k][1] + sc[k][0] * v / full for v in pl[k]] for k in range(2, min(len(pl), len(sc), 4))] if curves else []
            coords.append(list(zip(lat, lon, *extra)))
        want = {i for i, nm in enumerate(names) if name_filter in nm.lower()}
        out = []
        U = struct.unpack_from
        a, e = top[b"SDMC"]
        p, pool, definition = a, 0, 0
        while p < e:
            c = d[p]
            p += 1
            if c == 1:
                pool = U("<H", d, p)[0]
                p += 2
            elif c == 2:
                p += 4
            elif c == 3:
                definition = d[p]
                p += 1
            elif c == 4:
                definition = U("<H", d, p)[0]
                p += 2
            elif c == 5:
                definition = U("<I", d, p)[0]
                p += 4
            elif c == 6:
                p += 1
            elif c == 7:
                p += 2
            elif c == 8:
                p += 4
            elif c == 9:
                p += 1 + 2 * d[p]
            elif c == 10:
                p += 4
            elif c == 11:
                p += 1 + 4 * d[p]
            elif c == 12:
                n = d[p + 2]
                p += 3
                idx = U("<%dH" % n, d, p)
                p += 2 * n
                if definition in want:
                    out.append((names[definition], [coords[pool][i] for i in idx]))
            elif c == 13:
                _, i1, i2 = U("<HHH", d, p)
                p += 6
                if definition in want:
                    out.append((names[definition], [coords[pool][i] for i in range(i1, i2)]))
            elif c == 14:
                nw = d[p + 2]
                p += 3
                first = True
                for _ in range(nw):
                    n = d[p]
                    p += 1
                    idx = U("<%dH" % n, d, p)
                    p += 2 * n
                    if first and definition in want:
                        out.append((names[definition], [coords[pool][i] for i in idx]))
                    first = False
            elif c == 15:
                nw = d[p + 2]
                p += 3 + 2 * (nw + 1)
            elif c == 16:
                p += 2
            elif c == 17:
                p += 3
            elif c == 18:
                p += 11
            elif c in (23, 26, 29):
                p += 1 + 2 * d[p]
            elif c in (24, 27, 30):
                p += 1 + 4 * d[p]
            elif c in (25, 28, 31):
                p += 4
            elif c == 32:
                p += 1 + d[p]
            elif c == 33:
                p += 2 + U("<H", d, p)[0]
            elif c == 34:
                p += 4 + U("<I", d, p)[0]
            else:
                return []
        return out if p == e else []
    except Exception:                               # noqa
        return []


class LightLines:
    """The centre line light strings of one airport in local metres, with a grid for fast look-up."""
    CELL = 40.0

    def __init__(self, net, polylines):
        self.lines = []
        self.grid = {}
        self.cache = {}
        for pts in polylines:
            xy = []
            for lat, lon in pts:
                p = net.proj(lat, lon)
                if not xy or math.hypot(p[0] - xy[-1][0], p[1] - xy[-1][1]) > 0.3:
                    xy.append(p)
            if len(xy) < 2 or sum(math.hypot(xy[i + 1][0] - xy[i][0], xy[i + 1][1] - xy[i][1]) for i in range(len(xy) - 1)) < 3.0:
                continue
            self.add_line(xy)

    def add_line(self, xy):
        li = len(self.lines)
        self.lines.append(xy)
        self.cache = {}
        for si in range(len(xy) - 1):
            (x1, y1), (x2, y2) = xy[si], xy[si + 1]
            for cx in range(int((min(x1, x2) - LIGHT_MAX_M) // self.CELL), int((max(x1, x2) + LIGHT_MAX_M) // self.CELL) + 1):
                for cy in range(int((min(y1, y2) - LIGHT_MAX_M) // self.CELL), int((max(y1, y2) + LIGHT_MAX_M) // self.CELL) + 1):
                    self.grid.setdefault((cx, cy), []).append((li, si))
        return li

    def corridor(self, t):
        """The light lines that belong to this taxiway edge (t = the edge as a traversal tuple): walk along the
        apt.dat chord and, per sample, take the line that runs along it, sticking to the one we had.  Lines of
        neighbouring taxiways (parallel, crossing) do not end up in here."""
        key = (round(t[0]), round(t[1]), round(t[2]), round(t[3]))
        got = self.cache.get(key)
        if got is not None:
            return got
        L = max(t[4], 1.0)
        ux, uy = (t[2] - t[0]) / L, (t[3] - t[1]) / L
        n = max(2, int(L // 3.0))
        ids, last = [], None
        for k in range(n + 1):
            breathe(4)
            px, py = t[0] + ux * L * k / n, t[1] + uy * L * k / n
            best = None
            for li, si in self.grid.get((int(px // self.CELL), int(py // self.CELL)), ()):
                (ax, ay), (bx, by) = self.lines[li][si], self.lines[li][si + 1]
                dx, dy = bx - ax, by - ay
                L2 = dx * dx + dy * dy
                if L2 < 1e-6:
                    continue
                tt = clamp(((px - ax) * dx + (py - ay) * dy) / L2, 0.0, 1.0)
                d = math.hypot(px - (ax + tt * dx), py - (ay + tt * dy))
                if d > LIGHT_MAX_M:
                    continue
                dh = abs(norm180(brg_of(dx, dy) - t[5]))
                if min(dh, 180.0 - dh) > LIGHT_ANGLE:
                    continue
                # If several parallel centre lines belong to the same taxi corridor,
                # prefer the RIGHT-HAND lane in the current travel direction.
                # This is geometric lane choice, not a "prefer right turns" shortcut.
                qx, qy = ax + tt * dx, ay + tt * dy
                lateral_right = (qx - t[0]) * uy - (qy - t[1]) * ux
                lane_bias = -0.45 * clamp(lateral_right, 0.0, LIGHT_MAX_M) + 0.10 * clamp(-lateral_right, 0.0, LIGHT_MAX_M)
                sc = d + lane_bias - (2.0 if li == last else 0.0)
                if best is None or sc < best[0]:
                    best = (sc, li)
            if best:
                last = best[1]
                if last not in ids:
                    ids.append(last)
        res = frozenset(ids)
        self.cache[key] = res
        return res

    def nearest(self, x, y, bearing, prefer=None, only=None, chord=None):
        """The light segment to steer on: (line, segment, t, forward), or None.
        only  = the lines of this edge (see corridor): the others are ignored.
        chord = (x1, y1, x2, y2) of the edge: a segment only counts while it lies within LIGHT_MAX_M of it.
        Several lines around: only one within LIGHT_NEAR_M counts, or the one we are already on (up to
        LIGHT_MAX_M).  A single line in the neighbourhood counts up to LIGHT_MAX_M."""
        per_line = {}
        for li, si in self.grid.get((int(x // self.CELL), int(y // self.CELL)), ()):
            if only is not None and li not in only:
                continue
            (ax, ay), (bx, by) = self.lines[li][si], self.lines[li][si + 1]
            dx, dy = bx - ax, by - ay
            L2 = dx * dx + dy * dy
            if L2 < 1e-6:
                continue
            t = clamp(((x - ax) * dx + (y - ay) * dy) / L2, 0.0, 1.0)
            dist = math.hypot(x - (ax + t * dx), y - (ay + t * dy))
            if dist > LIGHT_MAX_M:
                continue
            if chord is not None and seg_dist(ax + t * dx, ay + t * dy, chord[0], chord[1], chord[2], chord[3]) > LIGHT_MAX_M:
                continue
            dh = norm180(brg_of(dx, dy) - bearing)
            fwd = abs(dh) <= 90.0
            ang = abs(dh) if fwd else 180.0 - abs(dh)
            if ang > LIGHT_ANGLE:
                continue
            score = dist + 0.05 * ang
            cur = per_line.get(li)
            if cur is None or score < cur[0]:
                per_line[li] = (score, dist, si, t, fwd)
        if not per_line:
            return None
        if prefer in per_line:                      # the line we follow: keep it
            sc, dist, si, t, fwd = per_line[prefer]
            return prefer, si, t, fwd
        li = min(per_line, key=lambda k: per_line[k][0])
        sc, dist, si, t, fwd = per_line[li]
        if len(per_line) > 1 and dist > LIGHT_NEAR_M:
            return None                             # several lines and none close: do not guess
        return li, si, t, fwd

    def edge_geometry(self, t):
        """The curved light line along this edge (traversal tuple t) as a few points in travel direction, from the
        start to the end of the edge, or None when the lights do not cover it.  Light lines are cut at the ends
        of the edge and lines that follow each other are joined."""
        key = ("g", round(t[0]), round(t[1]), round(t[2]), round(t[3]))
        if key in self.cache:
            return self.cache[key]
        res = None
        L = t[4]
        if L > 8.0:
            ux, uy = (t[2] - t[0]) / L, (t[3] - t[1]) / L

            def sd(p):
                return (p[0] - t[0]) * ux + (p[1] - t[1]) * uy, (p[0] - t[0]) * uy - (p[1] - t[1]) * ux

            runs = []
            for li in self.corridor(t):
                pts = self.lines[li]
                if len(pts) < 2:
                    continue
                s_first = sd(pts[0])[0]
                s_last = sd(pts[-1])[0]
                seq = pts if s_first <= s_last else pts[::-1]          # along the travel direction
                out = []
                for (px, py), (qx, qy) in zip(seq, seq[1:]):
                    s1, d1 = sd((px, py))
                    s2, d2 = sd((qx, qy))
                    if max(s1, s2) < 0.0 or min(s1, s2) > L or abs(s2 - s1) < 1e-6:
                        continue
                    f1 = clamp((0.0 - s1) / (s2 - s1), 0.0, 1.0)
                    f2 = clamp((L - s1) / (s2 - s1), 0.0, 1.0)
                    if f2 <= f1:
                        continue
                    a_ = (px + (qx - px) * f1, py + (qy - py) * f1)
                    b_ = (px + (qx - px) * f2, py + (qy - py) * f2)
                    if abs(sd(a_)[1]) > LIGHT_MAX_M or abs(sd(b_)[1]) > LIGHT_MAX_M:
                        continue
                    if not out or math.hypot(a_[0] - out[-1][0], a_[1] - out[-1][1]) > 1.0:
                        out.append(a_)
                    out.append(b_)
                if len(out) >= 2:
                    lat = sum(sd(q)[1] for q in out) / len(out)
                    runs.append((sd(out[0])[0], sd(out[-1])[0], lat, out))
            runs.sort(key=lambda r: r[0])
            # When multiple PARALLEL measured centrelines each cover this
            # taxi edge, select the geometrically right-hand lane in travel
            # direction. Do not merge left/right lanes into one zig-zag path.
            full = [r for r in runs if max(0.0, r[1]-r[0]) >= 0.60 * L]
            if len(full) > 1:
                best_lane = max(full, key=lambda r: (r[2], r[1]-r[0]))
                runs = [best_lane]
            chain, end = [], None
            for s0_, s1_, _lat, out in runs:
                if end is None:
                    chain.append(out)
                    end = s1_
                elif s0_ <= end + 6.0 and s1_ > end:
                    chain.append(out)
                    end = s1_
            if chain:
                first_s = sd(chain[0][0])[0]
                covered = sum(max(0.0, sd(c[-1])[0] - sd(c[0])[0]) for c in chain)
                if covered >= 0.6 * L:
                    pts_ = []
                    if first_s > 2.0:
                        pts_.append((t[0], t[1]))
                    for c in chain:
                        pts_.extend(c)
                    if end < L - 2.0:
                        pts_.append((t[2], t[3]))
                    res = rdp(pts_, RDP_TOL)
        self.cache[key] = res
        return res

    def cte_and_ahead(self, x, y, li, si, t, fwd, look):
        """Signed distance to the right of the light line and the bearing of the line 'look' metres ahead."""
        pts = self.lines[li]
        (ax, ay), (bx, by) = pts[si], pts[si + 1]
        dx, dy = (bx - ax, by - ay) if fwd else (ax - bx, ay - by)
        L = math.hypot(dx, dy)
        ux, uy = dx / L, dy / L
        px, py = ax + t * (bx - ax), ay + t * (by - ay)
        cte = (x - px) * uy - (y - py) * ux
        # the point 'look' metres ahead along the line (noise of single light points does not matter that way)
        i, left = si, look - (math.hypot(bx - px, by - py) if fwd else math.hypot(px - ax, py - ay))
        ex, ey = (bx, by) if fwd else (ax, ay)
        if left > 0:
            while True:
                i += 1 if fwd else -1
                if i < 0 or i + 1 >= len(pts):
                    break                               # the line ends before the look-ahead point: use its end
                (qx, qy), (rx, ry) = pts[i], pts[i + 1]
                seg = math.hypot(rx - qx, ry - qy)
                a0, a1 = ((qx, qy), (rx, ry)) if fwd else ((rx, ry), (qx, qy))
                if left <= seg:
                    f = left / max(seg, 1e-6)
                    ex, ey = qx + (rx - qx) * f, qy + (ry - qy) * f
                    if not fwd:
                        ex, ey = rx + (qx - rx) * f, ry + (qy - ry) * f
                    left = 0.0
                    break
                ex, ey = (rx, ry) if fwd else (qx, qy)
                left -= seg
        if left > 0 and math.hypot(ex - px, ey - py) < 0.5 * look:
            return cte, None                            # (almost) no line left ahead: the apt.dat line decides
        return cte, brg_of(ex - px, ey - py)




def parse_stands(text):
    """Stands (apt.dat row 1300): {name: (lat, lon, heading, type)}."""
    out = {}
    for line in text.splitlines():
        if line.startswith("1300"):
            p = line.split(None, 6)
            if len(p) >= 7:
                try:
                    out[p[6].strip()] = (float(p[1]), float(p[2]), float(p[3]), p[4])
                except ValueError:
                    pass
    return out


def parse_stand_categories(text):
    """{stand name: ('heavy', 'jets', 'turboprops', 'props', ...)} from apt.dat row 1300 (the aircraft the stand is made for)."""
    out = {}
    for line in text.splitlines():
        if line.startswith("1300"):
            p = line.split(None, 6)
            if len(p) >= 7:
                out[p[6].strip()] = tuple(sorted({c.strip().lower() for c in p[5].split("|") if c.strip()}))     # a tuple: it goes to JSON
    return out


class Net:
    """Taxinetwerk van een luchthaven in lokale meters (x oost, y noord)."""

    # Filled in after loading (airport loader, net cache, traffic). Annotations only: nothing is created at run time,
    # so getattr(net, name, None) keeps working; type checkers now know these attributes.
    flow: Any
    hold_gates: Any
    hold_marks: Any
    lights: Any
    net_format: Any
    paint: Any
    pavement: Any
    runway_signs: Any
    runways_in_use: Any
    scenery_lines: Any
    stand_cats: Any
    stand_class: Any
    stand_paint: Any
    tower_map: Any               # TarmacTower: what stands on the platform (tarmactower.PlatformMap)

    def __init__(self, icao, nodes, edges, runways, source=""):
        self.icao = icao
        self.source = source
        self.signs = []          # taxiway signs (x, y, ['A4', ...]): the names of holding points whose edge has no name
        self.lights = None       # verified green lights (code 101), never blue edges
        self.paint = None        # actual painted yellow taxi centerlines (1, 7, 51, 57)
        self.green_count = 0
        self.paint_count = 0
        self.stands = {}         # stand name -> (lat, lon, heading, type), from apt.dat row 1300
        self.hold_lines = []     # painted runway hold lines as local-metre segments (x1, y1, x2, y2); empty = unknown
        self.hot_edges = {}      # edge index -> {runway names}: edges inside the ATC hold short zone (the zone starts at the hold position)
        pts = list(nodes.values())
        for r in runways:
            pts += [r[1], r[2]]
        self.lat0 = sum(p[0] for p in pts) / len(pts) if pts else 0.0
        self.lon0 = sum(p[1] for p in pts) / len(pts) if pts else 0.0
        self.ky = 111194.9
        self.kx = 111194.9 * math.cos(math.radians(self.lat0))
        self.xy = {nid: self.proj(*ll) for nid, ll in nodes.items()}
        self.edges = []          # (a, b, oneway, is_runway, name, ax, ay, bx, by, length, bearing)
        self.adj = {}            # node -> [(edge_index, forward)]
        for a, b, oneway, typ, name in edges:
            if a not in self.xy or b not in self.xy or a == b:
                continue
            ax, ay = self.xy[a]
            bx, by = self.xy[b]
            length = math.hypot(bx - ax, by - ay)
            if length < 0.5:
                continue
            ei = len(self.edges)
            self.edges.append((a, b, oneway, typ == "runway", name.strip(), ax, ay, bx, by, length, brg_of(bx - ax, by - ay),
                               typ[-1] if typ.startswith("taxiway_") and len(typ) == 9 else ""))
            self.adj.setdefault(a, []).append((ei, True))
            if not oneway:
                self.adj.setdefault(b, []).append((ei, False))
        self.runways = []
        for width, (la1, lo1), (la2, lo2), n1, n2 in runways:
            x1, y1 = self.proj(la1, lo1)
            x2, y2 = self.proj(la2, lo2)
            length = math.hypot(x2 - x1, y2 - y1)
            if length > 50:
                self.runways.append((x1, y1, x2, y2, length, width / 2.0, brg_of(x2 - x1, y2 - y1), n1 + "/" + n2))
        # Het net geldt alleen binnen zijn eigen gebied (knopen + banen + marge).
        xs = [p[0] for p in self.xy.values()] + [v for r in self.runways for v in (r[0], r[2])]
        ys = [p[1] for p in self.xy.values()] + [v for r in self.runways for v in (r[1], r[3])]
        m = NET_MARGIN_M
        self.bbox = (min(xs) - m, min(ys) - m, max(xs) + m, max(ys) + m) if xs else (0, 0, 0, 0)

    def contains(self, x, y):
        b = self.bbox
        return b[0] <= x <= b[2] and b[1] <= y <= b[3]

    def unproj(self, x, y):
        return self.lat0 + y / self.ky, self.lon0 + x / self.kx

    def set_ils_zones(self, zones):
        idx = {(e[0], e[1]): i for i, e in enumerate(self.edges)}
        self.ils_edges = {idx[k]: set(v) for k, v in (zones or {}).items() if k in idx}

    def set_hot_zones(self, zones):
        """zones: {(node_a, node_b): {runway, ...}} from parse_hot_zones -> per edge index."""
        idx = {}
        for ei, e in enumerate(self.edges):
            idx[(e[0], e[1])] = ei
            idx[(e[1], e[0])] = ei
        self.hot_edges = {idx[k]: set(v) for k, v in (zones or {}).items() if k in idx}

    def set_hold_lines(self, chains):
        """chains: [[(lat, lon), ...]] from parse_hold_lines -> local metre segments."""
        segs = []
        taxi = [(e[5], e[6], e[7], e[8]) for e in self.edges if not e[3]]
        for ch in chains or []:
            xy = [self.proj(a, b) for a, b in ch]
            length = math.hypot(xy[-1][0] - xy[0][0], xy[-1][1] - xy[0][1])
            if not 8.0 <= length <= 90.0:
                continue
            mx = sum(p[0] for p in xy) / len(xy)
            my = sum(p[1] for p in xy) / len(xy)
            if self.runways and min(seg_dist(mx, my, r[0], r[1], r[2], r[3]) - r[5] for r in self.runways) > HOLD_LINE_MAX_RWY_DIST_M:
                continue
            across = False
            rx, ry = xy[-1][0] - xy[0][0], xy[-1][1] - xy[0][1]
            for ax, ay, bx, by in taxi:
                sx, sy = bx - ax, by - ay
                den = rx * sy - ry * sx
                if abs(den) < 1e-9:
                    continue
                t = ((ax - xy[0][0]) * sy - (ay - xy[0][1]) * sx) / den
                u = ((ax - xy[0][0]) * ry - (ay - xy[0][1]) * rx) / den
                if 0.0 <= t <= 1.0 and 0.0 <= u <= 1.0:
                    cosang = abs(rx * sx + ry * sy) / max(math.hypot(rx, ry) * math.hypot(sx, sy), 1e-9)
                    if cosang < 0.5:                      # more than 60 degrees to the taxiway: it lies ACROSS it
                        across = True
                        break
            if not across:
                continue
            segs += [(xy[i][0], xy[i][1], xy[i + 1][0], xy[i + 1][1]) for i in range(len(xy) - 1)]
        self.hold_lines = segs

    def proj(self, lat, lon):
        return (lon - self.lon0) * self.kx, (lat - self.lat0) * self.ky

    def trav(self, ei, fwd):
        """(sx, sy, ex, ey, length, bearing, startnode, endnode, name, is_runway, size class A..F or '')"""
        a, b, ow, rw, name, ax, ay, bx, by, L, brg, cls = self.edges[ei]
        if fwd:
            return ax, ay, bx, by, L, brg, a, b, name, rw, cls
        return bx, by, ax, ay, L, (brg + 180.0) % 360.0, b, a, name, rw, cls

    def runway_at(self, x, y, heading=None, side=None):
        """Naam van de baan waar dit punt op ligt. Met heading: alleen als de richting
        ongeveer met de baan meeloopt.  Zonder heading: elke baan (voor 'hold short')."""
        side = RUNWAY_SIDE_M if side is None else side
        for x1, y1, x2, y2, L, half, hdg, name in self.runways:
            ux, uy = (x2 - x1) / L, (y2 - y1) / L
            dx, dy = x - x1, y - y1
            along = dx * ux + dy * uy
            lat = -dx * uy + dy * ux
            if -RUNWAY_EXTRA_M <= along <= L + RUNWAY_EXTRA_M and abs(lat) <= half + side:
                if heading is None:
                    return name
                d = abs(norm180(heading - hdg))
                if min(d, 180.0 - d) <= RUNWAY_ALIGN_DEG:
                    return name
        return None

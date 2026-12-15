# -*- coding: utf-8 -*-
"""The most logical rest of the stand-alone taxi choice, worked out with TarmacPilot's own route modules (tp/):
  departure: gate (or where the aircraft stands) + RWY -> HP and VIA
  arrival:   RWY + stand -> exit (the first one in landing order that leads to the stand) and VIA
The field the pilot changed last stays as set; the fields after it are filled in again.
Pure logic, no X-Plane calls: runs in a background thread named TarmacPilot-... (tp.breathe gives way to X-Plane)."""
import threading

from .tp import airport as tp_airport, router as tp_router, arrivalplan, hpflow

_nets = {}
_lock = threading.Lock()


def net_for(root, icao):
    """TarmacPilot's taxi network of this airport (cached), or None."""
    with _lock:
        if icao in _nets:
            return _nets[icao]
    net = None
    for path in tp_airport.apt_files(root):
        block = tp_airport.find_airport_block(path, icao)
        if block:
            nodes, edges, runways = tp_airport.parse_block(block)
            net = tp_airport.Net(icao, nodes, edges, runways, path)
            net.stands = tp_airport.parse_stands(block)
            break
    with _lock:
        _nets[icao] = net
    return net


def _hp_name(label):
    return str(label).split(" (")[0].strip()


def departure(net, rwy, gate=None, pos=None, hp=None):
    """{"hp": name, "via": "A B C"} from the gate (else pos = (lat, lon)) to the runway; hp given: to that one. Or None."""
    if not net or not rwy:
        return None
    router = tp_router.Router(net)
    if gate and gate in net.stands:
        x, y = net.proj(*net.stands[gate][:2])
    elif pos:
        x, y = net.proj(*pos)
    else:
        return None
    starts = router.near_trav(x, y, None)
    entries = router.holds(rwy, near_threshold=True)
    if hp:
        entries = [(lab, tr) for lab, tr in entries if _hp_name(lab) == hp]
    if not starts or not entries:
        return None
    goals = router.departure_goals(rwy, [tr for _lab, tr in entries])
    path = router.route(starts, goals)
    if not path:
        return None
    names = {tuple(tr): _hp_name(lab) for lab, tr in entries}
    got = names.get(tuple(path[-1])) or hp or ""
    via = hpflow.names_of(net, path)
    if via and via[-1] == got:                      # the HP is its own field
        via = via[:-1]
    return {"hp": got, "via": " ".join(via)}


def arrival(net, rwy, stand, exit_name=None):
    """{"exit": name, "via": "A B C"}: the first exit in landing order that leads to the stand (or the exit given). Or None."""
    if not net or not rwy or not stand:
        return None
    router = tp_router.Router(net)
    goals = router.stand_goals(stand)[0]
    if not goals:
        return None
    for _along, name, trav in arrivalplan.exits(net, router, rwy):
        if exit_name and name != exit_name:
            continue
        path = router.route([(trav, 0.0)], goals)
        if path:
            via = hpflow.names_of(net, path)
            if via and via[0] == name:              # the exit is its own field
                via = via[1:]
            return {"exit": name, "via": " ".join(via)}
    return None


def refill(side, changed, sel, net, pos=None):
    """The fields to fill in again after the pilot changed `changed` on this side ("dep"/"arr"): {field: value}."""
    if side == "dep":
        if changed == "via" or not sel.get("rwy"):
            return {}
        got = departure(net, sel["rwy"], sel.get("gate"), pos, sel.get("hp") if changed == "hp" else None)
        if not got:
            return {}
        return {"via": got["via"]} if changed == "hp" else got
    if changed == "via" or not sel.get("rwy") or not sel.get("stand"):
        return {}
    got = arrival(net, sel["rwy"], sel["stand"], sel.get("exit") if changed == "exit" else None)
    if not got:
        return {}
    return {"via": got["via"]} if changed == "exit" else got

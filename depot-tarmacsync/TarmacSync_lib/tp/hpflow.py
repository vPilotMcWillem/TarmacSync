# -*- coding: utf-8 -*-
"""Input panel flow: destination first (holding point or stand), then VIA step by step, then the readback.
Every choice and every proposed route comes from the airport's taxi network.  Pure logic, no X-Plane calls."""
from .router import Router
from .geo import point_segment

MAX_CHOICES = 14


def names_of(net, path):
    """The taxiway names a route follows, in driving order (unnamed connectors left out, no doubles in a row)."""
    out = []
    for tr in path or ():
        name = (net.trav(*tr)[8] or "").strip()
        if name and (not out or out[-1] != name):
            out.append(name)
    return out


def _neighbours(net, name):
    """Taxiway names that touch `name`, also over unnamed connectors."""
    taxi = [e for e in net.edges if not e[3]]
    at = {}
    for e in taxi:
        at.setdefault(e[0], []).append(e)
        at.setdefault(e[1], []).append(e)
    nodes = [n for e in taxi if (e[4] or "").strip() == name for n in (e[0], e[1])]
    seen, found, todo = set(nodes), set(), list(nodes)
    while todo:
        node = todo.pop()
        for e in at.get(node, ()):
            other = e[1] if e[0] == node else e[0]
            label = (e[4] or "").strip()
            if label and label != name:
                found.add(label)
            elif not label and other not in seen:
                seen.add(other)
                todo.append(other)
    return found


def drivable_order(net, path):
    """No piece driven twice and nowhere a turn back on itself."""
    if len({tr[0] for tr in path}) != len(path):
        return False
    for a, b in zip(path, path[1:]):
        turn = abs((net.trav(*b)[5] - net.trav(*a)[5] + 180.0) % 360.0 - 180.0)
        if turn > 150.0:
            return False
    return True


def _in_order(sequence, wanted):
    left = iter(sequence)
    return all(name in left for name in wanted)


def _follows(sequence, wanted):
    """The route passes the wanted names in this order and never returns to a name it has left."""
    if len(set(sequence)) != len(sequence):
        return False
    at = 0
    for name in sequence:
        if at < len(wanted) and name == wanted[at]:
            at += 1
    return at == len(wanted)


def solve(net, starts, goals, via):
    """The route (list of traversals) for these VIA names, or None."""
    router = Router(net)
    return router.route_via(starts, list(via), goals) if via else router.route(starts, goals)


def choices(net, starts, goals, via):
    """The next taxiways the pilot can pick: they connect to the last one and still lead to the destination."""
    if not starts or not goals:
        return []
    if via:
        options = _neighbours(net, via[-1])
    else:
        first = {(net.trav(*tr)[8] or "").strip() for tr, _cost in starts} - {""}
        options = set(first)
        for name in first:
            options |= _neighbours(net, name)
    found = []
    for name in sorted(options - set(via)):
        path = solve(net, starts, goals, list(via) + [name])
        if path and drivable_order(net, path) and _follows(names_of(net, path), list(via) + [name]):
            found.append((sum(net.trav(*tr)[4] for tr in path), name))
    return [name for _length, name in sorted(found)[:MAX_CHOICES]]


def crossed_runways(net, path, destination_runway=None):
    """Runways the route goes over on its way (not the runway it is going to)."""
    router, out = Router(net), []
    for tr in (path or ())[:-1]:
        t = net.trav(*tr)
        if not router.runway_crossings(t):
            continue
        mx, my = (t[0] + t[2]) / 2.0, (t[1] + t[3]) / 2.0
        runway = min(net.runways, key=lambda r: _segment_distance(mx, my, r))[7]
        if destination_runway and destination_runway in runway.split("/"):
            continue
        if runway not in out:
            out.append(runway)
    return out


def _segment_distance(x, y, r):
    return point_segment(x, y, r[0], r[1], r[2], r[3])


def crossing_options(net, starts, goals, via, next_names, runway=None):
    """Runways that really can be crossed from here: on the route over these taxiways, or over one of the next choices."""
    found = []
    for steps in [list(via)] + [list(via) + [name] for name in next_names]:
        path = solve(net, starts, goals, steps)
        for name in crossed_runways(net, path, runway) if path else ():
            if name not in found:
                found.append(name)
    return sorted(found)


def keeps_crossings(net, starts, goals, via, next_names, wanted, runway=None):
    """The next taxiways whose route still crosses every runway in `wanted`."""
    out = []
    for name in next_names:
        path = solve(net, starts, goals, list(via) + [name])
        if path and set(wanted) <= set(crossed_runways(net, path, runway)):
            out.append(name)
    return out


def readback(net, starts, goals, via, runway=None):
    """What the pilot confirms: {'via': names to enter, 'length': m, 'crosses': [runways]}, or None without a route."""
    path = solve(net, starts, goals, via)
    if not path:
        return None
    if via:                                         # the proposed route already passes these taxiways: no detour added
        proposed = solve(net, starts, goals, [])
        if proposed and _in_order(names_of(net, proposed), via):
            path = proposed
    sequence = names_of(net, path)
    # confirm exactly what is shown: use the full list of names when entering it gives the same taxiways again
    again = solve(net, starts, goals, sequence) if sequence else None
    use = sequence if again and names_of(net, again) == sequence else list(via)
    return {"via": use, "shown": sequence, "length": sum(net.trav(*tr)[4] for tr in path),
            "crosses": crossed_runways(net, path, runway)}

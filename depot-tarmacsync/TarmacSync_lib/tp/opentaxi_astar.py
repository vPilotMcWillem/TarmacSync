# -*- coding: utf-8 -*-
"""OpenTaxi-derived A* routing kernel adapted to TarmacPilot's apt.dat traversal graph.

The algorithmic structure is adapted from OpenTaxi's MIT-licensed AStarPlanner:
https://github.com/ATMRI-NTU/OpenTaxi
Copyright (c) 2025 OpenTaxi Contributors.

TarmacPilot keeps its own graph, constraints and cost model; no networkx/numpy runtime
is required.  State is a directed TarmacPilot traversal, which already carries the
heading needed for turn-aware routing.
"""
import heapq
import math


def _goal_points(net, goals):
    pts = []
    for tr in goals:
        try:
            t = net.trav(*tr)
            pts.append((float(t[2]), float(t[3])))
        except Exception:
            continue
    return pts


def _heuristic(net, tr, goal_pts, weight=1.0):
    """Straight-line lower bound from traversal end to nearest goal end (times what a metre costs in this search)."""
    if not goal_pts:
        return 0.0
    t = net.trav(*tr)
    x, y = float(t[2]), float(t[3])
    return weight * min(math.hypot(gx - x, gy - y) for gx, gy in goal_pts)


def astar_traversals(net, starts, goals, step_cost, signed_turn,
                     max_cost=30000.0, first_left_penalty=0.0,
                     prefer_right=True, fork_left_penalty=0.0, h_weight=1.0):
    """Return cheapest directed traversal route with OpenTaxi-style A* search.

    starts: iterable of (traversal, initial_cost)
    goals: set or dict {traversal: terminal_extra_cost}
    step_cost(t, t2, abs_turn): TarmacPilot safety/geometry cost callback
    signed_turn(t, t2): signed heading delta, right positive

    The right preference is deliberately limited to the FIRST meaningful fork.
    It is not a global 'always turn right' rule.  A left route remains possible
    when it is the only valid/safe connection or is materially better.
    """
    extra = goals if isinstance(goals, dict) else {g: 0.0 for g in goals}
    if not extra:
        return None
    goal_pts = _goal_points(net, extra)
    g_score = {}
    prev = {}
    first_state = set()
    heap = []
    serial = 0

    for tr, c0 in starts:
        try:
            c0 = float(c0)
            net.trav(*tr)
        except Exception:
            continue
        if c0 < g_score.get(tr, float('inf')):
            g_score[tr] = c0
            prev[tr] = None
            first_state.add(tr)
            serial += 1
            heapq.heappush(heap, (c0 + _heuristic(net, tr, goal_pts, h_weight), c0, serial, tr))

    best_goal = None
    best_total = float('inf')
    while heap:
        f, g, _, tr = heapq.heappop(heap)
        if g > g_score.get(tr, float('inf')) + 1e-9:
            continue
        if f >= best_total:
            break
        if g > max_cost:
            continue
        if tr in extra:
            total = g + float(extra[tr])
            if total < best_total:
                best_total, best_goal = total, tr
            continue

        t = net.trav(*tr)
        options = []                                # every way on from here: (traversal, its trav, signed turn)
        for ej, fwd in net.adj.get(t[7], ()):
            t2 = net.trav(ej, fwd)
            if ej == tr[0]:
                if fwd == tr[1] or t2[9]:
                    continue
                turn_signed = 180.0
            else:
                turn_signed = float(signed_turn(t, t2))
            options.append(((ej, fwd), t2, turn_signed))
        # A real fork = two or more ways on that are not a turn-around and not a runway.
        fork = [o for o in options if abs(o[2]) < 150.0 and not o[1][9]]
        for nxt, t2, turn_signed in options:
            turn = abs(turn_signed)
            inc = float(step_cost(t, t2, turn))
            if (prefer_right and fork_left_penalty > 0.0 and len(fork) >= 2 and turn_signed < -20.0
                    and not t2[9] and any(o[2] > turn_signed + 20.0 for o in fork)):
                inc += fork_left_penalty            # pilot rule: with two taxiways, always the right one
            # User rule: at an ambiguous initial split, default to the right/
            # direct lane.  Penalise only a genuine first LEFT event; once the
            # route is established the normal distance/turn/safety model wins.
            if (prefer_right and tr in first_state and turn_signed < -20.0
                    and first_left_penalty > 0.0):
                inc += first_left_penalty
            ng = g + inc
            if ng >= best_total or ng > max_cost:
                continue
            if ng + 1e-9 < g_score.get(nxt, float('inf')):
                g_score[nxt] = ng
                prev[nxt] = tr
                serial += 1
                heapq.heappush(heap, (ng + _heuristic(net, nxt, goal_pts, h_weight), ng, serial, nxt))

    if best_goal is None:
        return None
    path = []
    tr = best_goal
    while tr is not None:
        path.append(tr)
        tr = prev.get(tr)
    path.reverse()
    return path

"""Autonomous delivery robot on the Pakistan road network (Module 9, robotics, version 2).

The robot gets one or more destinations, plans with A* on the hourly traffic forecast, and drives city to city. It can only
SEE the roads leaving the city it is standing in. Some roads are secretly blocked (flood, accident, roadworks): it finds out
only when it arrives, then re-plans. It also has a limited fuel range and must refuel in a city (20 min) when the next leg
would not fit. Roads already closed by user reports are known from the start.
Baseline: the same trip planned with full knowledge of every closure, to show what limited sensing costs.
"""
import random

from . import community, realcity, routing

REFUEL_MIN = 20
FUEL_CITY_POP = 0.3        # cities with at least this many million people have a fuel station


def _legs(brain, start, goal, blocked, minute, dow, weather, cache):
    """A* path on the traffic at the current hour of the trip."""
    h = int(minute // 60)
    key = (h, tuple(sorted(blocked)))
    if key not in cache:
        f = brain.forecast((cache["h0"] + h) % 24, (dow + (cache["h0"] + h) // 24) % 7, weather)
        cache[key] = realcity.build_graph(f["load"], False, blocked, f["effects"])
    g = cache[key]
    return routing.astar(g, start, goal), g


def _path_km(path, km):
    return sum(km[realcity.edge_key(a, b)] for a, b in zip(path, path[1:]))


def _refuel_points(path, km, fuel, full):
    """Fewest refuel stops along the path (greedy: drive as far as the fuel allows, to a city with a fuel station)."""
    cum = [0.0]
    for x, y in zip(path, path[1:]):
        cum.append(cum[-1] + km[realcity.edge_key(x, y)])
    i, f, stops = 0, fuel, set()
    while i < len(path) - 1:
        j = max((k for k in range(i + 1, len(path)) if cum[k] - cum[i] <= f and (k == len(path) - 1 or realcity.POP[path[k]] >= FUEL_CITY_POP)), default=None)
        if j is None:
            return None
        if j == len(path) - 1:
            break
        stops.add(path[j]); i, f = j, full
    return stops


def _plan(brain, cur, goal, blocked, minute, dow, weather, cache, km, fuel, full):
    """(path, refuel cities on it); (None, None) when the goal cannot be reached with the fuel stations available."""
    r, _g = _legs(brain, cur, goal, blocked, minute, dow, weather, cache)
    if not r.get("found"):
        return None, None
    stops = _refuel_points(r["path"], km, fuel, full)
    return (r["path"], stops) if stops is not None else (None, None)


def simulate(brain, start, stops, hour=8, dow=1, weather="clear", seed=0, fuel_km=900, hazards=5):
    rng = random.Random(seed)
    edges = realcity.edge_table()
    km = {e["id"]: e["km"] for e in edges}
    try:
        _m, closed_known = community.effects()
    except Exception:
        closed_known = set()
    known = set(closed_known)
    pool = [e["id"] for e in edges if e["id"] not in known]
    cache = {"h0": hour}
    hidden = set()

    def run(known_blocked, sense):
        """One full trip. sense=True: hidden roads are discovered on arrival; False: the robot knows them all."""
        kb = set(known_blocked) | (set() if sense else hidden)
        cur, minute, fuel, km_total = start, 0.0, float(fuel_km), 0.0
        goals, traj, log, discovered, refuels, replans = list(stops), [{"city": cur, "t": 0, "fuel": round(fuel)}], [], [], [], 0
        first_plan = None
        guard = 0
        while goals and guard < 400:
            guard += 1
            goal = goals[0]
            if cur == goal:
                log.append({"t": round(minute), "type": "arrive", "city": cur}); goals.pop(0); continue
            path, fuel_stops = _plan(brain, cur, goal, kb, minute, dow, weather, cache, km, fuel, fuel_km)
            if path is None:
                log.append({"t": round(minute), "type": "stuck", "city": cur})
                return {"success": False, "traj": traj, "log": log, "minutes": round(minute), "km": round(km_total), "replans": replans,
                        "refuels": refuels, "discovered": discovered, "first_plan": first_plan}
            if first_plan is None:
                first_plan = [cur] + path[1:]
            blocked_ahead = False
            for nxt in path[1:]:
                eid = realcity.edge_key(cur, nxt)
                if sense:     # sensors see every road leaving this city
                    new = [e for e in hidden if cur in e.split("-") and e not in kb]
                    for e in new:
                        kb.add(e); discovered.append({"edge": e, "t": round(minute), "at": cur})
                        log.append({"type": "found", "t": round(minute), "city": cur, "edge": e})
                    if eid in kb:
                        replans += 1; blocked_ahead = True
                        log.append({"type": "replan", "t": round(minute), "city": cur})
                        break
                g = _legs(brain, cur, nxt, kb, minute, dow, weather, cache)[1]
                mins = next(m for n, m, i in g[cur] if n == nxt and i == eid)
                minute += mins; fuel -= km[eid]; km_total += km[eid]; cur = nxt
                traj.append({"city": cur, "t": round(minute), "fuel": round(fuel), "edge": eid})
                if cur != goal and (cur in fuel_stops or (realcity.POP[cur] >= FUEL_CITY_POP and fuel < 0.4 * fuel_km)):   # planned stop, or top up when low
                    minute += REFUEL_MIN; fuel = float(fuel_km); refuels.append({"city": cur, "t": round(minute)})
                    log.append({"type": "refuel", "t": round(minute), "city": cur})
                    traj.append({"city": cur, "t": round(minute), "fuel": round(fuel), "refuel": True})
            if blocked_ahead:
                continue
        return {"success": not goals, "traj": traj, "log": log, "minutes": round(minute), "km": round(km_total), "replans": replans,
                "refuels": refuels, "discovered": discovered, "first_plan": first_plan}

    first = (_legs(brain, start, stops[0], known, 0, dow, weather, cache)[0].get("path") or [start])
    for _ in range(40):    # choose hidden closures that leave the trip possible (a closure that cuts the country in two is no test)
        on_route = [realcity.edge_key(a, b) for a, b in zip(first[1:], first[2:])]       # not the first road: the robot sees that one at once
        on_route = [e for e in on_route if e in pool]
        hidden = set(rng.sample(on_route, min(2, len(on_route), hazards)))                # some closures lie on the planned route, so re-planning is needed
        hidden |= set(rng.sample([e for e in pool if e not in hidden], max(0, min(hazards - len(hidden), len(pool)))))
        ideal = run(known, False)
        if ideal["success"]:
            break
    real = run(known, True)
    return {"start": start, "stops": stops, "fuel_km": fuel_km, "hidden": sorted(hidden), "known_closed": sorted(known),
            "robot": real, "ideal": {"minutes": ideal["minutes"], "km": ideal["km"], "success": ideal["success"]},
            "extra_minutes": real["minutes"] - ideal["minutes"] if real["success"] and ideal["success"] else None}

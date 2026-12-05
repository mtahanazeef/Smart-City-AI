"""Module 4: Informed search and optimisation.
Hill Climbing, Greedy Best-First, A*, TSP (greedy + A*), 8-Queens, 8-Puzzle.
"""
import heapq
import itertools
import random
import time

from .common import heuristic, dijkstra_all, path_cost
from .m02_search import ucs, dfs


# ------------------------------ route finding ------------------------------
def greedy_best_first(graph, start, goal):
    """Always expands the node that *looks* closest to the goal (h only). Fast, not optimal."""
    t0 = time.perf_counter()
    pq, seen, order = [(heuristic(start, goal), [start])], set(), []
    while pq:
        _, path = heapq.heappop(pq)
        node = path[-1]
        if node in seen:
            continue
        seen.add(node)
        order.append(node)
        if node == goal:
            return {"path": path, "cost": path_cost(graph, path), "expanded": len(order), "order": order,
                    "hops": len(path) - 1, "time_us": round((time.perf_counter() - t0) * 1e6, 1)}
        for nb, _ in graph[node]:
            if nb not in seen:
                heapq.heappush(pq, (heuristic(nb, goal), path + [nb]))
    return {"path": None, "cost": None, "expanded": len(order), "order": order}


def astar(graph, start, goal):
    """f(n) = g(n) + h(n). Optimal because h is admissible."""
    t0 = time.perf_counter()
    pq, best_g, order = [(heuristic(start, goal), 0.0, [start])], {}, []
    while pq:
        f, g, path = heapq.heappop(pq)
        node = path[-1]
        if node in best_g and best_g[node] <= g:
            continue
        best_g[node] = g
        order.append(node)
        if node == goal:
            return {"path": path, "cost": round(g, 2), "expanded": len(order), "order": order,
                    "hops": len(path) - 1, "time_us": round((time.perf_counter() - t0) * 1e6, 1)}
        for nb, w in graph[node]:
            ng = g + w
            if nb not in best_g or ng < best_g[nb]:
                heapq.heappush(pq, (ng + heuristic(nb, goal), ng, path + [nb]))
    return {"path": None, "cost": None, "expanded": len(order), "order": order}


def hill_climb_route(graph, start, goal):
    """Start from a poor route (DFS) and repeatedly apply the best local
    improvement: replace a sub-segment of the route by a cheaper detour."""
    init = dfs(graph, start, goal)["path"]
    path, steps = list(init), [(list(init), path_cost(graph, init))]
    while True:
        best, best_cost = None, path_cost(graph, path)
        for i in range(len(path) - 2):
            for j in range(i + 2, len(path)):
                blocked = set(path) - {path[i], path[j]}
                seg = ucs(graph, path[i], path[j], blocked)["path"]
                if not seg:
                    continue
                cand = path[:i] + seg + path[j + 1:]
                c = path_cost(graph, cand)
                if c < best_cost - 1e-9:
                    best, best_cost = cand, c
        if best is None:
            break
        path = best
        steps.append((list(path), best_cost))
    return {"path": path, "cost": path_cost(graph, path), "initial": init,
            "initial_cost": path_cost(graph, init), "steps": steps}


# ----------------------------------- TSP -----------------------------------
def tsp_greedy(graph, start, stops):
    """Nearest-neighbour tour. Fast but can be far from optimal."""
    d = dijkstra_all(graph)
    todo, cur, tour, total = set(stops) - {start}, start, [start], 0.0
    while todo:
        nxt = min(todo, key=lambda x: d[cur][x])
        total += d[cur][nxt]
        tour.append(nxt)
        todo.remove(nxt)
        cur = nxt
    total += d[cur][start]
    tour.append(start)
    return {"tour": tour, "cost": round(total, 2)}


def tsp_astar(graph, start, stops):
    """Exact A* over states (current city, visited set). Use only for small instances.
    h = largest remaining shortest-path distance to an unvisited city (or back to start),
    which never overestimates the true remaining cost -> admissible."""
    d = dijkstra_all(graph)
    stops = sorted(set(stops) | {start})
    full = frozenset(stops)

    def h(cur, visited):
        rest = [x for x in stops if x not in visited]
        return max([d[cur][x] for x in rest] + [d[cur][start]]) if rest else d[cur][start]

    pq = [(h(start, frozenset([start])), 0.0, start, frozenset([start]), [start])]
    best, expanded = {}, 0
    while pq:
        f, g, cur, vis, tour = heapq.heappop(pq)
        key = (cur, vis)
        if key in best and best[key] <= g:
            continue
        best[key] = g
        expanded += 1
        if vis == full:
            total = g + d[cur][start]
            return {"tour": tour + [start], "cost": round(total, 2), "expanded": expanded}
        for nxt in stops:
            if nxt not in vis:
                ng = g + d[cur][nxt]
                heapq.heappush(pq, (ng + h(nxt, vis | {nxt}), ng, nxt, vis | {nxt}, tour + [nxt]))


def tsp_bruteforce(graph, start, stops):
    d = dijkstra_all(graph)
    others = [s for s in set(stops) if s != start]
    best = min(itertools.permutations(others),
               key=lambda p: d[start][p[0]] + sum(d[a][b] for a, b in zip(p, p[1:])) + d[p[-1]][start])
    tour = [start, *best, start]
    cost = sum(d[a][b] for a, b in zip(tour, tour[1:]))
    return {"tour": tour, "cost": round(cost, 2)}


# --------------------------------- 8 Queens --------------------------------
def queens_conflicts(state):
    n, c = len(state), 0
    for i in range(n):
        for j in range(i + 1, n):
            if state[i] == state[j] or abs(state[i] - state[j]) == j - i:
                c += 1
    return c


def eight_queens_hill_climbing(seed=1, n=8, max_restarts=200):
    """Steepest-ascent hill climbing with random restarts. State: queen column per row."""
    rng = random.Random(seed)
    total_steps = 0
    for restart in range(1, max_restarts + 1):
        state = [rng.randrange(n) for _ in range(n)]
        while True:
            cur = queens_conflicts(state)
            if cur == 0:
                return {"solution": state, "restarts": restart, "steps": total_steps}
            best, best_h = None, cur
            for r in range(n):
                for c in range(n):
                    if c != state[r]:
                        nxt = state[:]
                        nxt[r] = c
                        h = queens_conflicts(nxt)
                        if h < best_h:
                            best, best_h = nxt, h
            if best is None:  # stuck at local minimum -> restart
                break
            state = best
            total_steps += 1
    return {"solution": None, "restarts": max_restarts, "steps": total_steps}


# --------------------------------- 8 Puzzle --------------------------------
GOAL8 = (1, 2, 3, 4, 5, 6, 7, 8, 0)


def _manhattan(s):
    total = 0
    for i, v in enumerate(s):
        if v:
            gi = GOAL8.index(v)
            total += abs(i // 3 - gi // 3) + abs(i % 3 - gi % 3)
    return total


def _neighbours(s):
    z = s.index(0)
    r, c = divmod(z, 3)
    for dr, dc, name in ((-1, 0, "Up"), (1, 0, "Down"), (0, -1, "Left"), (0, 1, "Right")):
        nr, nc = r + dr, c + dc
        if 0 <= nr < 3 and 0 <= nc < 3:
            t = list(s)
            t[z], t[nr * 3 + nc] = t[nr * 3 + nc], t[z]
            yield tuple(t), name


def scramble_puzzle(moves=25, seed=4):
    rng, s = random.Random(seed), GOAL8
    for _ in range(moves):
        s = rng.choice(list(_neighbours(s)))[0]
    return s


def eight_puzzle_astar(start):
    pq, best, expanded = [(_manhattan(start), 0, start, [])], {}, 0
    while pq:
        f, g, s, moves = heapq.heappop(pq)
        if s in best and best[s] <= g:
            continue
        best[s] = g
        expanded += 1
        if s == GOAL8:
            return {"moves": moves, "length": g, "expanded": expanded}
        for ns, name in _neighbours(s):
            heapq.heappush(pq, (g + 1 + _manhattan(ns), g + 1, ns, moves + [name]))


def eight_puzzle_bfs_expanded(start):
    """Uninformed comparison: number of states BFS expands on the same puzzle."""
    from collections import deque
    q, seen, expanded = deque([(start, 0)]), {start}, 0
    while q:
        s, g = q.popleft()
        expanded += 1
        if s == GOAL8:
            return {"length": g, "expanded": expanded}
        for ns, _ in _neighbours(s):
            if ns not in seen:
                seen.add(ns)
                q.append((ns, g + 1))


THEORY_TABLE = [
    {"Algorithm": "BFS", "Complete": "Yes", "Optimal": "Fewest edges only", "Time": "O(b^d)", "Space": "O(b^d)"},
    {"Algorithm": "DFS", "Complete": "Yes (finite, visited set)", "Optimal": "No", "Time": "O(b^m)", "Space": "O(bm)"},
    {"Algorithm": "UCS", "Complete": "Yes", "Optimal": "Yes", "Time": "O(b^(1+C*/e))", "Space": "O(b^(1+C*/e))"},
    {"Algorithm": "Greedy Best-First", "Complete": "No (tree) / Yes (graph)", "Optimal": "No", "Time": "O(b^m)", "Space": "O(b^m)"},
    {"Algorithm": "A*", "Complete": "Yes", "Optimal": "Yes (admissible h)", "Time": "O(b^d) worst, far less in practice", "Space": "O(b^d)"},
    {"Algorithm": "Hill Climbing", "Complete": "No (local maxima)", "Optimal": "No", "Time": "O(steps)", "Space": "O(1)"},
]

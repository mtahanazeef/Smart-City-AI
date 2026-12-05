"""Route search on the real-world graph: BFS, DFS, UCS, Greedy best-first and A*.

Graph format: {node: [(neighbour, minutes, edge_id), ...]}  (see realcity.build_graph)
Every function returns the same dictionary so the algorithms can be compared fairly.
"""
import heapq
import time
from collections import deque

from .realcity import heuristic


def _out(path, g, expanded, order, t0, algo):
    if not path:
        return {"algo": algo, "found": False, "expanded": expanded, "order": order}
    cost = sum(dict((n, c) for n, c, _ in g[a])[b] for a, b in zip(path, path[1:]))
    return {"algo": algo, "found": True, "path": path, "minutes": round(cost, 2), "hops": len(path) - 1,
            "expanded": expanded, "order": order, "ms": round((time.perf_counter() - t0) * 1e3, 3)}


def bfs(g, s, t):
    t0, fr, seen, order = time.perf_counter(), deque([[s]]), {s}, []
    while fr:
        p = fr.popleft(); order.append(p[-1])
        if p[-1] == t:
            return _out(p, g, len(order), order, t0, "BFS")
        for n, _, _ in sorted(g[p[-1]]):
            if n not in seen:
                seen.add(n); fr.append(p + [n])
    return _out(None, g, len(order), order, t0, "BFS")


def dfs(g, s, t):
    t0, st, seen, order = time.perf_counter(), [[s]], set(), []
    while st:
        p = st.pop()
        if p[-1] in seen:
            continue
        seen.add(p[-1]); order.append(p[-1])
        if p[-1] == t:
            return _out(p, g, len(order), order, t0, "DFS")
        for n, _, _ in sorted(g[p[-1]], reverse=True):
            if n not in seen:
                st.append(p + [n])
    return _out(None, g, len(order), order, t0, "DFS")


def _best_first(g, s, t, f_of, algo):
    """Generic best-first search. f_of(g_cost, node) gives the priority."""
    t0, order, best = time.perf_counter(), [], {}
    pq = [(f_of(0.0, s), 0.0, [s])]
    while pq:
        _, cost, p = heapq.heappop(pq)
        n = p[-1]
        if n in best and best[n] <= cost:
            continue
        best[n] = cost; order.append(n)
        if n == t:
            return _out(p, g, len(order), order, t0, algo)
        for nb, w, _ in g[n]:
            nc = cost + w
            if nb not in best or nc < best[nb]:
                heapq.heappush(pq, (f_of(nc, nb), nc, p + [nb]))
    return _out(None, g, len(order), order, t0, algo)


def ucs(g, s, t):
    return _best_first(g, s, t, lambda c, n: c, "UCS")


def greedy(g, s, t):
    return _best_first(g, s, t, lambda c, n: heuristic(n, t), "Greedy")


def astar(g, s, t):
    return _best_first(g, s, t, lambda c, n: c + heuristic(n, t), "A*")


ALGOS = {"BFS": bfs, "DFS": dfs, "UCS": ucs, "Greedy": greedy, "A*": astar}


def tsp(g, start, stops):
    """Delivery tour over several stops: nearest-neighbour (greedy) vs exact A* over (city, visited) states."""
    import itertools
    pts = sorted(set(stops) | {start})
    d = {a: {b: (0.0 if a == b else ucs(g, a, b)["minutes"]) for b in pts} for a in pts}
    # greedy
    todo, cur, tour, cost = set(pts) - {start}, start, [start], 0.0
    while todo:
        nx = min(todo, key=lambda x: d[cur][x]); cost += d[cur][nx]; tour.append(nx); todo.remove(nx); cur = nx
    greedy_res = {"tour": tour + [start], "minutes": round(cost + d[cur][start], 2)}
    # exact A*: h = largest remaining distance (admissible)
    full = frozenset(pts)

    def h(c, vis):
        rest = [x for x in pts if x not in vis]
        return max([d[c][x] for x in rest] + [d[c][start]]) if rest else d[c][start]

    pq, best, exp = [(h(start, frozenset([start])), 0.0, start, frozenset([start]), [start])], {}, 0
    while pq:
        _, gc, c, vis, tr = heapq.heappop(pq)
        if best.get((c, vis), 1e18) <= gc:
            continue
        best[(c, vis)] = gc; exp += 1
        if vis == full:
            return greedy_res, {"tour": tr + [start], "minutes": round(gc + d[c][start], 2), "expanded": exp}
        for nx in pts:
            if nx not in vis:
                heapq.heappush(pq, (gc + d[c][nx] + h(nx, vis | {nx}), gc + d[c][nx], nx, vis | {nx}, tr + [nx]))

"""Module 2: Problem solving and uninformed search (BFS, DFS, UCS) + Vacuum World."""
import heapq
import time
from collections import deque


def _result(path, cost, expanded, order, t):
    return {"path": path, "cost": cost, "hops": (len(path) - 1) if path else None,
            "expanded": expanded, "order": order, "time_us": round(t * 1e6, 1)}


def bfs(graph, start, goal, blocked=frozenset()):
    """Fewest edges. Complete; optimal in number of edges."""
    t0 = time.perf_counter()
    frontier, seen, order = deque([[start]]), {start}, []
    while frontier:
        path = frontier.popleft()
        node = path[-1]
        order.append(node)
        if node == goal:
            cost = sum(dict(graph[a])[b] for a, b in zip(path, path[1:]))
            return _result(path, round(cost, 2), len(order), order, time.perf_counter() - t0)
        for nb, _ in sorted(graph[node]):
            if nb not in seen and nb not in blocked:
                seen.add(nb)
                frontier.append(path + [nb])
    return _result(None, None, len(order), order, time.perf_counter() - t0)


def dfs(graph, start, goal, blocked=frozenset()):
    """Explores deep first. Complete on finite graphs with a visited set; not optimal."""
    t0 = time.perf_counter()
    stack, seen, order = [[start]], set(), []
    while stack:
        path = stack.pop()
        node = path[-1]
        if node in seen:
            continue
        seen.add(node)
        order.append(node)
        if node == goal:
            cost = sum(dict(graph[a])[b] for a, b in zip(path, path[1:]))
            return _result(path, round(cost, 2), len(order), order, time.perf_counter() - t0)
        for nb, _ in sorted(graph[node], reverse=True):
            if nb not in seen and nb not in blocked:
                stack.append(path + [nb])
    return _result(None, None, len(order), order, time.perf_counter() - t0)


def ucs(graph, start, goal, blocked=frozenset()):
    """Uniform Cost Search = Dijkstra. Complete and optimal for non-negative costs."""
    t0 = time.perf_counter()
    pq, best, order = [(0.0, [start])], {}, []
    while pq:
        cost, path = heapq.heappop(pq)
        node = path[-1]
        if node in best:
            continue
        best[node] = cost
        order.append(node)
        if node == goal:
            return _result(path, round(cost, 2), len(order), order, time.perf_counter() - t0)
        for nb, w in graph[node]:
            if nb not in best and nb not in blocked:
                heapq.heappush(pq, (cost + w, path + [nb]))
    return _result(None, None, len(order), order, time.perf_counter() - t0)


# ------------------------------ Vacuum World -------------------------------
# State = (agent_location, dirt_in_A, dirt_in_B); actions: Left, Right, Suck.
def vacuum_actions(state):
    loc, a, b = state
    return ["Left", "Right", "Suck"]


def vacuum_result(state, action):
    loc, a, b = state
    if action == "Left":
        return ("A", a, b)
    if action == "Right":
        return ("B", a, b)
    if action == "Suck":
        return (loc, False if loc == "A" else a, False if loc == "B" else b)


def vacuum_goal(state):
    return not state[1] and not state[2]


def vacuum_solve(start=("A", True, True)):
    """BFS over the 8-state vacuum world; returns the action sequence."""
    frontier, seen = deque([(start, [])]), {start}
    while frontier:
        s, actions = frontier.popleft()
        if vacuum_goal(s):
            return actions, s
        for act in vacuum_actions(s):
            ns = vacuum_result(s, act)
            if ns not in seen:
                seen.add(ns)
                frontier.append((ns, actions + [act]))
    return None, None


def vacuum_all_states():
    return [(loc, a, b) for loc in "AB" for a in (True, False) for b in (True, False)]

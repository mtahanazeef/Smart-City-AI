"""Module 3: Adversarial search: Minimax and Alpha-Beta pruning.

Two games share one generic implementation:
  * TrafficDuel: two competing signal agents share a road and pick green times.
  * TicTacToe : standalone algorithm demonstration.
"""
import math
import time

INF = math.inf


# ------------------------------ generic algorithms -------------------------
def minimax(game, state, maximizing, counter):
    counter[0] += 1
    if game.terminal(state):
        return game.utility(state), None
    best_move = None
    if maximizing:
        value = -INF
        for a in game.actions(state):
            v, _ = minimax(game, game.result(state, a), False, counter)
            if v > value:
                value, best_move = v, a
    else:
        value = INF
        for a in game.actions(state):
            v, _ = minimax(game, game.result(state, a), True, counter)
            if v < value:
                value, best_move = v, a
    return value, best_move


def alphabeta(game, state, maximizing, alpha, beta, counter):
    counter[0] += 1
    if game.terminal(state):
        return game.utility(state), None
    best_move = None
    if maximizing:
        value = -INF
        for a in game.actions(state):
            v, _ = alphabeta(game, game.result(state, a), False, alpha, beta, counter)
            if v > value:
                value, best_move = v, a
            alpha = max(alpha, value)
            if alpha >= beta:
                break
    else:
        value = INF
        for a in game.actions(state):
            v, _ = alphabeta(game, game.result(state, a), True, alpha, beta, counter)
            if v < value:
                value, best_move = v, a
            beta = min(beta, value)
            if alpha >= beta:
                break
    return value, best_move


def compare(game, state, maximizing=True):
    """Run both algorithms and report nodes explored and time."""
    c1, c2 = [0], [0]
    t0 = time.perf_counter()
    v1, m1 = minimax(game, state, maximizing, c1)
    t1 = time.perf_counter()
    v2, m2 = alphabeta(game, state, maximizing, -INF, INF, c2)
    t2 = time.perf_counter()
    return {"minimax": {"value": v1, "move": m1, "nodes": c1[0], "ms": round((t1 - t0) * 1e3, 2)},
            "alphabeta": {"value": v2, "move": m2, "nodes": c2[0], "ms": round((t2 - t1) * 1e3, 2)},
            "saved_pct": round(100 * (1 - c2[0] / c1[0]), 1)}


def build_tree(game, state, maximizing, alpha=-INF, beta=INF, move=None):
    """Alpha-beta search that records the tree (including pruned branches)."""
    node = {"move": move, "max": maximizing, "children": [], "pruned": False}
    if game.terminal(state):
        node["value"] = game.utility(state)
        node["leaf"] = True
        return node
    node["leaf"] = False
    acts = game.actions(state)
    value = -INF if maximizing else INF
    for i, a in enumerate(acts):
        child = build_tree(game, game.result(state, a), not maximizing, alpha, beta, a)
        node["children"].append(child)
        if maximizing:
            value = max(value, child["value"])
            alpha = max(alpha, value)
        else:
            value = min(value, child["value"])
            beta = min(beta, value)
        if alpha >= beta:
            for rest in acts[i + 1:]:
                node["children"].append({"move": rest, "pruned": True, "children": [], "leaf": True,
                                         "max": not maximizing, "value": None})
            break
    node["value"] = value
    node["alpha"], node["beta"] = alpha, beta
    return node


def render_tree(node, depth=0, max_depth=3):
    """ASCII game tree. 'X' marks a pruned (never evaluated) branch."""
    pad = "    " * depth
    role = "MAX" if node["max"] else "MIN"
    mv = f"[{node['move']}] " if node["move"] is not None else ""
    if node.get("pruned"):
        return [f"{pad}{mv}  x PRUNED"]
    if node["leaf"]:
        return [f"{pad}{mv}leaf = {node['value']:.1f}"]
    lines = [f"{pad}{mv}{role} node, value = {node['value']:.1f}"]
    if depth >= max_depth:
        lines[0] += "  (subtree hidden)"
        return lines
    for c in node["children"]:
        lines += render_tree(c, depth + 1, max_depth)
    return lines


# ------------------------------ Game 1: traffic duel -----------------------
class TrafficDuel:
    """Agent A (MAX) and agent B (MIN) alternate choosing a green time (s) for
    their own intersection, over two rounds. Both feed one shared road, so if
    the combined green time exceeds the road capacity there is spill-back that
    reduces the flow of whoever is over-greedy.
    Utility = flow(A) - flow(B)."""
    GREEN = (20, 40, 60)
    CAPACITY = 80
    DEMAND_A, DEMAND_B = 28, 24
    RATE = 0.5  # vehicles/second of green

    def __init__(self, rounds=2):
        self.total_moves = 2 * rounds

    def actions(self, state):
        return list(self.GREEN)

    def result(self, state, action):
        return state + (action,)

    def terminal(self, state):
        return len(state) == self.total_moves

    def _flow(self, greens, other, demand):
        total = 0.0
        for g, o in zip(greens, other):
            served = min(demand, g * self.RATE)
            spill = max(0, g + o - self.CAPACITY) * 0.35
            total += max(0.0, served - spill)
        return total

    def utility(self, state):
        a, b = state[0::2], state[1::2]
        return self._flow(a, b, self.DEMAND_A) - self._flow(b, a, self.DEMAND_B)

    def initial(self):
        return ()


# ------------------------------ Game 2: tic-tac-toe ------------------------
class TicTacToe:
    LINES = [(0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6)]

    def winner(self, b):
        for i, j, k in self.LINES:
            if b[i] != " " and b[i] == b[j] == b[k]:
                return b[i]
        return None

    def terminal(self, state):
        b, _ = state
        return self.winner(b) is not None or " " not in b

    def utility(self, state):
        w = self.winner(state[0])
        return 1 if w == "X" else (-1 if w == "O" else 0)

    def actions(self, state):
        return [i for i, c in enumerate(state[0]) if c == " "]

    def result(self, state, action):
        b, p = state
        nb = b[:action] + p + b[action + 1:]
        return (nb, "O" if p == "X" else "X")

    @staticmethod
    def show(board):
        rows = [" | ".join(board[i:i + 3]) for i in (0, 3, 6)]
        return "\n---------\n".join(rows)


def tictactoe_state(board="         ", player="X"):
    return (board, player)

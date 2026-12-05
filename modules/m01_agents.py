"""Module 1: Introduction to AI and Intelligent Agents.

Four traffic-signal agent types (simple reflex, model-based, goal-based,
utility-based) plus a small knowledge base and the course-topic summary.
"""
from collections import deque

# Green-time choices in seconds
SHORT, NORMAL, LONG, PRIORITY = 15, 30, 60, 90


def density_label(density: float) -> str:
    return "Low" if density < 35 else ("Medium" if density < 70 else "High")


class SimpleReflexAgent:
    """Acts only on the current percept using condition-action rules."""
    name = "Simple Reflex Agent"

    def act(self, percept: dict) -> dict:
        if percept.get("emergency"):
            return {"green": PRIORITY, "reason": "Emergency vehicle detected -> priority"}
        lab = density_label(percept["density"])
        green = {"Low": SHORT, "Medium": NORMAL, "High": LONG}[lab]
        return {"green": green, "reason": f"{lab} traffic -> {green}s green"}


class ModelBasedReflexAgent:
    """Keeps an internal state (recent history) so it can react to trends."""
    name = "Model-Based Reflex Agent"

    def __init__(self):
        self.history = deque(maxlen=3)

    def act(self, percept: dict) -> dict:
        self.history.append(percept["density"])
        if percept.get("emergency"):
            return {"green": PRIORITY, "reason": "Emergency vehicle -> priority"}
        avg = sum(self.history) / len(self.history)
        trend = self.history[-1] - self.history[0]
        lab = density_label(avg)
        green = {"Low": SHORT, "Medium": NORMAL, "High": LONG}[lab]
        if trend > 15:
            green = min(green + 10, LONG)
            why = f"{lab} average density and it is rising (+{trend:.0f}) -> +10s"
        elif trend < -15:
            green = max(green - 10, SHORT)
            why = f"{lab} average density and it is falling ({trend:.0f}) -> -10s"
        else:
            why = f"{lab} average density, stable -> {green}s"
        return {"green": green, "reason": why}


class GoalBasedAgent:
    """Goal: clear the waiting queue within one cycle. Simulates options."""
    name = "Goal-Based Agent"
    discharge_rate = 0.5  # vehicles per second of green

    def act(self, percept: dict) -> dict:
        if percept.get("emergency"):
            return {"green": PRIORITY, "reason": "Goal: clear path for emergency vehicle"}
        queue = percept["vehicles"]
        best, best_left = None, 1e9
        for g in (SHORT, NORMAL, LONG):
            left = max(0.0, queue - self.discharge_rate * g)
            if left < best_left - 1e-9:
                best, best_left = g, left
        return {"green": best,
                "reason": f"Goal 'empty queue': {best}s leaves {best_left:.0f} of {queue} vehicles"}


class UtilityBasedAgent:
    """Chooses the action with the highest utility = -(delay cost) - (wasted-green cost)."""
    name = "Utility-Based Agent"
    discharge_rate = 0.5

    def utility(self, percept: dict, g: int) -> float:
        queue, waiting = percept["vehicles"], percept["waiting"]
        served = min(queue, self.discharge_rate * g)
        left = queue - served
        wasted = max(0.0, self.discharge_rate * g - queue)  # green with nobody left
        cross_delay = 0.03 * g * percept.get("cross_vehicles", 20)  # cost for the other road
        return -(left * (1 + waiting / 60)) - 1.5 * wasted - cross_delay

    def act(self, percept: dict) -> dict:
        if percept.get("emergency"):
            return {"green": PRIORITY, "reason": "Utility of emergency priority dominates"}
        scores = {g: self.utility(percept, g) for g in (SHORT, NORMAL, LONG)}
        g = max(scores, key=scores.get)
        return {"green": g, "reason": "Utilities " + ", ".join(f"{k}s={v:.1f}" for k, v in scores.items())}


AGENT_CLASSES = [SimpleReflexAgent, ModelBasedReflexAgent, GoalBasedAgent, UtilityBasedAgent]

PERCEPT_TABLE = [
    ("Low traffic", {"density": 15, "vehicles": 8, "waiting": 10, "cross_vehicles": 20}),
    ("Medium traffic", {"density": 50, "vehicles": 25, "waiting": 30, "cross_vehicles": 20}),
    ("High traffic", {"density": 85, "vehicles": 45, "waiting": 70, "cross_vehicles": 20}),
    ("Emergency vehicle", {"density": 50, "vehicles": 25, "waiting": 30, "cross_vehicles": 20, "emergency": True}),
]


def compare_agents() -> list:
    """Run every agent on the four standard situations (the table in the project brief)."""
    rows = []
    for label, percept in PERCEPT_TABLE:
        row = {"Traffic condition": label}
        for cls in AGENT_CLASSES:
            a = cls()
            if cls is ModelBasedReflexAgent:  # give it a short history first
                for d in (max(percept["density"] - 20, 0), max(percept["density"] - 10, 0)):
                    a.act({**percept, "density": d, "emergency": False})
            res = a.act(percept)
            row[a.name] = f"{res['green']}s"
        rows.append(row)
    return rows


# ---------------------------- Knowledge representation ---------------------
class KnowledgeBase:
    """Facts (propositions) and if-then rules, with a tiny forward chainer."""

    def __init__(self):
        self.facts = set()
        self.rules = []  # (frozenset(conditions), conclusion)

    def tell(self, fact):
        self.facts.add(fact)

    def add_rule(self, conditions, conclusion):
        self.rules.append((frozenset(conditions), conclusion))

    def infer(self):
        changed, derived = True, []
        while changed:
            changed = False
            for cond, concl in self.rules:
                if cond <= self.facts and concl not in self.facts:
                    self.facts.add(concl)
                    derived.append((sorted(cond), concl))
                    changed = True
        return derived


def demo_knowledge_base():
    kb = KnowledgeBase()
    kb.add_rule(["rain", "rush_hour"], "heavy_congestion")
    kb.add_rule(["accident_on_road"], "road_blocked")
    kb.add_rule(["road_blocked"], "reroute_needed")
    kb.add_rule(["heavy_congestion"], "extend_green_time")
    kb.add_rule(["ambulance_nearby"], "give_signal_priority")
    for f in ["rain", "rush_hour", "accident_on_road", "ambulance_nearby"]:
        kb.tell(f)
    return kb, kb.infer()


TOPIC_NOTES = [
    ("What is AI?", "Building systems that perceive, reason, learn and act to achieve goals."),
    ("History", "1950 Turing's paper; 1956 Dartmouth workshop; expert systems in the 1980s; "
                "machine learning boom in the 1990s-2000s; deep learning since 2012."),
    ("Turing Machine / Test", "Turing machine: abstract model of computation. Turing Test: a machine "
                              "passes if a human judge cannot tell it from a person in conversation."),
    ("Weak vs Strong AI", "Weak AI solves one task (our traffic system). Strong AI would match general human ability."),
    ("Neat vs Scruffy AI", "Neat: clean formal logic and provable methods. Scruffy: ad-hoc, pragmatic, "
                           "whatever works (e.g. heuristics, neural nets)."),
    ("GOFAI", "Good Old-Fashioned AI: symbolic rules and search, as in our expert system and A*."),
    ("Artificial Life", "Wet life (biochemistry), hard life (robots/hardware), soft life (software simulations)."),
    ("AI paradigms used here", "Symbolic (search, rules, fuzzy) + statistical (SVM, ANN) + "
                               "learning from reward (Q-learning)."),
]

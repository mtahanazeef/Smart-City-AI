"""Module 5: Expert system (with certainty factors) and fuzzy-logic signal control."""
import numpy as np
import skfuzzy as fuzz
from skfuzzy import control as ctrl


# ------------------------------ Expert system ------------------------------
class ExpertSystem:
    """Forward-chaining inference engine. Facts carry a certainty factor (0..1);
    each rule has its own CF; conclusion CF = rule CF * min(condition CFs)."""

    def __init__(self):
        self.rules = []

    def rule(self, name, conditions, conclusion, cf=1.0):
        self.rules.append({"name": name, "if": conditions, "then": conclusion, "cf": cf})

    def infer(self, facts: dict):
        """Forward chaining to a fixed point. In every pass each conclusion's CF is
        recomputed from scratch by combining the evidence of ALL applicable rules
        (CF = old + new*(1-old)), so no rule's evidence is ever counted twice."""
        base = dict(facts)
        derived, fired = {}, []
        for _ in range(len(self.rules) + 1):          # rule chains are acyclic -> converges
            known = {**derived, **base}
            new_derived, fired = {}, []
            for r in self.rules:
                if all(c in known for c in r["if"]):
                    cf = round(r["cf"] * min(known[c] for c in r["if"]), 3)
                    old = new_derived.get(r["then"], 0.0)
                    new_derived[r["then"]] = round(old + cf * (1 - old), 3)
                    fired.append(f"{r['name']}: IF {' AND '.join(r['if'])} THEN {r['then']} (CF {cf})")
            if new_derived == derived:
                break
            derived = new_derived
        return {**base, **derived}, fired


def build_traffic_expert_system():
    es = ExpertSystem()
    es.rule("R1", ["rain", "rush_hour"], "heavy_congestion", 0.9)
    es.rule("R2", ["accident_reported"], "road_blocked", 0.95)
    es.rule("R3", ["road_blocked"], "recommend_alternative_route", 0.9)
    es.rule("R4", ["heavy_congestion"], "extend_green_time", 0.8)
    es.rule("R5", ["ambulance_detected"], "give_signal_priority", 1.0)
    es.rule("R6", ["snow"], "reduce_speed_limit", 0.85)
    es.rule("R7", ["heavy_congestion", "road_blocked"], "send_traffic_police", 0.8)
    es.rule("R8", ["school_zone", "school_hours"], "short_cycle_pedestrian_priority", 0.9)
    es.rule("R9", ["big_event"], "heavy_congestion", 0.7)
    # Pakistan rules (expert assumptions, see modules/pk_factors.py)
    es.rule("R10", ["fog"], "reduce_speed_limit", 0.9)
    es.rule("R11", ["fog"], "switch_on_hazard_advisory", 0.85)
    es.rule("R12", ["monsoon"], "warn_flooded_underpasses", 0.8)
    es.rule("R13", ["monsoon", "rush_hour"], "heavy_congestion", 0.85)
    es.rule("R14", ["friday_prayer"], "extend_green_near_mosques", 0.8)
    return es


# ------------------------------ Fuzzy logic --------------------------------
_vehicles = ctrl.Antecedent(np.arange(0, 101, 1), "vehicles")
_density = ctrl.Antecedent(np.arange(0, 101, 1), "density")
_waiting = ctrl.Antecedent(np.arange(0, 121, 1), "waiting")
_green = ctrl.Consequent(np.arange(10, 91, 1), "green")

_vehicles["low"] = fuzz.trimf(_vehicles.universe, [0, 0, 35])
_vehicles["medium"] = fuzz.trimf(_vehicles.universe, [20, 50, 80])
_vehicles["high"] = fuzz.trimf(_vehicles.universe, [60, 100, 100])
_density["low"] = fuzz.trimf(_density.universe, [0, 0, 40])
_density["medium"] = fuzz.trimf(_density.universe, [25, 50, 75])
_density["high"] = fuzz.trimf(_density.universe, [60, 100, 100])
_waiting["short"] = fuzz.trimf(_waiting.universe, [0, 0, 40])
_waiting["medium"] = fuzz.trimf(_waiting.universe, [25, 60, 95])
_waiting["long"] = fuzz.trimf(_waiting.universe, [75, 120, 120])
_green["short"] = fuzz.trimf(_green.universe, [10, 10, 35])
_green["normal"] = fuzz.trimf(_green.universe, [25, 45, 65])
_green["long"] = fuzz.trimf(_green.universe, [55, 90, 90])

FUZZY_RULES_TEXT = [
    "IF density is LOW THEN green is SHORT",
    "IF density is MEDIUM THEN green is NORMAL",
    "IF density is HIGH THEN green is LONG",
    "IF vehicles is HIGH AND waiting is LONG THEN green is LONG",
    "IF vehicles is LOW AND waiting is SHORT THEN green is SHORT",
    "IF waiting is LONG THEN green is LONG",
    "IF vehicles is MEDIUM THEN green is NORMAL",
    "IF EMERGENCY is PRESENT THEN green is MAXIMUM (crisp override, immediate priority)",
]

_rules = [
    ctrl.Rule(_density["low"], _green["short"]),
    ctrl.Rule(_density["medium"], _green["normal"]),
    ctrl.Rule(_density["high"], _green["long"]),
    ctrl.Rule(_vehicles["high"] & _waiting["long"], _green["long"]),
    ctrl.Rule(_vehicles["low"] & _waiting["short"], _green["short"]),
    ctrl.Rule(_waiting["long"], _green["long"]),
    ctrl.Rule(_vehicles["medium"], _green["normal"]),
]
_system = ctrl.ControlSystem(_rules)


def fuzzy_green_time(vehicles, density, waiting, emergency=False):
    """Returns (green seconds, explanation dict)."""
    if emergency:
        return 90.0, {"mode": "EMERGENCY PRIORITY", "note": "Crisp override: immediate green"}
    v = float(np.clip(vehicles, 0, 100))
    d = float(np.clip(density, 0, 100))
    w = float(np.clip(waiting, 0, 120))
    sim = ctrl.ControlSystemSimulation(_system)
    sim.input["vehicles"], sim.input["density"], sim.input["waiting"] = v, d, w
    sim.compute()
    g = float(sim.output["green"])

    def mu(var, x, keys):
        return {k: round(float(fuzz.interp_membership(var.universe, var[k].mf, x)), 2) for k in keys}

    degrees = {"vehicles": mu(_vehicles, v, ("low", "medium", "high")),
               "density": mu(_density, d, ("low", "medium", "high")),
               "waiting": mu(_waiting, w, ("short", "medium", "long"))}
    return round(g, 1), {"mode": "FUZZY", "memberships": degrees}


def membership_figure():
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 4, figsize=(15, 3.2))
    for a, var in zip(ax, (_vehicles, _density, _waiting, _green)):
        for term in var.terms:
            a.plot(var.universe, var[term].mf, label=term, lw=2)
        a.set_title(var.label)
        a.legend(fontsize=8)
        a.set_ylim(-0.02, 1.05)
    fig.tight_layout()
    return fig


def surface_figure():
    """Green time as a function of density and waiting (vehicles fixed at 50)."""
    import matplotlib.pyplot as plt
    ds, ws = np.linspace(0, 100, 21), np.linspace(0, 120, 21)
    Z = np.array([[fuzzy_green_time(50, d, w)[0] for d in ds] for w in ws])
    fig, ax = plt.subplots(figsize=(5.5, 4))
    im = ax.contourf(ds, ws, Z, levels=12, cmap="viridis")
    fig.colorbar(im, label="green time (s)")
    ax.set_xlabel("density (%)")
    ax.set_ylabel("waiting time (s)")
    ax.set_title("Fuzzy control surface (vehicles = 50)")
    fig.tight_layout()
    return fig


def fuzzy_set_operations():
    """Union, intersection and complement of two fuzzy sets on the density axis."""
    x = np.arange(0, 101, 1)
    A = fuzz.trimf(x, [25, 50, 75])   # medium density
    B = fuzz.trimf(x, [60, 100, 100])  # high density
    return x, A, B, fuzz.fuzzy_or(x, A, x, B)[1], fuzz.fuzzy_and(x, A, x, B)[1], fuzz.fuzzy_not(A)


def set_ops_figure():
    import matplotlib.pyplot as plt
    x, A, B, U, I, C = fuzzy_set_operations()
    fig, ax = plt.subplots(1, 3, figsize=(12, 3))
    ax[0].plot(x, A, label="A: medium"); ax[0].plot(x, B, label="B: high"); ax[0].set_title("Sets A and B")
    ax[1].plot(x, U, "g", label="A OR B (max)"); ax[1].plot(x, I, "r", label="A AND B (min)"); ax[1].set_title("Union / Intersection")
    ax[2].plot(x, C, "m", label="NOT A"); ax[2].set_title("Complement of A")
    for a in ax:
        a.legend(fontsize=8); a.set_ylim(-0.02, 1.05)
    fig.tight_layout()
    return fig

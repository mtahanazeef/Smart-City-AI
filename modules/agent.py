"""The intelligent decision-making agent that ties the AI modules together (project architecture):

   real traffic data -> ANN congestion forecast -> congestion-aware routing (A*) /
   fuzzy signal control / expert-system alerts -> results for the website dashboard
"""
import json
import numpy as np
import pandas as pd

from . import common, realcity, routing
from .common import LEVELS, OUT_DIR
from .m05_expert_fuzzy import fuzzy_green_time, build_traffic_expert_system
from . import community, pk_factors
from .m07_ann import CongestionForecaster, MODEL_DIR, train_ann

WEATHER = {  # name -> (temperature C, rain mm/h, cloud cover %)
    "clear": (16.0, 0.0, 10.0), "cloudy": (14.0, 0.0, 90.0),
    "rain": (12.0, 3.0, 95.0), "snow": (-6.0, 0.0, 95.0),
    # Pakistan conditions: the ANN sees them as the closest weather it was trained on, then pk_factors adds the local effect
    "fog": (6.0, 0.0, 100.0), "monsoon": (30.0, 8.0, 100.0),
}
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


class SmartCityBrain:
    def __init__(self):
        self.df = common.load_data()
        self.capacity = float(self.df["traffic_volume"].quantile(0.99))
        self.typical = self.df.groupby(["dayofweek", "hour"])["traffic_volume"].median()
        path = MODEL_DIR / "ann.npz"
        if not path.exists():
            train_ann(self.df)
        self.ann = CongestionForecaster.load(path)
        self.expert = build_traffic_expert_system()
        self._rl = None

    # ------------------------------------------------------------ forecasting
    def typical_volume(self, hour, dow):
        return float(self.typical.loc[(dow, hour)])

    def forecast(self, hour, dow, weather="clear", volume=None, ramadan=False):
        """ANN: predicted congestion level of the NEXT hour -> probabilities + expected corridor load."""
        vol = self.typical_volume(hour, dow) if volume is None else float(volume)
        t, rain, clouds = WEATHER[weather]
        level, p = self.ann.predict_level(vol, hour, dow, t, rain, clouds)
        load = float(sum(pk * lk for pk, lk in zip(p, realcity.LOAD_LEVEL)))
        eff = pk_factors.conditions(hour, dow, weather, ramadan)
        load = min(1.1, load * eff["load_mult"])
        shown = max(0.0, min(1.0, vol / self.capacity * eff["load_mult"]))
        return {"volume_now": round(vol * eff["load_mult"]), "level": LEVELS[level], "probs": [round(float(x), 3) for x in p],
                "load": round(load, 3), "density_pct": round(100 * shown, 1), "effects": eff, "notes": eff["notes"]}

    def daily_forecast(self, dow, weather="clear", ramadan=False):
        out = []
        for h in range(24):
            f = self.forecast(h, dow, weather, None, ramadan)
            out.append({"hour": h, "volume": f["volume_now"], "level": f["level"], "load": f["load"], "probs": f["probs"]})
        return out

    # ----------------------------------------------------------------- routing
    def route(self, start, goal, algo="A*", hour=8, dow=1, weather="clear", volume=None,
              emergency=False, blocked=(), ramadan=False):
        f = self.forecast(hour, dow, weather, volume, ramadan)
        try:                                                    # live reports from users (see modules/community.py)
            mult, closed = community.effects()
        except Exception:                                       # a broken report database must never break routing
            mult, closed = {}, set()
        if mult or closed:
            f["effects"] = {**f["effects"], "edge_mult": mult}
            f["notes"] = list(f["notes"]) + [f"{len(mult) + len(closed)} road(s) have recent reports from other users and are slowed or closed."]
            blocked = sorted(set(blocked) | closed)
        g = realcity.build_graph(f["load"], emergency, blocked, f["effects"])
        res = routing.ALGOS[algo](g, start, goal)
        free = routing.astar(realcity.build_graph(0.0, emergency, blocked), start, goal)   # same trip with empty roads
        if res.get("found") and free.get("found"):
            res["free_flow_minutes"] = free["minutes"]
            res["delay_minutes"] = round(res["minutes"] - free["minutes"], 2)
            res["km"] = round(self._km(res["path"]), 1)
            res["edges"] = [realcity.edge_key(a, b) for a, b in zip(res["path"], res["path"][1:])]
        res["forecast"] = f
        return res

    @staticmethod
    def _km(path):
        km = {e["id"]: e["km"] for e in realcity.edge_table()}
        return sum(km[realcity.edge_key(a, b)] for a, b in zip(path, path[1:]))

    def departure_profile(self, start, goal, dow, weather="clear", ramadan=False, blocked=()):
        """Travel time if you leave at each hour of the day (conditions at departure are used for the whole trip)."""
        rows = []
        for h in range(24):
            r = self.route(start, goal, "A*", h, dow, weather, None, False, blocked, ramadan)
            if not r.get("found"):
                return {"found": False}
            rows.append({"hour": h, "minutes": round(r["minutes"], 1), "level": r["forecast"]["level"]})
        best = min(rows, key=lambda x: x["minutes"]); worst = max(rows, key=lambda x: x["minutes"])
        ok = sorted((x for x in rows if x["minutes"] <= best["minutes"] * 1.08), key=lambda x: x["hour"])
        return {"found": True, "hours": rows, "best": best, "worst": worst,
                "good_hours": [x["hour"] for x in ok]}

    def compare(self, start, goal, hour, dow, weather, volume=None, blocked=(), ramadan=False):
        rows = []
        for name in routing.ALGOS:
            r = self.route(start, goal, name, hour, dow, weather, volume, False, blocked, ramadan)
            if r.get("found"):
                rows.append({"algo": name, "path": r["path"], "minutes": r["minutes"], "km": r["km"],
                             "hops": r["hops"], "expanded": r["expanded"], "ms": r["ms"]})
        best = min(r["minutes"] for r in rows) if rows else None
        for r in rows:
            r["optimal"] = abs(r["minutes"] - best) < 1e-6
        return rows

    def delivery(self, start, stops, hour, dow, weather, volume=None, ramadan=False):
        f = self.forecast(hour, dow, weather, volume, ramadan)
        g = realcity.build_graph(f["load"], effects=f["effects"])
        greedy, exact = routing.tsp(g, start, stops)

        def roads(tour):                       # expand stop-to-stop legs into the actual road path
            full = [tour[0]]
            for a, b in zip(tour, tour[1:]):
                full += routing.ucs(g, a, b)["path"][1:]
            return full
        exact["path"], greedy["path"] = roads(exact["tour"]), roads(greedy["tour"])
        return {"greedy": greedy, "optimal": exact, "forecast": f,
                "saved_minutes": round(greedy["minutes"] - exact["minutes"], 2)}

    # ----------------------------------------------------------- signal control
    def signal(self, vehicles, density, waiting, emergency, hour, dow, weather,
               accident=False, big_event=False, ramadan=False):
        green, info = fuzzy_green_time(vehicles, density, waiting, emergency)
        f = self.forecast(hour, dow, weather, None, ramadan)
        weekday = dow < 5
        facts = {"rain": 1.0 if weather == "rain" else None, "snow": 1.0 if weather == "snow" else None,
                 "fog": 1.0 if weather == "fog" else None, "monsoon": 1.0 if weather == "monsoon" else None,
                 "friday_prayer": 0.9 if dow == 4 and 12 <= hour < 14 else None,
                 "rush_hour": 0.9 if weekday and (7 <= hour <= 9 or 16 <= hour <= 18) else None,
                 "accident_reported": 0.9 if accident else None, "ambulance_detected": 1.0 if emergency else None,
                 "big_event": 0.8 if big_event else None}
        facts = {k: v for k, v in facts.items() if v}
        derived, trace = self.expert.infer(facts)
        alerts = [{"action": k.replace("_", " "), "certainty": v} for k, v in derived.items()
                  if k not in facts and k not in ("heavy_congestion", "road_blocked")]
        return {"green_seconds": green, "fuzzy": info, "forecast": f, "alerts": alerts, "trace": trace,
                "facts": {k: v for k, v in derived.items() if k in ("heavy_congestion", "road_blocked")}}

    # -------------------------------------------------------------- analytics
    def analytics(self):
        d = self.df
        cap = self.capacity
        d = d.assign(density=100 * np.minimum(1, d.traffic_volume / cap))
        hourly = d.groupby("hour")["traffic_volume"].mean().round(0)
        heat = d.pivot_table(index="dayofweek", columns="hour", values="traffic_volume", aggfunc="mean").round(0)
        wk = d[d.dayofweek < 5].groupby("hour")["traffic_volume"].mean().round(0)
        we = d[d.dayofweek >= 5].groupby("hour")["traffic_volume"].mean().round(0)
        month = d.groupby("month")["traffic_volume"].mean().round(0)
        year = d.groupby("year")["traffic_volume"].agg(["mean", "count"]).round(0)
        metrics = json.loads((OUT_DIR / "metrics.json").read_text()) if (OUT_DIR / "metrics.json").exists() else {}
        top = hourly.sort_values(ascending=False).head(3)
        return {
            "rows": int(len(d)), "from": str(d.datetime.min().date()), "to": str(d.datetime.max().date()),
            "total_vehicles": int(d.traffic_volume.sum()), "avg_hourly": round(float(d.traffic_volume.mean())),
            "avg_density_pct": round(float(d.density.mean()), 1), "capacity": round(cap),
            "peak_hours": [{"hour": int(h), "avg": int(v)} for h, v in top.items()],
            "hourly": [int(v) for v in hourly.values], "weekday": [int(v) for v in wk.values],
            "weekend": [int(v) for v in we.values], "heatmap": [[int(x) for x in r] for r in heat.values],
            "monthly": [int(v) for v in month.values], "years": {int(k): int(v["mean"]) for k, v in year.iterrows()},
            "levels": {LEVELS[i]: int((d.level == i).sum()) for i in range(3)},
            "thresholds": [round(x) for x in d.attrs["thresholds"]],
            "models": {"SVM (same-hour level)": metrics.get("svm_accuracy"),
                       "ANN (next-hour level)": metrics.get("ann_accuracy"),
                       "Baseline: next = now": metrics.get("persistence_baseline")},
        }

    # ------------------------------------------------------ reinforcement learning
    def rl(self):
        if self._rl is None:
            cache = OUT_DIR / "rl_cache.json"
            if not cache.exists():
                from . import m08_rl as m
                agent, rewards = m.train(3000)
                summ = m.evaluate(agent)
                sm = m.smooth(rewards)
                cache.write_text(json.dumps({
                    "curve": [round(float(x), 1) for x in sm[::20]], "summary": summ.reset_index().to_dict("records"),
                    "decisions": m.example_decisions(agent), "episodes": len(rewards)}))
            self._rl = json.loads(cache.read_text())
        return self._rl

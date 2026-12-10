"""3-day traffic simulation data: hourly conditions for 72 hours plus a set of trips between cities.

This is a SIMULATION driven by the model's hourly forecast. It is not live vehicle tracking.
The vehicle mix and the trip pairs are assumptions (a simple gravity model: bigger and closer cities exchange more trips).
"""
import random

from . import community, realcity

SHORT_KM = 160           # trips shorter than this may be made by rickshaws and motorcycles too
DAY3 = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _pairs(n_long, n_short, seed=7):
    rng = random.Random(seed)
    cities = [c for c in realcity.NODES if realcity.POP[c] >= 0.25]
    cand = []
    for a in cities:
        for b in cities:
            if a < b:
                d = realcity.haversine_km(a, b)
                cand.append((a, b, d, realcity.POP[a] * realcity.POP[b] / max(d, 30) ** 1.2))
    long_ = [c for c in cand if c[2] > SHORT_KM]
    short = [c for c in cand if 25 <= c[2] <= SHORT_KM]

    def pick(pool, n):
        out, w = [], [c[3] for c in pool]
        for c in rng.choices(pool, weights=w, k=n * 3):
            if c not in out:
                out.append(c)
            if len(out) == n:
                break
        return out
    return pick(long_, n_long), pick(short, n_short)


def build(brain, dow, weather, ramadan):
    km = {e["id"]: e["km"] for e in realcity.edge_table()}
    edges = realcity.edge_table()
    try:
        cmult, _closed = community.effects()
    except Exception:
        cmult = {}
    hours = []
    for i in range(72):
        d, h = (dow + i // 24) % 7, i % 24
        f = brain.forecast(h, d, weather, None, ramadan)
        eff = {**f["effects"], "edge_mult": cmult}
        mult = {e["id"]: round(realcity.congestion_multiplier(f["load"], e["load_share"]) * realcity.road_factor(e, eff), 3)
                for e in edges}
        hours.append({"label": f"{DAY3[d]} {h:02d}:00", "dow": d, "hour": h, "density": f["density_pct"], "level": f["level"],
                      "mult": mult, "notes": f["notes"][:2]})
    long_, short = _pairs(60, 40)
    routes = []
    for a, b, d, _w in long_ + short:
        r = brain.route(a, b, "A*", 3, dow, "clear", None, False, (), False)     # night-time path = the road people would pick
        if not r.get("found"):
            continue
        ids = [realcity.edge_key(x, y) for x, y in zip(r["path"], r["path"][1:])]
        routes.append({"path": r["path"], "km": [km[x] for x in ids], "edges": ids, "short": d <= SHORT_KM,
                       "total": round(sum(km[x] for x in ids), 1)})
    return {"hours": hours, "routes": routes,
            "assumptions": "Trips between cities follow a gravity model (bigger, closer cities exchange more). The vehicle mix is assumed: "
                           "long trips are cars 50%, trucks 27% (double at night), buses 18%, motorcycles 5%; short trips add rickshaws (22%) and more motorcycles (30%). "
                           "The number of vehicles follows the model's hourly forecast."}

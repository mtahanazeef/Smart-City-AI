"""Module 10: Data-science integration.

Collection -> preprocessing -> analysis -> visualisation -> feeding the ML models.
Everything runs on the real I-94 hourly traffic data (see common.clean_data for the cleaning rules).
"""
import json
import sqlite3

import numpy as np
import pandas as pd

from . import common
from .common import OUT_DIR, ROOT, LEVELS, DAYS

DB = ROOT / "data" / "smartcity.db"
CACHE = OUT_DIR / "ds_report.json"


# ------------------------------------------------------------ 1. collection
def collect():
    """Load the raw CSV and store raw + cleaned data in a SQLite database."""
    raw = common.load_raw()
    clean = common.load_data()
    with sqlite3.connect(DB) as con:
        raw.drop(columns=["datetime"]).to_sql("traffic_raw", con, if_exists="replace", index=False)
        out = clean[["datetime", "hour", "dayofweek", "month", "year", "holiday", "temp_c", "rain_1h", "snow_1h",
                     "clouds_all", "traffic_volume", "level"]].copy()
        out["datetime"] = out["datetime"].astype(str)
        out.to_sql("traffic", con, if_exists="replace", index=False)
    return raw, clean


# ---------------------------------------------------------- 2. preprocessing
def preprocessing_report(raw, clean):
    rep = dict(clean.attrs["cleaning"])
    rep["steps"] = [
        {"step": "Remove duplicate timestamps", "found": rep["duplicate_timestamps"], "action": "keep first reading per hour"},
        {"step": "0 K temperature (sensor sentinel)", "found": rep["temp_zero_kelvin"], "action": "replace by that month's median"},
        {"step": "Rain above 100 mm/h (impossible)", "found": rep["rain_over_100mm"], "action": "set to 0"},
        {"step": "Zero-volume hours (outage)", "found": rep["zero_volume_hours"], "action": "drop"},
        {"step": "Missing hours in the 6-year span", "found": rep["missing_hours_in_span"], "action": "kept as gaps (not invented)"},
        {"step": "Derived features", "found": 4, "action": "day of week, temperature in C, congestion level, density % of capacity"},
    ]
    return rep


# --------------------------------------------------------------- 3. analysis
def analyse(clean):
    cap = float(clean["traffic_volume"].quantile(0.99))
    d = clean.assign(density=100 * np.minimum(1, clean["traffic_volume"] / cap))
    hourly = d.groupby("hour")["traffic_volume"].mean()
    heat = d.pivot_table(index="dayofweek", columns="hour", values="traffic_volume", aggfunc="mean")
    return {
        "total_vehicles": int(d["traffic_volume"].sum()), "avg_hourly": round(float(d["traffic_volume"].mean())),
        "avg_density_pct": round(float(d["density"].mean()), 1), "capacity_veh_per_h": round(cap),
        "peak_hours": [{"hour": int(h), "avg": int(v)} for h, v in hourly.sort_values(ascending=False).head(3).items()],
        "quietest_hour": int(hourly.idxmin()),
        "busiest_day": DAYS[int(d.groupby("dayofweek")["traffic_volume"].mean().idxmax())],
        "quietest_day": DAYS[int(d.groupby("dayofweek")["traffic_volume"].mean().idxmin())],
        "weekday_vs_weekend_pct": round(100 * (d[d.dayofweek < 5].traffic_volume.mean() / d[d.dayofweek >= 5].traffic_volume.mean() - 1)),
        "congestion_share": {LEVELS[i]: round(100 * float((d.level == i).mean()), 1) for i in range(3)},
        "rain_effect_pct": round(float(100 * (d[d.rain_1h > 0.5].traffic_volume.mean() / d[d.rain_1h == 0].traffic_volume.mean() - 1)), 1),
        "heatmap": heat.round(0).astype(int).values.tolist(),
    }


def sql_queries():
    """The same questions answered with SQL on the SQLite database (proves the data store works)."""
    q = {
        "Top 3 peak hours": "SELECT hour, ROUND(AVG(traffic_volume)) AS avg_veh FROM traffic GROUP BY hour ORDER BY avg_veh DESC LIMIT 3",
        "Average by day of week": "SELECT dayofweek, ROUND(AVG(traffic_volume)) AS avg_veh FROM traffic GROUP BY dayofweek ORDER BY dayofweek",
        "High-congestion share by year": "SELECT year, ROUND(100.0*SUM(level=2)/COUNT(*),1) AS pct_high FROM traffic GROUP BY year ORDER BY year",
        "Heavy rain vs dry (avg vehicles)": "SELECT rain_1h>2 AS heavy_rain, ROUND(AVG(traffic_volume)) AS avg_veh, COUNT(*) AS hours FROM traffic GROUP BY rain_1h>2",
    }
    with sqlite3.connect(DB) as con:
        return {name: pd.read_sql_query(sql, con).to_dict("records")
                for name, sql in q.items()}, q


# ------------------------------------------------- 4. data science -> machine learning
def feature_importance(clean, seed=0):
    """Which inputs matter for forecasting next-hour congestion? Permutation importance of a gradient-boosting model
    on a chronological split (train on the past, test on the future)."""
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.inspection import permutation_importance
    from .m07_ann import forecast_frame, feature_matrix, FEATURES
    d = forecast_frame(clean)
    X, y = feature_matrix(d), d["level_next"].values.astype(int)
    cut = int(len(X) * 0.8)
    model = HistGradientBoostingClassifier(max_iter=120, random_state=seed).fit(X[:cut], y[:cut])
    acc = float(model.score(X[cut:], y[cut:]))
    pi = permutation_importance(model, X[cut:], y[cut:], n_repeats=5, random_state=seed, n_jobs=1)
    imp = sorted(zip(FEATURES, pi.importances_mean), key=lambda t: -t[1])
    corr = pd.DataFrame(X[:, [0, 6, 7, 8]], columns=["volume_now", "temp_c", "rain_log", "clouds"]).assign(next_level=y).corr().round(2)
    return {"gradient_boosting_accuracy": round(acc, 4),
            "importance": [{"feature": f, "drop_in_accuracy": round(float(v), 4)} for f, v in imp],
            "correlation_with_next_level": corr["next_level"].drop("next_level").to_dict()}


def model_performance():
    path = OUT_DIR / "metrics.json"
    m = json.loads(path.read_text()) if path.exists() else {}
    return {"SVM (same-hour level)": m.get("svm_accuracy"), "ANN (next-hour level)": m.get("ann_accuracy"),
            "Baseline: next hour = this hour": m.get("persistence_baseline")}


def run_pipeline(use_cache=True):
    if use_cache and CACHE.exists():
        return json.loads(CACHE.read_text())
    raw, clean = collect()
    sql, queries = sql_queries()
    rep = {"preprocessing": preprocessing_report(raw, clean), "analysis": analyse(clean), "sql": sql, "sql_text": queries,
           "ml": feature_importance(clean), "models": model_performance(), "period": [str(clean.datetime.min().date()), str(clean.datetime.max().date())]}
    CACHE.write_text(json.dumps(rep, default=int))
    return rep


# ---------------------------------------------------------- 5. visualisation
def dashboard_figure(rep, clean):
    import matplotlib.pyplot as plt
    a = rep["analysis"]
    fig, ax = plt.subplots(2, 3, figsize=(15, 8))
    wk = clean[clean.dayofweek < 5].groupby("hour")["traffic_volume"].mean()
    we = clean[clean.dayofweek >= 5].groupby("hour")["traffic_volume"].mean()
    ax[0, 0].plot(wk, label="weekday", lw=2.5); ax[0, 0].plot(we, label="weekend", lw=2.5)
    ax[0, 0].set(title="Average traffic by hour", xlabel="hour", ylabel="vehicles/h"); ax[0, 0].legend()
    im = ax[0, 1].imshow(a["heatmap"], aspect="auto", cmap="Blues")
    ax[0, 1].set(title="Congestion pattern (day x hour)", xlabel="hour", yticks=range(7), yticklabels=[d[:3] for d in DAYS]); fig.colorbar(im, ax=ax[0, 1])
    ax[0, 2].bar(a["congestion_share"].keys(), a["congestion_share"].values(), color=["#2e9e5b", "#e0a100", "#d64545"])
    ax[0, 2].set(title="Share of hours by congestion level (%)")
    mon = clean.groupby("month")["traffic_volume"].mean()
    ax[1, 0].bar(mon.index, mon.values, color="#1a5fd0"); ax[1, 0].set(title="Average traffic by month", xlabel="month")
    imp = rep["ml"]["importance"][:6][::-1]
    ax[1, 1].barh([i["feature"] for i in imp], [i["drop_in_accuracy"] for i in imp], color="#e0a100")
    ax[1, 1].set(title="What matters for the forecast?\n(permutation importance)", xlabel="accuracy lost when shuffled")
    m = {k: v for k, v in rep["models"].items() if v}
    ax[1, 2].barh(list(m), [v * 100 for v in m.values()], color=["#1a5fd0", "#2e9e5b", "#9aa5b8"][:len(m)])
    ax[1, 2].set(title="Model performance (test accuracy %)", xlim=(0, 100))
    for i, v in enumerate(m.values()):
        ax[1, 2].text(v * 100 + 1, i, f"{v * 100:.1f}%", va="center")
    fig.suptitle(f"Traffic data-science report - {a['total_vehicles'] / 1e6:.0f} M vehicles, {rep['period'][0]} to {rep['period'][1]}", fontsize=14)
    fig.tight_layout()
    return fig

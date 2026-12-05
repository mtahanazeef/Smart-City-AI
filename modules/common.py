"""Shared helpers: dataset loading, feature engineering, and the city road map."""
from pathlib import Path
import heapq
import math

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data" / "traffic.csv"
OUT_DIR = ROOT / "outputs"
OUT_DIR.mkdir(exist_ok=True)

LEVELS = ["Low", "Medium", "High"]
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


# --------------------------------------------------------------------------
# Real traffic dataset: Metro Interstate (I-94) hourly traffic volume
# --------------------------------------------------------------------------
def load_raw() -> pd.DataFrame:
    df = pd.read_csv(DATA_FILE)
    df = df.drop(columns=[c for c in df.columns if c.startswith("Unnamed")], errors="ignore")
    df["datetime"] = pd.to_datetime(df["date"] + " " + df["time"])
    return df


def clean_data(df: pd.DataFrame):
    """Fix the real data-quality problems found in the raw I-94 file. Returns (clean_df, report)."""
    rep = {"rows_raw": int(len(df))}
    df = df.sort_values("datetime").copy()
    rep["duplicate_timestamps"] = int(df["datetime"].duplicated().sum())
    df = df.drop_duplicates("datetime", keep="first")                  # several weather rows share one hour
    bad_temp = df["temp"] <= 0                                          # 0 K = sensor sentinel
    rep["temp_zero_kelvin"] = int(bad_temp.sum())
    df.loc[bad_temp, "temp"] = np.nan
    df["temp"] = df["temp"].fillna(df.groupby("month")["temp"].transform("median"))
    bad_rain = df["rain_1h"] > 100                                      # physically impossible mm per hour
    rep["rain_over_100mm"] = int(bad_rain.sum())
    df.loc[bad_rain, "rain_1h"] = 0.0
    zero = df["traffic_volume"] == 0                                    # sensor outage, not an empty highway
    rep["zero_volume_hours"] = int(zero.sum())
    df = df[~zero]
    full = pd.date_range(df["datetime"].min(), df["datetime"].max(), freq="h")
    rep["rows_clean"] = int(len(df))
    rep["missing_hours_in_span"] = int(len(full) - len(df))             # gaps are kept as gaps (not invented)
    return df.reset_index(drop=True), rep


def load_data() -> pd.DataFrame:
    df, rep = clean_data(load_raw())
    df["dayofweek"] = df["datetime"].dt.dayofweek
    df["temp_c"] = df["temp"] - 273.15
    q1, q2 = df["traffic_volume"].quantile([1 / 3, 2 / 3])
    df["level"] = np.where(df.traffic_volume <= q1, 0, np.where(df.traffic_volume <= q2, 1, 2))
    df.attrs["thresholds"] = (float(q1), float(q2))
    df.attrs["cleaning"] = rep
    return df


def make_features(df: pd.DataFrame, columns=None) -> pd.DataFrame:
    """Cyclic time features + weather. Traffic volume itself is NOT a feature
    (the label is derived from it, so using it would leak the answer)."""
    X = pd.DataFrame(index=df.index)
    X["hour_sin"] = np.sin(2 * np.pi * df["hour"] / 24)
    X["hour_cos"] = np.cos(2 * np.pi * df["hour"] / 24)
    X["dow_sin"] = np.sin(2 * np.pi * df["dayofweek"] / 7)
    X["dow_cos"] = np.cos(2 * np.pi * df["dayofweek"] / 7)
    X["month_sin"] = np.sin(2 * np.pi * df["month"] / 12)
    X["month_cos"] = np.cos(2 * np.pi * df["month"] / 12)
    X["is_weekend"] = (df["dayofweek"] >= 5).astype(int)
    X["holiday"] = (df["holiday"] > 0).astype(int)
    X["temp_c"] = df["temp_c"]
    X["rain_1h"] = np.log1p(df["rain_1h"])
    X["snow_1h"] = df["snow_1h"] * 100
    X["clouds_all"] = df["clouds_all"] / 100
    w = pd.get_dummies(df["weather_main"], prefix="weather").astype(int)
    X = pd.concat([X, w], axis=1)
    if columns is not None:
        X = X.reindex(columns=columns, fill_value=0)
    return X


# --------------------------------------------------------------------------
# City road map (weighted undirected graph, costs = travel minutes)
# --------------------------------------------------------------------------
COORDS = {
    "A": (2, 4), "B": (1, 3), "C": (3, 3), "D": (1, 2), "E": (3, 2),
    "F": (2, 1), "G": (2, 0), "H": (4, 1), "I": (0, 1), "J": (4, 3),
}
PLACE_NAMES = {
    "A": "City Hall", "B": "Hospital", "C": "Market", "D": "Station",
    "E": "Downtown", "F": "Stadium", "G": "Airport", "H": "Port",
    "I": "University", "J": "Industrial Zone",
}
# (u, v, congestion multiplier >= 1). Cost = euclidean length * multiplier * 5 min.
_EDGES = [
    ("A", "B", 1.2), ("A", "C", 1.0), ("B", "D", 1.0), ("C", "E", 1.5),
    ("D", "E", 1.0), ("D", "F", 1.3), ("E", "F", 1.1), ("F", "G", 1.0),
    ("C", "J", 1.1), ("J", "H", 1.4), ("E", "H", 1.2), ("H", "G", 1.6),
    ("D", "I", 1.5), ("I", "G", 1.3),
]


def euclid(a: str, b: str) -> float:
    (x1, y1), (x2, y2) = COORDS[a], COORDS[b]
    return math.hypot(x1 - x2, y1 - y2)


def heuristic(a: str, b: str) -> float:
    """Straight-line time at free-flow speed. Admissible and consistent because
    every real edge costs at least this much."""
    return euclid(a, b) * 5.0


def build_city(extra_cost: dict | None = None) -> dict:
    """Return adjacency dict {node: [(neighbour, cost), ...]}.
    extra_cost maps node -> multiplier applied to every edge touching that node
    (used to model predicted congestion)."""
    extra_cost = extra_cost or {}
    adj = {n: [] for n in COORDS}
    for u, v, m in _EDGES:
        f = max(extra_cost.get(u, 1.0), extra_cost.get(v, 1.0))
        c = round(euclid(u, v) * m * 5.0 * f, 2)
        adj[u].append((v, c))
        adj[v].append((u, c))
    return adj


def edge_list():
    return [(u, v) for u, v, _ in _EDGES]


def path_cost(graph: dict, path: list) -> float:
    total = 0.0
    for a, b in zip(path, path[1:]):
        total += dict(graph[a])[b]
    return round(total, 2)


def dijkstra_all(graph: dict) -> dict:
    """All-pairs shortest path costs (used by the TSP module)."""
    dist = {}
    for s in graph:
        d = {s: 0.0}
        pq = [(0.0, s)]
        while pq:
            c, u = heapq.heappop(pq)
            if c > d.get(u, 1e18):
                continue
            for v, w in graph[u]:
                if c + w < d.get(v, 1e18):
                    d[v] = c + w
                    heapq.heappush(pq, (c + w, v))
        dist[s] = d
    return dist

"""Module 6: Machine learning - SVM (supervised) and K-Means (unsupervised)."""
import json
import time

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import accuracy_score, confusion_matrix, classification_report
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from .common import LEVELS, OUT_DIR, make_features


def train_svm(df, n_train=12000, seed=42):
    X = make_features(df)
    y = df["level"].values
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, random_state=seed, stratify=y)
    rng = np.random.RandomState(seed)
    idx = rng.choice(len(Xtr), size=min(n_train, len(Xtr)), replace=False)
    scaler = StandardScaler().fit(Xtr.iloc[idx])
    t0 = time.perf_counter()
    model = SVC(kernel="rbf", C=3.0, gamma="scale").fit(scaler.transform(Xtr.iloc[idx]), ytr[idx])
    fit_s = time.perf_counter() - t0
    pred = model.predict(scaler.transform(Xte))
    acc = accuracy_score(yte, pred)
    res = {
        "accuracy": round(float(acc), 4),
        "train_rows": int(len(idx)), "test_rows": int(len(yte)),
        "fit_seconds": round(fit_s, 1),
        "confusion": confusion_matrix(yte, pred).tolist(),
        "report": classification_report(yte, pred, target_names=LEVELS, output_dict=True),
        "n_support_vectors": int(model.n_support_.sum()),
    }
    return model, scaler, res


def svm_boundary_data(df, seed=0, n=3000):
    """Two-feature SVM (hour, day-of-week) so the decision regions can be drawn."""
    d = df.sample(n=n, random_state=seed)
    X = d[["hour", "dayofweek"]].values.astype(float)
    y = d["level"].values
    sc = StandardScaler().fit(X)
    m = SVC(kernel="rbf", C=5, gamma="scale").fit(sc.transform(X), y)
    hh, dd = np.meshgrid(np.linspace(0, 23, 200), np.linspace(0, 6, 120))
    Z = m.predict(sc.transform(np.c_[hh.ravel(), dd.ravel()])).reshape(hh.shape)
    return X, y, hh, dd, Z, float(m.score(sc.transform(X), y))


def kmeans_patterns(df, k=3, seed=0):
    d = df.copy()
    feats = d[["hour", "dayofweek", "traffic_volume"]].values.astype(float)
    sc = StandardScaler().fit(feats)
    km = KMeans(n_clusters=k, n_init=10, random_state=seed).fit(sc.transform(feats))
    d["cluster"] = km.labels_
    summary = d.groupby("cluster").agg(rows=("hour", "size"), mean_volume=("traffic_volume", "mean"),
                                       mean_hour=("hour", "mean"), weekend_share=("dayofweek", lambda s: (s >= 5).mean()))
    summary = summary.sort_values("mean_volume").round(1)
    summary["pattern"] = ["Quiet (night / off-peak)", "Moderate (daytime)", "Busy (commute peaks)"][:len(summary)] if k == 3 else ""
    return d, summary


def save_metrics(update: dict):
    path = OUT_DIR / "metrics.json"
    data = json.loads(path.read_text()) if path.exists() else {}
    data.update(update)
    path.write_text(json.dumps(data, indent=2))
    return data


def load_metrics():
    path = OUT_DIR / "metrics.json"
    return json.loads(path.read_text()) if path.exists() else {}

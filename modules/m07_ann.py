"""Module 7: Artificial Neural Networks (perceptron + multi-layer network with backpropagation).

Everything is written in plain NumPy so that each step the course asks for is visible:
input / hidden / output layers, activation functions, forward propagation,
backpropagation, weight adjustment and model accuracy.

Task: predict NEXT-HOUR congestion level (Low / Medium / High) from the current
traffic volume, time of day, day of week and weather.  (The real I-94 dataset has
no speed or occupancy sensor columns, so current volume + time + weather are used.)
"""
import numpy as np
import pandas as pd

from .common import LEVELS, OUT_DIR

MODEL_DIR = OUT_DIR / "models"
MODEL_DIR.mkdir(exist_ok=True)
FEATURES = ["volume_now", "hour_sin", "hour_cos", "dow_sin", "dow_cos", "is_weekend",
            "temp_c", "rain_log", "clouds"]


# ------------------------------ data preparation ---------------------------
def forecast_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Pair every hour with the congestion level one hour later (when that hour exists)."""
    d = df.drop_duplicates("datetime").sort_values("datetime").reset_index(drop=True)
    nxt = d.set_index("datetime")["level"]
    d["level_next"] = (d["datetime"] + pd.Timedelta(hours=1)).map(nxt)
    d = d.dropna(subset=["level_next"]).copy()
    d["level_next"] = d["level_next"].astype(int)
    return d


def feature_matrix(d: pd.DataFrame) -> np.ndarray:
    return np.column_stack([
        d["traffic_volume"].values,
        np.sin(2 * np.pi * d["hour"] / 24), np.cos(2 * np.pi * d["hour"] / 24),
        np.sin(2 * np.pi * d["dayofweek"] / 7), np.cos(2 * np.pi * d["dayofweek"] / 7),
        (d["dayofweek"] >= 5).astype(float),
        d["temp_c"].values, np.log1p(d["rain_1h"].values), d["clouds_all"].values,
    ]).astype(float)


# ------------------------------ perceptron ---------------------------------
class Perceptron:
    """Single artificial neuron: y = step(w.x + b), trained with the perceptron rule
    w <- w + lr * (target - output) * x."""

    def __init__(self, n_inputs, lr=0.1, seed=0):
        rng = np.random.RandomState(seed)
        self.w, self.b, self.lr = rng.randn(n_inputs) * 0.1, 0.0, lr

    def predict(self, X):
        return (X @ self.w + self.b > 0).astype(int)

    def fit(self, X, y, epochs=30):
        hist = []
        for _ in range(epochs):
            errors = 0
            for xi, ti in zip(X, y):
                err = ti - int(xi @ self.w + self.b > 0)
                if err:
                    self.w += self.lr * err * xi
                    self.b += self.lr * err
                    errors += 1
            hist.append(errors)
            if errors == 0:
                break
        return hist


# ------------------------------ multi-layer network ------------------------
class NeuralNetwork:
    """Fully connected network: [inputs] -> ReLU hidden layers -> softmax output."""

    def __init__(self, sizes, seed=0):
        rng = np.random.RandomState(seed)
        self.sizes = list(sizes)
        self.W = [rng.randn(a, b) * np.sqrt(2.0 / a) for a, b in zip(sizes[:-1], sizes[1:])]  # He init
        self.b = [np.zeros(b) for b in sizes[1:]]
        self.vW = [np.zeros_like(w) for w in self.W]
        self.vb = [np.zeros_like(b) for b in self.b]

    # activation functions --------------------------------------------------
    @staticmethod
    def relu(z):
        return np.maximum(0.0, z)

    @staticmethod
    def softmax(z):
        e = np.exp(z - z.max(axis=1, keepdims=True))
        return e / e.sum(axis=1, keepdims=True)

    # forward propagation ---------------------------------------------------
    def forward(self, X):
        """Returns the list of layer activations [a0=X, a1, ..., aL=probabilities]."""
        acts = [X]
        for i, (W, b) in enumerate(zip(self.W, self.b)):
            z = acts[-1] @ W + b
            acts.append(self.softmax(z) if i == len(self.W) - 1 else self.relu(z))
        return acts

    def predict_proba(self, X):
        return self.forward(X)[-1]

    def predict(self, X):
        return self.predict_proba(X).argmax(axis=1)

    # loss + backpropagation ------------------------------------------------
    @staticmethod
    def loss(probs, y):
        return float(-np.mean(np.log(probs[np.arange(len(y)), y] + 1e-12)))

    def gradients(self, X, y):
        """Backpropagation: propagate the error from the output layer back to the input."""
        acts = self.forward(X)
        n = len(y)
        delta = acts[-1].copy()
        delta[np.arange(n), y] -= 1.0
        delta /= n                                  # d(loss)/d(z_output) for softmax + cross-entropy
        gW, gb = [None] * len(self.W), [None] * len(self.b)
        for i in reversed(range(len(self.W))):
            gW[i] = acts[i].T @ delta
            gb[i] = delta.sum(axis=0)
            if i > 0:
                delta = (delta @ self.W[i].T) * (acts[i] > 0)   # ReLU derivative
        return gW, gb

    # weight adjustment -----------------------------------------------------
    def step(self, gW, gb, lr, momentum=0.9, l2=1e-4):
        for i in range(len(self.W)):
            self.vW[i] = momentum * self.vW[i] - lr * (gW[i] + l2 * self.W[i])
            self.vb[i] = momentum * self.vb[i] - lr * gb[i]
            self.W[i] += self.vW[i]
            self.b[i] += self.vb[i]

    def fit(self, X, y, Xv=None, yv=None, epochs=60, lr=0.03, batch=128, seed=0):
        rng = np.random.RandomState(seed)
        hist = {"loss": [], "train_acc": [], "val_acc": []}
        for _ in range(epochs):
            idx = rng.permutation(len(X))
            for s in range(0, len(X), batch):
                b = idx[s:s + batch]
                gW, gb = self.gradients(X[b], y[b])
                self.step(gW, gb, lr)
            hist["loss"].append(self.loss(self.predict_proba(X), y))
            hist["train_acc"].append(float((self.predict(X) == y).mean()))
            if Xv is not None:
                hist["val_acc"].append(float((self.predict(Xv) == yv).mean()))
        return hist

    def numerical_gradient_error(self, X, y, eps=1e-5):
        """Gradient check: compare backprop with finite differences (should be ~1e-8 or smaller)."""
        gW, _ = self.gradients(X, y)
        worst = 0.0
        for i in range(len(self.W)):
            for _ in range(5):
                r, c = np.random.randint(self.W[i].shape[0]), np.random.randint(self.W[i].shape[1])
                old = self.W[i][r, c]
                self.W[i][r, c] = old + eps
                lp = self.loss(self.predict_proba(X), y)
                self.W[i][r, c] = old - eps
                lm = self.loss(self.predict_proba(X), y)
                self.W[i][r, c] = old
                num = (lp - lm) / (2 * eps)
                worst = max(worst, abs(num - gW[i][r, c]) / max(1e-8, abs(num) + abs(gW[i][r, c])))
        return worst


# ------------------------------ trained forecaster -------------------------
class CongestionForecaster:
    """Bundles the scaler and the trained network so it can be saved and reused."""

    def __init__(self, net, mean, std):
        self.net, self.mean, self.std = net, mean, std

    def predict_proba(self, X):
        return self.net.predict_proba((np.asarray(X, float) - self.mean) / self.std)

    def predict_level(self, volume_now, hour, dow, temp_c=15.0, rain_1h=0.0, clouds=40.0):
        x = np.array([[volume_now, np.sin(2 * np.pi * hour / 24), np.cos(2 * np.pi * hour / 24),
                       np.sin(2 * np.pi * dow / 7), np.cos(2 * np.pi * dow / 7), float(dow >= 5),
                       temp_c, np.log1p(rain_1h), clouds]])
        p = self.predict_proba(x)[0]
        return int(p.argmax()), p

    def save(self, path=MODEL_DIR / "ann.npz"):
        np.savez(path, sizes=self.net.sizes, mean=self.mean, std=self.std,
                 **{f"W{i}": w for i, w in enumerate(self.net.W)}, **{f"b{i}": b for i, b in enumerate(self.net.b)})

    @classmethod
    def load(cls, path=MODEL_DIR / "ann.npz"):
        z = np.load(path)
        net = NeuralNetwork(list(z["sizes"]))
        net.W = [z[f"W{i}"] for i in range(len(net.W))]
        net.b = [z[f"b{i}"] for i in range(len(net.b))]
        return cls(net, z["mean"], z["std"])


def train_ann(df, hidden=(16, 8), epochs=60, seed=0, save=True):
    """Chronological split (first 80% of time = train, last 20% = test) so the model is
    evaluated on the 'future', which is how it would be used."""
    d = forecast_frame(df)
    X, y = feature_matrix(d), d["level_next"].values.astype(int)
    cut = int(len(X) * 0.8)
    mean, std = X[:cut].mean(0), X[:cut].std(0) + 1e-9
    Xtr, Xte = (X[:cut] - mean) / std, (X[cut:] - mean) / std
    ytr, yte = y[:cut], y[cut:]
    net = NeuralNetwork([X.shape[1], *hidden, 3], seed=seed)
    hist = net.fit(Xtr, ytr, Xte, yte, epochs=epochs, seed=seed)
    pred = net.predict(Xte)
    conf = np.zeros((3, 3), int)
    for t, p in zip(yte, pred):
        conf[t, p] += 1
    # baselines for an honest comparison
    persistence = float((d["level"].values[cut:] == yte).mean())      # "next hour = this hour"
    majority = float((yte == np.bincount(ytr).argmax()).mean())          # "always predict the commonest class"
    model = CongestionForecaster(net, mean, std)
    if save:
        model.save()
    res = {"accuracy": round(float((pred == yte).mean()), 4), "train_accuracy": round(hist["train_acc"][-1], 4),
           "persistence_baseline": round(persistence, 4), "majority_baseline": round(majority, 4),
           "confusion": conf.tolist(), "train_rows": int(cut), "test_rows": int(len(yte)),
           "architecture": net.sizes, "epochs": epochs}
    return model, hist, res


def perceptron_demo(df, seed=0):
    """Single neuron separating Low vs High traffic from (volume, hour_cos) - a linearly separable toy case."""
    d = forecast_frame(df)
    d = d[d["level"].isin([0, 2])].sample(3000, random_state=seed)
    X = np.column_stack([d["traffic_volume"], np.cos(2 * np.pi * d["hour"] / 24)]).astype(float)
    y = (d["level"].values == 2).astype(int)
    mu, sd = X.mean(0), X.std(0)
    Xs = (X - mu) / sd
    p = Perceptron(2, seed=seed)
    hist = p.fit(Xs, y, epochs=40)
    return Xs, y, p, hist, float((p.predict(Xs) == y).mean())


def one_update_demo(df, seed=0):
    """Shows forward propagation and ONE weight adjustment on a tiny 3-4-3 network."""
    d = forecast_frame(df).sample(1, random_state=seed)
    x = feature_matrix(d)[:, [0, 1, 2]]
    x = (x - np.array([3300.0, 0, 0])) / np.array([1950.0, 1, 1])
    y = d["level_next"].values.astype(int)
    net = NeuralNetwork([3, 4, 3], seed=1)
    acts = net.forward(x)
    before = net.W[0].copy()
    gW, gb = net.gradients(x, y)
    net.step(gW, gb, lr=0.5, momentum=0.0, l2=0.0)
    loss_after = net.loss(net.predict_proba(x), y)
    return {"input": x[0].round(3).tolist(), "hidden": acts[1][0].round(3).tolist(),
            "output": acts[2][0].round(3).tolist(), "target": LEVELS[int(y[0])],
            "loss_before": round(net.loss(acts[2], y), 4), "loss_after": round(loss_after, 4),
            "weights_before": before[0].round(3).tolist(), "weights_after": net.W[0][0].round(3).tolist()}

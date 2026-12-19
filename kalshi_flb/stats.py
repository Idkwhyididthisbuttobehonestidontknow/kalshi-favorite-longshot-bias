"""Scoring rules, calibration, recalibration, cluster bootstrap, Kelly sizing."""
from __future__ import annotations

import numpy as np
import pandas as pd

EPS = 1e-6


def brier(p, y) -> float:
    p, y = np.asarray(p, float), np.asarray(y, float)
    return float(np.mean((p - y) ** 2))


def log_loss(p, y) -> float:
    p = np.clip(np.asarray(p, float), EPS, 1 - EPS)
    y = np.asarray(y, float)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def murphy_decomposition(p, y, bins: int = 20) -> dict:
    """Brier ~= reliability - resolution + uncertainty (binned approximation)."""
    p, y = np.asarray(p, float), np.asarray(y, float)
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p, edges) - 1, 0, bins - 1)
    base = y.mean()
    rel = res = 0.0
    for k in range(bins):
        m = idx == k
        if m.any():
            w = m.mean()
            rel += w * (p[m].mean() - y[m].mean()) ** 2
            res += w * (y[m].mean() - base) ** 2
    return {"brier": brier(p, y), "reliability": rel, "resolution": res,
            "uncertainty": base * (1 - base)}


def wilson(k, n, z: float = 1.96):
    k, n = np.asarray(k, float), np.asarray(n, float)
    phat = np.where(n > 0, k / np.maximum(n, 1), np.nan)
    denom = 1 + z ** 2 / n
    center = (phat + z ** 2 / (2 * n)) / denom
    half = z * np.sqrt(phat * (1 - phat) / n + z ** 2 / (4 * n ** 2)) / denom
    return center - half, center + half


def calibration_table(p, y, bins=None) -> pd.DataFrame:
    if bins is None:
        bins = np.array([0, .02, .05, .10, .20, .30, .40, .50, .60, .70, .80, .90, .95, .98, 1.0])
    df = pd.DataFrame({"p": p, "y": y})
    df["bin"] = pd.cut(df["p"], bins, include_lowest=True)
    g = df.groupby("bin", observed=True).agg(n=("y", "size"), wins=("y", "sum"),
                                             mean_p=("p", "mean"))
    g["freq"] = g["wins"] / g["n"]
    g["lo"], g["hi"] = wilson(g["wins"], g["n"])
    g["gap"] = g["freq"] - g["mean_p"]
    return g.reset_index()


def _logit(p):
    p = np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


class LogitRecalibrator:
    """y ~ sigmoid(a + b * logit(p)). b > 1 means prices are too compressed toward 50%
    (favorites underpriced, longshots overpriced): the favorite-longshot pattern."""

    def __init__(self, ridge: float = 1e-6):
        self.ridge = ridge
        self.a, self.b = 0.0, 1.0

    def fit(self, p, y, iters: int = 50):
        x = _logit(p)
        y = np.asarray(y, float)
        X = np.column_stack([np.ones_like(x), x])
        w = np.array([0.0, 1.0])
        for _ in range(iters):
            mu = 1 / (1 + np.exp(-(X @ w)))
            grad = X.T @ (mu - y) + self.ridge * w
            H = (X * (mu * (1 - mu))[:, None]).T @ X + self.ridge * np.eye(2)
            step = np.linalg.solve(H, grad)
            w -= step
            if np.max(np.abs(step)) < 1e-10:
                break
        self.a, self.b = float(w[0]), float(w[1])
        return self

    def predict(self, p):
        return 1 / (1 + np.exp(-(self.a + self.b * _logit(p))))


def cluster_bootstrap_mean(values, clusters, n_boot: int = 10_000, seed: int = 0):
    """Bootstrap the pooled mean by resampling whole clusters (events) with replacement.

    Outcomes inside one Kalshi event are mutually exclusive or tightly linked, so
    treating each market as independent would understate the standard error.
    Returns (mean, bootstrap draws).
    """
    v = np.asarray(values, float)
    codes, uniq = pd.factorize(pd.Series(clusters))
    k = len(uniq)
    sums = np.bincount(codes, weights=v, minlength=k)
    counts = np.bincount(codes, minlength=k).astype(float)
    rng = np.random.default_rng(seed)
    draws = np.empty(n_boot)
    for i in range(0, n_boot, 500):
        b = min(500, n_boot - i)
        pick = rng.integers(0, k, size=(b, k))
        draws[i:i + b] = sums[pick].sum(1) / counts[pick].sum(1)
    return float(v.mean()), draws


def kelly_fraction_binary(p, cost):
    """Full-Kelly bankroll fraction for a contract costing `cost` that pays $1 w.p. p."""
    p, cost = np.asarray(p, float), np.asarray(cost, float)
    return np.clip((p - cost) / (1 - cost), 0, None)


def max_drawdown(equity) -> float:
    e = np.asarray(equity, float)
    peak = np.maximum.accumulate(e)
    return float(np.max(1 - e / peak)) if len(e) else 0.0

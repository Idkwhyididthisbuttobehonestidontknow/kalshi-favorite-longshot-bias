"""Synthetic markets with a known, planted favorite-longshot bias, for testing the pipeline."""
from __future__ import annotations

import numpy as np
import pandas as pd


def make_synthetic(n_events: int = 6000, slope: float = 1.15, seed: int = 0,
                   start: str = "2025-01-01", end: str = "2026-12-15") -> pd.DataFrame:
    """True P(YES) = sigmoid(slope * logit(price)); slope > 1 plants FLB."""
    rng = np.random.default_rng(seed)
    t0, t1 = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC")
    rows = []
    for e in range(n_events):
        close = t0 + (t1 - t0) * rng.random()
        close = close.floor("h")
        series = f"SYN{rng.integers(0, 15):02d}"
        event = f"{series}-E{e:05d}"
        for j in range(rng.integers(1, 6)):
            price = float(np.clip(rng.beta(0.6, 0.6), 0.01, 0.99))
            logit = np.log(price / (1 - price))
            p_true = 1 / (1 + np.exp(-slope * logit))
            y = rng.random() < p_true
            half = rng.choice([0.005, 0.01, 0.015, 0.02, 0.03])
            bid = round(max(0.01, price - half), 2)
            ask = round(min(0.99, price + half), 2)
            if ask <= bid:
                ask = round(bid + 0.01, 2)
            # T-1h quote drifts toward the outcome
            drift = 0.5 * ((1.0 if y else 0.0) - price) * rng.random()
            cm = float(np.clip(price + drift, 0.01, 0.99))
            entry_ts = int((close - pd.Timedelta(hours=24)).timestamp())
            rows.append({
                "ticker": f"{event}-M{j}", "event_ticker": event, "series_ticker": series,
                "title": "synthetic", "open_time": (close - pd.Timedelta(days=7)).isoformat(),
                "close_time": close.isoformat(), "result": "yes" if y else "no",
                "volume": int(rng.integers(50, 50_000)),
                "entry_ts": entry_ts, "entry_yes_bid": bid, "entry_yes_ask": ask,
                "entry_last": round(price, 2), "entry_staleness_h": 0.0,
                "close_ts": entry_ts + 23 * 3600,
                "close_yes_bid": round(max(0.01, cm - 0.01), 2),
                "close_yes_ask": round(min(0.99, cm + 0.01), 2), "close_last": round(cm, 2),
            })
    return pd.DataFrame(rows)

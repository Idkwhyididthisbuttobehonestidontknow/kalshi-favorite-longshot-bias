"""Turn collected quotes into trades, test H1, and run calibration / CLV / Kelly analyses."""
from __future__ import annotations

from dataclasses import asdict

import numpy as np
import pandas as pd

from .config import StudyConfig
from .fees import taker_fee_per_contract
from . import stats


def prepare(raw: pd.DataFrame, cfg: StudyConfig) -> tuple[pd.DataFrame, dict]:
    """Clean rows and keep only markets with a tradable two-sided quote at entry."""
    df = raw.drop_duplicates("ticker").copy()
    log = {"raw": len(raw), "unique": len(df)}
    df = df[df["result"].isin(["yes", "no"])]
    df["y"] = (df["result"] == "yes").astype(int)
    time_col = "anchor_time" if "anchor_time" in df else "close_time"
    df["close_dt"] = pd.to_datetime(df[time_col], utc=True, format="ISO8601")
    for c in ["entry_yes_bid", "entry_yes_ask", "close_yes_bid", "close_yes_ask", "volume",
              "entry_staleness_h"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df[df["volume"] >= cfg.min_volume]
    log["after_volume"] = len(df)
    b, a = df["entry_yes_bid"], df["entry_yes_ask"]
    log["no_yes_bid"] = int((b <= 0).sum())
    two_sided = (b > 0) & (a < 1) & (a > b)
    df = df[two_sided & ((a - b) <= cfg.max_spread + 1e-9)
            & (df["entry_staleness_h"] <= cfg.max_staleness_hours)]
    log["after_quote_filters"] = len(df)
    df["mid"] = (df["entry_yes_bid"] + df["entry_yes_ask"]) / 2
    cb, ca = df["close_yes_bid"], df["close_yes_ask"]
    df["close_mid"] = np.where((cb > 0) & (ca < 1) & (ca > cb), (cb + ca) / 2, np.nan)
    df["oos"] = df["close_dt"] >= pd.Timestamp(cfg.oos_start, tz="UTC")
    log["in_sample"] = int((~df["oos"]).sum())
    log["out_of_sample"] = int(df["oos"].sum())
    return df.reset_index(drop=True), log


def both_sides(df: pd.DataFrame, cfg: StudyConfig) -> pd.DataFrame:
    """Every market as two hypothetical taker trades: buy YES at the ask, buy NO at 1 - bid."""
    yes = pd.DataFrame({"side": "YES", "cost": df["entry_yes_ask"], "win": df["y"],
                        "close_side_mid": df["close_mid"]})
    no = pd.DataFrame({"side": "NO", "cost": 1 - df["entry_yes_bid"], "win": 1 - df["y"],
                       "close_side_mid": 1 - df["close_mid"]})
    out = []
    for part in (yes, no):
        part = part.copy()
        for c in ["ticker", "event_ticker", "series_ticker", "close_dt", "oos", "mid"]:
            part[c] = df[c].values
        part["fee_mult"] = (pd.to_numeric(df["fee_multiplier"], errors="coerce").fillna(1).values
                            if "fee_multiplier" in df else 1.0)
        part["category"] = df["category"].values if "category" in df else ""
        out.append(part)
    t = pd.concat(out, ignore_index=True)
    t["fee"] = taker_fee_per_contract(t["cost"], cfg.contracts_per_order,
                                      cfg.taker_fee_rate * t["fee_mult"].to_numpy())
    t["all_in"] = t["cost"] + t["fee"]
    t["ret_gross"] = t["win"] / t["cost"] - 1
    t["ret_net"] = t["win"] / t["all_in"] - 1
    t["clv"] = t["close_side_mid"] - t["cost"]     # >0: you paid less than the closing line
    return t


def favorite_trades(trades: pd.DataFrame, cfg: StudyConfig) -> pd.DataFrame:
    m = (trades["cost"] >= cfg.favorite_threshold) & (trades["cost"] <= cfg.max_price)
    return trades[m].reset_index(drop=True)


def test_h1(fav: pd.DataFrame, cfg: StudyConfig, oos: bool = True) -> dict:
    s = fav[fav["oos"] == oos]
    if len(s) == 0:
        return {"n": 0, "verdict": "NO DATA"}
    mean, draws = stats.cluster_bootstrap_mean(s["ret_net"], s["event_ticker"],
                                               cfg.n_bootstrap, cfg.seed)
    p_one_sided = float(np.mean(draws <= 0))
    clv = s["clv"].dropna()
    side_mid = np.where(s["side"] == "YES", s["mid"], 1 - s["mid"])
    res = {
        "mean_side_mid": float(side_mid.mean()),
        "mispricing_at_mid_pp": float((s["win"].mean() - side_mid.mean()) * 100),
        "half_spread_paid_pp": float((s["cost"].mean() - side_mid.mean()) * 100),
        "n": int(len(s)), "events": int(s["event_ticker"].nunique()),
        "mean_net_return": mean,
        "ci95": [float(np.quantile(draws, .025)), float(np.quantile(draws, .975))],
        "p_one_sided": p_one_sided,
        "mean_gross_return": float(s["ret_gross"].mean()),
        "mean_cost": float(s["cost"].mean()), "mean_fee": float(s["fee"].mean()),
        "hit_rate": float(s["win"].mean()),
        "mean_clv": float(clv.mean()) if len(clv) else None,
        "clv_positive_share": float((clv > 0).mean()) if len(clv) else None,
    }
    if res["n"] < cfg.min_oos_contracts:
        res["verdict"] = f"INCONCLUSIVE (n={res['n']} < {cfg.min_oos_contracts})"
    elif p_one_sided < cfg.alpha and mean > 0:
        res["verdict"] = "SUPPORTED: positive net-of-fee return"
    else:
        res["verdict"] = "REJECTED: no significant net-of-fee edge"
    return res


def return_by_price(trades: pd.DataFrame, cfg: StudyConfig, oos: bool | None = None,
                    bins=None) -> pd.DataFrame:
    if bins is None:
        bins = np.array([0, .05, .10, .20, .30, .40, .50, .60, .70, .80, .90, .95, 1.0])
    t = trades if oos is None else trades[trades["oos"] == oos]
    t = t.assign(bucket=pd.cut(t["cost"], bins, include_lowest=True))
    rows = []
    for bucket, g in t.groupby("bucket", observed=True):
        mean, draws = stats.cluster_bootstrap_mean(g["ret_net"], g["event_ticker"],
                                                   min(cfg.n_bootstrap, 2000), cfg.seed)
        rows.append({"bucket": str(bucket), "lo_edge": bucket.left, "hi_edge": bucket.right,
                     "mean_cost": g["cost"].mean(), "n": len(g),
                     "net": mean, "net_lo": np.quantile(draws, .025),
                     "net_hi": np.quantile(draws, .975), "gross": g["ret_gross"].mean()})
    return pd.DataFrame(rows)


def calibration(df: pd.DataFrame, cfg: StudyConfig) -> dict:
    tr, te = df[~df["oos"]], df[df["oos"]]
    out = {"in_sample": stats.murphy_decomposition(tr["mid"], tr["y"]) if len(tr) else None,
           "out_of_sample": stats.murphy_decomposition(te["mid"], te["y"]) if len(te) else None}
    if len(tr) and len(te):
        rc = stats.LogitRecalibrator().fit(tr["mid"], tr["y"])
        p_rc = rc.predict(te["mid"])
        out["recalibration"] = {
            "a": rc.a, "b": rc.b,
            "oos_brier_market": stats.brier(te["mid"], te["y"]),
            "oos_brier_recal": stats.brier(p_rc, te["y"]),
            "oos_logloss_market": stats.log_loss(te["mid"], te["y"]),
            "oos_logloss_recal": stats.log_loss(p_rc, te["y"]),
        }
        out["_recalibrator"] = rc
    return out


def kelly_backtest(df: pd.DataFrame, trades: pd.DataFrame, rc: stats.LogitRecalibrator,
                   cfg: StudyConfig) -> dict:
    """OOS bankroll path: quarter Kelly on the recalibrated probability vs flat-stake favorites.

    Positions are grouped by close date and sized off the bankroll at the start of that
    day (a simplification: real entries at T-24h overlap two days, hence the exposure cap).
    """
    t = trades[trades["oos"]].copy()
    if t.empty:
        return {}
    p_yes = rc.predict(t["mid"])
    t["p_side"] = np.where(t["side"] == "YES", p_yes, 1 - p_yes)
    t["f"] = cfg.kelly_fraction * stats.kelly_fraction_binary(t["p_side"], t["all_in"])
    t["f"] = t["f"].clip(upper=cfg.max_bet_fraction)
    # one position per market: the side with the larger stake (at most one side has an edge)
    t = t.sort_values("f", ascending=False).drop_duplicates("ticker")
    t = t[t["f"] > 0]
    t["day"] = t["close_dt"].dt.floor("D")

    fav = favorite_trades(trades[trades["oos"]], cfg).copy()
    fav["day"] = fav["close_dt"].dt.floor("D")
    all_days = pd.concat([t["day"], fav["day"]])
    if all_days.empty:
        return {}
    days = pd.date_range(all_days.min(), all_days.max(), freq="D")

    def run(book: pd.DataFrame, flat: float | None):
        bank, curve, daily = 1.0, [], []
        by_day = {d: g for d, g in book.groupby("day")}
        for d in days:
            g = by_day.get(d)
            r = 0.0
            if g is not None and len(g):
                f = np.full(len(g), flat) if flat is not None else g["f"].to_numpy()
                if f.sum() > cfg.max_daily_exposure:
                    f = f * cfg.max_daily_exposure / f.sum()
                r = float(np.sum(f * g["ret_net"].to_numpy()))
            bank *= 1 + r
            curve.append(bank)
            daily.append(r)
        daily = np.array(daily)
        sharpe = float(daily.mean() / daily.std() * np.sqrt(365)) if daily.std() > 0 else 0.0
        return {"equity": pd.Series(curve, index=days), "final": bank, "sharpe_ann": sharpe,
                "max_drawdown": stats.max_drawdown(curve), "bets": int(len(book))}

    flat_size = cfg.max_daily_exposure / max(1, fav.groupby("day").size().max())
    out = {"kelly": run(t, None)} if len(t) else {}
    if len(fav):
        out["flat_favorites"] = run(fav, flat_size)
    return out


def by_group(fav: pd.DataFrame, col: str = "series_ticker", top: int = 12) -> pd.DataFrame:
    g = fav.groupby(col).agg(n=("ret_net", "size"), mean_net=("ret_net", "mean"),
                                         hit=("win", "mean"), mean_cost=("cost", "mean"))
    return g.sort_values("n", ascending=False).head(top)


def run_all(raw: pd.DataFrame, cfg: StudyConfig) -> dict:
    df, filt = prepare(raw, cfg)
    trades = both_sides(df, cfg)
    fav = favorite_trades(trades, cfg)
    cal = calibration(df, cfg)
    rc = cal.pop("_recalibrator", None)
    return {
        "config": asdict(cfg), "filters": filt, "df": df, "trades": trades, "fav": fav,
        "h1_oos": test_h1(fav, cfg, oos=True), "h1_is": test_h1(fav, cfg, oos=False),
        "calibration": cal,
        "ret_by_price_oos": return_by_price(trades, cfg, oos=True),
        "ret_by_price_is": return_by_price(trades, cfg, oos=False),
        "kelly": kelly_backtest(df, trades, rc, cfg) if rc is not None else {},
        "by_series_oos": by_group(fav[fav["oos"]], "series_ticker"),
        "by_category_oos": by_group(fav[fav["oos"]], "category", top=20),
    }

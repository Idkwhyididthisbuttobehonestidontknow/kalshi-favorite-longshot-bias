"""H3: do resting (maker) orders at the touch earn money after adverse selection?

At entry (24h before close) we post two independent 1-contract limit orders at the touch:
  - buy YES at the YES bid  b
  - buy NO  at 1 - YES ask  (economically: sell YES at the ask a)
Each stays live until the closing snapshot (1h before close), then is cancelled.

Kalshi keeps no order-book history, only trade prints, so a fill has to be inferred:
  floor   (trade-through): a trade prints strictly through our price. We would certainly
          have been filled, but these are the fills where price kept moving against us,
          so this rule is pessimistic.
  ceiling (touch):         a trade prints at our price on our side of the book (or through it),
          as if we were first in the queue. Includes touch-and-bounce fills, so it's optimistic.
Fills are at our limit price. P&L is held to settlement, net of maker fees where the series
charges them.
"""
from __future__ import annotations

import csv
import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd

from . import stats
from .client import KalshiClient
from .config import StudyConfig

EPS = 1e-9
MAX_PAGES = 200            # 200k trades per market; flagged if hit
FIELDS = ["ticker", "n_trades", "contracts", "truncated",
          "yes_floor_ts", "yes_ceil_ts", "no_floor_ts", "no_ceil_ts"]


def _ts(iso: str) -> float:
    return pd.Timestamp(iso).timestamp()


def first_fills(trades: list[dict], bid: float, ask: float, after_ts: float) -> dict:
    """Earliest fill time under each rule for the YES-bid and NO-bid (= YES-ask) orders.

    taker_side 'no' means the taker sold YES (hit the YES bid); 'yes' means they lifted the ask.
    """
    out = {"yes_floor_ts": None, "yes_ceil_ts": None, "no_floor_ts": None, "no_ceil_ts": None}

    def upd(k, t):
        if out[k] is None or t < out[k]:
            out[k] = t

    for tr in trades:
        t = _ts(tr["created_time"])
        if t <= after_ts:
            continue
        p = float(tr["yes_price_dollars"])
        side = tr.get("taker_side")
        if p < bid - EPS:
            upd("yes_floor_ts", t)
            upd("yes_ceil_ts", t)
        elif p <= bid + EPS and side == "no":
            upd("yes_ceil_ts", t)
        if p > ask + EPS:
            upd("no_floor_ts", t)
            upd("no_ceil_ts", t)
        elif p >= ask - EPS and side == "yes":
            upd("no_ceil_ts", t)
    return out


def _market_row(client: KalshiClient, r) -> dict:
    path = "/historical/trades" if r.source == "historical" else "/markets/trades"
    params = {"ticker": r.ticker, "limit": 1000, "min_ts": int(r.entry_ts), "max_ts": int(r.close_ts)}
    trades, pages = [], 0
    while True:
        data = client.get(path, params)
        trades.extend(data.get("trades") or [])
        pages += 1
        cur = data.get("cursor")
        if not cur or pages >= MAX_PAGES:
            break
        params["cursor"] = cur
    row = {"ticker": r.ticker, "n_trades": len(trades),
           "contracts": sum(float(t.get("count_fp") or 0) for t in trades),
           "truncated": int(bool(cur) and pages >= MAX_PAGES)}
    row.update(first_fills(trades, r.entry_yes_bid, r.entry_yes_ask, r.entry_ts))
    return row


def collect_fills(markets: pd.DataFrame, out_path: str, workers: int = 8,
                  min_interval: float = 0.06, verbose: bool = True) -> int:
    """Fetch trades for each market's entry->close window and write one fill-summary row each.

    Resumable: tickers already in out_path are skipped.
    """
    done = set()
    if os.path.exists(out_path):
        done = set(pd.read_csv(out_path, usecols=["ticker"])["ticker"])
    todo = markets[~markets["ticker"].isin(done)]
    client = KalshiClient(min_interval=min_interval)
    lock = threading.Lock()
    new = not os.path.exists(out_path)
    n = 0
    with open(out_path, "a", newline="") as f, ThreadPoolExecutor(workers) as ex:
        w = csv.DictWriter(f, FIELDS)
        if new:
            w.writeheader()
        futs = [ex.submit(_market_row, client, r) for r in todo.itertuples()]
        for fut in as_completed(futs):
            try:
                row = fut.result()
            except Exception as e:  # keep going; a missing row is visible in the coverage count
                if verbose:
                    print("error:", e)
                continue
            with lock:
                w.writerow(row)
                n += 1
                if n % 500 == 0:
                    f.flush()
                    if verbose:
                        print(f"{n}/{len(todo)} markets", flush=True)
    if verbose:
        print(f"done: {n} markets written to {out_path}")
    return n


def maker_fee_per_contract(price, fee_type, mult, contracts: int, rate: float):
    """Kalshi maker fee, charged only on series whose fee_type includes maker fees."""
    p = np.asarray(price, float)
    raw = rate * np.asarray(mult, float) * contracts * p * (1 - p) * 100
    fee = np.ceil(raw - 1e-9) / 100 / contracts
    charged = pd.Series(fee_type).fillna("").str.contains("maker").values
    return np.where(charged, fee, 0.0)


def build_orders(df: pd.DataFrame, fills: pd.DataFrame, fee_types: dict,
                 cfg: StudyConfig) -> pd.DataFrame:
    """One row per (market, side) resting order with fill flags and settlement P&L."""
    m = df.merge(fills, on="ticker", how="inner")
    ft = m["series_ticker"].map(fee_types)
    mult = pd.to_numeric(m.get("fee_multiplier", 1), errors="coerce").fillna(1)
    sides = []
    for side, price, win, close_val, fcol in [
        ("YES", m["entry_yes_bid"], m["y"], m["close_mid"], "yes"),
        ("NO", 1 - m["entry_yes_ask"], 1 - m["y"], 1 - m["close_mid"], "no"),
    ]:
        fee = maker_fee_per_contract(price, ft, mult, cfg.contracts_per_order, cfg.maker_fee_rate)
        sides.append(pd.DataFrame({
            "ticker": m["ticker"], "event_ticker": m["event_ticker"],
            "series_ticker": m["series_ticker"], "oos": m["oos"], "side": side,
            "price": price.values, "win": win.values, "fee": fee,
            "pnl": (win - price).values - fee,
            "markout_close": (close_val - price).values - fee,
            "floor": m[f"{fcol}_floor_ts"].notna().values,
            "ceiling": m[f"{fcol}_ceil_ts"].notna().values,
            "truncated": m["truncated"].values,
        }))
    return pd.concat(sides, ignore_index=True)


def test_rule(orders: pd.DataFrame, rule: str, cfg: StudyConfig) -> dict:
    o = orders[orders[rule]]
    n_events = o["event_ticker"].nunique()
    if len(o) == 0:
        return {"rule": rule, "n_fills": 0}
    mean, draws = stats.cluster_bootstrap_mean(o["pnl"], o["event_ticker"],
                                               cfg.n_bootstrap, cfg.seed)
    lo, hi = np.percentile(draws, [2.5, 97.5])
    mk = o["markout_close"].dropna()
    return {
        "rule": rule,
        "orders": int(len(orders)),
        "n_fills": int(len(o)),
        "n_events": int(n_events),
        "fill_rate": float(len(o) / len(orders)),
        "mean_pnl_cents": 100 * mean,
        "ci95_cents": [100 * lo, 100 * hi],
        "p_one_sided": float((draws <= 0).mean()),
        "return_per_dollar": float(o["pnl"].sum() / o["price"].sum()),
        "mean_price": float(o["price"].mean()),
        "win_rate": float(o["win"].mean()),
        "markout_close_cents": float(100 * mk.mean()) if len(mk) else None,
        "mean_fee_cents": float(100 * o["fee"].mean()),
    }


def verdict(floor: dict, ceil: dict, alpha: float) -> str:
    def sig_pos(r):
        return r.get("n_fills", 0) > 0 and r["p_one_sided"] < alpha

    def sig_neg(r):
        return r.get("n_fills", 0) > 0 and r["ci95_cents"][1] < 0

    if sig_pos(floor):
        return "EDGE: profitable even counting only trade-through fills"
    if sig_neg(ceil):
        return "NO EDGE: loses even when every touch counts as a fill"
    return "UNDECIDED: the answer depends on queue position; needs order-book data"


def by_price(orders: pd.DataFrame, rule: str, edges=(0, .1, .2, .35, .5, .65, .8, .9, 1.0)):
    o = orders[orders[rule]].copy()
    o["bucket"] = pd.cut(o["price"], list(edges), include_lowest=True)
    g = o.groupby("bucket", observed=True)
    return pd.DataFrame({"n": g.size(), "mean_pnl_cents": 100 * g["pnl"].mean(),
                         "win_rate": g["win"].mean(), "mean_price": g["price"].mean()})


def load_fee_types(path: str = "data/series_fee_types.json") -> dict:
    """Series -> fee_type, cached. Note: this is today's schedule, applied to past markets."""
    import json
    if os.path.exists(path):
        return json.load(open(path))
    series = KalshiClient().get("/series", {}).get("series", [])
    out = {s["ticker"]: s.get("fee_type", "") for s in series}
    json.dump(out, open(path, "w"))
    return out


def run(markets_path: str, fills_path: str, cfg: StudyConfig) -> dict:
    from .analysis import prepare
    df, _ = prepare(pd.read_csv(markets_path), cfg)
    fills = pd.read_csv(fills_path).drop_duplicates("ticker")
    orders = build_orders(df, fills, load_fee_types(), cfg)
    res = {"coverage": {"markets": int(len(df)), "with_trades_fetched": int(len(fills)),
                        "truncated": int(fills["truncated"].sum())}}
    for name, mask in [("oos", orders["oos"]), ("in_sample", ~orders["oos"])]:
        o = orders[mask]
        fl, ce = test_rule(o, "floor", cfg), test_rule(o, "ceiling", cfg)
        res[name] = {"floor": fl, "ceiling": ce, "verdict": verdict(fl, ce, cfg.alpha),
                     "by_price_floor": by_price(o, "floor").round(3).reset_index().astype(str).to_dict("records"),
                     "by_price_ceiling": by_price(o, "ceiling").round(3).reset_index().astype(str).to_dict("records")}
    return res, orders


def plot_maker(orders: pd.DataFrame, res: dict, path: str, cfg: StudyConfig,
               edges=(0, .1, .2, .35, .5, .65, .8, .9, 1.0)):
    """Out-of-sample P&L per filled contract by price, floor vs ceiling, with event-clustered CIs."""
    from .report import BLUE, ORANGE, TEXT2, plt
    o = orders[orders["oos"]].copy()
    o["bucket"] = pd.cut(o["price"], list(edges), include_lowest=True)
    cats = o["bucket"].cat.categories
    x = np.arange(len(cats))
    fig, ax = plt.subplots(figsize=(8, 4.6))
    for j, (rule, color, label) in enumerate([("floor", ORANGE, "Floor: trade-through fills only"),
                                              ("ceiling", BLUE, "Ceiling: every touch fills")]):
        means, lo, hi = [], [], []
        for c in cats:
            g = o[(o["bucket"] == c) & o[rule]]
            if len(g) < 30:
                means.append(np.nan); lo.append(np.nan); hi.append(np.nan); continue
            m, d = stats.cluster_bootstrap_mean(g["pnl"], g["event_ticker"], 2000, cfg.seed)
            a, b = np.percentile(d, [2.5, 97.5])
            means.append(100 * m); lo.append(100 * (m - a)); hi.append(100 * (b - m))
        ax.errorbar(x + (j - 0.5) * 0.18, means, yerr=[lo, hi], fmt="o", color=color,
                    ms=6, capsize=3, lw=1.5, label=label)
    ax.axhline(0, color=TEXT2, lw=1)
    ax.set_xticks(x, [f"{int(100*c.left)}–{int(100*c.right)}¢" for c in cats])
    ax.set_xlabel("Price of the resting order")
    ax.set_ylabel("P&L per filled contract (¢)")
    f, c = res["oos"]["floor"], res["oos"]["ceiling"]
    verdict_title = ("Resting orders lose even when every touch fills"
                     if c["ci95_cents"][1] < 0 else "Resting orders at the touch")
    ax.set_title(verdict_title, loc="left", pad=22, fontweight="bold")
    ax.text(0, 1.015, f"Out of sample (Jul–Dec 2026). Pooled: floor {f['mean_pnl_cents']:+.2f}¢ "
            f"[{f['ci95_cents'][0]:+.2f}, {f['ci95_cents'][1]:+.2f}], "
            f"ceiling {c['mean_pnl_cents']:+.2f}¢ [{c['ci95_cents'][0]:+.2f}, {c['ci95_cents'][1]:+.2f}]. "
            f"95% CIs clustered by event.", transform=ax.transAxes, va="bottom",
            color=TEXT2, fontsize=9)
    ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)

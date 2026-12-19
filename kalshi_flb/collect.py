"""Two-stage collection from Kalshi's public API.

Stage 1 (index): stream settled binary markets (historical + recent), keep those that were
  open and liquid 24h before their *scheduled* expiration, and write metadata to index.csv.
Stage 2 (quotes): for a stratified sample (by series and month), fetch hourly candlesticks
  and record the yes bid/ask at the entry time (T-24h) and the closing snapshot (T-1h).

Timing anchor: `expected_expiration_time`, which Kalshi sets before the event. Anchoring on the
actual `close_time` would leak the outcome for markets that close early when the event happens.
"""
from __future__ import annotations

import csv
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import requests

from .client import KalshiClient

INDEX_FIELDS = ["ticker", "event_ticker", "series_ticker", "category", "fee_multiplier",
                "source", "title", "open_time", "close_time", "expected_expiration_time",
                "anchor_time", "result", "volume"]
QUOTE_FIELDS = INDEX_FIELDS + [
    "entry_ts", "entry_yes_bid", "entry_yes_ask", "entry_last", "entry_staleness_h",
    "close_ts", "close_yes_bid", "close_yes_ask", "close_last"]


def _ts(iso: str | None) -> int | None:
    if not iso:
        return None
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())


def _num(v) -> float | None:
    return None if v in (None, "") else float(v)


def _price(d: dict | None, key: str) -> float | None:
    """Price in dollars. Live endpoints send '<key>_dollars' strings, historical endpoints send
    dollar strings under '<key>', and the legacy API sent integer cents under '<key>'."""
    if not d:
        return None
    v = d.get(f"{key}_dollars")
    if v not in (None, ""):
        return float(v)
    v = d.get(key)
    if v in (None, ""):
        return None
    if isinstance(v, str):
        return float(v)
    return float(v) / 100.0


def series_of(event_ticker: str) -> str:
    return event_ticker.split("-")[0]


def snapshot(candles: list[dict], target_ts: int) -> dict | None:
    """Last hourly candle that ended at or before target_ts."""
    best = None
    for c in candles:
        end = c.get("end_period_ts")
        if end is not None and end <= target_ts and (best is None or end > best["end_period_ts"]):
            best = c
    if best is None:
        return None
    return {"ts": best["end_period_ts"],
            "yes_bid": _price(best.get("yes_bid"), "close"),
            "yes_ask": _price(best.get("yes_ask"), "close"),
            "last": _price(best.get("price"), "close")}


# ---------------------------------------------------------------- stage 1: index

def load_series_meta(client: KalshiClient) -> dict:
    out = {}
    for s in client.get("/series", {}).get("series", []):
        out[s["ticker"]] = {"category": s.get("category", ""),
                            "fee_multiplier": s.get("fee_multiplier", 1)}
    return out


def _index_row(m: dict, source: str, sm: dict, lo: int, hi: int, entry_h: float,
               min_volume: float) -> dict | None:
    close = _ts(m.get("close_time"))
    if close is None or close < lo or close >= hi:
        return None
    if m.get("market_type", "binary") != "binary" or m.get("result") not in ("yes", "no"):
        return None
    vol = _num(m.get("volume_fp")) or _num(m.get("volume")) or 0
    if vol < min_volume:
        return None
    anchor = _ts(m.get("expected_expiration_time")) or close
    anchor = min(anchor, _ts(m.get("latest_expiration_time")) or anchor)
    entry = anchor - int(entry_h * 3600)
    opened = _ts(m.get("open_time"))
    if opened is None or opened > entry or close <= entry:
        return None   # not open at entry, or already closed by then
    return {
        "ticker": m["ticker"], "event_ticker": m.get("event_ticker", ""),
        "series_ticker": series_of(m.get("event_ticker", "")), "category": sm.get("category", ""),
        "fee_multiplier": sm.get("fee_multiplier", 1), "source": source,
        "title": (m.get("title") or "")[:200], "open_time": m.get("open_time"),
        "close_time": m.get("close_time"),
        "expected_expiration_time": m.get("expected_expiration_time"),
        "anchor_time": datetime.fromtimestamp(anchor, timezone.utc).isoformat(),
        "result": m["result"], "volume": vol}


def _series_markets(client: KalshiClient, series: str, lo: int, hi: int):
    """Yield (source, market) for one series from the live and historical endpoints."""
    params = {"limit": 1000, "status": "settled", "series_ticker": series,
              "min_close_ts": lo, "max_close_ts": hi}
    for m in client.paginate("/markets", "markets", params):
        yield "live", m
    params = {"limit": 1000, "series_ticker": series}
    while True:   # historical ignores close filters; returns roughly newest first
        data = client.get("/historical/markets", params)
        markets = data.get("markets", []) or []
        newest = None
        for m in markets:
            c = _ts(m.get("close_time"))
            if c is not None:
                newest = c if newest is None else max(newest, c)
            yield "historical", m
        cursor = data.get("cursor")
        if not cursor or not markets or (newest is not None and newest < lo - 14 * 86400):
            return
        params["cursor"] = cursor


def build_index(out_path: str, start: str, end: str, entry_h: float = 24.0,
                min_volume: float = 100, client: KalshiClient | None = None,
                workers: int = 6, only_series: set[str] | None = None,
                verbose: bool = True) -> int:
    """Walk every series (except hourly / 15-minute ones, which can never be open 24h ahead)."""
    import threading
    from concurrent.futures import ThreadPoolExecutor, as_completed

    client = client or KalshiClient(min_interval=1 / 15)
    lo = _ts(start + "T00:00:00Z")
    hi = _ts(end + "T00:00:00Z")
    series = [s for s in client.get("/series", {}).get("series", [])
              if s.get("frequency") not in ("hourly", "fifteen_min")
              and not s["ticker"].startswith("KXMVE")]
    if only_series is not None:
        series = [s for s in series if s["ticker"] in only_series]
    if verbose:
        print(f"{len(series):,} series to scan", flush=True)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    lock = threading.Lock()
    kept = seen = done_n = failed = 0

    append = only_series is not None and os.path.exists(out_path)
    with open(out_path, "a" if append else "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=INDEX_FIELDS)
        if not append:
            w.writeheader()

        def work(s):
            sm = {"category": s.get("category", ""), "fee_multiplier": s.get("fee_multiplier", 1)}
            rows, n = [], 0
            for source, m in _series_markets(client, s["ticker"], lo, hi):
                n += 1
                r = _index_row(m, source, sm, lo, hi, entry_h, min_volume)
                if r:
                    rows.append(r)
            return rows, n

        with ThreadPoolExecutor(workers) as ex:
            futs = {ex.submit(work, s): s["ticker"] for s in series}
            for fut in as_completed(futs):
                try:
                    rows, n = fut.result()
                except Exception as e:     # keep going; report at the end
                    failed += 1
                    rows, n = [], 0
                    if verbose:
                        print(f"  ! {futs[fut]}: {e}", flush=True)
                with lock:
                    seen += n
                    kept += len(rows)
                    done_n += 1
                    w.writerows(rows)
                    if verbose and done_n % 500 == 0:
                        f.flush()
                        print(f"  {done_n:,}/{len(series):,} series: seen {seen:,}, kept {kept:,}",
                              flush=True)
    if verbose:
        print(f"index done: kept {kept:,} of {seen:,} markets ({failed} series failed) -> {out_path}")
    return kept


# ---------------------------------------------------------------- stage 2: quotes

def stratified_sample(index: pd.DataFrame, per_series_month: int, seed: int = 7) -> pd.DataFrame:
    """Cap markets per (series, month) so a few high-frequency series don't dominate."""
    idx = index.copy()
    idx["month"] = pd.to_datetime(idx["anchor_time"], utc=True, format="ISO8601").dt.strftime("%Y-%m")
    rng = np.random.default_rng(seed)
    idx["_r"] = rng.random(len(idx))
    idx = idx.sort_values("_r").groupby(["series_ticker", "month"], sort=False).head(per_series_month)
    return idx.drop(columns=["_r"]).sort_values("anchor_time").reset_index(drop=True)


def fetch_candles(client: KalshiClient, row: dict, start_ts: int, end_ts: int) -> list[dict]:
    params = {"start_ts": start_ts, "end_ts": end_ts, "period_interval": 60}
    if row["source"] == "historical":
        path = f"/historical/markets/{row['ticker']}/candlesticks"
    else:
        path = f"/series/{row['series_ticker']}/markets/{row['ticker']}/candlesticks"
    return client.get(path, params).get("candlesticks", []) or []


def _quote_row(client: KalshiClient, row: dict, entry_h: float, closing_h: float) -> dict | None:
    anchor = _ts(row["anchor_time"])
    close = _ts(row["close_time"])
    entry_t = anchor - int(entry_h * 3600)
    closing_t = min(anchor, close) - int(closing_h * 3600)
    try:
        candles = fetch_candles(client, row, entry_t - 24 * 3600, min(anchor, close))
    except requests.HTTPError:
        return None
    e = snapshot(candles, entry_t)
    if e is None:
        return None
    c = snapshot(candles, closing_t)
    return {**row,
            "entry_ts": e["ts"], "entry_yes_bid": e["yes_bid"], "entry_yes_ask": e["yes_ask"],
            "entry_last": e["last"], "entry_staleness_h": (entry_t - e["ts"]) / 3600,
            "close_ts": c["ts"] if c else None,
            "close_yes_bid": c["yes_bid"] if c else None,
            "close_yes_ask": c["yes_ask"] if c else None,
            "close_last": c["last"] if c else None}


def collect_quotes(index_path: str, out_path: str, per_series_month: int = 15,
                   entry_h: float = 24.0, closing_h: float = 1.0, max_markets: int | None = None,
                   client: KalshiClient | None = None, workers: int = 12,
                   verbose: bool = True) -> int:
    from concurrent.futures import ThreadPoolExecutor

    client = client or KalshiClient(min_interval=1 / 15)
    sample = stratified_sample(pd.read_csv(index_path, low_memory=False), per_series_month)
    if max_markets:
        sample = sample.sample(n=min(max_markets, len(sample)), random_state=7)
    done: set[str] = set()
    if os.path.exists(out_path):
        done = set(pd.read_csv(out_path, usecols=["ticker"])["ticker"])
    new_file = not os.path.exists(out_path)
    todo = sample[~sample["ticker"].isin(done)].to_dict("records")
    if verbose:
        print(f"sample {len(sample):,} markets, {len(done):,} already done, {len(todo):,} to fetch",
              flush=True)
    written = skipped = 0
    with open(out_path, "a", newline="") as f, ThreadPoolExecutor(workers) as ex:
        w = csv.DictWriter(f, fieldnames=QUOTE_FIELDS, extrasaction="ignore")
        if new_file:
            w.writeheader()
        # map() keeps order and bounds nothing, so submit in chunks to cap memory
        for i in range(0, len(todo), 2000):
            for out in ex.map(lambda r: _quote_row(client, r, entry_h, closing_h), todo[i:i + 2000]):
                if out is None:
                    skipped += 1
                else:
                    w.writerow(out)
                    written += 1
            f.flush()
            if verbose:
                print(f"  {written + skipped:,}/{len(todo):,}: {written:,} written, "
                      f"{skipped:,} no quote", flush=True)
    if verbose:
        print(f"quotes done: {written:,} written, {skipped:,} skipped -> {out_path}")
    return written

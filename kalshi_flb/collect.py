"""Download settled Kalshi markets and the quotes at T-24h and T-1h before close.

Output: one row per market with the entry (T-24h) and closing (T-1h) yes bid/ask,
the settlement result, and metadata. Prices are in dollars (0-1).
"""
from __future__ import annotations

import csv
import os
from datetime import datetime, timezone

import requests

from .client import KalshiClient

# Multivariate combo/parlay markets: priced as bundles, not comparable to single binaries.
DEFAULT_EXCLUDE_PREFIXES = ("KXMVE",)

FIELDS = [
    "ticker", "event_ticker", "series_ticker", "title", "open_time", "close_time",
    "result", "volume",
    "entry_ts", "entry_yes_bid", "entry_yes_ask", "entry_last", "entry_staleness_h",
    "close_ts", "close_yes_bid", "close_yes_ask", "close_last",
]


def _ts(iso: str | None) -> int | None:
    if not iso:
        return None
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())


def _price(d: dict | None, key: str) -> float | None:
    """Read a price as dollars, accepting both the integer-cents field and the *_dollars string."""
    if not d:
        return None
    v = d.get(f"{key}_dollars")
    if v not in (None, ""):
        return float(v)
    v = d.get(key)
    if v in (None, ""):
        return None
    return float(v) / 100.0


def series_of(event_ticker: str) -> str:
    """Kalshi event tickers are '<SERIES>-<suffix>'; good enough for the candlestick route."""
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
    price = best.get("price") or {}
    return {
        "ts": best["end_period_ts"],
        "yes_bid": _price(best.get("yes_bid"), "close"),
        "yes_ask": _price(best.get("yes_ask"), "close"),
        "last": _price(price, "close"),
    }


def fetch_candles(client: KalshiClient, series: str, ticker: str,
                  start_ts: int, end_ts: int) -> list[dict]:
    data = client.get(
        f"/series/{series}/markets/{ticker}/candlesticks",
        {"start_ts": start_ts, "end_ts": end_ts, "period_interval": 60},
    )
    return data.get("candlesticks", []) or []


def iter_settled_markets(client: KalshiClient, min_close: datetime, max_close: datetime,
                         series_ticker: str | None = None, max_markets: int | None = None):
    params = {
        "status": "settled",
        "limit": 1000,
        "min_close_ts": int(min_close.timestamp()),
        "max_close_ts": int(max_close.timestamp()),
    }
    if series_ticker:
        params["series_ticker"] = series_ticker
    yield from client.paginate("/markets", "markets", params, max_items=max_markets)


def collect(out_path: str, start: str, end: str, entry_h: float = 24.0, closing_h: float = 1.0,
            min_volume: int = 100, series_ticker: str | None = None,
            max_markets: int | None = None,
            exclude_prefixes: tuple[str, ...] = DEFAULT_EXCLUDE_PREFIXES,
            client: KalshiClient | None = None, verbose: bool = True) -> int:
    client = client or KalshiClient()
    min_close = datetime.fromisoformat(start).replace(tzinfo=timezone.utc)
    max_close = datetime.fromisoformat(end).replace(tzinfo=timezone.utc)

    done: set[str] = set()
    if os.path.exists(out_path):   # resume: skip tickers already written
        with open(out_path) as f:
            done = {row["ticker"] for row in csv.DictReader(f)}
    new_file = not os.path.exists(out_path)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)

    written = skipped = 0
    with open(out_path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            w.writeheader()
        for m in iter_settled_markets(client, min_close, max_close, series_ticker, max_markets):
            ticker = m.get("ticker", "")
            if ticker in done or ticker.startswith(exclude_prefixes):
                continue
            if m.get("result") not in ("yes", "no"):
                continue          # voided / scalar settlements
            volume = m.get("volume") or 0
            if volume < min_volume:
                continue
            close_ts = _ts(m.get("close_time"))
            open_ts = _ts(m.get("open_time"))
            entry_target = close_ts - int(entry_h * 3600)
            if open_ts is not None and open_ts > entry_target:
                continue          # market did not exist at T-24h
            closing_target = close_ts - int(closing_h * 3600)
            event = m.get("event_ticker", "")
            try:
                candles = fetch_candles(client, series_of(event), ticker,
                                        entry_target - 12 * 3600, close_ts)
            except requests.HTTPError:
                skipped += 1
                continue
            e = snapshot(candles, entry_target)
            c = snapshot(candles, closing_target)
            if e is None:
                skipped += 1
                continue
            w.writerow({
                "ticker": ticker, "event_ticker": event, "series_ticker": series_of(event),
                "title": m.get("title", ""), "open_time": m.get("open_time"),
                "close_time": m.get("close_time"), "result": m["result"], "volume": volume,
                "entry_ts": e["ts"], "entry_yes_bid": e["yes_bid"], "entry_yes_ask": e["yes_ask"],
                "entry_last": e["last"], "entry_staleness_h": (entry_target - e["ts"]) / 3600,
                "close_ts": c["ts"] if c else None,
                "close_yes_bid": c["yes_bid"] if c else None,
                "close_yes_ask": c["yes_ask"] if c else None,
                "close_last": c["last"] if c else None,
            })
            written += 1
            if verbose and written % 250 == 0:
                print(f"  {written} markets written ({skipped} skipped)", flush=True)
                f.flush()
    if verbose:
        print(f"done: {written} new markets written to {out_path} ({skipped} skipped)")
    return written

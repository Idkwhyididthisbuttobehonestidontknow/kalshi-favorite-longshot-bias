import numpy as np
import pandas as pd
import pytest

from kalshi_flb import stats
from kalshi_flb.analysis import run_all, both_sides, prepare
from kalshi_flb.collect import _price, snapshot, series_of
from kalshi_flb.config import StudyConfig
from kalshi_flb.fees import taker_fee_per_contract
from kalshi_flb.synth import make_synthetic


def test_fee_matches_kalshi_formula():
    # 100 contracts at 50c: 0.07*100*0.25 = $1.75 -> 1.75c per contract
    assert taker_fee_per_contract(0.50, 100) == pytest.approx(0.0175)
    # 1 contract at 50c: 0.0175 rounds up to 2c
    assert taker_fee_per_contract(0.50, 1) == pytest.approx(0.02)
    # 100 contracts at 95c: 0.07*100*0.0475 = 0.3325 -> 34c per order
    assert taker_fee_per_contract(0.95, 100) == pytest.approx(0.0034)


def test_price_parsing_accepts_cents_and_dollars():
    assert _price({"close": 57}, "close") == pytest.approx(0.57)
    assert _price({"close_dollars": "0.5700"}, "close") == pytest.approx(0.57)
    assert _price({"close": "0.0400"}, "close") == pytest.approx(0.04)   # historical endpoint
    assert _price({}, "close") is None


def test_snapshot_picks_last_candle_at_or_before_target():
    candles = [{"end_period_ts": t, "yes_bid": {"close": t // 100}, "yes_ask": {"close": t // 100 + 2},
                "price": {"close": t // 100 + 1}} for t in (100, 200, 300)]
    s = snapshot(candles, 250)
    assert s["ts"] == 200 and s["yes_bid"] == pytest.approx(0.02)
    assert snapshot(candles, 50) is None
    assert series_of("KXHIGHNY-25DEC18") == "KXHIGHNY"


def test_brier_and_decomposition():
    p = np.array([0.1, 0.9, 0.9, 0.1])
    y = np.array([0, 1, 1, 0])
    assert stats.brier(p, y) == pytest.approx(0.01)
    d = stats.murphy_decomposition(p, y, bins=10)
    assert d["brier"] == pytest.approx(d["reliability"] - d["resolution"] + d["uncertainty"], abs=1e-9)


def test_recalibrator_recovers_planted_slope():
    rng = np.random.default_rng(1)
    price = rng.uniform(0.02, 0.98, 200_000)
    lg = np.log(price / (1 - price))
    y = rng.random(len(price)) < 1 / (1 + np.exp(-(0.1 + 1.3 * lg)))
    rc = stats.LogitRecalibrator().fit(price, y)
    assert rc.b == pytest.approx(1.3, abs=0.03)
    assert rc.a == pytest.approx(0.1, abs=0.03)


def test_cluster_bootstrap_wider_than_naive_when_clustered():
    rng = np.random.default_rng(2)
    clusters = np.repeat(np.arange(200), 10)
    shock = rng.normal(0, 1, 200)[clusters]          # shared within cluster
    v = shock + rng.normal(0, 0.1, len(clusters))
    _, draws = stats.cluster_bootstrap_mean(v, clusters, 4000, 0)
    naive_se = v.std() / np.sqrt(len(v))
    assert draws.std() > 2 * naive_se


def test_kelly():
    assert stats.kelly_fraction_binary(0.9, 0.8) == pytest.approx(0.5)
    assert stats.kelly_fraction_binary(0.7, 0.8) == 0


def test_both_sides_returns():
    raw = pd.DataFrame([{
        "ticker": "A-1", "event_ticker": "A-1", "series_ticker": "A", "title": "", "open_time": None,
        "close_time": "2026-08-01T00:00:00Z", "result": "yes", "volume": 1000,
        "entry_ts": 0, "entry_yes_bid": 0.84, "entry_yes_ask": 0.86, "entry_last": 0.85,
        "entry_staleness_h": 0, "close_ts": 0, "close_yes_bid": 0.94, "close_yes_ask": 0.96,
        "close_last": 0.95}])
    cfg = StudyConfig()
    df, _ = prepare(raw, cfg)
    t = both_sides(df, cfg).set_index("side")
    fee = taker_fee_per_contract(0.86)
    assert t.loc["YES", "ret_net"] == pytest.approx(1 / (0.86 + fee) - 1)
    assert t.loc["NO", "ret_net"] == pytest.approx(-1)
    assert t.loc["YES", "clv"] == pytest.approx(0.95 - 0.86)


def test_pipeline_detects_planted_bias_and_not_absent_bias():
    cfg = StudyConfig(n_bootstrap=1000)
    biased = run_all(make_synthetic(4000, slope=1.4, seed=3), cfg)
    assert biased["calibration"]["recalibration"]["b"] > 1.2
    fair = run_all(make_synthetic(4000, slope=1.0, seed=3), cfg)
    assert abs(fair["calibration"]["recalibration"]["b"] - 1.0) < 0.1
    assert not fair["h1_oos"]["verdict"].startswith("SUPPORTED")


def _tr(t, p, side):
    return {"created_time": pd.Timestamp(t, unit="s", tz="UTC").isoformat(),
            "yes_price_dollars": f"{p:.4f}", "taker_side": side}


def test_maker_fill_rules_floor_vs_touch():
    from kalshi_flb.maker import first_fills
    bid, ask = 0.40, 0.45
    trades = [
        _tr(90, 0.30, "no"),    # before entry: ignored
        _tr(110, 0.40, "no"),   # seller hits our bid exactly: touch fill only
        _tr(120, 0.40, "yes"),  # buyer at 40c means the ask came down; not a hit on our bid
        _tr(130, 0.39, "yes"),  # prints through our bid: certain fill
        _tr(140, 0.45, "yes"),  # buyer lifts our ask: touch fill for the NO order
    ]
    f = first_fills(trades, bid, ask, after_ts=100)
    assert f["yes_ceil_ts"] == 110 and f["yes_floor_ts"] == 130
    assert f["no_ceil_ts"] == 140 and f["no_floor_ts"] is None


def test_maker_verdict_logic():
    from kalshi_flb.maker import verdict
    pos = {"n_fills": 10, "p_one_sided": 0.01, "ci95_cents": [0.1, 1.0]}
    neg = {"n_fills": 10, "p_one_sided": 1.0, "ci95_cents": [-2.0, -1.0]}
    mid = {"n_fills": 10, "p_one_sided": 0.4, "ci95_cents": [-1.0, 1.0]}
    assert verdict(pos, pos, 0.05).startswith("EDGE")
    assert verdict(neg, neg, 0.05).startswith("NO EDGE")
    assert verdict(neg, mid, 0.05).startswith("UNDECIDED")


def test_maker_fee_only_where_series_charges_it():
    from kalshi_flb.maker import maker_fee_per_contract
    fee = maker_fee_per_contract([0.5, 0.5], ["quadratic", "quadratic_with_maker_fees"], [1, 1], 100, 0.0175)
    assert fee[0] == 0 and fee[1] == pytest.approx(0.0044)   # ceil(43.75c)/100

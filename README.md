# Favorite-longshot bias on Kalshi: a pre-registered test

Does buying heavy favorites on Kalshi make money **after fees**, out of sample?
This repo pulls every settled Kalshi binary contract, records the quotes 24 hours and 1 hour
before close, and tests one pre-registered hypothesis.

## H1 (pre-registered)

> On Kalshi binary contracts closing on or after **2026-07-01**, buying the side priced
> **≥ $0.80 24h before close** gives a mean net-of-fee return per dollar risked above zero at
> **p < 0.05** (one-sided cluster bootstrap by event, **n ≥ 1,000** contracts). Otherwise the
> favorite-longshot bias is rejected as a tradable edge on this venue.

All parameters are frozen in [`kalshi_flb/config.py`](kalshi_flb/config.py). Changing them after
seeing out-of-sample results invalidates the test.

## Why this design

| Choice | Reason |
|---|---|
| Taker prices (YES at ask, NO at 1 − bid), not mid | Mid-price backtests overstate returns by half the spread |
| Kalshi fee `ceil(0.07·C·P·(1−P))` per 100-contract order | The fee is the main reason a gross edge disappears |
| Bootstrap resamples whole **events** | Brackets within an event (e.g. temperature ranges) are mutually exclusive; treating them as independent understates error |
| Time-based in-sample / out-of-sample split | The recalibration and Kelly sizing are fit on the past and judged only on the future |
| CLV versus the T−1h mid | A lower-variance check: did we buy cheaper than where the market closed? |
| Multivariate parlay markets (`KXMVE*`) excluded | Combo pricing isn't comparable to single binaries |

## What it measures

- **Calibration**: realized YES frequency against price, with Wilson intervals. Brier score
  split into reliability, resolution and uncertainty (Murphy decomposition).
- **Recalibration**: `logit(p*) = a + b·logit(price)`, fit in-sample. A slope `b > 1` is the
  favorite-longshot pattern. Out-of-sample Brier score and log loss are compared with raw
  market prices.
- **Return by price bucket**: net and gross, with cluster-bootstrap CIs.
- **Sizing**: quarter Kelly `f = 0.25·(p − c)/(1 − c)` on the recalibrated probability, with
  each bet capped at 5% and each day's total at 50%, compared with flat stakes. Reports Sharpe
  and max drawdown.

## Run it

```bash
pip install -r requirements.txt
python -m pytest -q                                   # unit tests + planted-bias recovery test
python -m kalshi_flb synth --out data/synthetic.csv   # synthetic markets with a known bias
python -m kalshi_flb analyze --data data/synthetic.csv --out reports/synthetic_demo --synthetic
python -m kalshi_flb collect --start 2025-01-01 --end 2026-12-15 --out data/markets.csv
python -m kalshi_flb analyze --data data/markets.csv --out reports/live
```

`collect` uses Kalshi's public market-data API (no key needed), is rate-limited, and resumes
where it stopped. Expect about one request per market.

## Known limitations

- **Overlapping positions**: the Kelly backtest groups bets by close day. Real entries at T−24h
  overlap two days, so daily exposure is capped at 50%.
- **Liquidity**: the backtest assumes you fill 100 contracts at the top-of-book quote from an
  hourly candle. Book depth isn't modelled.
- **Fee rates vary by series**: a few series use different fee rates or charge makers too.
  Those aren't adjusted for.
- **`close_time` isn't the event time**: some markets close early or settle after the
  information is public.
- **Statistical power**: on synthetic data with a real planted bias (slope 1.15), about 2,350
  out-of-sample favorites did not reach p < 0.05. A null result at small n means
  "inconclusive", not "no bias".

## Roadmap

1. Run H1 on live Kalshi data.
2. Add an LLM forecaster, tested only on markets that opened after the model's training cutoff
   (anything earlier risks the model already knowing the outcome). H2: blending the LLM with
   market price lowers out-of-sample Brier score versus market price alone.
3. Forward paper trading, with logged CLV.

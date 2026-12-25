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
seeing out-of-sample results invalidates the test. Every rule tested and every out-of-sample run
is listed in the [trial ledger](docs/trial_ledger.md): **2 rules tested, 1 version each, 0 winners**.

## Result: H1 rejected

Data: 53,122 settled Kalshi binaries (Jan–Dec 2026), sampled at most 5 per series per month
from a 1.58M-market index across 4,288 series. 30,355 had a two-sided quote at T−24h.
Full report: [`reports/live/summary.md`](reports/live/summary.md).

| Favorites ≥ $0.80, out-of-sample (Jul 1 – Dec 15 2026) | |
|---|---|
| Contracts (events) | 9,831 (8,686) |
| Hit rate vs mean mid-price | 89.12% vs 89.42% |
| **Mispricing at mid** | **−0.31 pp**: no favorite-longshot edge |
| Half-spread paid by crossing to the ask | 1.64 pp |
| Taker fee | 0.55 pp |
| **Net return per $ risked** | **−2.80%** (95% CI −3.51% to −2.10%, p = 1.00) |
| CLV vs T−1h mid | −4.09¢; 29% of entries beat the close |

<img src="reports/live/linkedin_calibration.png" width="480" alt="Kalshi calibration: market price vs share resolved YES, out of sample">

What the data says:

1. **Kalshi mid-prices 24h out are close to perfectly calibrated.** The recalibration slope is
   1.05 overall and 1.00 for Sports, and recalibrating doesn't improve out-of-sample Brier
   score (0.1644 → 0.1646).
2. **The small favorite edge seen in-sample (+0.93 pp at mid) didn't hold out-of-sample
   (−0.31 pp).** Had I tuned on the first half of the year, I'd have "found" an edge.
3. **Takers lose on both sides; the spread is the cost.** Favorites lose 2.8% per dollar.
   Longshots priced ≤ 10¢ lose 7% per dollar at the mid but 27% at the ask, so
   crossing the spread accounts for most of the longshot loss.
4. **Quarter Kelly protected the bankroll.** With slope ≈ 1, the model found few edges, made
   764 bets and lost 2.6%. Flat-staking every favorite lost 46%.

Implication: if there is money in Kalshi's pricing, it goes to whoever **provides** liquidity,
not whoever takes it. Testing that needs order-book depth and fill modelling, not hourly
candles.

## Why this design

| Choice | Reason |
|---|---|
| Taker prices (YES at ask, NO at 1 − bid), not mid | Mid-price backtests overstate returns by half the spread |
| Kalshi fee `ceil(0.07·m·C·P·(1−P))` per 100-contract order, with each series' own multiplier `m` | The fee is the main reason a gross edge disappears |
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
python -m kalshi_flb index  --start 2026-01-01 --end 2026-12-16 --out data/index.csv
python -m kalshi_flb quotes --index data/index.csv --out data/markets.csv --per-series-month 15
python -m kalshi_flb analyze --data data/markets.csv --out reports/live
python -m kalshi_flb.linkedin   # one-panel 4:5 chart for social posts
```

`index` streams settled markets from Kalshi's public API (live `/markets` plus
`/historical/markets`; no key needed) and keeps binaries that were open and had volume ≥ 100
24h before expiry. `quotes` takes a stratified sample (at most N markets per series per month,
so high-frequency series don't dominate) and makes one candlestick request per market. Both
are rate-limited, and `quotes` resumes where it stopped.

## Known limitations

- **Overlapping positions**: the Kelly backtest groups bets by close day. Real entries at T−24h
  overlap two days, so daily exposure is capped at 50%.
- **Liquidity**: the backtest assumes you fill 100 contracts at the top-of-book quote from an
  hourly candle. Book depth isn't modelled.
- **Timing anchor**: entry is 24h before Kalshi's `expected_expiration_time`, which is set before
  the event. Using the actual close would leak the outcome for markets that close early when the
  event happens. Markets that already closed by entry time are skipped, as a trader would find them.
- **Statistical power**: on synthetic data with a real planted bias (slope 1.15), about 2,350
  out-of-sample favorites did not reach p < 0.05. The live test had 9,831, and its CI sits
  entirely below zero.
- **Sample composition**: Sports is about 70% of the sample because Kalshi lists thousands of
  sports series. Results by category are in the report.
- **Excluded tails**: 10,662 markets had no YES bid at T−24h. Their NO side would cost $1, so
  they can't be favorite trades and have no mid-price.

## Result: H3 (maker side) also has no edge

Pre-registered in [docs/H3_preregistration.md](docs/H3_preregistration.md) before any
Jul–Dec trade data was fetched. At T−24h, rest a 1-contract buy at the YES bid and at the
NO bid, held until T−1h. Kalshi has no historical order book, so fills come from public trade
prints and are bracketed by two rules:

- **Floor:** fill only if a trade prints *through* the order (pessimistic: drops the
  touch-and-bounce fills that are the best ones).
- **Ceiling:** fill on every touch (optimistic: assumes you were first in the queue).

| Out of sample (Jul–Dec 2026), 21,930 markets | Floor | Ceiling |
|---|---|---|
| Fills (events) | 21,138 (12,785) | 26,308 (14,729) |
| Fill rate | 48% | 60% |
| **P&L per filled contract** | **−1.63¢** (CI −1.97 to −1.29) | **−0.80¢** (CI −1.07 to −0.55) |
| Return per $ risked | −3.3% | −1.7% |
| Markout, fill to T−1h mid | −1.44¢ | −0.38¢ |
| Maker fee | 0.01¢ | 0.01¢ |

**Verdict: no edge.** Even the optimistic ceiling is significantly negative, so better queue
modelling can't rescue it: the order-book collection isn't worth starting. Fees are not the
cause (most series charge makers nothing). The loss is adverse selection: the fills that
happen are the ones the price is moving away from. In-sample (Jan–Jun) the ceiling was
−0.18¢ (CI −0.42 to +0.06), so the edge got worse, not better, out of sample.

![Maker P&L by price, out of sample](reports/live/maker_by_price_oos.png)

Caveats: fills are at the T−24h quote, so orders aren't re-quoted as the market moves; one
contract per order ignores size; 4,172 markets had no trades in the window (no fills, so they
don't enter the P&L).

## Roadmap

1. ~~Run H1 on live Kalshi data~~: rejected (see above).
2. ~~Maker-side test (H3)~~: no edge, even under the touch ceiling (see above).
3. Add an LLM forecaster, tested only on markets that opened after the model's training cutoff
   (anything earlier risks the model already knowing the outcome). H2: blending the LLM with
   market price lowers out-of-sample Brier score versus market price alone.
4. Forward paper trading, with logged CLV.

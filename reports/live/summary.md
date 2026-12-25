# Favorite-longshot bias on Kalshi: H1 test

**H1.** On Kalshi binary contracts closing on or after 2026-07-01, buying the side priced ≥ $0.80 24h before close gives a mean net-of-fee return per dollar risked above zero at p < 0.05 (one-sided cluster bootstrap by event, n ≥ 1,000).

## Verdict (out-of-sample): REJECTED: no significant net-of-fee edge

| Out-of-sample | |
|---|---|
| Contracts (events) | 9,831 (8,686) |
| Mean price paid / fee | 0.911 / 0.55¢ |
| Hit rate | 89.12% |
| Mispricing at mid (hit rate − mid) | -0.31 pp |
| Half-spread paid by crossing | 1.64 pp |
| Mean return per $, gross | -2.19% |
| **Mean return per $, net** | **-2.80%** |
| 95% CI (cluster bootstrap) | [-3.51%, -2.10%] |
| One-sided p (H0: mean ≤ 0) | 1.0000 |
| Mean CLV vs T−1h mid | -4.09¢ (29% of trades beat the close) |

| In-sample (for reference only) | |
|---|---|
| Contracts (events) | 4,042 (2,978) |
| Mean price paid / fee | 0.917 / 0.51¢ |
| Hit rate | 90.95% |
| Mispricing at mid (hit rate − mid) | +0.93 pp |
| Half-spread paid by crossing | 1.66 pp |
| Mean return per $, gross | -0.82% |
| **Mean return per $, net** | **-1.39%** |
| 95% CI (cluster bootstrap) | [-2.42%, -0.37%] |
| One-sided p (H0: mean ≤ 0) | 0.9956 |
| Mean CLV vs T−1h mid | -5.26¢ (31% of trades beat the close) |

## Calibration

![calibration](calibration.png)

- in-sample: Brier 0.1518 = reliability 0.0002 − resolution 0.0789 + uncertainty 0.2307
- out-of-sample: Brier 0.1644 = reliability 0.0002 − resolution 0.0696 + uncertainty 0.2340
- Logistic recalibration fit in-sample: logit(p*) = -0.024 + 1.051·logit(price). A slope above 1 means prices are squeezed toward 50%, the favorite-longshot pattern.
- Out-of-sample Brier: market 0.1644 → recalibrated 0.1646; log loss 0.4934 → 0.4937.

## Return by contract price

![oos](return_by_price_oos.png)

![is](return_by_price_is.png)

## Sizing (out-of-sample)

![equity](equity_oos.png)

| Strategy | Bets | Final bankroll | Ann. Sharpe | Rule versions tried | Max drawdown |
|---|---|---|---|---|---|
| 0.25× Kelly on recalibrated p | 764 | 0.974 | -3.45 | 1 | 3.0% |
| Flat stake, favorites | 9,831 | 0.542 | -9.67 | 1 | 46.0% |

Rule versions tried: every version of the rule run on out-of-sample data, from [docs/trial_ledger.md](../../docs/trial_ledger.md).

## Favorite trades by category (out-of-sample)

| Category | n | Mean net return | Hit rate | Mean price |
|---|---|---|---|---|
| Sports | 7274 | -3.19% | 87.6% | 0.898 |
| Economics | 648 | -2.65% | 92.0% | 0.940 |
| Climate and Weather | 447 | -0.69% | 95.1% | 0.955 |
| Politics | 315 | -1.51% | 94.0% | 0.949 |
| Financials | 275 | -4.45% | 90.5% | 0.941 |
| Commodities | 259 | -2.75% | 91.9% | 0.940 |
| Entertainment | 212 | -0.97% | 94.8% | 0.953 |
| Science and Technology | 149 | +4.03% | 100.0% | 0.961 |
| Mentions | 107 | -2.94% | 91.6% | 0.934 |
| Crypto | 94 | +0.41% | 95.7% | 0.951 |
| Elections | 51 | -0.50% | 94.1% | 0.940 |

## Favorite trades by series (out-of-sample, largest first)

| Series | n | Mean net return | Hit rate | Mean price |
|---|---|---|---|---|
| KXLIGAMX1HSPREAD | 27 | -0.85% | 92.6% | 0.928 |
| KXBRASILEIRO1HBTTS | 26 | -4.46% | 80.8% | 0.838 |
| KXLIGAPORTUGAL1HBTTS | 24 | -8.13% | 79.2% | 0.857 |
| KXLIGAMXSPREAD | 24 | -1.03% | 91.7% | 0.918 |
| KXEFLCHAMPIONSHIPSPREAD | 24 | -15.30% | 79.2% | 0.929 |
| KXMLSSCORE | 23 | +4.30% | 100.0% | 0.956 |
| KXMLSSPREAD | 23 | -2.60% | 87.0% | 0.889 |
| KXKLEAGUESPREAD | 23 | -9.61% | 82.6% | 0.900 |
| KXSERIEA1HSPREAD | 23 | +3.33% | 95.7% | 0.923 |
| KXMLS1HSPREAD | 23 | +5.00% | 95.7% | 0.908 |
| KXSERIEA1HBTTS | 22 | -24.62% | 63.6% | 0.835 |
| KXARGPREMDIVSPREAD | 22 | -1.03% | 90.9% | 0.912 |

## Data and filters

Rows collected 53,122 (53,122 unique) → volume ≥ 100 53,122 → two-sided quote, spread ≤ 10¢, quote ≤ 6h old 30,355 (in-sample 8,425, out-of-sample 21,930).

10,662 markets had no YES bid at entry. Those are near-certain NOs whose NO side would cost $1, so they can't produce a favorite trade and have no mid-price for calibration.

Fees: Kalshi taker schedule, 0.07 × series fee multiplier × C × P × (1−P), rounded up per 100-contract order.

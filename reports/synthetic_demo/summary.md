> **SYNTHETIC DATA.** Generated to exercise the pipeline; these numbers are not a finding.

# Favorite-longshot bias on Kalshi: H1 test

**H1.** On Kalshi binary contracts closing on or after 2026-07-01, buying the side priced ≥ $0.80 24h before close gives a mean net-of-fee return per dollar risked above zero at p < 0.05 (one-sided cluster bootstrap by event, n ≥ 1,000).

## Verdict (out-of-sample): REJECTED: no significant net-of-fee edge

| Out-of-sample | |
|---|---|
| Contracts (events) | 2,350 (1,171) |
| Mean price paid / fee | 0.927 / 0.45¢ |
| Hit rate | 93.70% |
| Mean return per $, gross | +1.16% |
| **Mean return per $, net** | **+0.64%** |
| 95% CI (cluster bootstrap) | [-0.45%, +1.68%] |
| One-sided p (H0: mean ≤ 0) | 0.1164 |
| Mean CLV vs T−1h mid | -0.75¢ (35% of trades beat the close) |

| In-sample (for reference only) | |
|---|---|
| Contracts (events) | 8,088 (3,984) |
| Mean price paid / fee | 0.927 / 0.45¢ |
| Hit rate | 93.34% |
| Mean return per $, gross | +0.67% |
| **Mean return per $, net** | **+0.16%** |
| 95% CI (cluster bootstrap) | [-0.43%, +0.75%] |
| One-sided p (H0: mean ≤ 0) | 0.3042 |
| Mean CLV vs T−1h mid | -1.05¢ (35% of trades beat the close) |

## Calibration

![calibration](calibration.png)

- in-sample: Brier 0.1243 = reliability 0.0006 − resolution 0.1261 + uncertainty 0.2500
- out-of-sample: Brier 0.1257 = reliability 0.0009 − resolution 0.1249 + uncertainty 0.2500
- Logistic recalibration fit in-sample: logit(p*) = -0.020 + 1.166·logit(price). A slope above 1 means prices are squeezed toward 50%, the favorite-longshot pattern.
- Out-of-sample Brier: market 0.1257 → recalibrated 0.1252; log loss 0.3910 → 0.3879.

## Return by contract price

![oos](return_by_price_oos.png)

![is](return_by_price_is.png)

## Sizing (out-of-sample)

![equity](equity_oos.png)

| Strategy | Bets | Final bankroll | Ann. Sharpe | Rule versions tried | Max drawdown |
|---|---|---|---|---|---|
| 0.25× Kelly on recalibrated p | 1,975 | 1.594 | 2.45 | 1 | 12.1% |
| Flat stake, favorites | 2,350 | 1.233 | 1.80 | 1 | 12.9% |

## Favorite trades by series (out-of-sample, largest first)

| Series | n | Mean net return | Hit rate | Mean price |
|---|---|---|---|---|
| SYN00 | 192 | -1.04% | 92.2% | 0.927 |
| SYN04 | 190 | +1.00% | 94.7% | 0.935 |
| SYN11 | 188 | -0.92% | 92.6% | 0.929 |
| SYN02 | 178 | -1.01% | 91.6% | 0.917 |
| SYN08 | 170 | -2.98% | 90.0% | 0.922 |
| SYN10 | 166 | +3.03% | 96.4% | 0.931 |
| SYN05 | 165 | -0.19% | 92.7% | 0.924 |
| SYN06 | 157 | +4.02% | 96.8% | 0.928 |
| SYN09 | 155 | +2.63% | 94.2% | 0.917 |
| SYN12 | 147 | +1.44% | 93.9% | 0.921 |
| SYN13 | 142 | +3.05% | 95.8% | 0.927 |
| SYN07 | 136 | +2.28% | 95.6% | 0.933 |

## Data and filters

Rows collected 18,036 → volume ≥ 100 18,019 → two-sided quote, spread ≤ 10¢, quote ≤ 6h old 18,019 (in-sample 13,887, out-of-sample 4,132).

Fees: Kalshi general taker schedule, 0.07 × C × P × (1−P), rounded up per 100-contract order. Series with other fee rates are not adjusted.

# H3 pre-registration: do resting orders earn the spread?

Written and committed before fetching any trade data for out-of-sample markets.
The only data looked at so far is a 300-market in-sample pilot, used to test the code.

## Question

H1 showed takers lose on Kalshi: the bias is tiny and the spread plus fees eat it.
H3 asks the other side: does a trader who *posts* the bid and ask make money, once
the fills that come right before price moves against them are counted?

## Universe

The same markets as H1 (`analysis.prepare`, same filters). Out-of-sample = markets
closing on or after 2026-07-01: 21,930 markets. In-sample results are reported for
comparison only.

## Orders

At entry (24h before expected expiry) post two independent 1-contract limit orders at the touch:

- buy YES at the YES bid `b`
- buy NO at `1 - a`, where `a` is the YES ask (same as selling YES at the ask)

Each order is live from entry until the closing snapshot (1h before expiry), then cancelled.

## Fills

Kalshi publishes trade prints but no order-book history, so fills are bounded from both sides:

- **Floor (trade-through).** A trade prints strictly through our price after entry.
  We would surely have been filled, but this keeps only fills where price kept going
  against us. Pessimistic.
- **Ceiling (touch).** Also counts a trade at exactly our price where the taker hit our side
  (`taker_side = no` for the YES bid, `yes` for the NO bid). Assumes we were first in the
  queue. Optimistic.

Fills happen at our limit price.

## P&L and test

- P&L per filled contract = settlement payout − price − maker fee. The maker fee
  (0.0175 × P × (1−P), rounded up per 100-contract order) applies only on series whose
  `fee_type` charges makers.
- Statistic: mean P&L per filled contract, in cents.
- 95% CI and one-sided p-value from a 10,000-draw bootstrap clustered by event.

## Decision rule (out-of-sample, α = 0.05)

| Result | Verdict |
|---|---|
| Floor mean > 0 at p < 0.05 | **Edge**: profitable even on the worst fills |
| Ceiling 95% CI entirely below 0 | **No edge**: loses even on the best fills |
| Anything else | **Undecided**: depends on queue position; needs forward order-book collection |

Secondary, descriptive only: fill rates, P&L by price bucket, markout to the 1h-before-close mid.

## Known biases

- Our order doesn't exist in the real book, so it can't change anyone's behavior.
- 1-contract orders ignore size: a large print through our level fills us fully.
- `fee_type` is today's schedule applied to past markets.
- Markets with more than 200,000 trades in the window are truncated and flagged.

# Trial ledger

Every rule this repo has tested, how many versions of it were tried, and every time it was run
on out-of-sample data. The point: a backtest is only as trustworthy as the number of versions
that came before the one being reported. Here that number is **1 per hypothesis**.

Anyone can check it: the rules live in [`kalshi_flb/config.py`](../kalshi_flb/config.py), and
`git log -- kalshi_flb/config.py` shows every change to that file.

## Summary

| Hypothesis | Rule versions tried | Rule fixed in commit | Out-of-sample result | Verdict |
|---|---|---|---|---|
| H1: buy favorites ≥ $0.80 at T−24h (taker) | **1** | `4176dc9`, before any market data was collected | −2.80% per $ (CI −3.51% to −2.10%), Sharpe −9.67 | Rejected |
| H3: rest orders at the touch (maker) | **1** | `b252a43`, before any Jul–Dec trade data was fetched | floor −1.63¢, ceiling −0.80¢ per fill, both CIs < 0 | No edge |

Rules tested in total: **2**. Rules that won: **0**. Neither result needs a multiple-testing
discount, because that discount guards against a lucky winner and there isn't one: trying more
versions can make a fake edge look real, but it can't turn a real edge into a significant loss.

## Change log of `config.py`

| Commit | Date | Change | Affects a tested rule? |
|---|---|---|---|
| `4176dc9` | 2026-12-19 | File created: H1 entry time, price threshold, OOS date, fees, bootstrap | Defines H1 |
| `b252a43` | 2026-12-23 | Added `maker_fee_rate` | Defines H3; H1 untouched |

No H1 parameter has changed since the file was created.

## Every run that touched out-of-sample data

| When (UTC) | What | Why | Rule changed after? |
|---|---|---|---|
| 2026-12-19 18:02 | H1 pipeline on a partial copy of the data, still being collected (2 runs) | Code-path check: filters, empty buckets, chart rendering | No |
| 2026-12-19 19:19 | **H1 on the full dataset**: the reported result | Pre-registered test | No |
| 2026-12-19 19:20+ | Re-runs of H1 adding descriptive columns (mispricing at mid, half-spread) | Explain *why* it lost; same rule, same verdict | No |
| 2026-12-23 | H3 pilot on 300 **in-sample** markets only | Check the fill code | No (disclosed in the pre-registration) |
| 2026-12-23 16:07 | **H3 on 21,930 out-of-sample markets**: the reported result | Pre-registered test | No |
| 2026-12-23 16:07+ | H3 re-run to fix the chart title | Presentation only | No |

Bugs found during the build (historical prices read 100× too small, entry timed off the actual
close) were fixed before the full H1 run, so no reported number came from a buggy version.

## Rule for adding to this ledger

Any new hypothesis gets a row here, and its rule gets committed **before** the run on new data.
Any parameter change to a tested rule counts as a new version and increments its count.

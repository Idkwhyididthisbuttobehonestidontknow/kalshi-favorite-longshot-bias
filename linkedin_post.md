I tried to prove a well-known betting-market bias makes money on Kalshi. It doesn't, and the reason is more useful than the edge would have been.

The hypothesis comes from decades of research on the favorite-longshot bias (Thaler & Ziemba 1988; Snowberg & Wolfers 2010): people overpay for longshots, so heavy favorites should be underpriced. I wrote one falsifiable rule and fixed the out-of-sample date before collecting any data:

"Buying any contract priced ≥ $0.80, 24h before expiry, earns a positive return after fees, out of sample."

The data:
• Indexed 1.58M settled Kalshi markets across 4,288 series in 2026
• Sampled 53,122, capped per series per month so a few series couldn't dominate
• Every trade pays the real ask plus Kalshi's fee, with no mid-price fills
• Errors resampled by event, since outcomes within one event are correlated

The result (9,831 out-of-sample favorites):
→ Net return: −2.80% per dollar (95% CI −3.51% to −2.10%)
→ Mispricing at the mid: −0.31 pp, essentially zero
→ Half-spread paid: 1.64 pp. Fee: 0.55 pp.

What I learned:

1. Kalshi prices are well calibrated. 24h out, a 70¢ contract wins about 70% of the time. Correcting for the "bias" made forecasts no better out of sample.

2. The in-sample edge was a mirage. January–June showed favorites underpriced by +0.93 pp. July–December: −0.31 pp. Had I tuned on the first half, I'd have published a fake edge.

3. The spread is the tax. Takers lose on both ends: longshots under 10¢ lose 7% at the mid but 27% at the ask. Whatever bias exists goes to the market maker, not the trader.

4. Sizing matters even with no edge. Quarter-Kelly placed only 764 bets and lost 2.6%. Betting every favorite with flat stakes lost 46%.

Also worth knowing: an early version of my parser read historical prices 100× too small, and timing entries off the actual close would have leaked outcomes. Both were caught before any result was computed.

Next: test the liquidity-provider side (do resting orders at the mid earn the spread after adverse selection?), and an LLM forecaster evaluated only on markets that opened after its training cutoff.

Code, tests, and the full report: https://github.com/Idkwhyididthisbuttobehonestidontknow/kalshi-favorite-longshot-bias

#QuantitativeFinance #PredictionMarkets #MarketMicrostructure

# Backtest results (read before trading real money)

Data: real Binance 15-minute candles (BTC, ETH, SOL, BNB, XRP, DOGE), 2020-09 to 2026-09, resampled.
Method: strategy parameters were chosen on 2020-09..2024-12 only. 2025-01..2026-09 was then run once.
Costs: 0.25% round trip (0.5% also tested). Entries fill at the next candle open; stop wins ties.

| Strategy | Period | Trades | Win rate | Avg/trade | Profit factor |
|---|---|---|---|---|---|
| Trend Target (daily) | selection | 368 | 64% | +5.1% | 1.90 |
| Trend Target (daily) | untouched test | 109 | 53% | +0.6% | 1.12 |
| Dip Buyer (daily) | selection | 283 | 78% | +2.7% | 2.05 |
| Dip Buyer (daily) | untouched test | 107 | 68% | +0.1% | 1.05 |
| Swing 4H | selection | 1216 | 60% | +1.3% | 1.35 |
| Swing 4H | untouched test | 398 | 56% | -0.2% | 0.92 |
| Old 1h momentum style | both | 8661 / 3257 | 50% / 49% | -0.2% / -0.3% | 0.88 / 0.71 |

Over the same test period, buy-and-hold lost: BTC -16%, ETH -26%, SOL -47%, XRP -33%, DOGE -73%.

## What this means
- Win rate above 57% is reached in the selection period and by Dip Buyer on the test period (68%),
  but its average profit per trade there is about zero, and bootstrap intervals include losses.
- No strategy here has shown a proven, lasting profit. Results shrank sharply on unseen data.
- The ML models (research/) had no usable edge on real hourly data (AUC 0.51-0.53) and are not used.
- Run paper mode for weeks and check the Dashboard before any live money.

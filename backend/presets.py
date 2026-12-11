"""Strategy presets. Chosen on 2020-09..2024-12 Binance data, then run once on
2025-01..2026-09. See BACKTEST_RESULTS.md before trusting any of them.

Enhanced presets (2026-12): higher frequency, volume confirmation, tighter stops
for better PnL, and new strategy kinds (EMA cross, mean reversion, VWAP bounce).
"""
from strategy import StrategyParams

PRESETS: dict[str, StrategyParams] = {
    # Original presets (enhanced parameters)
    "steady": StrategyParams(kind="momentum", timeframe="1d", trend_len=50,
                             breakout_len=20, stop_atr=4.0, take_atr=3.0, max_bars=24,
                             volume_confirm=True, min_momentum_pct=0.3),
    "active": StrategyParams(kind="momentum", timeframe="4h", trend_len=200,
                             breakout_len=48, stop_atr=3.5, take_atr=2.5, max_bars=48,
                             volume_confirm=True, min_momentum_pct=0.2),
    "dip": StrategyParams(kind="pullback", timeframe="1d", trend_len=50, rsi_len=2,
                          rsi_entry=25.0, exit_len=10, stop_atr=4.0, max_bars=30,
                          volume_confirm=False),

    # New high-frequency presets
    "ema_cross_4h": StrategyParams(kind="ema_cross", timeframe="4h", trend_len=100,
                                   ema_fast_len=9, ema_slow_len=21, stop_atr=3.0,
                                   take_atr=2.0, max_bars=36, volume_confirm=True),
    "mean_rev_1h": StrategyParams(kind="mean_reversion", timeframe="1h", trend_len=50,
                                  bb_len=20, bb_std=2.0, stop_atr=2.5, take_atr=1.5,
                                  max_bars=24, volume_confirm=True),
    "vwap_15m": StrategyParams(kind="vwap_bounce", timeframe="15m", trend_len=100,
                               stop_atr=2.0, take_atr=1.5, max_bars=48,
                               volume_confirm=True),
    "breakout_1h": StrategyParams(kind="breakout", timeframe="1h", trend_len=100,
                                  breakout_len=20, exit_len=10, stop_atr=3.0,
                                  take_atr=2.5, max_bars=36, volume_confirm=True),
    "pullback_4h": StrategyParams(kind="pullback", timeframe="4h", trend_len=100,
                                  rsi_len=14, rsi_entry=35.0, exit_len=5,
                                  stop_atr=3.0, take_atr=2.0, max_bars=36,
                                  volume_confirm=True),
}

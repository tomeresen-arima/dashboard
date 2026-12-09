"""Strategy presets. Chosen on 2020-09..2024-12 Binance data, then run once on
2025-01..2026-09. See BACKTEST_RESULTS.md before trusting any of them.
"""
from strategy import StrategyParams

PRESETS: dict[str, StrategyParams] = {
    "steady": StrategyParams(kind="momentum", timeframe="1d", trend_len=50,
                             breakout_len=20, stop_atr=5.0, take_atr=3.0, max_bars=24),
    "active": StrategyParams(kind="momentum", timeframe="4h", trend_len=200,
                             breakout_len=48, stop_atr=4.0, take_atr=3.0, max_bars=48),
    "dip": StrategyParams(kind="pullback", timeframe="1d", trend_len=50, rsi_len=2,
                          rsi_entry=20.0, exit_len=10, stop_atr=5.0, max_bars=30),
}

"""Bot registry. The two original ids are kept so saved settings still work."""
from .base import SYMBOLS, BaseBot, Signal

__all__ = ["ALL_BOTS", "SYMBOLS", "BaseBot", "Signal", "get_bot"]

ALL_BOTS = [
    BaseBot("arimasna22", "ArimaSNA22 · Dip Buyer", "dip",
            "Daily candles. Buys a short sharp dip while price is above its 50-day "
            "average. Exits when price recovers above its 10-day average, at a wide "
            "stop, or after 30 days."),
    BaseBot("cryptolive7ai", "CryptoLive7AI · Trend Target", "steady",
            "Daily candles. Buys strength above the 50-day average, takes profit at "
            "3x daily range, stop at 5x, exits after 24 days."),
    BaseBot("swing4h", "Swing 4H (experimental)", "active",
            "4-hour candles, more trades. Lost money slightly on 2025-2026 test "
            "data: paper trade only."),
    # Enhanced high-frequency bots
    BaseBot("ema_cross", "EMA Cross 4H", "ema_cross_4h",
            "4-hour EMA(9/21) crossover. Higher frequency signals with volume "
            "confirmation. Tight 3x ATR stop, 2x ATR target."),
    BaseBot("mean_rev", "Mean Reversion 1H", "mean_rev_1h",
            "1-hour Bollinger Band bounce. Buys at lower band in uptrend, "
            "exits at middle band. High frequency, tight stops."),
    BaseBot("vwap_bounce", "VWAP Bounce 15m", "vwap_15m",
            "15-minute VWAP bounce strategy. Highest frequency with tight "
            "2x ATR stops. Volume-confirmed entries only."),
    BaseBot("breakout_1h", "Breakout 1H", "breakout_1h",
            "1-hour breakout above 20-bar high with volume confirmation. "
            "Catches momentum moves early."),
    BaseBot("pullback_4h", "Pullback 4H", "pullback_4h",
            "4-hour RSI pullback in uptrend. RSI(14) < 35 entry, exits at "
            "5-bar SMA. Balanced frequency and precision."),
]
BOTS_BY_ID = {b.id: b for b in ALL_BOTS}


def get_bot(bot_id: str) -> BaseBot | None:
    return BOTS_BY_ID.get(bot_id)


def list_bots() -> list[dict]:
    return [{"id": b.id, "name": b.name, "description": b.description,
             "symbols": b.symbols, "preset": b.preset, "timeframe": b.timeframe,
             "params": b.params.to_dict()} for b in ALL_BOTS]

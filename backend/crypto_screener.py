"""Crypto screener: breakout detection and EMA crossover signals."""
from __future__ import annotations

import asyncio

import feeds
import history
from indicators import calculate_indicators


def _ema(data: list[float], period: int) -> float:
    """Calculate EMA for the last value."""
    if not data or period <= 0:
        return data[-1] if data else 0.0
    multiplier = 2.0 / (period + 1)
    ema = data[0]
    for val in data[1:]:
        ema = (val - ema) * multiplier + ema
    return ema


async def crypto_screener() -> list[dict]:
    """Screen crypto pairs for breakouts and EMA crossovers."""
    snap = await feeds.refresh_market()
    market = snap.get("market", {})

    results = []
    for sym, data in market.items():
        price = data.get("price", 0)
        change = data.get("change_24h", 0)
        volume = data.get("volume", 0)
        ob = data.get("order_book", {})

        # Fetch candles from history module
        try:
            candles = await history.candles(sym, "1h", 100)
        except Exception:
            candles = []

        if not candles or len(candles) < 20:
            continue

        indicators = calculate_indicators(candles)
        rsi = indicators.get("rsi", 50)
        macd = indicators.get("macd", {})
        macd_hist = macd.get("histogram", 0)
        volume_ratio = indicators.get("volume_ratio", 1)
        sr = indicators.get("sr", {})
        near_support = sr.get("near_support", False)
        near_resistance = sr.get("near_resistance", False)
        direction = indicators.get("direction", 0)

        # Breakout detection
        breakout = False
        breakout_strength = 0.0
        if near_resistance and volume_ratio > 1.3 and change > 1:
            breakout = True
            breakout_strength = min(1.0, (volume_ratio / 3.0) + (abs(change) / 10.0))

        # EMA crossover
        closes = [c["close"] for c in candles]
        ema_fast = _ema(closes, 9)
        ema_slow = _ema(closes, 21)
        ema_cross = "none"
        if ema_fast > ema_slow * 1.001:
            ema_cross = "bullish"
        elif ema_fast < ema_slow * 0.999:
            ema_cross = "bearish"

        ema_gap_pct = ((ema_fast - ema_slow) / ema_slow * 100) if ema_slow else 0

        # Overall signals
        signals = []
        if breakout:
            signals.append("BREAKOUT")
        if ema_cross == "bullish" and macd_hist > 0:
            signals.append("BULLISH_EMA_CROSS")
        if ema_cross == "bearish" and macd_hist < 0:
            signals.append("BEARISH_EMA_CROSS")
        if rsi > 70:
            signals.append("OVERBOUGHT")
        if rsi < 30:
            signals.append("OVERSOLD")
        if change >= 3 and ema_cross == "bullish":
            signals.append("MOMENTUM_UP")
        elif change >= 5:
            signals.append("MOMENTUM_UP")
        if change <= -3 and ema_cross == "bearish":
            signals.append("MOMENTUM_DOWN")
        elif change <= -5:
            signals.append("MOMENTUM_DOWN")

        if not signals:
            continue

        results.append({
            "symbol": sym,
            "price": price,
            "change_24h": change,
            "volume": volume,
            "rsi": round(rsi, 1),
            "ema_fast": round(ema_fast, 2),
            "ema_slow": round(ema_slow, 2),
            "ema_gap_pct": round(ema_gap_pct, 2),
            "ema_cross": ema_cross,
            "macd_hist": round(macd_hist, 4),
            "volume_ratio": round(volume_ratio, 2),
            "breakout": breakout,
            "breakout_strength": round(breakout_strength, 3),
            "near_support": near_support,
            "near_resistance": near_resistance,
            "direction": direction,
            "signals": signals,
            "order_book_imbalance": round(
                (ob.get("bids", 0) - ob.get("asks", 0)) / (ob.get("bids", 0) + ob.get("asks", 0) + 1e-9), 3
            ),
        })

    results.sort(key=lambda x: (x["breakout_strength"], len(x["signals"])), reverse=True)
    return results
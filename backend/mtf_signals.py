"""Multi-timeframe signal aggregation."""
from __future__ import annotations

import asyncio

import history
import feeds
from indicators import calculate_indicators


async def multi_timeframe_signal(symbol: str) -> dict:
    """Aggregate signals from multiple timeframes (1m, 5m, 15m, 1h, 4h, 1d)."""
    timeframes = ["1m", "5m", "15m", "1h", "4h", "1d"]
    weights = {"1m": 0.05, "5m": 0.1, "15m": 0.15, "1h": 0.3, "4h": 0.25, "1d": 0.15}

    tf_results = {}
    weighted_score = 0.0
    total_weight = 0.0

    for tf in timeframes:
        try:
            candles = await history.candles(symbol, tf, 100)
            if not candles or len(candles) < 20:
                continue

            indicators = calculate_indicators(candles)
            rsi = indicators.get("rsi", 50)
            macd = indicators.get("macd", {})
            macd_hist = macd.get("histogram", 0)
            direction = indicators.get("direction", 0)
            volume_ratio = indicators.get("volume_ratio", 1)

            # Score for this timeframe (-1 to 1)
            score = 0.0
            # RSI component
            if rsi > 70:
                score -= 0.3  # overbought
            elif rsi > 55:
                score += 0.2
            elif rsi < 30:
                score += 0.2  # oversold bounce potential
            elif rsi < 45:
                score -= 0.1

            # MACD component
            if macd_hist > 0:
                score += 0.3
            else:
                score -= 0.3

            # Direction component
            score += direction * 0.3

            # Volume confirmation
            if volume_ratio > 1.5:
                score *= 1.2  # amplify

            score = max(-1.0, min(1.0, score))
            tf_results[tf] = {
                "score": round(score, 3),
                "rsi": round(rsi, 1),
                "macd_hist": round(macd_hist, 4),
                "direction": direction,
                "volume_ratio": round(volume_ratio, 2),
            }

            weighted_score += score * weights[tf]
            total_weight += weights[tf]

        except Exception:
            continue

    if total_weight == 0:
        return {"symbol": symbol, "error": "No data"}

    final_score = weighted_score / total_weight

    # Determine signal
    if final_score > 0.3:
        signal = "STRONG_BUY"
    elif final_score > 0.1:
        signal = "BUY"
    elif final_score < -0.3:
        signal = "STRONG_SELL"
    elif final_score < -0.1:
        signal = "SELL"
    else:
        signal = "NEUTRAL"

    # Confluence: how many timeframes agree
    bullish_count = sum(1 for r in tf_results.values() if r["score"] > 0.1)
    bearish_count = sum(1 for r in tf_results.values() if r["score"] < -0.1)

    return {
        "symbol": symbol,
        "signal": signal,
        "score": round(final_score, 3),
        "confidence": round(abs(final_score), 3),
        "timeframes": tf_results,
        "confluence": {
            "bullish": bullish_count,
            "bearish": bearish_count,
            "total": len(tf_results),
        },
    }


async def multi_timeframe_scan(symbols: list[str] | None = None) -> list[dict]:
    """Scan multiple symbols for multi-timeframe signals."""
    if symbols is None:
        snap = await feeds.get_market_snapshot()
        symbols = list(snap.get("market", {}).keys())

    results = await asyncio.gather(
        *[multi_timeframe_signal(s) for s in symbols],
        return_exceptions=True,
    )

    out = []
    for r in results:
        if isinstance(r, dict) and "error" not in r:
            out.append(r)

    # Sort by absolute score (strongest signals first)
    out.sort(key=lambda x: abs(x.get("score", 0)), reverse=True)
    return out
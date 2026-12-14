"""Stock screener: 5-year profitability + technicals + Yahoo fundamentals.

Scores (all 0-100):
- profitability_score: long-term (5y) return/volatility/drawdown/trend score.
- technical_score: trend/momentum/RSI/52-week/volume score from daily closes.
- fundamental_score: valuation/quality/growth/leverage/analysts, when Yahoo
  quoteSummary data is available (otherwise None and excluded from blending).
- combined_score: 0.35/0.35/0.30 (profitability/technical/fundamental) when
  fundamentals exist, else 0.5/0.5 profitability/technical.
"""
from __future__ import annotations

import asyncio
import statistics
import time

import httpx

import indicators
import stock_feed

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}

# Screener universe extends the quote feed with large-cap staples/financials.
EXTRA_SCREENER_SYMBOLS = ["HD", "PG", "UNH", "CVX", "KO", "PEP", "MRK", "ABT", "ACN", "COST"]
SCREENER_SYMBOLS = list(dict.fromkeys(
    [*stock_feed.DEFAULT_STOCK_SYMBOLS, *EXTRA_SCREENER_SYMBOLS]))

CACHE_TTL = 300  # seconds; screener polling every 60s reuses one computation
_cache: dict = {"results": [], "ts": 0.0}
_cache_lock = asyncio.Lock()


def _sma(values: list[float], period: int) -> float | None:
    if len(values) < period:
        return None
    return sum(values[-period:]) / period


def _ema_series(values: list[float], period: int) -> list[float]:
    k = 2 / (period + 1)
    out: list[float] = []
    prev = None
    for v in values:
        prev = v if prev is None else v * k + prev * (1 - k)
        out.append(prev)
    return out


def _ret(values: list[float], sessions_ago: int) -> float | None:
    if len(values) <= sessions_ago or values[-sessions_ago - 1] <= 0:
        return None
    return (values[-1] - values[-sessions_ago - 1]) / values[-sessions_ago - 1] * 100


def _technical_analysis(closes: list[float], volumes: list[float]) -> dict:
    """Pure technical scoring from paired daily closes/volumes (offline-testable)."""
    price = closes[-1]
    recent_252 = closes[-252:]
    high_52w, low_52w = max(recent_252), min(recent_252)
    sma_50 = _sma(closes, 50)
    sma_200 = _sma(closes, 200)
    ema_9 = _ema_series(closes, 9)[-1]
    ema_21 = _ema_series(closes, 21)[-1]
    rsi_14 = indicators.rsi(closes, 14)
    ret_1m, ret_3m, ret_6m = _ret(closes, 21), _ret(closes, 63), _ret(closes, 126)
    # Yahoo's last daily bar is today's *partial* session (live price, but
    # volume accumulated so far), which systematically understates the ratio.
    # Use the last completed session instead: volumes[-2] vs the 20 before it.
    if len(volumes) >= 22:
        ref_volume = volumes[-2]
        window = volumes[-22:-2]
    elif volumes:
        ref_volume = volumes[-1]
        window = volumes[:-1][-20:]
    else:
        ref_volume, window = 0, []
    avg_vol_20 = sum(window) / len(window) if window else 0.0
    volume_ratio = (ref_volume / avg_vol_20) if avg_vol_20 else None

    signals: list[str] = []
    score = 0.0
    # Trend (30)
    if sma_200 and price > sma_200:
        score += 15
        signals.append("ABOVE_SMA200")
    elif sma_200:
        signals.append("BELOW_SMA200")
    if sma_50 and sma_200 and sma_50 > sma_200:
        score += 10
        signals.append("UP_TREND")
    elif sma_50 and sma_200:
        signals.append("DOWN_TREND")
    if ema_9 > ema_21:
        score += 5
    # Momentum (30)
    for ret, threshold in ((ret_1m, 5.0), (ret_3m, 10.0)):
        if ret is None:
            continue
        if ret > threshold:
            score += 15
            signals.append("MOMENTUM_UP")
        elif ret < -threshold:
            signals.append("MOMENTUM_DOWN")
    if len(closes) > 21:
        ema9_prev = _ema_series(closes[:-1], 9)[-1]
        ema21_prev = _ema_series(closes[:-1], 21)[-1]
    else:
        ema9_prev = ema21_prev = None
    if ema9_prev is not None and ema9_prev <= ema21_prev and ema_9 > ema_21:
        signals.append("EMA_CROSS_UP")
        score += 5
    elif ema9_prev is not None and ema9_prev >= ema21_prev and ema_9 < ema_21:
        signals.append("EMA_CROSS_DOWN")
    # RSI band (15)
    if rsi_14 < 30:
        score += 10
        signals.append("OVERSOLD")
    elif rsi_14 > 70:
        signals.append("OVERBOUGHT")
    elif 50 <= rsi_14 <= 65:
        score += 15
    elif 40 <= rsi_14 < 50:
        score += 8
    # 52-week position (15)
    dist_high = (price - high_52w) / high_52w * 100 if high_52w else 0.0
    dist_low = (price - low_52w) / low_52w * 100 if low_52w else 0.0
    if dist_high >= -2:
        score += 15
        signals.append("BREAKOUT_52W")
    elif dist_high >= -10:
        score += 8
    if dist_low <= 5:
        signals.append("NEAR_52W_LOW")
    # Volume (10)
    if volume_ratio is not None and volume_ratio >= 1.5:
        score += 10
        signals.append("VOLUME_SURGE")
    elif volume_ratio is not None and volume_ratio >= 1.2:
        score += 5

    return {
        "rsi_14": round(rsi_14, 1),
        "sma_50": round(sma_50, 2) if sma_50 else None,
        "ema_9": round(ema_9, 2),
        "ema_21": round(ema_21, 2),
        "return_1m": round(ret_1m, 2) if ret_1m is not None else None,
        "return_3m": round(ret_3m, 2) if ret_3m is not None else None,
        "return_6m": round(ret_6m, 2) if ret_6m is not None else None,
        "dist_to_52w_high_pct": round(dist_high, 2),
        "dist_to_52w_low_pct": round(dist_low, 2),
        "volume_ratio": round(volume_ratio, 2) if volume_ratio is not None else None,
        "signals": list(dict.fromkeys(signals)),
        "technical_score": round(min(100.0, score), 1),
    }


def _raw(node) -> float | None:
    if isinstance(node, dict):
        v = node.get("raw")
        return float(v) if isinstance(v, (int, float)) else None
    return float(node) if isinstance(node, (int, float)) else None


def signal_for_score(combined: float) -> tuple[str, str]:
    """Map a 0-100 combined score to (BUY|HOLD|SELL, detailed recommendation)."""
    if combined >= 75:
        return "BUY", "Strong Buy"
    if combined >= 60:
        return "BUY", "Buy"
    if combined >= 40:
        return "HOLD", "Hold"
    if combined >= 25:
        return "SELL", "Reduce"
    return "SELL", "Sell"


def _fundamental_score(f: dict) -> float | None:
    """Score Yahoo quoteSummary fundamentals (0-100); None when no data."""
    if not f:
        return None
    parts: list[tuple[float, float]] = []  # (points, max_points)

    pe = f.get("trailing_pe")
    if pe:
        parts.append((25 if pe < 15 else 18 if pe <= 25 else 8 if pe <= 40 else 0, 25))
    peg = f.get("peg")
    if peg:
        parts.append((15 if peg < 1 else 10 if peg <= 2 else 4 if peg <= 3 else 0, 15))
    margins = f.get("profit_margins")
    if margins is not None:
        parts.append((20 if margins > 0.25 else 14 if margins > 0.15 else 7 if margins > 0.05 else 0, 20))
    growth = f.get("revenue_growth")
    if growth is not None:
        parts.append((15 if growth > 0.15 else 10 if growth > 0.05 else 5 if growth > 0 else 0, 15))
    earnings = f.get("earnings_growth")
    if earnings is not None:
        parts.append((10 if earnings > 0.15 else 6 if earnings > 0.05 else 3 if earnings > 0 else 0, 10))
    debt = f.get("debt_to_equity")
    if debt is not None:
        parts.append((10 if debt < 50 else 6 if debt < 150 else 2 if debt < 300 else 0, 10))
    upside = f.get("analyst_upside_pct")
    if upside is not None:
        parts.append((5 if upside > 10 else 3 if upside > 0 else 0, 5))
    if not parts:
        return None
    if len(parts) < 3:
        # A score rescaled from 1-2 fields (e.g. only analyst upside) reads as
        # a confident 0/100 on almost no evidence — treat it as unavailable.
        return None
    earned = sum(p for p, _ in parts)
    possible = sum(m for _, m in parts)
    return round(earned / possible * 100, 1) if possible else None


_crumb: dict = {"value": "", "ts": 0.0}
_crumb_lock = asyncio.Lock()


async def _yahoo_crumb(client: httpx.AsyncClient) -> str | None:
    """Yahoo quoteSummary needs a cookie + crumb pair; cache both briefly."""
    if _crumb["value"] and time.time() - _crumb["ts"] < 1800:
        return _crumb["value"]
    try:
        await client.get("https://fc.yahoo.com/")
        r = await client.get("https://query2.finance.yahoo.com/v1/test/getcrumb")
        if r.status_code == 200 and r.text.strip():
            _crumb.update(value=r.text.strip(), ts=time.time())
            return _crumb["value"]
    except Exception:
        pass
    return None


async def _fetch_fundamentals(symbol: str, client: httpx.AsyncClient) -> dict:
    crumb = await _yahoo_crumb(client)
    if not crumb:
        return {}
    try:
        r = await client.get(
            f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{symbol}",
            params={"modules": "price,summaryDetail,defaultKeyStatistics,financialData",
                    "crumb": crumb},
        )
        if r.status_code != 200:
            return {}
        result = (r.json().get("quoteSummary", {}).get("result") or [None])[0] or {}
    except Exception:
        return {}
    price = result.get("price", {})
    detail = result.get("summaryDetail", {})
    stats = result.get("defaultKeyStatistics", {})
    financials = result.get("financialData", {})
    current = _raw(price.get("regularMarketPrice"))
    target = _raw(financials.get("targetMeanPrice"))
    return {
        "trailing_pe": _raw(detail.get("trailingPE")),
        "peg": _raw(stats.get("pegRatio")),
        "beta": _raw(detail.get("beta")),
        "dividend_yield": _raw(detail.get("dividendYield")),
        "profit_margins": _raw(financials.get("profitMargins")),
        "revenue_growth": _raw(financials.get("revenueGrowth")),
        "earnings_growth": _raw(financials.get("earningsGrowth")),
        "debt_to_equity": _raw(financials.get("debtToEquity")),
        "analyst_target_mean": target,
        "analyst_upside_pct": round((target - current) / current * 100, 2)
        if target and current else None,
        "market_cap": _raw(price.get("marketCap")),
        "eps_ttm": _raw(stats.get("trailingEps")),
    }


async def fetch_stock_fundamentals(symbol: str) -> dict:
    """Fetch 5-year price history, score it, and blend in technicals/fundamentals."""
    try:
        async with httpx.AsyncClient(timeout=15, headers=HEADERS) as client:
            r = await client.get(
                f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
                params={"interval": "1d", "range": "5y"},
            )
            if r.status_code != 200:
                return {"symbol": symbol, "error": "Failed to fetch chart data"}

            data = r.json()
            result = data.get("chart", {}).get("result", [])
            if not result:
                return {"symbol": symbol, "error": "No chart data"}

            meta = result[0].get("meta", {})
            quote = result[0].get("indicators", {}).get("quote", [{}])[0]

            raw_closes = quote.get("close", []) or []
            raw_volumes = quote.get("volume", []) or []
            paired = []
            for i, close in enumerate(raw_closes):
                if close is None:
                    continue
                volume = raw_volumes[i] if i < len(raw_volumes) else 0
                paired.append((close, volume or 0))
            closes = [c for c, _ in paired]
            volumes = [v for _, v in paired]

            if len(closes) < 20:
                return {"symbol": symbol, "error": "Insufficient price data"}

            current_price = meta.get("regularMarketPrice", closes[-1])
            name = meta.get("shortName", symbol)

            first_price = closes[0]
            total_return = (current_price - first_price) / first_price * 100
            annualized_return = ((current_price / first_price) ** (1 / 5) - 1) * 100 if first_price > 0 else 0

            daily_returns = [
                (closes[i] - closes[i - 1]) / closes[i - 1]
                for i in range(1, len(closes)) if closes[i - 1] > 0
            ]
            volatility = statistics.stdev(daily_returns) * (252 ** 0.5) * 100 if len(daily_returns) > 1 else 0

            peak = closes[0]
            max_dd = 0
            for c in closes:
                peak = max(peak, c)
                max_dd = max(max_dd, (peak - c) / peak * 100)

            avg_volume = sum(volumes) / len(volumes) if volumes else 0
            recent = closes[-252:]
            high_52w, low_52w = max(recent), min(recent)

            sma_200 = sum(closes[-200:]) / min(200, len(closes))
            trend_factor = 1 + (annualized_return / 100 * 0.5)
            expected_price = sma_200 * trend_factor
            # Keep the model estimate in a sane band around the live price:
            # after a crash far below SMA200 (or a parabolic run), the raw
            # trend extrapolation otherwise prints absurd upsides (+80%+).
            if current_price and current_price > 0:
                expected_price = min(max(expected_price, 0.5 * current_price),
                                     1.5 * current_price)

            score = 0
            if total_return > 0:
                score += min(30, total_return / 5)
            if annualized_return > 5:
                score += min(20, annualized_return * 2)
            if volatility < 30:
                score += 20
            elif volatility < 50:
                score += 10
            if max_dd < 30:
                score += 15
            elif max_dd < 50:
                score += 8
            if current_price > sma_200:
                score += 15

            if score >= 75:
                rating = "Excellent"
            elif score >= 50:
                rating = "Good"
            elif score >= 25:
                rating = "Fair"
            else:
                rating = "Poor"

            upside_pct = ((expected_price - current_price) / current_price * 100) if current_price else 0

            technical = _technical_analysis(closes, volumes)
            fundamentals = await _fetch_fundamentals(symbol, client)
            fundamental_score = _fundamental_score(fundamentals)
            profitability = round(min(100.0, max(0.0, score)), 1)
            technical_score = technical["technical_score"]
            if fundamental_score is not None:
                combined = (0.35 * profitability + 0.35 * technical_score
                            + 0.30 * fundamental_score)
            else:
                combined = 0.5 * profitability + 0.5 * technical_score
            combined = round(min(100.0, max(0.0, combined)), 1)
            signal, recommendation = signal_for_score(combined)

            return {
                "symbol": symbol,
                "name": name,
                "current_price": round(current_price, 2),
                "expected_price": round(expected_price, 2),
                "upside_pct": round(upside_pct, 2),
                "rating": rating,
                "profitability_score": profitability,
                "technical_score": technical_score,
                "fundamental_score": fundamental_score,
                "combined_score": combined,
                "signal": signal,
                "recommendation": recommendation,
                "signals": technical["signals"],
                "technical": technical,
                "fundamentals": fundamentals,
                "metrics": {
                    "total_return_5y": round(total_return, 2),
                    "annualized_return": round(annualized_return, 2),
                    "volatility": round(volatility, 2),
                    "max_drawdown": round(max_dd, 2),
                    "avg_volume": round(avg_volume, 0),
                    "high_52w": round(high_52w, 2),
                    "low_52w": round(low_52w, 2),
                    "sma_200": round(sma_200, 2),
                    "data_points": len(closes),
                },
            }
    except Exception as e:
        return {"symbol": symbol, "error": str(e)}


async def stock_screener(symbols: list[str] | None = None) -> list[dict]:
    """Screen stocks by combined profitability/technical/fundamental score (cached 5m)."""
    if symbols is None and _cache["results"] and time.time() - _cache["ts"] < CACHE_TTL:
        return _cache["results"]
    symbols = symbols or SCREENER_SYMBOLS
    await stock_feed.refresh_stocks(symbols)
    results = await asyncio.gather(
        *[fetch_stock_fundamentals(s) for s in symbols],
        return_exceptions=True,
    )
    out = [r for r in results if isinstance(r, dict) and "error" not in r]
    out.sort(key=lambda x: x.get("combined_score", 0), reverse=True)
    if symbols == SCREENER_SYMBOLS:
        async with _cache_lock:
            _cache.update(results=out, ts=time.time())
    return out

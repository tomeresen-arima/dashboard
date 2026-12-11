"""Stock screener: 5-year profitability + expected price estimates."""
from __future__ import annotations

import asyncio
import statistics

import stock_feed


async def fetch_stock_fundamentals(symbol: str) -> dict:
    """Fetch 5-year price history and compute profitability + expected price."""
    import httpx

    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }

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
            indicators = result[0].get("indicators", {})
            quote = indicators.get("quote", [{}])[0]

            closes = [c for c in quote.get("close", []) if c is not None]
            volumes = [v for v in quote.get("volume", []) if v is not None]

            if not closes or len(closes) < 20:
                return {"symbol": symbol, "error": "Insufficient price data"}

            current_price = meta.get("regularMarketPrice", closes[-1])
            name = meta.get("shortName", symbol)

            # 5-year performance metrics
            first_price = closes[0]
            total_return = (current_price - first_price) / first_price * 100
            annualized_return = ((current_price / first_price) ** (1 / 5) - 1) * 100 if first_price > 0 else 0

            # Volatility
            daily_returns = []
            for i in range(1, len(closes)):
                if closes[i - 1] > 0:
                    daily_returns.append((closes[i] - closes[i - 1]) / closes[i - 1])
            volatility = statistics.stdev(daily_returns) * (252 ** 0.5) * 100 if len(daily_returns) > 1 else 0

            # Max drawdown
            peak = closes[0]
            max_dd = 0
            for c in closes:
                if c > peak:
                    peak = c
                dd = (peak - c) / peak * 100
                max_dd = max(max_dd, dd)

            # Average volume
            avg_volume = sum(volumes) / len(volumes) if volumes else 0

            # 52-week high/low
            recent = closes[-252:] if len(closes) >= 252 else closes
            high_52w = max(recent)
            low_52w = min(recent)

            # Expected price: trend continuation + mean reversion
            sma_200 = sum(closes[-200:]) / min(200, len(closes)) if closes else current_price
            trend_factor = 1 + (annualized_return / 100 * 0.5)
            expected_price = sma_200 * trend_factor

            # Profitability score (0-100)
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

            return {
                "symbol": symbol,
                "name": name,
                "current_price": round(current_price, 2),
                "expected_price": round(expected_price, 2),
                "upside_pct": round(upside_pct, 2),
                "rating": rating,
                "profitability_score": round(score, 1),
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
    """Screen stocks for 5-year profitability and expected price."""
    symbols = symbols or stock_feed.DEFAULT_STOCK_SYMBOLS
    await stock_feed.refresh_stocks(symbols)
    results = await asyncio.gather(
        *[fetch_stock_fundamentals(s) for s in symbols],
        return_exceptions=True,
    )
    out = []
    for r in results:
        if isinstance(r, dict) and "error" not in r:
            out.append(r)
    out.sort(key=lambda x: x.get("profitability_score", 0), reverse=True)
    return out
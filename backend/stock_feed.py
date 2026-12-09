"""Stock market data feed using Yahoo Finance public API (no key needed)."""
from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone

import httpx

DEFAULT_STOCK_SYMBOLS = [
    "AAPL", "MSFT", "GOOGL", "AMZN", "TSLA",
    "NVDA", "META", "NFLX", "AMD", "INTC",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}


async def fetch_stock_quote(symbol: str) -> dict | None:
    """Fetch a single stock quote from Yahoo Finance."""
    try:
        async with httpx.AsyncClient(timeout=10, headers=HEADERS) as client:
            r = await client.get(
                f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
                params={"interval": "1d", "range": "5d"},
            )
            if r.status_code != 200:
                return None
            data = r.json()
            result = data.get("chart", {}).get("result", [])
            if not result:
                return None
            meta = result[0].get("meta", {})
            indicators = result[0].get("indicators", {})
            quote = indicators.get("quote", [{}])[0]

            price = meta.get("regularMarketPrice", 0)
            prev_close = meta.get("previousClose", price)
            change_pct = ((price - prev_close) / prev_close * 100) if prev_close else 0

            closes = quote.get("close", [])
            volumes = quote.get("volume", [])
            highs = quote.get("high", [])
            lows = quote.get("low", [])
            opens = quote.get("open", [])

            candles = []
            for i in range(len(closes)):
                if closes[i] is not None:
                    candles.append({
                        "open": opens[i] or closes[i],
                        "high": highs[i] or closes[i],
                        "low": lows[i] or closes[i],
                        "close": closes[i],
                        "volume": volumes[i] or 0,
                    })

            return {
                "symbol": symbol,
                "price": price,
                "change_24h": round(change_pct, 2),
                "volume": meta.get("regularMarketVolume", 0),
                "market_cap": meta.get("marketCap", 0),
                "previous_close": prev_close,
                "candles": candles,
                "currency": meta.get("currency", "USD"),
                "exchange": meta.get("exchangeName", ""),
                "name": meta.get("shortName", symbol),
            }
    except Exception:
        return None


async def fetch_stock_quotes(symbols: list[str] | None = None) -> dict[str, dict]:
    """Fetch quotes for multiple stock symbols concurrently."""
    symbols = symbols or DEFAULT_STOCK_SYMBOLS
    results = await asyncio.gather(
        *[fetch_stock_quote(s) for s in symbols],
        return_exceptions=True,
    )
    out = {}
    for sym, r in zip(symbols, results):
        if isinstance(r, dict) and r is not None:
            out[sym] = r
    return out


# Simple cache
_cache: dict = {"stocks": {}, "ts": 0}
_cache_lock = asyncio.Lock()
CACHE_TTL = 60  # seconds


async def refresh_stocks(symbols: list[str] | None = None) -> dict[str, dict]:
    """Refresh stock cache and return updated quotes."""
    quotes = await fetch_stock_quotes(symbols)
    async with _cache_lock:
        if quotes:
            _cache["stocks"] = quotes
        _cache["ts"] = time.time()
    return quotes


async def get_stock_snapshot() -> dict[str, dict]:
    """Return cached stock quotes."""
    async with _cache_lock:
        if time.time() - _cache["ts"] > CACHE_TTL:
            pass  # stale but return what we have
        return dict(_cache["stocks"])
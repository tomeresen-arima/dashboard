"""Live market data feeds.

- Prices: ccxt public tickers (no API key needed) with an in-memory cache so
  the dashboard and bots share one snapshot.
- Sentiment: derived heuristically from price momentum + a public
  Fear & Greed index when reachable (alternative.me). This is a transparent
  proxy, not a trained model.
- News: CryptoCompare news API (free, keyless) with graceful fallback.

All network calls are best-effort and wrapped so a failure never crashes the
app; stale cache is returned instead.
"""
from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone

import httpx

try:
    import ccxt  # type: ignore
except Exception:  # pragma: no cover
    ccxt = None

# Must cover every symbol any bot watches, or that bot can never signal on it.
DEFAULT_SYMBOLS = [
    "BTC/USDT",
    "ETH/USDT",
    "SOL/USDT",
    "BNB/USDT",
    "XRP/USDT",
    "DOGE/USDT",
]

_cache: dict[str, dict] = {"prices": {}, "sentiment": {}, "news": [], "open_interest": {}, "ts": 0}
_cache_lock = asyncio.Lock()

# Shared ccxt exchange instances for public data. Binance geo-blocks some
# regions (error -2015) even on public endpoints, so we try several providers
# and use the first that returns data.
_EXCHANGE_CANDIDATES = ["binance", "kraken", "coinbase", "okx", "bybit"]
_exchanges: list = []
if ccxt is not None:
    for _name in _EXCHANGE_CANDIDATES:
        _klass = getattr(ccxt, _name, None)
        if _klass is None:
            continue
        try:
            _exchanges.append(_klass({"enableRateLimit": True}))
        except Exception:
            continue


async def _fetch_fear_greed() -> float | None:
    """Return 0..100 fear&greed value or None."""
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get("https://api.alternative.me/fng/?limit=1")
            if r.status_code == 200:
                data = r.json().get("data", [])
                if data:
                    return float(data[0]["value"])
    except Exception:
        return None
    return None


async def _fetch_tickers(symbols: list[str]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    if not _exchanges:
        return out

    def _blocking(exchange) -> dict:
        tickers = exchange.fetch_tickers()
        res = {}
        for sym in symbols:
            t = tickers.get(sym)
            if not t:
                continue
            last = t.get("last") or 0.0
            open_ = t.get("open") or last
            change = ((last - open_) / open_ * 100.0) if open_ else 0.0
            res[sym] = {"price": float(last), "change_24h": float(change)}
        return res

    for exchange in _exchanges:
        try:
            res = await asyncio.to_thread(_blocking, exchange)
        except Exception:
            continue
        if res:
            return res
    return out


async def _fetch_open_interest(symbols: list[str]) -> dict[str, dict]:
    """Fetch open interest data for futures contracts."""
    out: dict[str, dict] = {}
    if not _exchanges:
        return out

    def _blocking(exchange) -> dict:
        res = {}
        for sym in symbols:
            try:
                # Try to fetch open interest - not all exchanges support this
                if hasattr(exchange, "fetch_open_interest"):
                    oi = exchange.fetch_open_interest(sym)
                    if oi:
                        res[sym] = {
                            "open_interest": float(oi.get("openInterestAmount", 0)),
                            "open_interest_value": float(oi.get("openInterestValue", 0)),
                        }
            except Exception:
                # If open interest fetch fails, just skip this symbol
                continue
        return res

    for exchange in _exchanges:
        try:
            res = await asyncio.to_thread(_blocking, exchange)
        except Exception:
            continue
        if res:
            return res
    return out


def _sentiment_from_change(change_24h: float, fg: float | None) -> float:
    # Map momentum to -1..1, then blend with fear&greed if available.
    momentum = max(-1.0, min(1.0, change_24h / 5.0))
    if fg is None:
        return momentum
    fg_norm = (fg - 50.0) / 50.0  # -1..1
    return max(-1.0, min(1.0, 0.6 * momentum + 0.4 * fg_norm))


def _label(score: float) -> str:
    if score > 0.25:
        return "bullish"
    if score < -0.25:
        return "bearish"
    return "neutral"


async def refresh_market(symbols: list[str] | None = None) -> dict:
    """Refresh the shared cache and return it. Safe to call concurrently."""
    symbols = symbols or DEFAULT_SYMBOLS
    tickers = await _fetch_tickers(symbols)
    open_interest = await _fetch_open_interest(symbols)
    fg = await _fetch_fear_greed()

    prices: dict[str, dict] = {}
    sentiment: dict[str, dict] = {}
    oi_data: dict[str, dict] = {}
    for sym in symbols:
        t = tickers.get(sym)
        if not t:
            # keep previous value if present
            prev = _cache["prices"].get(sym)
            if prev:
                prices[sym] = prev
            continue
        score = _sentiment_from_change(t["change_24h"], fg)
        prices[sym] = {
            "symbol": sym,
            "price": t["price"],
            "change_24h": t["change_24h"],
            "ts": datetime.now(timezone.utc).isoformat(),
        }
        sentiment[sym] = {
            "symbol": sym,
            "score": round(score, 4),
            "label": _label(score),
            "ts": datetime.now(timezone.utc).isoformat(),
        }
        # Add open interest if available
        oi = open_interest.get(sym)
        if oi:
            oi_data[sym] = {
                "symbol": sym,
                "open_interest": oi["open_interest"],
                "open_interest_value": oi["open_interest_value"],
                "ts": datetime.now(timezone.utc).isoformat(),
            }

    async with _cache_lock:
        if prices:
            _cache["prices"] = prices
        if sentiment:
            _cache["sentiment"] = sentiment
        if oi_data:
            _cache["open_interest"] = oi_data
        _cache["ts"] = time.time()

    return await get_market_snapshot()


async def get_market_snapshot() -> dict:
    """Return the combined snapshot used by bots and the dashboard."""
    async with _cache_lock:
        prices = dict(_cache["prices"])
        sentiment = dict(_cache["sentiment"])
        news = list(_cache["news"])
        open_interest = dict(_cache["open_interest"])

    # Build the compact snapshot bots consume.
    market: dict[str, dict] = {}
    for sym, p in prices.items():
        s = sentiment.get(sym, {})
        oi = open_interest.get(sym, {})
        market[sym] = {
            "price": p["price"],
            "change_24h": p["change_24h"],
            "sentiment": s.get("score", 0.0),
            "open_interest": oi.get("open_interest", 0),
        }

    return {
        "market": market,
        "prices": prices,
        "sentiment": sentiment,
        "news": news,
        "open_interest": open_interest,
        "ts": _cache["ts"],
    }


async def _fetch_news() -> list[dict]:
    try:
        async with httpx.AsyncClient(timeout=6) as client:
            r = await client.get(
                "https://min-api.cryptocompare.com/data/v2/news/?lang=EN",
            )
            if r.status_code == 200:
                items = r.json().get("Data", [])[:12]
                out = []
                for it in items:
                    out.append(
                        {
                            "title": it.get("title", ""),
                            "url": it.get("url", ""),
                            "source": it.get("source_info", {}).get("name", "")
                            or it.get("source", ""),
                            "ts": datetime.fromtimestamp(
                                it.get("published_on", time.time()), tz=timezone.utc
                            ).isoformat(),
                        }
                    )
                return out
    except Exception:
        return []
    return []


async def refresh_news() -> list[dict]:
    items = await _fetch_news()
    async with _cache_lock:
        if items:
            _cache["news"] = items
        return list(_cache["news"])

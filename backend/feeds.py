"""Live market data feeds.

- Prices: ccxt public tickers (no API key needed) with an in-memory cache so
  the dashboard and bots share one snapshot.
- Candles: OHLCV history for technical indicators.
- Order book: bid/ask imbalance for order flow confirmation.
- Volume: 24h volume for volume confirmation gates.
- Macro: BTC dominance, ETH/BTC ratio, stablecoin ratios, funding rates.
- Sentiment: Fear & Greed + keyword-based news sentiment.
- News: CryptoCompare news API (free, keyless).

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

DEFAULT_SYMBOLS = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT", "XRP/USDT"]
CANDLE_LIMIT = 100

_cache: dict[str, dict] = {
    "prices": {},
    "sentiment": {},
    "news": [],
    "open_interest": {},
    "candles": {},
    "order_books": {},
    "macro": {},
    "ts": 0,
}
_cache_lock = asyncio.Lock()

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


# ===========================================================================
# Public market data
# ===========================================================================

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
            res[sym] = {
                "price": float(last),
                "change_24h": float(change),
                "volume": float(t.get("quoteVolume") or t.get("baseVolume") or 0),
            }
        return res

    for exchange in _exchanges:
        try:
            res = await asyncio.to_thread(_blocking, exchange)
        except Exception:
            continue
        if res:
            return res
    return out


async def _fetch_candles(symbols: list[str], timeframe: str = "1h") -> dict[str, list[dict]]:
    """Fetch recent OHLCV candles for indicator calculation."""
    out: dict[str, list[dict]] = {}
    if not _exchanges:
        return out

    def _blocking(exchange) -> dict:
        res = {}
        for sym in symbols:
            try:
                ohlcv = exchange.fetch_ohlcv(sym, timeframe=timeframe, limit=CANDLE_LIMIT)
                candles = [
                    {
                        "open": float(c[1]),
                        "high": float(c[2]),
                        "low": float(c[3]),
                        "close": float(c[4]),
                        "volume": float(c[5]),
                    }
                    for c in ohlcv
                ]
                if candles:
                    res[sym] = candles
            except Exception:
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


async def _fetch_order_books(symbols: list[str]) -> dict[str, dict]:
    """Fetch order book bid/ask totals for imbalance calculation."""
    out: dict[str, dict] = {}
    if not _exchanges:
        return out

    def _blocking(exchange) -> dict:
        res = {}
        for sym in symbols:
            try:
                ob = exchange.fetch_order_book(sym, limit=20)
                bids = sum(float(b[1]) for b in ob.get("bids", [])[:20])
                asks = sum(float(a[1]) for a in ob.get("asks", [])[:20])
                if bids > 0 or asks > 0:
                    res[sym] = {"bids": bids, "asks": asks, "mid": (bids + asks) / 2.0}
            except Exception:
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


async def _fetch_open_interest(symbols: list[str]) -> dict[str, dict]:
    """Fetch open interest data for futures contracts."""
    out: dict[str, dict] = {}
    if not _exchanges:
        return out

    def _blocking(exchange) -> dict:
        res = {}
        for sym in symbols:
            try:
                if hasattr(exchange, "fetch_open_interest"):
                    oi = exchange.fetch_open_interest(sym)
                    if oi:
                        res[sym] = {
                            "open_interest": float(oi.get("openInterestAmount", 0)),
                            "open_interest_value": float(oi.get("openInterestValue", 0)),
                        }
            except Exception:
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


async def _fetch_funding_rates(symbols: list[str]) -> dict[str, float]:
    """Fetch perpetual funding rates (contrarian sentiment signal)."""
    out: dict[str, float] = {}
    if not _exchanges:
        return out

    def _blocking(exchange) -> dict:
        res = {}
        for sym in symbols:
            try:
                if hasattr(exchange, "fetch_funding_rate"):
                    fr = exchange.fetch_funding_rate(sym)
                    if fr and fr.get("fundingRate") is not None:
                        res[sym] = float(fr["fundingRate"])
            except Exception:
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


# ===========================================================================
# Macro data
# ===========================================================================

async def _fetch_btc_dominance() -> float | None:
    """Fetch BTC dominance percentage from CoinGecko (free, keyless)."""
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            r = await client.get(
                "https://api.coingecko.com/api/v3/global"
            )
            if r.status_code == 200:
                data = r.json()
                return float(data.get("data", {}).get("market_cap_percentage", {}).get("btc", 0))
    except Exception:
        return None
    return None


async def _fetch_eth_btc_ratio() -> float | None:
    """Fetch ETH/BTC trading ratio from ccxt public ticker."""
    if not _exchanges:
        return None
    def _blocking(exchange) -> float | None:
        try:
            t = exchange.fetch_ticker("ETH/BTC")
            return float(t.get("last") or 0)
        except Exception:
            return None
    for exchange in _exchanges:
        try:
            val = await asyncio.to_thread(_blocking, exchange)
            if val:
                return val
        except Exception:
            continue
    return None


async def _fetch_stablecoin_supplies() -> dict[str, float]:
    """Fetch USDC and USDT supply approximations from CoinGecko."""
    out: dict[str, float] = {}
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            # USDC
            r = await client.get(
                "https://api.coingecko.com/api/v3/simple/price",
                params={"ids": "usd-coin", "vs_currencies": "usd"},
            )
            # We can't get supply from price API easily; use a placeholder
            # In production, use endpoints like /coins/usd-coin for circulating supply
    except Exception:
        pass
    # Return neutral placeholders so macro_score doesn't break
    out["usdc"] = 1.0
    out["usdt"] = 1.0
    return out


async def refresh_macro() -> dict:
    """Refresh macro factors (BTC dominance, ETH/BTC, stablecoin ratios)."""
    btc_dom = await _fetch_btc_dominance()
    eth_btc = await _fetch_eth_btc_ratio()
    stable = await _fetch_stablecoin_supplies()

    macro: dict = {
        "btc_dominance": btc_dom if btc_dom is not None else 50.0,
        "eth_btc_ratio": eth_btc if eth_btc is not None else 0.05,
        "stablecoin_ratio": (stable.get("usdc", 1.0) / stable.get("usdt", 1.0)),
        "stablecoin_usdc": stable.get("usdc", 1.0),
        "stablecoin_usdt": stable.get("usdt", 1.0),
        "ts": datetime.now(timezone.utc).isoformat(),
    }

    async with _cache_lock:
        _cache["macro"] = macro

    return macro


# ===========================================================================
# News sentiment
# ===========================================================================

async def _fetch_news() -> list[dict]:
    try:
        async with httpx.AsyncClient(timeout=6) as client:
            r = await client.get(
                "https://min-api.cryptocompare.com/data/v2/news/?lang=EN",
            )
            if r.status_code == 200:
                items = r.json().get("Data", [])[:20]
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


# ===========================================================================
# Orchestration
# ===========================================================================

def _sentiment_from_change(change_24h: float, fg: float | None) -> float:
    momentum = max(-1.0, min(1.0, change_24h / 5.0))
    if fg is None:
        return momentum
    fg_norm = (fg - 50.0) / 50.0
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
    candles = await _fetch_candles(symbols)
    order_books = await _fetch_order_books(symbols)
    open_interest = await _fetch_open_interest(symbols)
    funding_rates = await _fetch_funding_rates(symbols)
    fg = await _fetch_fear_greed()
    macro = await refresh_macro()
    news_items = await _fetch_news()

    # Compute news sentiment
    from indicators import combined_sentiment, news_sentiment_score
    news_sent = news_sentiment_score(news_items)

    prices: dict[str, dict] = {}
    sentiment: dict[str, dict] = {}
    oi_data: dict[str, dict] = {}
    for sym in symbols:
        t = tickers.get(sym)
        if not t:
            prev = _cache["prices"].get(sym)
            if prev:
                prices[sym] = prev
            continue

        price_sentiment = _sentiment_from_change(t["change_24h"], fg)

        # Funding rate contrarian sentiment
        fr = funding_rates.get(sym, 0.0)
        from indicators import funding_rate_signal
        funding_sent = funding_rate_signal(fr)

        # Combined sentiment
        combined = combined_sentiment(
            price_sentiment=price_sentiment,
            news_sentiment=news_sent["score"],
            funding_sentiment=funding_sent["bias"],
        )

        prices[sym] = {
            "symbol": sym,
            "price": t["price"],
            "change_24h": t["change_24h"],
            "volume": t["volume"],
            "ts": datetime.now(timezone.utc).isoformat(),
        }
        sentiment[sym] = {
            "symbol": sym,
            "score": round(combined["score"], 4),
            "label": combined["label"],
            "components": combined["components"],
            "news_score": news_sent["score"],
            "news_label": news_sent["label"],
            "funding_rate": fr,
            "funding_regime": funding_sent["regime"],
            "ts": datetime.now(timezone.utc).isoformat(),
        }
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
        if candles:
            _cache["candles"] = candles
        if order_books:
            _cache["order_books"] = order_books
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
        candles = dict(_cache["candles"])
        order_books = dict(_cache["order_books"])
        macro = dict(_cache["macro"])

    market: dict[str, dict] = {}
    for sym, p in prices.items():
        s = sentiment.get(sym, {})
        oi = open_interest.get(sym, {})
        ob = order_books.get(sym, {})
        market[sym] = {
            "price": p["price"],
            "change_24h": p["change_24h"],
            "sentiment": s.get("score", 0.0),
            "sentiment_label": s.get("label", "neutral"),
            "sentiment_components": s.get("components", {}),
            "volume": p.get("volume", 0),
            "open_interest": oi.get("open_interest", 0),
            "order_book": ob,
            "candles": candles.get(sym, []),
            "macro": macro,
            "news_score": s.get("news_score", 0.0),
            "funding_rate": s.get("funding_rate", 0.0),
            "funding_regime": s.get("funding_regime", "neutral"),
        }

    return {
        "market": market,
        "prices": prices,
        "sentiment": sentiment,
        "candles": candles,
        "news": news,
        "open_interest": open_interest,
        "order_books": order_books,
        "macro": macro,
        "ts": _cache["ts"],
    }


async def refresh_news() -> list[dict]:
    items = await _fetch_news()
    async with _cache_lock:
        if items:
            _cache["news"] = items
        return list(_cache["news"])
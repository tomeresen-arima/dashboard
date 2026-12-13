"""Closed OHLCV candles from public exchange APIs (no keys needed)."""
from __future__ import annotations

import asyncio
import time

from strategy import TIMEFRAME_MS

try:
    import ccxt  # type: ignore
except Exception:  # pragma: no cover
    ccxt = None

_SOURCES = ("binance", "okx", "bybit", "coinbase", "kraken")
_clients: dict = {}
_cache: dict[tuple, tuple[float, list]] = {}
_lock = asyncio.Lock()  # ccxt clients are not shared across threads
_MAX_CACHE_ENTRIES = 20  # Limit cache size to prevent OOM


def _client(name: str):
    if name not in _clients:
        _clients[name] = getattr(ccxt, name)({"enableRateLimit": True, "timeout": 15000})
    return _clients[name]


def _download(symbol: str, timeframe: str, bars: int) -> list[dict]:
    step = TIMEFRAME_MS[timeframe]
    best: list[dict] = []
    for name in _SOURCES:
        try:
            ex = _client(name)
            since = int(time.time() * 1000) - (bars + 2) * step
            rows: dict[int, list] = {}
            for _ in range(40):
                batch = ex.fetch_ohlcv(symbol, timeframe, since=since, limit=1000)
                fresh = [r for r in batch if r[0] not in rows]
                if not fresh:
                    break
                rows.update({r[0]: r for r in fresh})
                since = max(rows) + step
                if since > time.time() * 1000:
                    break
        except Exception:
            continue
        now = time.time() * 1000
        out = [{"ts": int(r[0]), "open": float(r[1]), "high": float(r[2]), "low": float(r[3]),
                "close": float(r[4]), "volume": float(r[5] or 0)}
               for _, r in sorted(rows.items()) if r[0] + step <= now]  # drop forming candle
        # only accept a source whose latest candle is current
        if out and out[-1]["ts"] + 2 * step >= now:
            if len(out) >= bars * 0.9:
                return out[-bars:]
            if len(out) > len(best):
                best = out
    return best[-bars:]


async def candles(symbol: str, timeframe: str, bars: int = 200) -> list[dict]:
    """Cached until the next candle closes."""
    if ccxt is None:
        return []
    step = TIMEFRAME_MS[timeframe]
    key = (symbol, timeframe, bars)
    async with _lock:
        hit = _cache.get(key)
        now = time.time()
        if hit and now < hit[0]:
            return hit[1]
        # Evict oldest entries if cache is too large
        if len(_cache) >= _MAX_CACHE_ENTRIES:
            oldest_key = min(_cache.keys(), key=lambda k: _cache[k][0])
            del _cache[oldest_key]
        data = await asyncio.to_thread(_download, symbol, timeframe, bars)
        next_close = (int(now * 1000) // step + 1) * step / 1000
        current = bool(data) and data[-1]["ts"] + 2 * step > now * 1000
        _cache[key] = (next_close + 5 if current else now + 60, data)
        return data

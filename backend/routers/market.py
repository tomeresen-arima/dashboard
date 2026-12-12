from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

import feeds
import history
from database import get_session
from schemas import NewsItem, OpenInterestPoint, PricePoint, SentimentPoint

router = APIRouter(prefix="/api/market", tags=["market"])


@router.get("/prices", response_model=list[PricePoint])
async def prices():
    snap = await feeds.get_market_snapshot()
    return [PricePoint(**p) for p in snap["prices"].values()]


@router.get("/sentiment", response_model=list[SentimentPoint])
async def sentiment():
    snap = await feeds.get_market_snapshot()
    return [SentimentPoint(**s) for s in snap["sentiment"].values()]


@router.get("/news", response_model=list[NewsItem])
async def news():
    items = await feeds.refresh_news()
    return [NewsItem(**n) for n in items]


@router.get("/snapshot")
async def snapshot():
    return await feeds.get_market_snapshot()


@router.get("/open-interest", response_model=list[OpenInterestPoint])
async def open_interest():
    """Get open interest data for all symbols."""
    snap = await feeds.get_market_snapshot()
    return [OpenInterestPoint(**oi) for oi in snap.get("open_interest", {}).values()]


@router.get("/candles")
async def candles(symbol: str = "BTC/USDT", timeframe: str = "1d", limit: int = 100):
    """Get candlestick data for charting."""
    try:
        bars = await history.candles(symbol, timeframe, limit)
        return {
            "symbol": symbol,
            "timeframe": timeframe,
            "candles": [
                {
                    "timestamp": b["ts"],
                    "open": b["open"],
                    "high": b["high"],
                    "low": b["low"],
                    "close": b["close"],
                    "volume": b.get("volume", 0),
                }
                for b in bars
            ],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
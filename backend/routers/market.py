from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

import feeds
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
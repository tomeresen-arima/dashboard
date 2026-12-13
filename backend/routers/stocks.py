from fastapi import APIRouter

import stock_feed

router = APIRouter(prefix="/api/stocks", tags=["stocks"])


@router.get("/quotes")
async def stock_quotes():
    """Get latest stock quotes from Yahoo Finance."""
    snap = await stock_feed.get_stock_snapshot()
    if not snap:
        snap = await stock_feed.refresh_stocks()
    return list(snap.values())


@router.get("/symbols")
async def stock_symbols():
    """Get list of available stock symbols."""
    return {"symbols": stock_feed.DEFAULT_STOCK_SYMBOLS}


@router.post("/refresh")
async def refresh_stock_data():
    """Force refresh stock data."""
    quotes = await stock_feed.refresh_stocks()
    return {"count": len(quotes), "quotes": list(quotes.values())}
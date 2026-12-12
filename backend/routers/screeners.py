from fastapi import APIRouter, Depends, HTTPException

import crypto_screener
import stock_screener

router = APIRouter(prefix="/api/screeners", tags=["screeners"])


@router.get("/crypto")
async def crypto_screen():
    """Screen crypto pairs for breakouts and EMA crossovers."""
    try:
        results = await crypto_screener.crypto_screener()
        return {"results": results, "count": len(results)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/stocks")
async def stock_screen():
    """Screen stocks for 5-year profitability and expected price."""
    try:
        results = await stock_screener.stock_screener()
        return {"results": results, "count": len(results)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

import exchange
import feeds
import trader
from database import Trade, get_session
from deps import get_current_user, get_or_create_settings, verify_csrf
from schemas import PlaceOrderRequest, TradeListResponse, TradeResponse

router = APIRouter(prefix="/api/trades", tags=["trades"])


def _to_resp(t: Trade) -> TradeResponse:
    return TradeResponse(**{k: getattr(t, k) for k in TradeResponse.model_fields})


async def _resolve_price(symbol: str) -> float | None:
    """Crypto price from the market snapshot; stock symbols fall back to Yahoo."""
    snap = await feeds.get_market_snapshot()
    price = trader.fresh_price(snap["prices"], symbol)
    if price is not None:
        return price
    import stock_feed
    quotes = await stock_feed.get_stock_snapshot()
    q = quotes.get(symbol)
    if not q:
        quotes = await stock_feed.refresh_stocks([symbol])
        q = quotes.get(symbol)
    return q["price"] if q and q.get("price") else None


@router.get("", response_model=TradeListResponse)
async def list_trades(
    user=Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    status: str | None = Query(default=None, pattern="^(open|closed)$"),
):
    base = select(Trade).where(Trade.user_id == user.id)
    if status:
        base = base.where(Trade.status == status)
    total = (await session.execute(select(func.count()).select_from(base.subquery()))).scalar()
    res = await session.execute(base.order_by(Trade.id.desc()).limit(limit).offset(offset))
    return TradeListResponse(
        trades=[_to_resp(t) for t in res.scalars().all()],
        total=total, limit=limit, offset=offset)


@router.get("/export")
async def export_csv(user=Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    res = await session.execute(
        select(Trade).where(Trade.user_id == user.id).order_by(Trade.id))
    buf = io.StringIO()
    fields = list(TradeResponse.model_fields)
    w = csv.writer(buf)
    w.writerow(fields)
    for t in res.scalars().all():
        w.writerow([getattr(t, f) for f in fields])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="trades.csv"'})


@router.post("", response_model=TradeResponse, status_code=201)
async def place_order(
    body: PlaceOrderRequest,
    user=Depends(get_current_user),
    st=Depends(get_or_create_settings),
    session: AsyncSession = Depends(get_session),
    _csrf=Depends(verify_csrf),
):
    from subscriptions import can_trade_live

    price = await _resolve_price(body.symbol)
    if price is None:
        raise HTTPException(status_code=400, detail="Unknown symbol or no current market data")
    # Stock symbols (no "/") trade paper-only: live execution is ccxt spot (crypto).
    is_stock = "/" not in body.symbol
    if is_stock:
        asset_class = "stocks"
    elif body.asset_class:
        asset_class = body.asset_class
    else:
        asset_class = "futures" if body.leverage > 1 else "crypto"
    leverage = body.leverage if asset_class == "futures" else 1
    mode = "paper" if is_stock else ("live" if st.live_trading else "paper")
    if mode == "live" and not can_trade_live(user):
        raise HTTPException(status_code=402, detail="Live trading requires a Pro subscription")
    sign = 1 if body.side == "buy" else -1
    stop = price * (1 - sign * body.stop_pct / 100) if body.stop_pct else None
    take = price * (1 + sign * body.take_pct / 100) if body.take_pct else None
    try:
        trade = await exchange.execute_trade(
            session, user.id, st, bot="manual", symbol=body.symbol, side=body.side,
            amount=body.amount, price=price, mode=mode, stop_price=stop, take_price=take,
            order_type=body.order_type, limit_price=body.limit_price,
            asset_class=asset_class, leverage=leverage)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _to_resp(trade)


async def _close(session, user_id, st, trade):
    price = await _resolve_price(trade.symbol)
    return await exchange.close_trade(session, user_id, st, trade, price)


@router.post("/close-all")
async def close_all(
    user=Depends(get_current_user),
    st=Depends(get_or_create_settings),
    session: AsyncSession = Depends(get_session),
    _csrf=Depends(verify_csrf),
):
    """Emergency button: stop new entries, then close every open position."""
    from database import UserSettings

    row = await session.get(UserSettings, st.id)
    row.bot_enabled = False
    await session.commit()
    closed, errors = 0, []
    for trade in await exchange.open_trades(session, user.id):
        symbol = trade.symbol
        try:
            await _close(session, user.id, st, trade)
            closed += 1
        except ValueError as e:
            errors.append(f"{symbol}: {e}")
    return {"closed": closed, "errors": errors}


@router.post("/{trade_id}/close", response_model=TradeResponse)
async def close_trade(
    trade_id: int,
    user=Depends(get_current_user),
    st=Depends(get_or_create_settings),
    session: AsyncSession = Depends(get_session),
    _csrf=Depends(verify_csrf),
):
    res = await session.execute(
        select(Trade).where(Trade.id == trade_id, Trade.user_id == user.id))
    trade = res.scalar_one_or_none()
    if not trade:
        raise HTTPException(status_code=404, detail="Trade not found")
    try:
        trade = await _close(session, user.id, st, trade)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _to_resp(trade)

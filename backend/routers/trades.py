from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

import exchange
from database import Trade, get_session
from deps import get_current_user, get_or_create_settings, verify_csrf
from schemas import PlaceOrderRequest, TradeResponse, TradeListResponse

router = APIRouter(prefix="/api/trades", tags=["trades"])


def _to_resp(t: Trade) -> TradeResponse:
    return TradeResponse(
        id=t.id,
        bot=t.bot,
        symbol=t.symbol,
        side=t.side,
        amount=t.amount,
        price=t.price,
        leverage=t.leverage,
        mode=t.mode,
        status=t.status,
        pnl=t.pnl,
        created_at=t.created_at,
    )


@router.get("", response_model=TradeListResponse)
async def list_trades(
    user=Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    base = select(Trade).where(Trade.user_id == user.id)
    total = await session.execute(select(func.count()).select_from(base.subquery()))
    total = total.scalar()
    res = await session.execute(
        base.order_by(Trade.id.desc()).limit(limit).offset(offset)
    )
    return TradeListResponse(
        trades=[_to_resp(t) for t in res.scalars().all()],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=TradeResponse, status_code=201)
async def place_order(
    request: Request,
    body: PlaceOrderRequest,
    user=Depends(get_current_user),
    st=Depends(get_or_create_settings),
    session: AsyncSession = Depends(get_session),
    _csrf=Depends(verify_csrf),
):
    import feeds
    from subscriptions import FREE_BOT_ID, can_trade_live, is_pro_active

    if st.active_bot != FREE_BOT_ID and not is_pro_active(user):
        raise HTTPException(
            status_code=402, detail="This bot requires a Pro subscription"
        )

    snap = await feeds.get_market_snapshot()
    price_info = snap["prices"].get(body.symbol)
    if not price_info or price_info.get("price", 0) <= 0:
        raise HTTPException(status_code=400, detail="Unknown symbol or no market data")
    price = price_info["price"]

    mode = "live" if st.live_trading else "paper"
    if mode == "live" and not can_trade_live(user):
        raise HTTPException(
            status_code=402, detail="Live trading requires a Pro subscription"
        )
    try:
        trade = await exchange.execute_trade(
            session,
            user.id,
            st,
            bot=st.active_bot,
            symbol=body.symbol,
            side=body.side,
            amount=body.amount,
            price=price,
            mode=mode,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _to_resp(trade)


@router.post("/{trade_id}/close", response_model=TradeResponse)
async def close_trade(
    request: Request,
    trade_id: int,
    user=Depends(get_current_user),
    st=Depends(get_or_create_settings),
    session: AsyncSession = Depends(get_session),
    _csrf=Depends(verify_csrf),
):
    res = await session.execute(
        select(Trade).where(Trade.id == trade_id, Trade.user_id == user.id)
    )
    trade = res.scalar_one_or_none()
    if not trade:
        raise HTTPException(status_code=404, detail="Trade not found")

    import feeds

    snap = await feeds.get_market_snapshot()
    price = snap["prices"].get(trade.symbol, {}).get("price", trade.price)
    try:
        trade = await exchange.close_trade(session, user.id, st, trade, price)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _to_resp(trade)

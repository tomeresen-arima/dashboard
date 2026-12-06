from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import exchange
from database import Trade, get_session
from deps import get_current_user, get_or_create_settings
from schemas import PlaceOrderRequest, TradeResponse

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


@router.get("", response_model=list[TradeResponse])
async def list_trades(
    user=Depends(get_current_user), session: AsyncSession = Depends(get_session)
):
    res = await session.execute(
        select(Trade).where(Trade.user_id == user.id).order_by(Trade.id.desc())
    )
    return [_to_resp(t) for t in res.scalars().all()]


@router.post("", response_model=TradeResponse, status_code=201)
async def place_order(
    body: PlaceOrderRequest,
    user=Depends(get_current_user),
    st=Depends(get_or_create_settings),
    session: AsyncSession = Depends(get_session),
):
    import feeds
    from subscriptions import FREE_BOT_ID, can_trade_live, is_pro_active

    if st.active_bot != FREE_BOT_ID and not is_pro_active(user):
        raise HTTPException(
            status_code=402, detail="This bot requires a Pro subscription"
        )

    snap = await feeds.get_market_snapshot()
    price = snap["prices"].get(body.symbol, {}).get("price", 0.0)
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
    trade_id: int,
    user=Depends(get_current_user),
    st=Depends(get_or_create_settings),
    session: AsyncSession = Depends(get_session),
):
    res = await session.execute(
        select(Trade).where(Trade.id == trade_id, Trade.user_id == user.id)
    )
    trade = res.scalar_one_or_none()
    if not trade:
        raise HTTPException(status_code=404, detail="Trade not found")

    # Use latest price from feed for paper close / pnl.
    import feeds

    snap = await feeds.get_market_snapshot()
    price = snap["prices"].get(trade.symbol, {}).get("price", trade.price)
    try:
        trade = await exchange.close_trade(session, user.id, st, trade, price)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _to_resp(trade)
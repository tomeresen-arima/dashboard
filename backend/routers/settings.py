from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import security
from bots import get_bot
from database import User, UserSettings, get_session
from deps import get_current_user, get_or_create_settings
from schemas import SettingsResponse, SettingsUpdate

router = APIRouter(prefix="/api/settings", tags=["settings"])

# Exchanges we support for live trading (must match ccxt ids).
SUPPORTED_EXCHANGES = {"binance", "coinbase", "kraken", "bybit", "okx"}


def _resp(st: UserSettings) -> SettingsResponse:
    return SettingsResponse(
        exchange_name=st.exchange_name,
        has_api_key=bool(st.api_key_enc),
        testnet=st.testnet,
        leverage=st.leverage,
        max_positions=st.max_positions,
        active_bot=st.active_bot,
        live_trading=st.live_trading,
        auto_trade=st.auto_trade,
    )


@router.get("", response_model=SettingsResponse)
async def get_settings(st: UserSettings = Depends(get_or_create_settings)):
    return _resp(st)


@router.put("", response_model=SettingsResponse)
async def update_settings(
    body: SettingsUpdate,
    user: User = Depends(get_current_user),
    st: UserSettings = Depends(get_or_create_settings),
    session: AsyncSession = Depends(get_session),
):
    from subscriptions import FREE_BOT_ID, can_trade_live, is_pro_active

    if body.live_trading and not can_trade_live(user):
        raise HTTPException(
            status_code=402, detail="Live trading requires a Pro subscription"
        )
    if body.auto_trade and not is_pro_active(user):
        raise HTTPException(
            status_code=402, detail="Auto-trading requires a Pro subscription"
        )
    if body.active_bot is not None and body.active_bot != FREE_BOT_ID:
        if not is_pro_active(user):
            raise HTTPException(
                status_code=402,
                detail="Additional bots require a Pro subscription",
            )

    if body.exchange_name is not None:
        if body.exchange_name not in SUPPORTED_EXCHANGES:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported exchange: {body.exchange_name}",
            )
        st.exchange_name = body.exchange_name
    if body.api_key is not None:
        st.api_key_enc = security.encrypt(body.api_key) if body.api_key else ""
    if body.api_secret is not None:
        st.api_secret_enc = (
            security.encrypt(body.api_secret) if body.api_secret else ""
        )
    if body.testnet is not None:
        st.testnet = body.testnet
    if body.leverage is not None:
        st.leverage = body.leverage
    if body.max_positions is not None:
        st.max_positions = body.max_positions
    if body.active_bot is not None:
        if get_bot(body.active_bot) is None:
            raise HTTPException(
                status_code=400, detail=f"Unknown bot: {body.active_bot}"
            )
        st.active_bot = body.active_bot
    if body.live_trading is not None:
        st.live_trading = body.live_trading
    if body.auto_trade is not None:
        st.auto_trade = body.auto_trade

    await session.commit()
    await session.refresh(st)
    return _resp(st)
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

import exchange
import notify
import security
from auth import verify_password
from bots import SYMBOLS, get_bot
from config import settings as app_settings
from database import User, UserSettings, get_session
from deps import get_current_user, get_or_create_settings, verify_csrf
from ratelimit import allow
from schemas import SettingsResponse, SettingsUpdate

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _resp(st: UserSettings) -> SettingsResponse:
    return SettingsResponse(
        exchange_name=st.exchange_name, has_api_key=bool(st.api_key_enc),
        api_key_fingerprint=security.fingerprint(security.decrypt(st.api_key_enc)),
        api_validated_at=st.api_validated_at,
        testnet=st.testnet, max_positions=st.max_positions, active_bot=st.active_bot,
        live_trading=st.live_trading, auto_trade=st.auto_trade,
        symbols=[s for s in st.symbols.split(",") if s], risk_pct=st.risk_pct,
        max_position_pct=st.max_position_pct,
        daily_loss_limit_pct=st.daily_loss_limit_pct, paper_balance=st.paper_balance,
        fee_pct=st.fee_pct, has_telegram=bool(st.telegram_token_enc),
        telegram_chat_id=st.telegram_chat_id,
        live_allowed_by_server=app_settings.live_trading_enabled,
        leverage=st.leverage, preferred_asset=st.preferred_asset,
        default_amount_crypto=st.default_amount_crypto,
        default_amount_stocks=st.default_amount_stocks,
        default_amount_futures=st.default_amount_futures,
    )


@router.get("", response_model=SettingsResponse)
async def get_settings(st: UserSettings = Depends(get_or_create_settings)):
    return _resp(st)


@router.put("", response_model=SettingsResponse)
async def update_settings(
    body: SettingsUpdate,
    user: User = Depends(get_current_user),
    current: UserSettings = Depends(get_or_create_settings),
    session: AsyncSession = Depends(get_session),
    _csrf=Depends(verify_csrf),
):
    from subscriptions import FREE_BOT_ID, can_trade_live, is_pro_active

    if not allow(f"settings:{user.id}", limit=20, window_seconds=60):
        raise HTTPException(status_code=429, detail="Too many settings changes, slow down")
    st = await session.get(UserSettings, current.id)
    was_live = bool(st.live_trading)
    if body.live_trading and not can_trade_live(user):
        raise HTTPException(status_code=402, detail="Live trading requires a Pro subscription")
    if body.auto_trade and not is_pro_active(user):
        raise HTTPException(status_code=402, detail="Auto-trading requires a Pro subscription")
    if body.active_bot is not None:
        if get_bot(body.active_bot) is None:
            raise HTTPException(status_code=400, detail=f"Unknown bot: {body.active_bot}")
        if body.active_bot != FREE_BOT_ID and not is_pro_active(user):
            raise HTTPException(status_code=402, detail="Additional bots require a Pro subscription")
    if body.exchange_name is not None and body.exchange_name not in exchange.SUPPORTED_EXCHANGES:
        raise HTTPException(status_code=400, detail=f"Unsupported exchange: {body.exchange_name}")
    if body.symbols is not None and (not body.symbols or set(body.symbols) - set(SYMBOLS)):
        raise HTTPException(status_code=400, detail="Pick at least one supported coin")

    # Moving accounts would make open live positions impossible to close correctly.
    moving = (
        (body.exchange_name is not None and body.exchange_name != st.exchange_name)
        or (body.testnet is not None and body.testnet != st.testnet)
        or body.api_key == "" or body.api_secret == ""
    )
    if moving and any(t.mode == "live" for t in await exchange.open_trades(session, user.id)):
        raise HTTPException(
            status_code=400,
            detail="Close your open live positions before changing exchange, testnet or removing keys")

    for name in ("exchange_name", "testnet", "max_positions", "active_bot", "live_trading",
                 "auto_trade", "risk_pct", "max_position_pct", "daily_loss_limit_pct",
                 "paper_balance", "fee_pct", "telegram_chat_id", "leverage",
                 "preferred_asset", "default_amount_crypto", "default_amount_stocks",
                 "default_amount_futures"):
        value = getattr(body, name)
        if value is not None:
            setattr(st, name, value)
    if body.symbols is not None:
        st.symbols = ",".join(body.symbols)
    for field, column in (("api_key", "api_key_enc"), ("api_secret", "api_secret_enc"),
                          ("telegram_token", "telegram_token_enc")):
        value = getattr(body, field)
        if value is not None:
            setattr(st, column, security.encrypt(value.strip()) if value.strip() else "")
    if body.api_key is not None or body.api_secret is not None:
        st.api_validated_at = None  # new credentials are unproven until tested

    if body.live_trading:
        if not app_settings.live_trading_enabled:
            raise HTTPException(status_code=400, detail="Live trading is switched off on this server")
        if not st.api_key_enc or not st.api_secret_enc:
            raise HTTPException(status_code=400, detail="Add your API key and secret first")

    # Step-up: changing exchange credentials or turning live trading on needs
    # fresh proof of presence — a 2FA/backup code when 2FA is enabled,
    # otherwise the account password. Checked before commit; on failure the
    # uncommitted changes are discarded when the session closes.
    sensitive = (
        body.api_key is not None
        or body.api_secret is not None
        or (bool(body.live_trading) and not was_live)
    )
    if sensitive:
        if user.totp_enabled:
            from routers.auth import _check_code

            if not body.confirm_code or not _check_code(user, body.confirm_code):
                raise HTTPException(
                    status_code=403,
                    detail="Enter your current 2FA code to change exchange keys or enable live trading")
        elif not body.confirm_password or not verify_password(body.confirm_password, user.hashed_password):
            raise HTTPException(
                status_code=403,
                detail="Re-enter your password to change exchange keys or enable live trading")

    await session.commit()
    await session.refresh(st)
    return _resp(st)


@router.post("/test-connection")
async def test_exchange_connection(
    user: User = Depends(get_current_user),
    current: UserSettings = Depends(get_or_create_settings),
    session: AsyncSession = Depends(get_session),
    _csrf=Depends(verify_csrf),
):
    """Validate the SAVED exchange credentials with a read-only balance fetch."""
    if not allow(f"settings-test:{user.id}", limit=10, window_seconds=60):
        raise HTTPException(status_code=429, detail="Too many connection tests, slow down")
    st = await session.get(UserSettings, current.id)
    if not st.api_key_enc or not st.api_secret_enc:
        raise HTTPException(status_code=400, detail="Save your API key and secret first")
    try:
        usdt_total = await exchange.test_connection(st)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    st.api_validated_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(st)
    return {
        "ok": True,
        "exchange": st.exchange_name,
        "testnet": st.testnet,
        "usdt_total": usdt_total,
        "api_key_fingerprint": security.fingerprint(security.decrypt(st.api_key_enc)),
        "api_validated_at": st.api_validated_at.isoformat() if st.api_validated_at else None,
    }


@router.post("/telegram-test")
async def telegram_test(
    st: UserSettings = Depends(get_or_create_settings), _csrf=Depends(verify_csrf)
):
    if not await notify.telegram(st, "Arima: Telegram alerts are working."):
        raise HTTPException(status_code=400, detail="Not sent: check the bot token and chat id, and save first")
    return {"ok": True}

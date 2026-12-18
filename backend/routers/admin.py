"""Admin endpoints: user management for the site owner.

Read-mostly: list users with their trading config summary and trade stats,
plus a few repair actions (pro grant, settings reset, disable/enable).
API credentials are never returned — only whether they exist.
"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import Trade, User, UserSettings, get_session
from deps import get_current_user
from subscriptions import is_pro_active

router = APIRouter(prefix="/api/admin", tags=["admin"])


async def require_admin(user: User = Depends(get_current_user)) -> User:
    if not getattr(user, "is_admin", False):
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


def _priority_flags(u: dict) -> tuple[int, list[str]]:
    """Attention score: higher = check this user first."""
    flags: list[str] = []
    score = 0
    s = u.get("settings") or {}
    open_n = (u.get("trades") or {}).get("open", {}).get("count", 0)
    closed_n = (u.get("trades") or {}).get("closed", {}).get("count", 0)

    if s.get("live_trading"):
        score += 100; flags.append("live")
    if s.get("auto_trade"):
        score += 40; flags.append("auto")
    if open_n:
        score += 30 + min(open_n, 5) * 5; flags.append("open positions")
    if (s.get("live_trading") or s.get("auto_trade")) and not s.get("has_api_key"):
        score += 50; flags.append("missing key")
    if s.get("live_trading") and s.get("testnet"):
        score += 20; flags.append("live on testnet")
    if s.get("bot_enabled") is False:
        score += 10; flags.append("bot off")
    if closed_n == 0 and (s.get("auto_trade") or s.get("live_trading")):
        score += 10; flags.append("no trades yet")
    last = u.get("last_login_at")
    if last:
        try:
            dt = datetime.fromisoformat(last)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) - dt > timedelta(days=14):
                score += 15; flags.append("stale login")
        except Exception:
            pass
    if not u.get("is_pro") and (s.get("live_trading") or s.get("auto_trade")):
        score += 25; flags.append("not pro")
    return score, flags


async def _user_row(session: AsyncSession, user: User, st: UserSettings | None) -> dict:
    trades = (await session.execute(
        select(Trade.status, func.count(), func.coalesce(func.sum(Trade.pnl), 0.0))
        .where(Trade.user_id == user.id)
        .group_by(Trade.status))).all()
    stats = {status: {"count": n, "pnl": round(pnl, 4)} for status, n, pnl in trades}
    return {
        "id": user.id,
        "email": user.email,
        "is_pro": is_pro_active(user),
        "is_admin": bool(getattr(user, "is_admin", False)),
        "totp_enabled": bool(user.totp_enabled),
        "token_version": user.token_version,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "last_login_ip": user.last_login_ip or "",
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "settings": None if st is None else {
            "exchange": st.exchange_name,
            "testnet": st.testnet,
            "asset": st.preferred_asset,
            "bot": st.active_bot,
            "bot_enabled": st.bot_enabled,
            "auto_trade": st.auto_trade,
            "live_trading": st.live_trading,
            "leverage": st.leverage,
            "symbols": [s for s in st.symbols.split(",") if s],
            "risk_pct": st.risk_pct,
            "max_position_pct": st.max_position_pct,
            "paper_balance": st.paper_balance,
            "has_api_key": bool(st.api_key_enc),
            "has_telegram": bool(st.telegram_token_enc),
        },
        "trades": stats,
    }


@router.get("/users")
async def list_users(admin: User = Depends(require_admin),
                     session: AsyncSession = Depends(get_session)):
    users = (await session.execute(select(User).order_by(User.id))).scalars().all()
    rows = []
    for u in users:
        st = (await session.execute(
            select(UserSettings).where(UserSettings.user_id == u.id))).scalar_one_or_none()
        row = await _user_row(session, u, st)
        score, flags = _priority_flags(row)
        row["priority"] = score
        row["flags"] = flags
        rows.append(row)
    rows.sort(key=lambda r: (-r["priority"], r["id"]))
    return rows


@router.get("/overview")
async def overview(admin: User = Depends(require_admin),
                   session: AsyncSession = Depends(get_session)):
    total = (await session.execute(select(func.count(User.id)))).scalar_one()
    pro = (await session.execute(select(func.count(User.id)).where(User.is_pro.is_(True)))).scalar_one()
    open_trades = (await session.execute(
        select(func.count(Trade.id)).where(Trade.status == "open"))).scalar_one()
    return {"users": total, "pro": pro, "open_trades": open_trades}


class ProUpdate(BaseModel):
    is_pro: bool
    days: int | None = None  # None = no expiry


@router.post("/users/{user_id}/pro")
async def set_pro(user_id: int, body: ProUpdate,
                  admin: User = Depends(require_admin),
                  session: AsyncSession = Depends(get_session)):
    if user_id == admin.id:
        raise HTTPException(status_code=400, detail="Cannot change your own pro status here")
    u = (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if u is None:
        raise HTTPException(status_code=404, detail="User not found")
    u.is_pro = body.is_pro
    u.pro_expires_at = (datetime.now(timezone.utc) + timedelta(days=body.days)
                        if body.is_pro and body.days else None)
    await session.commit()
    return {"ok": True, "is_pro": is_pro_active(u)}


@router.post("/users/{user_id}/reset-settings")
async def reset_settings(user_id: int,
                         admin: User = Depends(require_admin),
                         session: AsyncSession = Depends(get_session)):
    """Reset trading preferences to safe defaults. Exchange credentials and
    Telegram settings are preserved."""
    st = (await session.execute(
        select(UserSettings).where(UserSettings.user_id == user_id))).scalar_one_or_none()
    if st is None:
        raise HTTPException(status_code=404, detail="User has no settings")
    st.active_bot = "arimasna22"
    st.bot_enabled = True
    st.auto_trade = False
    st.live_trading = False
    st.preferred_asset = "crypto"
    st.leverage = 1
    st.symbols = "BTC/USDT,ETH/USDT,BNB/USDT"
    st.risk_pct = 1.0
    st.max_position_pct = 15.0
    st.daily_loss_limit_pct = 3.0
    st.paper_balance = 1000.0
    st.testnet = True
    st.max_positions = 3
    await session.commit()
    return {"ok": True}


@router.post("/users/{user_id}/disable")
async def disable_user(user_id: int,
                       admin: User = Depends(require_admin),
                       session: AsyncSession = Depends(get_session)):
    """Revoke all sessions and stop trading. User must log in again."""
    if user_id == admin.id:
        raise HTTPException(status_code=400, detail="Cannot disable yourself")
    u = (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if u is None:
        raise HTTPException(status_code=404, detail="User not found")
    u.token_version += 1
    st = (await session.execute(
        select(UserSettings).where(UserSettings.user_id == user_id))).scalar_one_or_none()
    if st is not None:
        st.bot_enabled = False
        st.auto_trade = False
        st.live_trading = False
    await session.commit()
    return {"ok": True}


@router.post("/users/{user_id}/enable")
async def enable_user(user_id: int,
                      admin: User = Depends(require_admin),
                      session: AsyncSession = Depends(get_session)):
    st = (await session.execute(
        select(UserSettings).where(UserSettings.user_id == user_id))).scalar_one_or_none()
    if st is None:
        raise HTTPException(status_code=404, detail="User has no settings")
    st.bot_enabled = True
    await session.commit()
    return {"ok": True}

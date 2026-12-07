from fastapi import APIRouter, Depends

import bot_manager
from bots import list_bots
from deps import get_current_user
from schemas import BotInfo, BotToggleRequest, Signal

router = APIRouter(prefix="/api/bots", tags=["bots"])


@router.get("", response_model=list[BotInfo])
async def bots():
    return [BotInfo(**b) for b in list_bots()]


@router.get("/signals", response_model=list[Signal])
async def live_signals():
    """Public live signal feed across all bots/users."""
    return [Signal(**s) for s in bot_manager.get_global_signals(30)]


@router.get("/my-signals", response_model=list[Signal])
async def my_signals(user=Depends(get_current_user)):
    return [Signal(**s) for s in bot_manager.get_user_signals(user.id)]


@router.get("/profitability")
async def profitability(user=Depends(get_current_user)):
    """Aggregate paper/live PnL preview for the current user."""
    from database import SessionLocal, Trade
    from sqlalchemy import select

    async with SessionLocal() as session:
        res = await session.execute(select(Trade).where(Trade.user_id == user.id))
        trades = res.scalars().all()
    by_bot: dict[str, dict] = {}
    for t in trades:
        b = by_bot.setdefault(
            t.bot, {"trades": 0, "open": 0, "closed": 0, "pnl": 0.0, "wins": 0}
        )
        b["trades"] += 1
        if t.status != "closed":
            b["open"] += 1
            continue
        # Win rate and realised PnL only make sense for closed trades.
        b["closed"] += 1
        b["pnl"] += t.pnl
        if t.pnl > 0:
            b["wins"] += 1
    for b in by_bot.values():
        b["win_rate"] = round(b["wins"] / b["closed"], 3) if b["closed"] else 0.0
        b["pnl"] = round(b["pnl"], 4)
    return {"by_bot": by_bot, "total_trades": len(trades)}


@router.get("/status")
async def bot_status(user=Depends(get_current_user)):
    """Get the current bot status for the authenticated user."""
    return {
        "enabled": bot_manager.is_user_bot_enabled(user.id),
        "manager": bot_manager.get_manager_status(),
    }


@router.post("/toggle")
async def toggle_bot(
    body: BotToggleRequest,
    user=Depends(get_current_user),
):
    """Enable or disable the bot for the current user."""
    enabled = body.enabled
    bot_manager.set_user_bot_enabled(user.id, enabled)
    return {"enabled": enabled, "message": f"Bot {'enabled' if enabled else 'disabled'}"}

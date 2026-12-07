"""Background bot manager.

Runs a single async loop that:
  1. refreshes market data (prices + sentiment),
  2. asks the active bot of each opted-in user for a signal,
  3. auto-executes trades when the user enabled auto_trade, respecting
     leverage / max positions / live-vs-paper.

A registry of the latest signals per user is kept in memory for the dashboard
to poll, and a global "latest signals" list powers the public live view.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from sqlalchemy import select

import exchange
import feeds
from bots import get_bot
from database import SessionLocal, User, UserSettings

# user_id -> list of recent signal dicts
_user_signals: dict[int, list[dict]] = {}
# global recent signals across all users/bots
_global_signals: list[dict] = []
_lock = asyncio.Lock()

# user_id -> bool (whether bot is enabled for this user)
_user_bot_enabled: dict[int, bool] = {}

_task: asyncio.Task | None = None
_running = False


def get_user_signals(user_id: int) -> list[dict]:
    return list(_user_signals.get(user_id, []))


def get_global_signals(limit: int = 30) -> list[dict]:
    return list(_global_signals[-limit:])


def is_user_bot_enabled(user_id: int) -> bool:
    """Check if bot is enabled for a specific user."""
    return _user_bot_enabled.get(user_id, True)


def set_user_bot_enabled(user_id: int, enabled: bool) -> None:
    """Enable or disable bot for a specific user."""
    _user_bot_enabled[user_id] = enabled


def get_manager_status() -> dict:
    """Get the overall status of the bot manager."""
    return {
        "running": _running,
        "enabled_users": len(_user_bot_enabled),
        "total_signals": len(_global_signals),
    }


async def _push_signal(user_id: int, sig: dict) -> None:
    async with _lock:
        _user_signals.setdefault(user_id, []).append(sig)
        _user_signals[user_id] = _user_signals[user_id][-20:]
        _global_signals.append(sig)
        if len(_global_signals) > 200:
            del _global_signals[: len(_global_signals) - 200]


async def _tick() -> None:
    snapshot = await feeds.refresh_market()
    await feeds.refresh_news()
    market = snapshot["market"]

    async with SessionLocal() as session:
        from subscriptions import FREE_BOT_ID, can_trade_live, is_pro_active

        res = await session.execute(
            select(UserSettings).join(User, User.id == UserSettings.user_id)
        )
        settings_rows = res.scalars().all()
        for st in settings_rows:
            # Skip if bot is disabled for this user
            if not is_user_bot_enabled(st.user_id):
                continue

            bot = get_bot(st.active_bot)
            if bot is None:
                continue
            # Re-load the user for Pro checks.
            ures = await session.execute(
                select(User).where(User.id == st.user_id)
            )
            user = ures.scalar_one_or_none()
            if user is None:
                continue

            sig = bot.generate_signal(market)
            if sig is None:
                continue
            d = sig.to_dict()
            await _push_signal(st.user_id, d)

            if not st.auto_trade:
                continue
            # Free tier: only the free bot, paper only.
            if st.active_bot != FREE_BOT_ID and not is_pro_active(user):
                continue

            mode = "live" if st.live_trading else "paper"
            if mode == "live" and not can_trade_live(user):
                continue
            # Position sizing: risk a fixed fraction of strength.
            notional = 50.0 * sig.strength
            amount = notional / sig.price if sig.price else 0.0
            if amount <= 0:
                continue
            try:
                await exchange.execute_trade(
                    session,
                    st.user_id,
                    st,
                    bot=bot.id,
                    symbol=sig.symbol,
                    side=sig.side,
                    amount=amount,
                    price=sig.price,
                    mode=mode,
                )
            except ValueError:
                # limit reached or missing creds; skip silently
                pass


async def _loop() -> None:
    global _running
    _running = True
    last_err = 0.0
    while _running:
        try:
            await _tick()
        except Exception as exc:  # never let the loop die
            import time

            now = time.time()
            if now - last_err > 60:  # throttle to ~1/min
                print(f"[bot_manager] tick error: {exc}")
                last_err = now
        await asyncio.sleep(15)


def start() -> None:
    global _task
    if _task is None or _task.done():
        _task = asyncio.create_task(_loop())


def stop() -> None:
    global _running, _task
    _running = False
    if _task:
        _task.cancel()
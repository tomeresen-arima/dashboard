"""Background loop: market data -> exits -> signals -> entries."""
from __future__ import annotations

import asyncio
import logging
import os

from sqlalchemy import select

import feeds
import history
import notify
import trader
from bots import get_bot
from database import SessionLocal, User, UserSettings
from ml_models import Ensemble, RiverModel

log = logging.getLogger("bot_manager")

_user_signals: dict[int, list[dict]] = {}
_global_signals: list[dict] = []
_task: asyncio.Task | None = None
_running = False

# Shared ensemble for ML metrics and model rankings
_ensemble = None

def get_ensemble():
    """Return the shared ML ensemble, creating it if needed."""
    global _ensemble
    if _ensemble is None:
        _ensemble = Ensemble(min_confidence=0.55)
        _ensemble.add_model(RiverModel())
    return _ensemble

def save_ensemble_state():
    """Save ensemble state to disk."""
    ensemble = get_ensemble()
    state_path = os.path.join(os.path.dirname(__file__), "ensemble_state.json")
    ensemble.save_state(state_path)

def load_ensemble_state():
    """Load ensemble state from disk."""
    ensemble = get_ensemble()
    state_path = os.path.join(os.path.dirname(__file__), "ensemble_state.json")
    ensemble.load_state(state_path)


def get_user_signals(user_id: int) -> list[dict]:
    return list(_user_signals.get(user_id, []))


def get_global_signals(limit: int = 30) -> list[dict]:
    return list(_global_signals[-limit:])[::-1]


def get_manager_status() -> dict:
    return {"running": _running, "total_signals": len(_global_signals)}


def _remember(store: list[dict], d: dict, keep: int) -> bool:
    """Append once per (bot, symbol, candle)."""
    key = (d["bot"], d["symbol"], d["bar_ts"])
    if any((s["bot"], s["symbol"], s["bar_ts"]) == key for s in store):
        return False
    store.append(d)
    del store[:-keep]
    return True


async def _tick() -> None:
    snapshot = await feeds.refresh_market()
    prices = snapshot["prices"]

    async with SessionLocal() as session:
        from subscriptions import FREE_BOT_ID, can_trade_live, is_pro_active

        rows = (await session.execute(
            select(UserSettings, User).join(User, User.id == UserSettings.user_id))).all()
        for st, user in rows:
            try:
                await trader.manage_exits(session, st, prices, history.candles)

                bot = get_bot(st.active_bot)
                if bot is None or not st.bot_enabled:
                    continue
                symbols = [s for s in st.symbols.split(",") if s in bot.symbols]
                candles = {s: await history.candles(s, bot.timeframe) for s in symbols}
                signals = bot.signals(candles, symbols)
                for sig in signals:
                    d = sig.to_dict()
                    _remember(_global_signals, d, 200)
                    if _remember(_user_signals.setdefault(st.user_id, []), d, 30) \
                            and not st.auto_trade:
                        await notify.telegram(st, f"Signal: BUY {sig.symbol} — {sig.reason}")

                if not st.auto_trade:
                    continue
                if st.active_bot != FREE_BOT_ID and not is_pro_active(user):
                    continue
                mode = "live" if st.live_trading else "paper"
                if mode == "live" and not can_trade_live(user):
                    continue
                await trader.enter(session, st, bot, signals, prices, mode)
            except Exception:  # one user's failure must not stop the others
                log.exception("tick failed for user %s", st.user_id)
                await session.rollback()


async def _loop() -> None:
    global _running
    _running = True
    while _running:
        try:
            await _tick()
        except Exception:
            log.exception("tick failed")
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

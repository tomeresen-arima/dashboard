"""Background loop: market data -> exits -> signals -> entries."""
from __future__ import annotations

import asyncio
import logging
import os
import time
from datetime import datetime, timezone

from sqlalchemy import select

import feeds
import history
import notify
import trader
from autolearn import autolearner
from bots import get_bot
from config import settings
from database import SessionLocal, User, UserSettings
from ml_models import Ensemble, OnlineRiverModel, RiverModel
from strategy import StrategyParams

log = logging.getLogger("bot_manager")

_user_signals: dict[int, list[dict]] = {}
_global_signals: list[dict] = []
_task: asyncio.Task | None = None
_running = False

# Shared ensemble for ML metrics and model rankings
_ensemble = None

# Vendored order-flow engine (backend/vendor): fed each tick from REST order
# book + trades via feeds.fetch_microstructure; gates auto_trade entries.
_order_flow = None

# Bots currently promoted to live mode (user_id, bot_id) — hysteresis so a
# small WR dip doesn't flap the mode every tick.
_promoted_live: set[tuple[int, str]] = set()

# ML learning loop: predictions queued on rule signals, resolved when price
# hits +/- barrier or after ML_HORIZON_TICKS ticks, then recorded as outcomes.
_pending_ml: list[dict] = []
_tick_count = 0
ML_HORIZON_TICKS = 40          # ~10 min at the 15s tick
ML_MAX_PENDING = 200
ML_SAVE_EVERY_TICKS = 20

def get_ensemble():
    """Return the shared ML ensemble, creating it if needed."""
    global _ensemble
    if _ensemble is None:
        _ensemble = Ensemble(min_confidence=0.55)
        _ensemble.add_model(RiverModel())
        _ensemble.add_model(OnlineRiverModel("tree"))
        _ensemble.add_model(OnlineRiverModel("nb"))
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


def _queue_ml_signal(sig, bars, params) -> None:
    """Record an ensemble prediction for a new rule signal (best-effort)."""
    if not bars:
        return
    try:
        from strategy import Prepared
        feats = Prepared(bars, params).features_at(len(bars) - 1)
        barrier = (1.5 * sig.atr / sig.price) if sig.atr and sig.price else 0.01
        barrier = min(0.05, max(0.005, barrier))
        msig = get_ensemble().predict(feats, barrier_pct=barrier)
        _pending_ml.append({
            "signal": msig, "symbol": sig.symbol, "entry": sig.price,
            "barrier": barrier, "ticks_left": ML_HORIZON_TICKS,
        })
        del _pending_ml[:-ML_MAX_PENDING]
    except Exception:
        log.exception("ML queue failed for %s", sig.symbol)


def _resolve_pending_ml(prices) -> None:
    """Resolve queued predictions against fresh prices (best-effort)."""
    if not _pending_ml:
        return
    ens = get_ensemble()
    remaining = []
    for p in _pending_ml:
        price = trader.fresh_price(prices, p["symbol"])
        if price is None:
            remaining.append(p)
            continue
        if price >= p["entry"] * (1 + p["barrier"]):
            went_up = True
        elif price <= p["entry"] * (1 - p["barrier"]):
            went_up = False
        else:
            p["ticks_left"] -= 1
            if p["ticks_left"] > 0:
                remaining.append(p)
                continue
            went_up = price >= p["entry"]
        try:
            ens.record_outcome(p["signal"], went_up)
        except Exception:
            log.exception("ML record_outcome failed for %s", p["symbol"])
    _pending_ml[:] = remaining


def _get_order_flow():
    global _order_flow
    if _order_flow is None:
        from bots import ALL_BOTS
        symbols = sorted({sym for b in ALL_BOTS for sym in b.symbols})
        from vendor.order_flow_engine import OrderFlowEngine
        _order_flow = OrderFlowEngine(symbols)
        log.info("order flow engine tracking %d symbols", len(symbols))
    return _order_flow


def _order_flow_ok(symbol: str, side: str) -> bool:
    """Fail-open when microstructure data is missing or stale."""
    eng = _get_order_flow()
    st = eng.states.get(symbol)
    if st is None or time.time() - st.last_update > 300:
        return True
    confirmed, res = eng.confirm_entry(symbol, side)
    if not confirmed:
        failed = [k for k, v in res.get("checks", {}).items() if not v.get("passed")]
        log.info("order flow rejected %s %s: %s", side, symbol,
                 res.get("error") or ",".join(failed))
    return confirmed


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


def _live_gate_ok(user_id: int, bot, preset: str) -> bool:
    """Win-rate promotion gate. A bot trades live only after proving >=
    live_min_win_rate_pct over live_min_trades closed trades; below that it
    stays in paper mode where autolearn keeps retraining on every outcome.
    Hysteresis: once promoted, demote only below threshold - buffer."""
    perf = autolearner.get_performance(bot.id, preset)
    recent = list(perf.recent_trades)[-settings.live_gate_window:]
    if len(recent) < settings.live_min_trades:
        return False
    wins = sum(1 for t in recent if t.get("pnl", 0) > 0)
    wr_pct = wins / len(recent) * 100.0
    key = (user_id, bot.id)
    promote_at = settings.live_min_win_rate_pct
    demote_at = promote_at - settings.live_demote_buffer_pct
    ok = wr_pct >= (demote_at if key in _promoted_live else promote_at)
    if ok and key not in _promoted_live:
        _promoted_live.add(key)
        log.info("bot %s promoted to live (WR %.1f%% over last %d trades)",
                 bot.id, wr_pct, len(recent))
    elif not ok and key in _promoted_live:
        _promoted_live.discard(key)
        log.info("bot %s demoted to paper retraining (WR %.1f%%)",
                 bot.id, wr_pct)
    return ok


async def _tick() -> None:
    snapshot = await feeds.refresh_market()
    prices = snapshot["prices"]

    # Merge cached stock quotes so manual stock trades get stop/take exits.
    try:
        import stock_feed
        now_iso = datetime.now(timezone.utc).isoformat()
        for sym, q in (await stock_feed.get_stock_snapshot()).items():
            if q.get("price"):
                prices.setdefault(sym, {"price": q["price"], "ts": now_iso})
    except Exception:
        log.exception("stock price merge failed")

    _resolve_pending_ml(prices)

    async with SessionLocal() as session:
        from subscriptions import FREE_BOT_ID, can_trade_live, is_pro_active

        rows = (await session.execute(
            select(UserSettings, User).join(User, User.id == UserSettings.user_id))).all()

        if settings.order_flow_entries:
            needed = set()
            for st, _u in rows:
                b = get_bot(st.active_bot)
                if b and st.bot_enabled and st.auto_trade:
                    needed.update(s for s in st.symbols.split(",") if s in b.symbols)
            if needed:
                micro = await feeds.fetch_microstructure(sorted(needed))
                eng = _get_order_flow()
                for sym, d in micro.items():
                    eng.update_orderbook(sym, d["bids"], d["asks"])
                    for t in d["trades"]:
                        eng.update_trade(sym, t["price"], t["amount"],
                                         t["side"].upper())

        for st, user in rows:
            try:
                await trader.manage_exits(session, st, prices, history.candles)

                bot = get_bot(st.active_bot)
                if bot is None or not st.bot_enabled:
                    continue
                # Autolearn-adjusted params drive entries AND the exits stored on
                # each trade, so paper results feed back into live parameters.
                adj = autolearner.get_adjusted_params(bot.id, bot.params.to_dict())
                eff = StrategyParams(**{k: v for k, v in adj.items()
                                        if k in StrategyParams.__dataclass_fields__})
                symbols = [s for s in st.symbols.split(",") if s in bot.symbols]
                candles = {s: await history.candles(s, bot.timeframe) for s in symbols}
                signals = bot.signals(candles, symbols, params=eff)
                for sig in signals:
                    d = sig.to_dict()
                    if _remember(_global_signals, d, 200):
                        _queue_ml_signal(sig, candles.get(sig.symbol) or [], eff)
                    if _remember(_user_signals.setdefault(st.user_id, []), d, 30) \
                            and not st.auto_trade:
                        await notify.telegram(st, f"Signal: BUY {sig.symbol} — {sig.reason}")

                if not st.auto_trade:
                    continue
                if st.active_bot != FREE_BOT_ID and not is_pro_active(user):
                    continue
                mode = "live" if st.live_trading else "paper"
                if mode == "live":
                    if not can_trade_live(user):
                        continue
                    if not _live_gate_ok(st.user_id, bot, bot.preset):
                        mode = "paper"  # retrain on paper until WR recovers
                if autolearner.is_cooled_down(bot.id):
                    continue
                entry_signals = signals
                if settings.order_flow_entries:
                    entry_signals = [s for s in signals
                                     if _order_flow_ok(s.symbol, "buy")]
                await trader.enter(session, st, bot, entry_signals, prices, mode,
                                   adj=adj, params=eff)
            except Exception:  # one user's failure must not stop the others
                log.exception("tick failed for user %s", st.user_id)
                await session.rollback()


async def _loop() -> None:
    global _running, _tick_count
    _running = True
    while _running:
        try:
            await _tick()
        except Exception:
            log.exception("tick failed")
        _tick_count += 1
        if _tick_count % ML_SAVE_EVERY_TICKS == 0:
            try:
                save_ensemble_state()
            except Exception:
                log.exception("ML state save failed")
        await asyncio.sleep(15)


def start() -> None:
    global _task
    try:
        load_ensemble_state()
    except Exception:
        log.exception("ML state load failed; starting fresh")
    if _task is None or _task.done():
        _task = asyncio.create_task(_loop())


def stop() -> None:
    global _running
    try:
        save_ensemble_state()
    except Exception:
        log.exception("ML state save on stop failed")
    _running = False
    if _task:
        _task.cancel()

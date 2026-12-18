"""Position management: exits first, then risk-checked entries."""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone

from sqlalchemy import select

import exchange
import notify
from bots import BaseBot
from database import Trade, UserSettings
from autolearn import autolearner
from presets import PRESETS
from strategy import TIMEFRAME_MS, Prepared, StrategyParams
from vendor.dynamic_risk_manager import DynamicRiskManager
from vendor.risk_utils import kelly_scale_factor

log = logging.getLogger("trader")
# Per-user portfolio drawdown gates (vendored dynamic_risk_manager).
_risk_managers: dict[int, DynamicRiskManager] = {}


PRICE_MAX_AGE = 120            # seconds
ENTRY_WINDOW_MS = 3_600_000    # enter only within 1h of the candle close
_attempted: set[tuple] = set()  # one order attempt per signal candle
_last_alert: dict[int, float] = {}


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def fresh_price(prices: dict, symbol: str) -> float | None:
    p = prices.get(symbol)
    if not p or not p.get("price"):
        return None
    try:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(p["ts"])).total_seconds()
    except (KeyError, ValueError):
        return None
    return p["price"] if age <= PRICE_MAX_AGE else None


def _trade_params(trade: Trade) -> StrategyParams | None:
    """Effective params for this trade: stored (possibly autolearn-adjusted)
    params for bot entries, else the base preset."""
    if trade.params_json:
        try:
            return StrategyParams(**json.loads(trade.params_json))
        except (ValueError, TypeError):
            pass
    return PRESETS.get(trade.strategy or "")


def exit_reason(trade: Trade, price: float, bars: list[dict]) -> str | None:
    """Why this open trade should close now, or None."""
    long = trade.side == "buy"
    params = _trade_params(trade)

    # Trailing stop: if enabled, stop follows price up
    if params and params.trailing_stop_pct > 0 and bars:
        # Find highest price since entry
        highs = [b["high"] for b in bars if b["ts"] >= int(_utc(trade.created_at).timestamp() * 1000)]
        if highs:
            peak = max(highs)
            trailing_stop = peak * (1 - params.trailing_stop_pct / 100.0)
            if long and price <= trailing_stop:
                return "trailing_stop"
            if not long and price >= trailing_stop:
                return "trailing_stop"

    if trade.stop_price and (price <= trade.stop_price if long else price >= trade.stop_price):
        return "stop"
    if trade.take_price and (price >= trade.take_price if long else price <= trade.take_price):
        return "take"
    if not params or not bars:
        return None
    step = TIMEFRAME_MS[params.timeframe]
    entry_bar = int(_utc(trade.created_at).timestamp() * 1000) // step * step
    held = [i for i, b in enumerate(bars) if b["ts"] >= entry_bar]
    if not held:
        return None
    if Prepared(bars, params).exit_signal(len(bars) - 1):
        return "signal"
    if (bars[-1]["ts"] - entry_bar) // step + 1 >= params.max_bars:
        return "time"
    return None


async def _take_partial_profits(session, st: UserSettings, trade: Trade, price: float) -> None:
    """Paper-only TP1/TP2/TP3 ladder: bank fractions of the position as each
    level is hit, move the stop to breakeven after the first hit."""
    try:
        levels = json.loads(trade.tp_levels)
    except (ValueError, TypeError):
        trade.tp_levels = ""
        return
    if not isinstance(levels, list):
        return
    long = trade.side == "buy"
    hit_any = False
    for lv in levels:
        if lv.get("hit"):
            continue
        target = float(lv.get("price") or 0)
        if not ((long and price >= target) or (not long and price <= target)):
            continue
        qty = min(float(lv.get("qty") or 0), trade.amount)
        lv["hit"] = True
        hit_any = True
        if qty <= 0:
            continue
        trade.pnl = round(trade.pnl + exchange.net_pnl(trade, price, st.fee_pct, qty), 6)
        trade.amount = round(trade.amount - qty, 8)
        if long and (not trade.stop_price or trade.stop_price < trade.price):
            trade.stop_price = trade.price  # breakeven once TP1 is banked
    if hit_any:
        trade.tp_levels = json.dumps(levels)
        await session.commit()
        await notify.telegram(
            st, f"Partial profit {trade.symbol} #{trade.id} at {price:g} [{trade.mode}]")


async def manage_exits(session, st: UserSettings, prices: dict, get_candles) -> list[Trade]:
    """Runs for every user, even when the bot is stopped or Pro has lapsed."""
    closed = []
    for trade in await exchange.open_trades(session, st.user_id):
        price = fresh_price(prices, trade.symbol)
        if price is None or not (trade.stop_price or trade.take_price or trade.strategy
                                 or trade.tp_levels):
            continue
        if trade.tp_levels and trade.mode == "paper":
            await _take_partial_profits(session, st, trade, price)
            if trade.amount <= 1e-8:
                try:
                    done = await exchange.close_trade(session, st.user_id, st, trade, price, "ladder_done")
                    closed.append(done)
                except ValueError as exc:
                    log.error("close of trade %s failed: %s", trade.id, exc)
                continue
        bars = []
        if trade.strategy in PRESETS:
            bars = await get_candles(trade.symbol, PRESETS[trade.strategy].timeframe)
        reason = exit_reason(trade, price, bars)
        if not reason:
            continue
        try:
            done = await exchange.close_trade(session, st.user_id, st, trade, price, reason)
        except ValueError as exc:
            log.error("close of trade %s failed: %s", trade.id, exc)
            if time.time() - _last_alert.get(trade.id, 0) > 900:
                _last_alert[trade.id] = time.time()
                await notify.telegram(st, f"⚠️ Could not close {trade.symbol} #{trade.id}: {exc}")
            continue
        closed.append(done)
        await notify.telegram(
            st, f"Closed {done.symbol} ({reason}) at {done.exit_price:g}, "
                f"PnL {done.pnl:+.2f} USDT [{done.mode}]")
    return closed


async def account(session, user_id: int, st: UserSettings, mode: str, prices: dict) -> dict:
    """Realized/unrealized PnL for one mode."""
    res = await session.execute(
        select(Trade).where(Trade.user_id == user_id, Trade.mode == mode))
    trades = res.scalars().all()
    today = datetime.now(timezone.utc).date()
    closed = [t for t in trades if t.status == "closed"]
    opened = [t for t in trades if t.status == "open"]
    unreal = sum(
        exchange.net_pnl(t, fresh_price(prices, t.symbol) or t.price, st.fee_pct) for t in opened)
    return {
        "realized": sum(t.pnl for t in closed),
        "unrealized": unreal,
        "today": sum(t.pnl for t in closed
                     if t.closed_at and _utc(t.closed_at).date() == today),
        "open_cost": sum(t.price * t.amount for t in opened),
        "closed": closed,
        "open": opened,
    }


def position_size(equity: float, price: float, stop: float, risk_pct: float,
                  max_position_pct: float) -> float:
    """USDT to spend so that hitting the stop loses about risk_pct of equity."""
    distance = (price - stop) / price
    if equity <= 0 or distance <= 0:
        return 0.0
    return min(equity * risk_pct / 100.0 / distance, equity * max_position_pct / 100.0)


async def enter(session, st: UserSettings, bot: BaseBot, signals: list, prices: dict,
                mode: str, now_ms: int | None = None,
                adj: dict | None = None, params: StrategyParams | None = None) -> list[Trade]:
    now_ms = now_ms or int(time.time() * 1000)
    step = TIMEFRAME_MS[bot.timeframe]
    opened: list[Trade] = []
    avail_cache: dict[int, float | None] = {}
    for sig in signals:
        if not 0 <= now_ms - (sig.bar_ts + step) <= ENTRY_WINDOW_MS:
            continue
        key = (st.user_id, bot.id, sig.symbol, sig.bar_ts)
        price = fresh_price(prices, sig.symbol)
        if key in _attempted or price is None:
            continue
        res = await session.execute(select(Trade.id).where(
            Trade.user_id == st.user_id, Trade.symbol == sig.symbol,
            (Trade.status == "open") | ((Trade.signal_ts == sig.bar_ts) & (Trade.bot == bot.id))))
        if res.first():
            continue
        acct = await account(session, st.user_id, st, mode, prices)
        try:
            if mode == "live":
                equity = await exchange.live_equity(st, acct["open_cost"])
            else:
                equity = st.paper_balance + acct["realized"]
            day_pnl = acct["today"] + min(0.0, acct["unrealized"])
            if day_pnl <= -equity * st.daily_loss_limit_pct / 100.0:
                log.info("user %s: daily loss limit reached", st.user_id)
                break
            mgr = _risk_managers.get(st.user_id)
            if mgr is None:
                mgr = DynamicRiskManager(
                    initial_capital=max(equity + max(0.0, acct["unrealized"]), 1.0))
                _risk_managers[st.user_id] = mgr
            if not mgr.check_drawdown_limits(equity + max(0.0, acct["unrealized"])):
                log.info("user %s: portfolio drawdown limit reached", st.user_id)
                break
            stop = max(price - sig.stop_atr * sig.atr, price * 0.5)
            take = price + sig.take_atr * sig.atr if sig.take_atr > 0 else None
            usdt = position_size(equity, price, stop, st.risk_pct, st.max_position_pct)
            if usdt <= 0:
                continue
            # Autolearn may shrink/grow size; TP ladder replaces the single target.
            usdt *= float((adj or {}).get("_position_multiplier", 1.0) or 1.0)
            # Kelly criterion scale from autolearn stats; inert until 30 trades.
            perf = autolearner.get_performance(bot.id, bot.preset)
            if perf.total_trades >= 30:
                wins = [t["pnl"] for t in perf.recent_trades if t.get("pnl", 0) > 0]
                losses = [t["pnl"] for t in perf.recent_trades if t.get("pnl", 0) < 0]
                avg_win = sum(wins) / len(wins) if wins else 0.0
                avg_loss = abs(sum(losses) / len(losses)) if losses else 0.0
                usdt *= kelly_scale_factor(perf.win_rate, avg_win, avg_loss,
                                           min_trades=30)
            asset_class = "futures" if st.preferred_asset == "futures" else "crypto"
            if mode == "live":
                # Never size beyond what the exchange says is actually free:
                # spot needs the full notional, futures need notional/leverage
                # of free margin. Cached once per user per tick.
                if st.user_id not in avail_cache:
                    try:
                        avail_cache[st.user_id] = await exchange.available_balance(st)
                    except Exception as exc:
                        log.warning("user %s balance check failed: %s", st.user_id, exc)
                        avail_cache[st.user_id] = None
                avail = avail_cache.get(st.user_id)
                if avail is None:
                    continue
                lev = st.leverage if asset_class == "futures" else 1
                usdt = min(usdt, avail * lev)
                if usdt <= 0:
                    continue
            amount = usdt / price
            tp_levels = ""
            ladder = (adj or {}).get("_tp_ladder")
            if mode == "paper" and ladder:
                unit = (take - price) if take else (price - stop)  # target dist or 1R
                if unit and unit > 0:
                    tp_levels = json.dumps([
                        {"price": round(price + float(l["mult"]) * unit, 8),
                         "qty": round(amount * float(l["frac"]), 8), "hit": False}
                        for l in ladder])
                    take = None  # ladder owns the upside; runner uses trail/signal/time
            _attempted.add(key)
            trade = await exchange.execute_trade(
                session, st.user_id, st, bot=bot.id, symbol=sig.symbol, side="buy",
                amount=amount, price=price, mode=mode, stop_price=stop,
                take_price=take, strategy=bot.preset, signal_ts=sig.bar_ts,
                params_json=json.dumps(params.to_dict()) if params else "",
                tp_levels=tp_levels, asset_class=asset_class,
                leverage=st.leverage if asset_class == "futures" else 1)
        except ValueError as exc:
            log.warning("user %s %s entry skipped: %s", st.user_id, sig.symbol, exc)
            continue
        opened.append(trade)
        await notify.telegram(
            st, f"Bought {trade.symbol} at {trade.price:g} [{mode}]\nStop {trade.stop_price:g}"
                + (f" · Target {trade.take_price:g}" if trade.take_price else "")
                + f"\n{sig.reason}")
    return opened

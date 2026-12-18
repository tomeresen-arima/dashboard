"""Execution layer: paper fills and live SPOT orders through ccxt.

Live trading is spot and long-only: a live "sell" is only ever the close of a
position this app opened. API secrets are decrypted in memory at call time.
"""
from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import security
from config import settings
from database import Trade, UserSettings

try:
    import ccxt  # type: ignore
except Exception:  # pragma: no cover
    ccxt = None

SUPPORTED_EXCHANGES = ("binance", "coinbase", "kraken", "bybit", "okx", "mexc")

# One lock per user so the bot loop and the web UI cannot double-open/close.
_locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)


def _build_exchange(st: UserSettings, market_type: str = "spot"):
    if ccxt is None:
        raise ValueError("ccxt is not installed")
    if st.exchange_name not in SUPPORTED_EXCHANGES:
        raise ValueError(f"Unsupported exchange: {st.exchange_name}")
    key, secret = security.decrypt(st.api_key_enc), security.decrypt(st.api_secret_enc)
    if not key or not secret:
        raise ValueError("Live trading needs API credentials; enter them again in Settings")
    ex = getattr(ccxt, st.exchange_name)({
        "apiKey": key, "secret": secret, "enableRateLimit": True,
        "options": {"defaultType": market_type},
    })
    if st.testnet:
        # Fail CLOSED: never fall through to real money when testnet was asked for.
        try:
            ex.set_sandbox_mode(True)
        except Exception as exc:
            raise ValueError(
                f"{st.exchange_name} has no testnet here; order NOT sent") from exc
    return ex


def _order_qty(ex, market: dict, symbol: str, side: str, amount: float, price: float) -> float:
    """Quantity rounded to exchange precision, enforcing min qty/cost."""
    qty = float(ex.amount_to_precision(symbol, amount))
    limits = market.get("limits") or {}
    min_qty = (limits.get("amount") or {}).get("min") or 0
    min_cost = (limits.get("cost") or {}).get("min") or 0
    if qty <= 0 or qty < min_qty or qty * price < min_cost:
        raise ValueError(
            f"Order too small for {symbol}: minimum about {max(min_cost, min_qty * price):.2f} USDT")
    return qty


def _market_order(ex, symbol: str, side: str, amount: float, price: float) -> dict:
    """Blocking. Returns {id, filled, average, base_fee}."""
    ex.load_markets()
    market = ex.market(symbol)
    qty = float(ex.amount_to_precision(symbol, amount))
    limits = market.get("limits") or {}
    min_qty = (limits.get("amount") or {}).get("min") or 0
    min_cost = (limits.get("cost") or {}).get("min") or 0
    if qty <= 0 or qty < min_qty or qty * price < min_cost:
        raise ValueError(
            f"Order too small for {symbol}: minimum about {max(min_cost, min_qty * price):.2f} USDT")
    order = ex.create_order(symbol, "market", side, qty, price)
    if order.get("filled") is None or not order.get("average"):
        try:
            order = {**order, **{k: v for k, v in ex.fetch_order(order["id"], symbol).items() if v}}
        except Exception:
            pass
    fees = order.get("fees") or ([order["fee"]] if order.get("fee") else [])
    base_fee = sum(float(f.get("cost") or 0) for f in fees if f.get("currency") == market.get("base"))
    filled = order.get("filled")
    return {
        "id": order.get("id"),
        "filled": float(qty if filled is None else filled),
        "average": float(order.get("average") or order.get("price") or price),
        "base_fee": base_fee,
    }


def _limit_order(ex, symbol: str, side: str, amount: float, limit_price: float) -> dict:
    """Place a limit order. Returns fill info (may be unfilled)."""
    markets = ex.load_markets()
    market = markets.get(symbol)
    if market is None:
        raise ValueError(f"Unknown symbol on this exchange: {symbol}")
    qty = _order_qty(ex, market, symbol, side, amount, limit_price)
    if qty <= 0:
        raise ValueError(f"Order quantity rounds to zero for {symbol}")
    order = ex.create_order(symbol, "limit", side, qty, limit_price)
    return {
        "id": order.get("id"),
        "filled": float(order.get("filled") or 0),
        "average": float(order.get("average") or order.get("price") or limit_price),
        "status": order.get("status", "open"),
    }


def _sellable(ex, symbol: str, amount: float) -> float:
    """Exchange fees can leave slightly less coin than was bought."""
    try:
        free = float(ex.fetch_balance().get(symbol.split("/")[0], {}).get("free") or 0)
    except Exception:
        return amount
    return free if amount * 0.99 <= free < amount else amount


def _futures_symbol(st: UserSettings, symbol: str) -> str:
    """ccxt unified swap symbol for MEXC USDT-margined perps."""
    if st.exchange_name == "mexc" and ":" not in symbol:
        return f"{symbol}:USDT"
    return symbol


def _swap_market_order(ex, symbol: str, side: str, contracts: float,
                       price: float) -> dict:
    """MEXC USDT-M swap market order (hedge mode). Returns fill in BASE units."""
    markets = ex.load_markets()
    market = markets.get(symbol)
    if market is None:
        raise ValueError(f"Unknown swap symbol: {symbol}")
    contract_size = float(market.get("contractSize") or 1.0)
    qty = float(ex.amount_to_precision(symbol, contracts))
    if qty <= 0:
        raise ValueError(f"Order quantity rounds to zero for {symbol}")
    order = ex.create_order(symbol, "market", side, qty, price, {"hedged": True})
    if order.get("filled") is None or not order.get("average"):
        try:
            order = {**order, **{k: v for k, v in ex.fetch_order(order["id"], symbol).items() if v}}
        except Exception:
            pass
    filled_contracts = order.get("filled")
    return {
        "id": order.get("id"),
        # MEXC reports fills in contracts; convert back to base-asset units so
        # Trade.amount / net_pnl stay consistent with spot trades.
        "filled": float(qty if filled_contracts is None else filled_contracts) * contract_size,
        "average": float(order.get("average") or order.get("price") or price),
        "base_fee": 0.0,  # futures fees settle in USDT; st.fee_pct covers them
    }


async def _run_order(fn):
    try:
        return await asyncio.to_thread(fn)
    except ValueError:
        raise
    except Exception as exc:
        msg = str(exc)
        if "-2015" in msg or "-1022" in msg:
            msg = "Exchange rejected the API key (invalid key, IP not allowlisted, or no trade permission)."
        raise ValueError(
            f"Exchange order failed: {msg[:300]} (check the exchange for a fill before retrying)"
        ) from exc


async def live_equity(st: UserSettings, open_live_cost: float) -> float:
    def _fetch():
        bal = _build_exchange(st).fetch_balance()
        total = float((bal.get("USDT") or {}).get("total") or 0)
        if st.exchange_name == "mexc" and getattr(st, "preferred_asset", "") == "futures":
            try:
                bal2 = _build_exchange(st, "swap").fetch_balance()
                total += float((bal2.get("USDT") or {}).get("total") or 0)
            except Exception:
                pass
        return total

    return await _run_order(_fetch) + open_live_cost


async def available_balance(st: UserSettings) -> float:
    """Free USDT available for new orders. For MEXC futures users this is the
    swap wallet's free margin (already net of margin locked in open
    positions, including ones this app did not open) plus any free spot USDT.
    """
    def _fetch():
        total = 0.0
        bal = _build_exchange(st).fetch_balance()
        total += float((bal.get("USDT") or {}).get("free") or 0)
        if st.exchange_name == "mexc" and getattr(st, "preferred_asset", "") == "futures":
            try:
                bal2 = _build_exchange(st, "swap").fetch_balance()
                total += float((bal2.get("USDT") or {}).get("free") or 0)
            except Exception:
                pass
        return total

    return await _run_order(_fetch)


async def test_connection(st: UserSettings) -> float:
    """Validate stored credentials with a read-only balance fetch.

    Returns the USDT total. Raises ValueError (sanitized) on any failure —
    invalid key, IP not allowlisted, no read permission, etc. Note this
    cannot prove the key lacks *withdrawal* permission; that is an
    exchange-side setting the user must verify.
    """
    def _fetch():
        bal = _build_exchange(st).fetch_balance()
        return float((bal.get("USDT") or {}).get("total") or 0)

    return await _run_order(_fetch)


async def open_trades(session: AsyncSession, user_id: int) -> list[Trade]:
    res = await session.execute(
        select(Trade).where(Trade.user_id == user_id, Trade.status == "open"))
    return list(res.scalars().all())


async def execute_trade(
    session: AsyncSession, user_id: int, st: UserSettings, bot: str, symbol: str,
    side: str, amount: float, price: float, mode: str,
    stop_price: float | None = None, take_price: float | None = None,
    strategy: str | None = None, signal_ts: int | None = None,
    order_type: str = "market", limit_price: float | None = None,
    asset_class: str = "crypto", leverage: int = 1,
    params_json: str = "", tp_levels: str = "",
) -> Trade:
    """Place (or simulate) a trade. Raises ValueError on any violation."""
    if not price or price <= 0 or amount <= 0:
        raise ValueError(f"No valid price or amount for {symbol}")
    async with _locks[user_id]:
        if len(await open_trades(session, user_id)) >= st.max_positions:
            raise ValueError(f"Max open positions reached ({st.max_positions})")
        order_id = None
        status = "open"
        if mode == "live":
            if asset_class == "futures" and st.exchange_name != "mexc":
                raise ValueError("Live futures trading is only supported on MEXC")
            if not settings.live_trading_enabled:
                raise ValueError("Live trading is switched off on this server (LIVE_TRADING_ENABLED)")
            if side != "buy":
                raise ValueError("Live trading opens longs only (spot buy / futures long); close to exit")
            if asset_class == "futures":
                ex = _build_exchange(st, "swap")
                sym = _futures_symbol(st, symbol)

                def _open():
                    ex.load_markets()
                    market = ex.market(sym)
                    try:
                        # Hedge mode: positionType 1 = long, openType 2 = cross.
                        ex.set_leverage(int(leverage or 1), sym,
                                        {"positionType": 1, "openType": 2})
                    except Exception:
                        pass  # leverage persists per symbol; order still valid
                    return _swap_market_order(
                        ex, sym, "buy",
                        amount / float(market.get("contractSize") or 1.0), price)

                fill = await _run_order(_open)
                amount = fill["filled"]
                if amount <= 0:
                    raise ValueError("Order did not fill")
                shift = fill["average"] / price
                stop_price = stop_price and stop_price * shift
                take_price = take_price and take_price * shift
                price, order_id = fill["average"], fill["id"]
            else:
                ex = _build_exchange(st)
            if asset_class != "futures":
                if order_type == "limit" and limit_price:
                    fill = await _run_order(lambda: _limit_order(ex, symbol, side, amount, limit_price))
                    if fill["status"] == "open" and fill["filled"] == 0:
                        # Limit order not filled yet - mark as pending
                        status = "pending"
                        price = limit_price
                    else:
                        amount = fill["filled"]
                        if amount <= 0:
                            raise ValueError("Limit order did not fill")
                        shift = fill["average"] / price if price else 1.0
                        stop_price = stop_price and stop_price * shift
                        take_price = take_price and take_price * shift
                        price, order_id = fill["average"], fill["id"]
                else:
                    fill = await _run_order(lambda: _market_order(ex, symbol, side, amount, price))
                    amount = fill["filled"] - fill["base_fee"]
                    if amount <= 0:
                        raise ValueError("Order did not fill")
                    shift = fill["average"] / price
                    stop_price = stop_price and stop_price * shift
                    take_price = take_price and take_price * shift
                    price, order_id = fill["average"], fill["id"]

        trade = Trade(
            user_id=user_id, bot=bot, symbol=symbol, side=side, amount=amount,
            price=price, leverage=leverage, asset_class=asset_class, mode=mode, status=status, pnl=0.0,
            exchange_order_id=order_id, stop_price=stop_price, take_price=take_price,
            strategy=strategy, signal_ts=signal_ts,
            params_json=params_json, tp_levels=tp_levels,
            created_at=datetime.now(timezone.utc),
        )
        session.add(trade)
        await session.commit()
        await session.refresh(trade)
        return trade


def net_pnl(trade: Trade, price: float, fee_pct: float, amount: float | None = None) -> float:
    """PnL after fees. Futures (paper) multiply the price move by leverage."""
    qty = trade.amount if amount is None else amount
    direction = 1.0 if trade.side == "buy" else -1.0
    fees = (trade.price + price) * qty * (fee_pct / 100.0) / 2.0
    lev = trade.leverage if getattr(trade, "asset_class", "crypto") == "futures" else 1
    return (price - trade.price) * qty * direction * lev - fees


async def close_trade(
    session: AsyncSession, user_id: int, st: UserSettings, trade: Trade,
    price: float, reason: str = "manual",
) -> Trade:
    async with _locks[user_id]:
        await session.refresh(trade)
        if trade.status != "open":
            return trade
        if not price or price <= 0:
            raise ValueError(f"No current price for {trade.symbol}; try again shortly")

        # Closing is allowed even if live trading was switched off: it reduces risk.
        if trade.mode == "live":
            is_futures = getattr(trade, "asset_class", "crypto") == "futures"
            ex = _build_exchange(st, "swap" if is_futures else "spot")
            side = "sell" if trade.side == "buy" else "buy"

            if is_futures:
                sym = _futures_symbol(st, trade.symbol)

                def _close():
                    ex.load_markets()
                    market = ex.market(sym)
                    return _swap_market_order(
                        ex, sym, "sell",
                        trade.amount / float(market.get("contractSize") or 1.0), price)
            else:
                def _close():
                    ex.load_markets()
                    qty = _sellable(ex, trade.symbol, trade.amount) if side == "sell" else trade.amount
                    return _market_order(ex, trade.symbol, side, qty, price)

            fill = await _run_order(_close)
            price = fill["average"]
            if fill["filled"] < trade.amount * 0.99:
                trade.pnl = round(trade.pnl + net_pnl(trade, price, st.fee_pct, fill["filled"]), 6)
                trade.amount -= fill["filled"]
                await session.commit()
                raise ValueError("Close only partly filled; the rest is still open")

        trade.pnl = round(trade.pnl + net_pnl(trade, price, st.fee_pct), 6)
        trade.exit_price, trade.exit_reason = price, reason
        trade.closed_at = datetime.now(timezone.utc)
        trade.status = "closed"
        await session.commit()
        await session.refresh(trade)
        try:
            from autolearn import autolearner
            autolearner.record_outcome(trade.bot, trade.strategy or "", trade.pnl or 0.0, trade.symbol)
        except Exception:
            pass  # autolearn tracking is best-effort; never block a close
        return trade

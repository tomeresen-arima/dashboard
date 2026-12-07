"""Exchange execution layer.

Supports live trading via ccxt (per-user API credentials, decrypted at use) and
a paper-trading mode that simulates fills against the live price feed. Enforces
per-user leverage and maximum concurrent open positions.

SECURITY: API secrets are decrypted only in-memory at call time and never
logged or returned to the client.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import security
from config import settings as app_settings
from database import Trade, UserSettings

try:
    import ccxt  # type: ignore
except Exception:  # pragma: no cover
    ccxt = None


def _build_exchange(settings_row: UserSettings):
    if ccxt is None:
        raise RuntimeError("ccxt is not installed")
    api_key = security.decrypt(settings_row.api_key_enc)
    api_secret = security.decrypt(settings_row.api_secret_enc)
    klass = getattr(ccxt, settings_row.exchange_name, None)
    if klass is None:
        klass = ccxt.binance
    exchange = klass(
        {
            "apiKey": api_key,
            "secret": api_secret,
            "enableRateLimit": True,
        }
    )
    if settings_row.testnet and hasattr(exchange, "set_sandbox_mode"):
        try:
            exchange.set_sandbox_mode(True)
        except Exception:
            pass
    return exchange


async def _count_open_positions(session: AsyncSession, user_id: int) -> int:
    res = await session.execute(
        select(Trade).where(Trade.user_id == user_id, Trade.status == "open")
    )
    return len(res.scalars().all())


async def execute_trade(
    session: AsyncSession,
    user_id: int,
    settings_row: UserSettings,
    bot: str,
    symbol: str,
    side: str,
    amount: float,
    price: float,
    mode: str,
) -> Trade:
    """Place (or simulate) a trade. Raises ValueError on limit violations."""
    open_count = await _count_open_positions(session, user_id)
    if open_count >= settings_row.max_positions:
        raise ValueError(
            f"Max open positions reached ({settings_row.max_positions})"
        )

    if mode == "live" and not app_settings.live_trading_enabled:
        raise ValueError("Live trading is disabled on this server")

    leverage = max(1, min(settings_row.leverage, app_settings.max_leverage_allowed))
    exchange_order_id = None

    if mode == "paper" and (price is None or price <= 0):
        raise ValueError(
            f"No valid market price for {symbol}; cannot simulate a fill"
        )

    if mode == "live":
        if not settings_row.api_key_enc or not settings_row.api_secret_enc:
            raise ValueError("Live trading requires API credentials in Settings")
        exchange = _build_exchange(settings_row)

        def _place():
            try:
                exchange.set_leverage(leverage, symbol)
            except Exception:
                pass
            return exchange.create_order(
                symbol, "market", side, amount, None
            )

        try:
            order = await asyncio.to_thread(_place)
        except ValueError:
            raise
        except Exception as exc:
            # Convert ccxt/network/auth errors into a clean client error.
            msg = str(exc)
            if getattr(exc, "code", None) in ("-2015", "-1022"):
                msg = (
                    "Exchange rejected the API key (invalid key, IP not "
                    "allowlisted, or missing trade permissions)."
                )
            raise ValueError(f"Exchange order failed: {msg}") from exc
        exchange_order_id = order.get("id")
        price = order.get("average") or order.get("price") or price
    # paper mode: fill at feed price, no network.

    trade = Trade(
        user_id=user_id,
        bot=bot,
        symbol=symbol,
        side=side,
        amount=amount,
        price=price,
        leverage=leverage,
        mode=mode,
        status="open",
        pnl=0.0,
        exchange_order_id=exchange_order_id,
        created_at=datetime.now(timezone.utc),
    )
    session.add(trade)
    await session.commit()
    await session.refresh(trade)
    return trade


async def close_trade(
    session: AsyncSession, user_id: int, settings_row: UserSettings, trade: Trade, price: float
) -> Trade:
    if trade.status != "open":
        return trade

    if trade.mode == "live" and trade.exchange_order_id:
        exchange = _build_exchange(settings_row)

        def _close():
            opposite = "sell" if trade.side == "buy" else "buy"
            return exchange.create_order(
                trade.symbol, "market", opposite, trade.amount, None
            )

        try:
            await asyncio.to_thread(_close)
        except Exception as exc:
            msg = str(exc)
            if getattr(exc, "code", None) in ("-2015", "-1022"):
                msg = "Exchange rejected the API key (invalid key or permissions)."
            raise ValueError(f"Exchange close failed: {msg}") from exc

    # Compute simple PnL.
    direction = 1.0 if trade.side == "buy" else -1.0
    pnl = (price - trade.price) * trade.amount * direction * trade.leverage
    trade.pnl = round(pnl, 6)
    trade.status = "closed"
    await session.commit()
    await session.refresh(trade)
    return trade
    return trade

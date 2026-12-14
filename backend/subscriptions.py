"""Subscription handling (Pro tier = €1 / year, "as cheap as a coffee").

This module implements the subscription state transitions. The actual payment
capture is intentionally abstracted: `activate_pro` is the single entry point a
real payment webhook (e.g. Stripe) would call after verifying payment. A mock
checkout endpoint is provided in the router for local/demo use.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from config import settings
from database import User

# Free tier may only use this bot; Pro unlocks all bots + live/auto trading.
FREE_BOT_ID = "arimasna22"


def can_use_bot(user: User, bot_id: str) -> bool:
    return is_pro_active(user) or bot_id == FREE_BOT_ID


def can_trade_live(user: User) -> bool:
    return is_pro_active(user)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def is_pro_active(user: User) -> bool:
    if not user.is_pro:
        return False
    if user.pro_expires_at is None:
        return True
    expires = user.pro_expires_at
    # SQLite may return naive datetimes; normalize to aware UTC for comparison.
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    return _now() < expires


def activate_pro(user: User) -> User:
    """Grant/extend Pro by one billing period (€1/year)."""
    base = (user.pro_expires_at if is_pro_active(user) else None) or _now()
    user.is_pro = True
    user.pro_expires_at = base + timedelta(days=365)
    return user


def subscription_summary(user: User) -> dict:
    return {
        "is_pro": is_pro_active(user),
        "price_eur": settings.pro_price_eur,
        "currency": "EUR",
        "period": settings.pro_period,
        "pro_expires_at": user.pro_expires_at.isoformat()
        if user.pro_expires_at
        else None,
    }
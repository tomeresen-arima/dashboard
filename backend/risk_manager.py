"""Risk management engine: position sizing, circuit breakers, correlation limits."""
from __future__ import annotations

import math
from datetime import datetime, timezone

from sqlalchemy import select

from database import Trade, UserSettings


def _utc_naive(dt):
    """DB datetimes are stored naive-UTC (SQLite strips tz) — normalize before
    comparing, or aware-vs-naive comparisons raise TypeError."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def _today_start_utc_naive():
    return datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0, tzinfo=None)


class RiskManager:
    """Enforces risk limits and computes optimal position sizes."""

    def __init__(self, st: UserSettings):
        self.st = st

    def kelly_position_size(
        self,
        equity: float,
        win_rate: float,
        avg_win: float,
        avg_loss: float,
        price: float,
    ) -> float:
        """Kelly Criterion position sizing.

        Returns the amount (in base currency) to buy.
        f* = (bp - q) / b
        where b = avg_win / avg_loss, p = win_rate, q = 1 - p
        """
        if avg_loss <= 0 or price <= 0:
            return 0

        b = avg_win / avg_loss
        p = win_rate
        q = 1 - p

        kelly_fraction = (b * p - q) / b
        # Clamp to [0, max_position_pct]
        kelly_fraction = max(0.0, min(kelly_fraction, self.st.max_position_pct / 100.0))

        # Use half-Kelly for safety
        kelly_fraction *= 0.5

        usd_to_spend = equity * kelly_fraction
        return usd_to_spend / price

    async def check_daily_loss_limit(self, session, user_id: int) -> bool:
        """Check if daily loss limit is breached. Returns True if trading should stop."""
        today_start = _today_start_utc_naive()

        res = await session.execute(
            select(Trade).where(
                Trade.user_id == user_id,
                Trade.closed_at >= today_start,
                Trade.status == "closed",
            )
        )
        today_trades = res.scalars().all()

        total_pnl = sum(t.pnl for t in today_trades)
        equity = self.st.paper_balance

        if equity <= 0:
            return False

        loss_pct = (total_pnl / equity) * 100 if total_pnl < 0 else 0
        return loss_pct < -self.st.daily_loss_limit_pct

    async def check_correlation_limit(
        self, session, user_id: int, symbol: str
    ) -> bool:
        """Check if adding this symbol breaches correlation limits.

        Returns True if trade should be blocked (too correlated with existing positions).
        """
        # Define correlation groups (simplified)
        correlation_groups = {
            "BTC": ["BTC/USDT"],
            "ETH": ["ETH/USDT"],
            "Alts": ["SOL/USDT", "BNB/USDT", "XRP/USDT", "DOGE/USDT", "ADA/USDT", "AVAX/USDT"],
        }

        # Find group for this symbol
        base = symbol.split("/")[0]
        group = None
        for g, syms in correlation_groups.items():
            if base in [s.split("/")[0] for s in syms]:
                group = g
                break

        if not group:
            return False

        # Count open positions in same group
        res = await session.execute(
            select(Trade).where(
                Trade.user_id == user_id,
                Trade.status == "open",
            )
        )
        open_trades = res.scalars().all()

        group_count = 0
        for t in open_trades:
            t_base = t.symbol.split("/")[0]
            if t_base in [s.split("/")[0] for s in correlation_groups[group]]:
                group_count += 1

        # Limit: max 2 positions per correlation group
        return group_count >= 2

    async def get_risk_status(self, session, user_id: int) -> dict:
        """Get current risk status for the user."""
        res = await session.execute(
            select(Trade).where(
                Trade.user_id == user_id,
                Trade.status == "closed",
            )
        )
        closed_trades = res.scalars().all()

        today_start = _today_start_utc_naive()
        today_trades = [t for t in closed_trades if t.closed_at and _utc_naive(t.closed_at) >= today_start]

        today_pnl = sum(t.pnl for t in today_trades)
        equity = self.st.paper_balance

        # Max drawdown from peak
        sorted_trades = sorted(
            [t for t in closed_trades if t.closed_at],
            key=lambda t: _utc_naive(t.closed_at),
        )
        peak = equity
        running = equity
        max_dd = 0.0
        for t in sorted_trades:
            running += t.pnl
            peak = max(peak, running)
            dd = (peak - running) / peak * 100 if peak > 0 else 0
            max_dd = max(max_dd, dd)

        daily_loss_breached = await self.check_daily_loss_limit(session, user_id)

        return {
            "today_pnl": round(today_pnl, 2),
            "today_loss_pct": round((today_pnl / equity * 100) if equity else 0, 2),
            "daily_loss_limit_pct": self.st.daily_loss_limit_pct,
            "daily_loss_breached": daily_loss_breached,
            "max_drawdown_pct": round(max_dd, 2),
            "trading_allowed": not daily_loss_breached,
        }
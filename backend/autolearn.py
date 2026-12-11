"""Autolearning: tracks bot performance and auto-adjusts parameters."""
from __future__ import annotations

import json
import os
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select

from database import Trade, SessionLocal


@dataclass
class BotPerformance:
    """Performance tracking for a single bot preset."""
    bot_id: str
    preset: str
    total_trades: int = 0
    wins: int = 0
    losses: int = 0
    total_pnl: float = 0.0
    total_fees: float = 0.0
    consecutive_wins: int = 0
    consecutive_losses: int = 0
    best_trade: float = 0.0
    worst_trade: float = 0.0
    recent_trades: deque = field(default_factory=lambda: deque(maxlen=100))

    @property
    def win_rate(self) -> float:
        return self.wins / self.total_trades if self.total_trades > 0 else 0.5

    @property
    def avg_win(self) -> float:
        return self.total_pnl / self.wins if self.wins > 0 else 0

    @property
    def avg_loss(self) -> float:
        losses_pnl = sum(t["pnl"] for t in self.recent_trades if t["pnl"] < 0)
        return abs(losses_pnl) / self.losses if self.losses > 0 else 1.0

    @property
    def profit_factor(self) -> float:
        wins_pnl = sum(t["pnl"] for t in self.recent_trades if t["pnl"] > 0)
        losses_pnl = abs(sum(t["pnl"] for t in self.recent_trades if t["pnl"] < 0))
        return wins_pnl / losses_pnl if losses_pnl > 0 else 0.0

    def record_trade(self, pnl: float, symbol: str = ""):
        """Record a completed trade."""
        self.total_trades += 1
        self.total_pnl += pnl
        self.recent_trades.append({
            "pnl": pnl,
            "symbol": symbol,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

        if pnl > 0:
            self.wins += 1
            self.consecutive_wins += 1
            self.consecutive_losses = 0
            self.best_trade = max(self.best_trade, pnl)
        else:
            self.losses += 1
            self.consecutive_losses += 1
            self.consecutive_wins = 0
            self.worst_trade = min(self.worst_trade, pnl)


class AutoLearner:
    """Automatically adjusts bot parameters based on performance."""

    def __init__(self):
        self.performance: dict[str, BotPerformance] = {}
        self.adjustments: dict[str, dict] = {}
        self._load_state()

    def _state_path(self) -> str:
        return os.path.join(os.path.dirname(__file__), "autolearn_state.json")

    def _load_state(self):
        path = self._state_path()
        if os.path.exists(path):
            try:
                with open(path) as f:
                    data = json.load(f)
                for bot_id, perf_data in data.get("performance", {}).items():
                    p = BotPerformance(
                        bot_id=bot_id,
                        preset=perf_data.get("preset", ""),
                        total_trades=perf_data.get("total_trades", 0),
                        wins=perf_data.get("wins", 0),
                        losses=perf_data.get("losses", 0),
                        total_pnl=perf_data.get("total_pnl", 0.0),
                    )
                    p.recent_trades = deque(perf_data.get("recent_trades", []), maxlen=100)
                    self.performance[bot_id] = p
                self.adjustments = data.get("adjustments", {})
            except Exception:
                pass

    def _save_state(self):
        data = {
            "performance": {
                bot_id: {
                    "preset": p.preset,
                    "total_trades": p.total_trades,
                    "wins": p.wins,
                    "losses": p.losses,
                    "total_pnl": p.total_pnl,
                    "recent_trades": list(p.recent_trades),
                }
                for bot_id, p in self.performance.items()
            },
            "adjustments": self.adjustments,
        }
        path = self._state_path()
        with open(path + ".tmp", "w") as f:
            json.dump(data, f, indent=2)
        os.replace(path + ".tmp", path)

    def get_performance(self, bot_id: str, preset: str) -> BotPerformance:
        """Get or create performance tracker for a bot."""
        if bot_id not in self.performance:
            self.performance[bot_id] = BotPerformance(bot_id=bot_id, preset=preset)
        return self.performance[bot_id]

    def record_outcome(self, bot_id: str, preset: str, pnl: float, symbol: str = ""):
        """Record a trade outcome and potentially adjust parameters."""
        perf = self.get_performance(bot_id, preset)
        perf.record_trade(pnl, symbol)

        # Auto-adjustment rules
        adjustment = {}

        # If win rate is very low (< 30%) after 20+ trades, tighten entry
        if perf.total_trades >= 20 and perf.win_rate < 0.3:
            adjustment["entry_tightening"] = 1.2  # require stronger signals
            adjustment["reason"] = "Low win rate - tightening entry criteria"

        # If win rate is high (> 70%), loosen entry for more frequency
        elif perf.total_trades >= 20 and perf.win_rate > 0.7:
            adjustment["entry_loosening"] = 0.8  # allow more signals
            adjustment["reason"] = "High win rate - increasing signal frequency"

        # If profit factor < 1.0 (losing money), reduce position size
        if perf.profit_factor < 1.0 and perf.total_trades >= 10:
            adjustment["position_reduction"] = 0.5
            adjustment["reason"] = "Profit factor < 1 - reducing position size"

        # If consecutive losses >= 5, pause and reset
        if perf.consecutive_losses >= 5:
            adjustment["cooldown"] = True
            adjustment["reason"] = "5 consecutive losses - entering cooldown"

        if adjustment:
            self.adjustments[bot_id] = adjustment

        self._save_state()
        return perf

    def get_adjusted_params(self, bot_id: str, base_params: dict) -> dict:
        """Get parameters adjusted by autolearning."""
        if bot_id not in self.adjustments:
            return base_params

        adj = self.adjustments[bot_id].copy()
        adjusted = base_params.copy()

        # Apply entry tightening/loosening
        if "entry_tightening" in adj:
            factor = adj["entry_tightening"]
            if "rsi_entry" in adjusted:
                adjusted["rsi_entry"] = max(5.0, adjusted["rsi_entry"] / factor)
            if "min_momentum_pct" in adjusted:
                adjusted["min_momentum_pct"] *= factor

        if "entry_loosening" in adj:
            factor = adj["entry_loosening"]
            if "rsi_entry" in adjusted:
                adjusted["rsi_entry"] = min(50.0, adjusted["rsi_entry"] / factor)
            if "min_momentum_pct" in adjusted:
                adjusted["min_momentum_pct"] *= factor

        # Position size reduction
        if "position_reduction" in adj:
            adjusted["_position_multiplier"] = adj["position_reduction"]

        return adjusted

    def get_best_preset(self) -> str | None:
        """Return the preset with best performance."""
        if not self.performance:
            return None

        best_bot = None
        best_score = -float("inf")

        for bot_id, perf in self.performance.items():
            if perf.total_trades < 10:
                continue
            # Score: profit factor + win rate - drawdown penalty
            score = perf.profit_factor + perf.win_rate * 2 - (perf.consecutive_losses * 0.1)
            if score > best_score:
                best_score = score
                best_bot = bot_id

        return best_bot

    async def learn_from_trades(self, user_id: int | None = None):
        """Learn from recent closed trades in the database."""
        async with SessionLocal() as session:
            query = select(Trade).where(Trade.status == "closed")
            if user_id:
                query = query.where(Trade.user_id == user_id)

            res = await session.execute(query)
            trades = res.scalars().all()

            # Group by bot
            by_bot = {}
            for t in trades:
                by_bot.setdefault(t.bot, []).append(t)

            for bot_id, bot_trades in by_bot.items():
                perf = self.get_performance(bot_id, bot_trades[0].strategy or "unknown")
                # Reset and replay (simplified - in production, track incrementally)
                perf.total_trades = 0
                perf.wins = 0
                perf.losses = 0
                perf.total_pnl = 0.0
                perf.recent_trades = deque(maxlen=100)

                for t in sorted(bot_trades, key=lambda x: x.closed_at or x.created_at):
                    perf.record_trade(t.pnl, t.symbol)

            self._save_state()


# Global autolearner instance
autolearner = AutoLearner()
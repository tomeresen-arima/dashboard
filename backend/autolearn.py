"""Autolearning: tracks bot performance and auto-adjusts parameters."""
from __future__ import annotations

import json
import os
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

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
        reasons = []

        # If win rate is very low (< 30%) after 20+ trades, tighten entry
        if perf.total_trades >= 20 and perf.win_rate < 0.3:
            adjustment["entry_tightening"] = 1.2  # require stronger signals
            reasons.append("Low win rate - tightening entry criteria")

        # If win rate is high (> 70%), loosen entry for more frequency
        elif perf.total_trades >= 20 and perf.win_rate > 0.7:
            adjustment["entry_loosening"] = 0.8  # allow more signals
            reasons.append("High win rate - increasing signal frequency")

        # If profit factor < 1.0 (losing money), reduce position size
        if perf.profit_factor < 1.0 and perf.total_trades >= 10:
            adjustment["position_reduction"] = 0.5
            reasons.append("Profit factor < 1 - reducing position size")

        # If consecutive losses >= 5, pause and reset
        if perf.consecutive_losses >= 5:
            adjustment["cooldown"] = True
            adjustment["cooldown_until"] = (
                datetime.now(timezone.utc) + timedelta(hours=6)).isoformat()
            reasons.append("5 consecutive losses - entering cooldown")

        # Exit tuning once enough trades exist: adapt stop/target distances and
        # enable trailing stop + TP1/2/3 ladder only for genuinely profitable bots.
        if perf.total_trades >= 15:
            pf = perf.profit_factor
            wins = [t["pnl"] for t in perf.recent_trades if t["pnl"] > 0]
            losses = [t["pnl"] for t in perf.recent_trades if t["pnl"] < 0]
            avg_win = sum(wins) / len(wins) if wins else 0.0
            avg_loss = abs(sum(losses) / len(losses)) if losses else 0.0

            if pf < 0.9:
                adjustment["stop_mult"] = 1.15   # wider stop, fewer stop-outs
                adjustment["take_mult"] = 0.85   # bank profits sooner
                reasons.append("Poor profit factor - wider stops, quicker targets")
            elif pf > 1.3 and avg_loss > 0 and avg_win >= avg_loss * 1.2:
                adjustment["stop_mult"] = 0.9    # tighter stop once edge is proven
                adjustment["take_mult"] = 1.1
                adjustment["trail_pct"] = 3.0    # trail 3% below peak price
                adjustment["tp_ladder"] = [      # TP1/TP2/TP3 partials, 20% runner
                    {"mult": 1.0, "frac": 0.30},
                    {"mult": 2.0, "frac": 0.30},
                    {"mult": 3.0, "frac": 0.20},
                ]
                reasons.append("Strong profit factor - tighter stops, trailing + TP ladder")

        if reasons:
            adjustment["reason"] = "; ".join(reasons)

        # Recompute every outcome so stale adjustments clear once performance
        # recovers (previously they persisted forever).
        if adjustment:
            self.adjustments[bot_id] = adjustment
        else:
            self.adjustments.pop(bot_id, None)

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

        # Exit tuning: scale ATR distances and enable trailing/TP ladder.
        # Multipliers are clamped so learning can never produce absurd levels.
        if "stop_mult" in adj:
            adjusted["stop_atr"] = max(
                0.5, adjusted.get("stop_atr", 1.0)
                * min(1.25, max(0.8, float(adj["stop_mult"]))))
        if "take_mult" in adj and adjusted.get("take_atr", 0) > 0:
            adjusted["take_atr"] = adjusted["take_atr"] * min(
                1.25, max(0.8, float(adj["take_mult"])))
        if adj.get("trail_pct"):
            adjusted["trailing_stop_pct"] = float(adj["trail_pct"])
        if adj.get("tp_ladder"):
            adjusted["_tp_ladder"] = adj["tp_ladder"]

        return adjusted

    def is_cooled_down(self, bot_id: str) -> bool:
        """True while a bot is in its post-loss cooldown window."""
        until = (self.adjustments.get(bot_id) or {}).get("cooldown_until")
        if not until:
            return False
        try:
            return datetime.now(timezone.utc) < datetime.fromisoformat(until)
        except ValueError:
            return False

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
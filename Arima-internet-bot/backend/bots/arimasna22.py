"""ArimaSNA22 bot.

A momentum + mean-reversion hybrid signal generator. It looks for coins whose
24h change and social sentiment agree, then emits a directional signal scaled
by the agreement strength. Pure, deterministic, and side-effect free so it can
run in both paper and live modes.
"""
from __future__ import annotations

from .base import BaseBot, MarketSnapshot, Signal


class ArimaSna22Bot(BaseBot):
    id = "arimasna22"
    name = "ArimaSNA22"
    description = (
        "Momentum + sentiment confluence bot. Buys when positive price action "
        "aligns with positive sentiment; sells on the inverse."
    )
    symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT"]

    # Tunables
    min_change = 0.5      # minimum abs 24h % move to consider
    min_strength = 0.35   # minimum confluence strength to emit

    def generate_signal(self, market: MarketSnapshot) -> Signal | None:
        best: Signal | None = None

        for symbol in self.symbols:
            snap = market.get(symbol)
            if not snap:
                continue
            price = snap.get("price", 0.0)
            change = snap.get("change_24h", 0.0)
            sentiment = snap.get("sentiment", 0.0)

            if price <= 0 or abs(change) < self.min_change:
                continue

            # Confluence: price direction must agree with sentiment direction.
            price_dir = 1.0 if change > 0 else -1.0
            sent_dir = 1.0 if sentiment > 0 else -1.0
            agreement = price_dir == sent_dir

            # Strength grows with the magnitude of both signals.
            strength = (abs(change) / 10.0) * 0.5 + (abs(sentiment)) * 0.5
            strength = min(1.0, strength)

            if not agreement:
                # Fade the move: opposite direction with reduced strength.
                side = "sell" if change > 0 else "buy"
                strength *= 0.5
                reason = (
                    f"Divergence: price {change:+.2f}% vs sentiment "
                    f"{sentiment:+.2f}; fading move on {symbol}"
                )
            else:
                side = "buy" if change > 0 else "sell"
                reason = (
                    f"Confluence: price {change:+.2f}% + sentiment "
                    f"{sentiment:+.2f} on {symbol}"
                )

            if strength < self.min_strength:
                continue

            if best is None or strength > best.strength:
                best = Signal(
                    bot=self.id,
                    symbol=symbol,
                    side=side,
                    strength=strength,
                    price=price,
                    reason=reason,
                )

        return best
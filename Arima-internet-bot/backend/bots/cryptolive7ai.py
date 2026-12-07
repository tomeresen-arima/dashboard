"""CryptoLive7AI bot.

A trend-following "7" strategy: it requires a strong directional 24h move and
uses sentiment as a confirmation filter rather than a primary driver. Emits
fewer, higher-conviction signals than ArimaSNA22.
"""
from __future__ import annotations

from .base import BaseBot, MarketSnapshot, Signal


class CryptoLive7AIBot(BaseBot):
    id = "cryptolive7ai"
    name = "CryptoLive7AI"
    description = (
        "Trend-following bot requiring a strong 24h move confirmed by "
        "sentiment. Fewer but higher-conviction signals."
    )
    symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "DOGE/USDT"]

    strong_move = 2.0      # minimum abs 24h % move
    confirm_threshold = 0.1

    def generate_signal(self, market: MarketSnapshot) -> Signal | None:
        best: Signal | None = None

        for symbol in self.symbols:
            snap = market.get(symbol)
            if not snap:
                continue
            price = snap.get("price", 0.0)
            change = snap.get("change_24h", 0.0)
            sentiment = snap.get("sentiment", 0.0)

            if price <= 0 or abs(change) < self.strong_move:
                continue

            side = "buy" if change > 0 else "sell"

            # Sentiment must confirm (same sign and above threshold).
            confirms = (side == "buy" and sentiment >= self.confirm_threshold) or (
                side == "sell" and sentiment <= -self.confirm_threshold
            )
            if not confirms:
                continue

            # Strength from move magnitude, boosted by confirmation.
            strength = min(1.0, abs(change) / 15.0 + abs(sentiment) * 0.3)

            if best is None or strength > best.strength:
                best = Signal(
                    bot=self.id,
                    symbol=symbol,
                    side=side,
                    strength=strength,
                    price=price,
                    reason=(
                        f"Strong trend {change:+.2f}% confirmed by sentiment "
                        f"{sentiment:+.2f} on {symbol}"
                    ),
                )

        return best
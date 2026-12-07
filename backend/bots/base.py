"""Base bot interface and shared signal type.

A "market snapshot" is a dict produced by the feeds module:
    {
        "BTC/USDT": {"price": 42000.0, "change_24h": 1.2, "sentiment": 0.4},
        ...
    }
Bots consume the snapshot and emit at most one Signal per evaluation.
"""
from __future__ import annotations

import abc
from datetime import datetime, timezone
from typing import TypedDict


class CoinSnapshot(TypedDict, total=False):
    price: float
    change_24h: float
    sentiment: float


MarketSnapshot = dict[str, CoinSnapshot]


class Signal:
    def __init__(
        self,
        bot: str,
        symbol: str,
        side: str,
        strength: float,
        price: float,
        reason: str,
    ) -> None:
        self.bot = bot
        self.symbol = symbol
        self.side = side
        self.strength = max(0.0, min(1.0, strength))
        self.price = price
        self.reason = reason
        self.timestamp = datetime.now(timezone.utc)

    def to_dict(self) -> dict:
        return {
            "bot": self.bot,
            "symbol": self.symbol,
            "side": self.side,
            "strength": round(self.strength, 4),
            "price": self.price,
            "reason": self.reason,
            "timestamp": self.timestamp.isoformat(),
        }


class BaseBot(abc.ABC):
    id: str = "base"
    name: str = "Base Bot"
    description: str = ""
    symbols: list[str] = ["BTC/USDT", "ETH/USDT"]

    @abc.abstractmethod
    def generate_signal(self, market: MarketSnapshot) -> Signal | None:
        """Return a Signal or None. Called once per evaluation tick."""
        raise NotImplementedError
"""Base bot interface and shared signal type.

A "market snapshot" is a dict produced by the feeds module:
    {
        "BTC/USDT": {
            "price": float, "change_24h": float, "sentiment": float,
            "volume": float, "order_book": {"bids": float, "asks": float},
            "open_interest": float, "candles": [...],
            "indicators": {...}, "macro": {...}, "news_score": float,
            "funding_rate": float, "funding_regime": str,
            "sentiment_components": {...}
        },
        ...
    }
Bots consume the snapshot and emit at most one Signal per evaluation.
"""
from __future__ import annotations

import abc
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TypedDict


class CoinSnapshot(TypedDict, total=False):
    price: float
    change_24h: float
    sentiment: float
    volume: float
    open_interest: float
    order_book: dict  # {"bids": float, "asks": float}
    candles: list     # [{"open","high","low","close","volume"}, ...]
    indicators: dict  # pre-calculated indicators
    news_score: float
    funding_rate: float
    funding_regime: str
    sentiment_components: dict
    sentiment_label: str


MarketSnapshot = dict[str, CoinSnapshot]


@dataclass
class Signal:
    bot: str
    symbol: str
    side: str              # buy / sell / hold
    strength: float        # 0..1
    price: float
    reason: str
    confidence: float = 0.0  # ML ensemble confidence (0..1)
    indicators: dict = field(default_factory=dict)  # gate/indicator values
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def to_dict(self) -> dict:
        return {
            "bot": self.bot,
            "symbol": self.symbol,
            "side": self.side,
            "strength": round(max(0.0, min(1.0, self.strength)), 4),
            "price": self.price,
            "reason": self.reason,
            "confidence": round(max(0.0, min(1.0, self.confidence)), 4),
            "indicators": self.indicators,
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

    def build_features(self, sym: str, snap: CoinSnapshot) -> dict:
        """Build a flat feature dict for ML models from a coin snapshot.

        Features include: price action, momentum, indicators, macro factors,
        sentiment components, order book, and funding rates.
        """
        indicators = snap.get("indicators", {})
        ob = snap.get("order_book", {}) or {}
        sr = indicators.get("sr", {})

        return {
            # Price action
            "price": indicators.get("price", snap.get("price", 0)),
            "change_24h": snap.get("change_24h", 0),
            "sentiment": snap.get("sentiment", 0),
            "news_score": snap.get("news_score", 0),

            # Technical indicators
            "zscore": indicators.get("zscore", 0),
            "rsi": indicators.get("rsi", 50),
            "atr": indicators.get("atr", 0),
            "macd_hist": indicators.get("macd", {}).get("histogram", 0),
            "bb_percent_b": indicators.get("bollinger", {}).get("percent_b", 0.5),
            "adx": indicators.get("adx", 0),
            "obv": indicators.get("obv", 0),

            # Volume
            "volume_ratio": indicators.get("volume_ratio", 1),
            "volume_confirmed": float(indicators.get("volume_confirmed", False)),

            # Trend
            "direction": indicators.get("direction", 0),

            # Order book
            "order_book_imbalance": order_book_imbalance(
                ob.get("bids", 0), ob.get("asks", 0)
            ),

            # Macro
            "macro_score": snap.get("macro", {}).get("macro_score", 0) if isinstance(snap.get("macro"), dict) else 0,
            "btc_dominance": snap.get("macro", {}).get("btc_dominance", 50) if isinstance(snap.get("macro"), dict) else 50,
            "eth_btc_ratio": snap.get("macro", {}).get("eth_btc_ratio", 0.05) if isinstance(snap.get("macro"), dict) else 0.05,
            "stablecoin_ratio": snap.get("macro", {}).get("stablecoin_ratio", 1.0) if isinstance(snap.get("macro"), dict) else 1.0,

            # Funding
            "funding_rate": snap.get("funding_rate", 0),

            # Support/Resistance
            "near_support": float(sr.get("near_support", False)),
            "near_resistance": float(sr.get("near_resistance", False)),
            "support_distance": sr.get("support_distance", 0),
            "resistance_distance": sr.get("resistance_distance", 0),

            # Open interest
            "open_interest": snap.get("open_interest", 0),
        }


def order_book_imbalance(bids: float, asks: float) -> float:
    """Return order-book imbalance in [-1, 1]. Positive = more bids (bullish)."""
    total = bids + asks
    if total == 0:
        return 0.0
    return (bids - asks) / total
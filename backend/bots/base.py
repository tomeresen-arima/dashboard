"""Bot = a named strategy preset. Signals come from closed candles only."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from presets import PRESETS
from strategy import TIMEFRAME_MS, Prepared

SYMBOLS = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT", "XRP/USDT", "DOGE/USDT", "ZEC/USDT", "HYPE/USDT", "PEPE/USDT", "SUI/USDT", "LINK/USDT"]


@dataclass
class Signal:
    bot: str
    symbol: str
    side: str
    strength: float
    price: float
    reason: str
    bar_ts: int = 0       # open time of the candle that triggered
    stop_atr: float = 0.0
    take_atr: float = 0.0
    atr: float = 0.0
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def to_dict(self) -> dict:
        return {
            "bot": self.bot, "symbol": self.symbol, "side": self.side,
            "strength": round(self.strength, 4), "price": self.price,
            "reason": self.reason, "bar_ts": self.bar_ts,
            "timestamp": self.timestamp.isoformat(),
        }


class BaseBot:
    def __init__(self, bot_id: str, name: str, preset: str, description: str):
        self.id, self.name, self.preset, self.description = bot_id, name, preset, description
        self.params = PRESETS[preset]
        self.symbols = SYMBOLS

    @property
    def timeframe(self) -> str:
        return self.params.timeframe

    def signals(self, candles: dict[str, list[dict]], symbols: list[str],
                params=None) -> list[Signal]:
        """One signal per symbol whose LAST CLOSED candle meets the entry rule.
        `params` overrides self.params (e.g. autolearn-adjusted parameters)."""
        p = params or self.params
        out = []
        for sym in symbols:
            bars = candles.get(sym) or []
            if len(bars) < p.warmup:
                continue
            s = Prepared(bars, p)
            i = len(bars) - 1
            if not s.entry(i):
                continue
            ts = bars[i]["ts"]
            out.append(Signal(
                bot=self.id, symbol=sym, side="buy", strength=1.0, price=bars[i]["close"],
                reason=s.describe(i), bar_ts=ts, atr=s.atr[i],
                stop_atr=p.stop_atr, take_atr=p.take_atr,
                timestamp=datetime.fromtimestamp(
                    (ts + TIMEFRAME_MS[self.timeframe]) / 1000, tz=timezone.utc),
            ))
        return out

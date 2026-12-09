"""Rule-based strategies shared by the live bot loop and the backtester.

One implementation on purpose: what you backtest is what trades. Long-only,
because live execution is spot. Signals use CLOSED candles only.

Candle: {"ts": ms, "open", "high", "low", "close", "volume"}
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

TIMEFRAME_MS = {"15m": 900_000, "1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000}


@dataclass(frozen=True)
class StrategyParams:
    kind: str = "pullback"       # pullback | breakout | momentum
    timeframe: str = "4h"
    trend_len: int = 200         # only buy above this moving average
    rsi_len: int = 2
    rsi_entry: float = 10.0      # pullback: buy when RSI is below this
    exit_len: int = 5            # pullback: exit above SMA; breakout: below N-bar low
    breakout_len: int = 20
    stop_atr: float = 3.0        # stop distance in ATRs
    take_atr: float = 0.0        # 0 = no fixed take-profit
    max_bars: int = 30           # time stop

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def warmup(self) -> int:
        return max(self.trend_len, self.breakout_len, 30) + 2


# ---------------------------------------------------------------- indicators
def sma(values: list[float], n: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    total = 0.0
    for i, v in enumerate(values):
        total += v
        if i >= n:
            total -= values[i - n]
        if i >= n - 1:
            out[i] = total / n
    return out


def _wilder(values: list[float], n: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if len(values) < n:
        return out
    avg = sum(values[:n]) / n
    out[n - 1] = avg
    for i in range(n, len(values)):
        avg = (avg * (n - 1) + values[i]) / n
        out[i] = avg
    return out


def rsi(closes: list[float], n: int) -> list[float | None]:
    ups = [0.0] + [max(b - a, 0.0) for a, b in zip(closes, closes[1:])]
    downs = [0.0] + [max(a - b, 0.0) for a, b in zip(closes, closes[1:])]
    au, ad = _wilder(ups[1:], n), _wilder(downs[1:], n)
    out: list[float | None] = [None]
    for u, d in zip(au, ad):
        if u is None:
            out.append(None)
        elif u + d == 0:
            out.append(50.0)
        else:
            out.append(100.0 * u / (u + d))
    return out


def atr(highs, lows, closes, n: int = 14) -> list[float | None]:
    tr = [highs[0] - lows[0]] + [
        max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
        for i in range(1, len(closes))
    ]
    return _wilder(tr, n)


# ---------------------------------------------------------------- signals
class Prepared:
    """Indicator series for one symbol."""

    def __init__(self, candles: list[dict], p: StrategyParams):
        self.p = p
        self.c = candles
        self.close = [x["close"] for x in candles]
        self.high = [x["high"] for x in candles]
        self.low = [x["low"] for x in candles]
        self.trend = sma(self.close, p.trend_len)
        self.exit_sma = sma(self.close, p.exit_len)
        self.rsi = rsi(self.close, p.rsi_len)
        self.atr = atr(self.high, self.low, self.close) if candles else []

    def entry(self, i: int) -> bool:
        p = self.p
        if i < p.warmup - 1 or self.trend[i] is None or not self.atr[i]:
            return False
        c = self.close[i]
        if c <= self.trend[i]:
            return False
        if p.kind == "pullback":
            return self.rsi[i] is not None and self.rsi[i] < p.rsi_entry
        if p.kind == "breakout":
            return c > max(self.high[i - p.breakout_len:i])
        if p.kind == "momentum":
            return c > self.close[i - p.breakout_len] * 1.005
        raise ValueError(f"unknown strategy kind: {p.kind}")

    def exit_signal(self, i: int) -> bool:
        p = self.p
        if p.kind == "pullback":
            return self.exit_sma[i] is not None and self.close[i] > self.exit_sma[i]
        if p.kind == "breakout":
            return i >= p.exit_len and self.close[i] < min(self.low[i - p.exit_len:i])
        return False

    def levels(self, i: int, entry_price: float) -> tuple[float, float | None]:
        """(stop price, take-profit price or None) for an entry signalled at bar i."""
        p = self.p
        stop = entry_price - p.stop_atr * self.atr[i]
        take = entry_price + p.take_atr * self.atr[i] if p.take_atr > 0 else None
        return max(stop, entry_price * 0.5), take

    def describe(self, i: int) -> str:
        p = self.p
        if p.kind == "pullback":
            return (f"Dip in uptrend: RSI({p.rsi_len}) {self.rsi[i]:.0f}, "
                    f"price above {p.trend_len}-bar average ({p.timeframe})")
        if p.kind == "breakout":
            return f"{p.breakout_len}-bar breakout in uptrend ({p.timeframe})"
        return f"Momentum in uptrend ({p.timeframe})"

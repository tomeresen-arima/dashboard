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
    kind: str = "pullback"       # pullback | breakout | momentum | ema_cross | mean_reversion | vwap_bounce
    timeframe: str = "4h"
    trend_len: int = 200         # only buy above this moving average
    rsi_len: int = 2
    rsi_entry: float = 10.0      # pullback: buy when RSI is below this
    exit_len: int = 5            # pullback: exit above SMA; breakout: below N-bar low
    breakout_len: int = 20
    stop_atr: float = 3.0        # stop distance in ATRs
    take_atr: float = 0.0        # 0 = no fixed take-profit
    max_bars: int = 30           # time stop
    # Enhancements for higher frequency/precision
    volume_confirm: bool = False  # require volume > avg
    ema_fast_len: int = 9         # EMA crossover fast
    ema_slow_len: int = 21        # EMA crossover slow
    bb_len: int = 20              # Bollinger Bands period
    bb_std: float = 2.0           # Bollinger Bands std dev
    min_momentum_pct: float = 0.5  # minimum momentum % for entry
    trailing_stop_pct: float = 0.0  # 0 = disabled, else trailing stop %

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


def ema(values: list[float], n: int) -> list[float | None]:
    """Exponential moving average."""
    out: list[float | None] = [None] * len(values)
    if len(values) < n:
        return out
    multiplier = 2.0 / (n + 1)
    ema_val = sum(values[:n]) / n
    out[n - 1] = ema_val
    for i in range(n, len(values)):
        ema_val = (values[i] - ema_val) * multiplier + ema_val
        out[i] = ema_val
    return out


def bollinger_bands(values: list[float], n: int = 20, std_dev: float = 2.0) -> list[tuple[float, float, float] | None]:
    """Bollinger Bands: (upper, middle, lower)."""
    out: list[tuple[float, float, float] | None] = [None] * len(values)
    for i in range(n - 1, len(values)):
        window = values[i - n + 1 : i + 1]
        mean = sum(window) / n
        variance = sum((x - mean) ** 2 for x in window) / n
        std = variance ** 0.5
        out[i] = (mean + std_dev * std, mean, mean - std_dev * std)
    return out


def vwap(candles: list[dict]) -> list[float | None]:
    """Volume-weighted average price."""
    out: list[float | None] = [None] * len(candles)
    cum_vol = 0.0
    cum_pv = 0.0
    for i, c in enumerate(candles):
        typical = (c["high"] + c["low"] + c["close"]) / 3.0
        vol = c.get("volume", 0) or 0
        cum_vol += vol
        cum_pv += typical * vol
        if cum_vol > 0:
            out[i] = cum_pv / cum_vol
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
        self.volume = [x.get("volume", 0) or 0 for x in candles]
        self.trend = sma(self.close, p.trend_len)
        self.exit_sma = sma(self.close, p.exit_len)
        self.rsi = rsi(self.close, p.rsi_len)
        self.atr = atr(self.high, self.low, self.close) if candles else []
        # New indicators for enhanced strategies
        self.ema_fast = ema(self.close, p.ema_fast_len)
        self.ema_slow = ema(self.close, p.ema_slow_len)
        self.bb = bollinger_bands(self.close, p.bb_len, p.bb_std)
        self.vwap_series = vwap(candles) if candles else []
        # Average volume for confirmation
        self.avg_volume = sma([float(v) for v in self.volume], 20) if self.volume else []

    def entry(self, i: int) -> bool:
        p = self.p
        if i < p.warmup - 1 or self.trend[i] is None or not self.atr[i]:
            return False
        c = self.close[i]
        if c <= self.trend[i]:
            return False

        # Volume confirmation (applies to all strategies)
        if p.volume_confirm and i < len(self.avg_volume):
            avg_vol = self.avg_volume[i]
            if avg_vol and self.volume[i] < avg_vol * 0.8:
                return False

        if p.kind == "pullback":
            return self.rsi[i] is not None and self.rsi[i] < p.rsi_entry
        if p.kind == "breakout":
            return c > max(self.high[i - p.breakout_len:i])
        if p.kind == "momentum":
            return c > self.close[i - p.breakout_len] * (1 + p.min_momentum_pct / 100.0)
        if p.kind == "ema_cross":
            # EMA crossover: fast EMA crosses above slow EMA
            if self.ema_fast[i] is None or self.ema_slow[i] is None:
                return False
            if i == 0 or self.ema_fast[i - 1] is None or self.ema_slow[i - 1] is None:
                return False
            # Crossed up on this bar
            return (self.ema_fast[i] > self.ema_slow[i] and
                    self.ema_fast[i - 1] <= self.ema_slow[i - 1])
        if p.kind == "mean_reversion":
            # Buy when price touches lower Bollinger Band in uptrend
            if self.bb[i] is None:
                return False
            upper, middle, lower = self.bb[i]
            # Price at or below lower band, but above trend
            return c <= lower * 1.02 and c > self.trend[i] * 0.95
        if p.kind == "vwap_bounce":
            # Buy when price bounces off VWAP from below
            if self.vwap_series[i] is None or self.vwap_series[i - 1] is None:
                return False
            vwap_now = self.vwap_series[i]
            vwap_prev = self.vwap_series[i - 1]
            # Price was below VWAP, now above (bounce)
            return self.close[i - 1] < vwap_prev and c > vwap_now
        raise ValueError(f"unknown strategy kind: {p.kind}")

    def exit_signal(self, i: int) -> bool:
        p = self.p
        if p.kind == "pullback":
            return self.exit_sma[i] is not None and self.close[i] > self.exit_sma[i]
        if p.kind == "breakout":
            return i >= p.exit_len and self.close[i] < min(self.low[i - p.exit_len:i])
        if p.kind == "ema_cross":
            # Exit when EMA crosses down
            if self.ema_fast[i] is None or self.ema_slow[i] is None:
                return False
            if i == 0 or self.ema_fast[i - 1] is None or self.ema_slow[i - 1] is None:
                return False
            return (self.ema_fast[i] < self.ema_slow[i] and
                    self.ema_fast[i - 1] >= self.ema_slow[i - 1])
        if p.kind == "mean_reversion":
            # Exit when price reaches middle Bollinger Band
            if self.bb[i] is None:
                return False
            _, middle, _ = self.bb[i]
            return self.close[i] >= middle
        if p.kind == "vwap_bounce":
            # Exit when price falls back below VWAP
            if self.vwap_series[i] is None:
                return False
            return self.close[i] < self.vwap_series[i]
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
        if p.kind == "ema_cross":
            return f"EMA({p.ema_fast_len}) crossed above EMA({p.ema_slow_len}) ({p.timeframe})"
        if p.kind == "mean_reversion":
            return f"Bollinger Band bounce in uptrend ({p.timeframe})"
        if p.kind == "vwap_bounce":
            return f"VWAP bounce in uptrend ({p.timeframe})"
        return f"Momentum in uptrend ({p.timeframe})"

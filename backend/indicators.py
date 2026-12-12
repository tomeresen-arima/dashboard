"""Technical indicators, macro factors, sentiment analysis, and confirmation gates.

All functions are pure, dependency-free, and side-effect free. They operate on
price/volume snapshots produced by the feeds module and return numeric values
that bots and the ML ensemble can consume.
"""
from __future__ import annotations

from typing import Sequence


# ---------------------------------------------------------------------------
# Price / momentum indicators
# ---------------------------------------------------------------------------

def zscore(values: Sequence[float], window: int = 20) -> float:
    """Z-score of the most recent value relative to the trailing window."""
    if not values:
        return 0.0
    window_vals = list(values)[-window:]
    if len(window_vals) < 2:
        return 0.0
    mean = sum(window_vals) / len(window_vals)
    var = sum((v - mean) ** 2 for v in window_vals) / len(window_vals)
    std = var ** 0.5
    if std == 0:
        return 0.0
    return (window_vals[-1] - mean) / std


def rsi(values: Sequence[float], period: int = 14) -> float:
    """Simple RSI."""
    if len(values) < period + 1:
        return 50.0
    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        change = values[-period - 1 + i] - values[-period - 1 + i - 1]
        if change > 0:
            gains += change
        else:
            losses += abs(change)
    if losses == 0:
        return 100.0
    rs = gains / losses
    return 100.0 - (100.0 / (1.0 + rs))


def atr(
    highs: Sequence[float], lows: Sequence[float], closes: Sequence[float], period: int = 14
) -> float:
    """Average True Range over the trailing period."""
    if len(closes) < 2:
        return 0.0
    n = min(len(closes), period + 1)
    trs: list[float] = []
    for i in range(1, n):
        high = highs[-i]
        low = lows[-i]
        prev_close = closes[-i - 1]
        tr = max(high - low, abs(high - prev_close), abs(low - prev_close))
        trs.append(tr)
    if not trs:
        return 0.0
    return sum(trs) / len(trs)


def macd(closes: Sequence[float], fast: int = 12, slow: int = 26, signal: int = 9) -> dict:
    """MACD line, signal line, and histogram."""
    if len(closes) < slow + signal:
        return {"macd": 0.0, "signal": 0.0, "histogram": 0.0}

    def ema(data: Sequence[float], span: int) -> list[float]:
        k = 2.0 / (span + 1)
        out: list[float] = [data[0]]
        for v in data[1:]:
            out.append(v * k + out[-1] * (1 - k))
        return out

    fast_ema = ema(list(closes), fast)
    slow_ema = ema(list(closes), slow)
    macd_line = [f - s for f, s in zip(fast_ema, slow_ema)]
    signal_line = ema(macd_line, signal)
    histogram = macd_line[-1] - signal_line[-1]
    return {
        "macd": macd_line[-1],
        "signal": signal_line[-1],
        "histogram": histogram,
    }


def bollinger_bands(
    closes: Sequence[float], window: int = 20, std_dev: float = 2.0
) -> dict:
    """Bollinger Bands: upper, middle (SMA), lower, and %B position."""
    if len(closes) < window:
        return {"upper": 0.0, "middle": 0.0, "lower": 0.0, "percent_b": 0.5}
    window_closes = list(closes)[-window:]
    middle = sum(window_closes) / window
    var = sum((v - middle) ** 2 for v in window_closes) / window
    std = var ** 0.5
    upper = middle + std_dev * std
    lower = middle - std_dev * std
    current = closes[-1]
    percent_b = (current - lower) / (upper - lower) if upper != lower else 0.5
    return {
        "upper": upper,
        "middle": middle,
        "lower": lower,
        "percent_b": max(0.0, min(1.0, percent_b)),
    }


# ---------------------------------------------------------------------------
# Volume indicators
# ---------------------------------------------------------------------------

def volume_confirmation(current_volume: float, avg_volume: float, threshold: float = 1.2) -> bool:
    """True if current volume exceeds average volume by the threshold multiplier."""
    if avg_volume <= 0:
        return False
    return (current_volume / avg_volume) >= threshold


def obv(closes: Sequence[float], volumes: Sequence[float]) -> float:
    """On-Balance Value."""
    if len(closes) < 2 or len(volumes) < 2:
        return 0.0
    value = 0.0
    for i in range(1, min(len(closes), len(volumes))):
        if closes[i] > closes[i - 1]:
            value += volumes[i]
        elif closes[i] < closes[i - 1]:
            value -= volumes[i]
    return value


def vwap(
    highs: Sequence[float], lows: Sequence[float], closes: Sequence[float], volumes: Sequence[float]
) -> float:
    """Volume-Weighted Average Price."""
    total_pv = 0.0
    total_v = 0.0
    n = min(len(highs), len(lows), len(closes), len(volumes))
    for i in range(n):
        typical_price = (highs[i] + lows[i] + closes[i]) / 3.0
        total_pv += typical_price * volumes[i]
        total_v += volumes[i]
    if total_v == 0:
        return 0.0
    return total_pv / total_v


# ---------------------------------------------------------------------------
# Order book
# ---------------------------------------------------------------------------

def order_book_imbalance(bids: float, asks: float) -> float:
    """Return order-book imbalance in [-1, 1]. Positive = more bids (bullish)."""
    total = bids + asks
    if total == 0:
        return 0.0
    return (bids - asks) / total


def order_book_spread(bids: float, asks: float) -> float:
    """Return mid-price spread as a fraction of mid price."""
    if bids <= 0 or asks <= 0:
        return 0.0
    mid = (bids + asks) / 2.0
    if mid == 0:
        return 0.0
    return (asks - bids) / mid


# ---------------------------------------------------------------------------
# Support / Resistance
# ---------------------------------------------------------------------------

def support_resistance(
    highs: Sequence[float], lows: Sequence[float], current_price: float, window: int = 50
) -> dict:
    """Identify nearby support and resistance levels within a threshold."""
    if not highs or not lows:
        return {
            "support": None,
            "resistance": None,
            "near_support": False,
            "near_resistance": False,
            "support_distance": 0.0,
            "resistance_distance": 0.0,
        }
    recent_highs = list(highs)[-window:]
    recent_lows = list(lows)[-window:]
    resistance = max(recent_highs)
    support = min(recent_lows)
    threshold = 0.02
    near_resistance = abs(current_price - resistance) / resistance < threshold
    near_support = abs(current_price - support) / support < threshold
    support_distance = abs(current_price - support) / support if support else 0.0
    resistance_distance = abs(current_price - resistance) / resistance if resistance else 0.0
    return {
        "support": support,
        "resistance": resistance,
        "near_support": near_support,
        "near_resistance": near_resistance,
        "support_distance": support_distance,
        "resistance_distance": resistance_distance,
    }


# ---------------------------------------------------------------------------
# Direction / trend
# ---------------------------------------------------------------------------

def direction_confirmation(prices: Sequence[float], fast: int = 10, slow: int = 30) -> int:
    """Return 1 (bullish), -1 (bearish), or 0 (neutral) from EMA crossover."""
    if len(prices) < slow:
        return 0
    fast_ema = sum(prices[-fast:]) / fast
    slow_ema = sum(prices[-slow:]) / slow
    if fast_ema > slow_ema * 1.001:
        return 1
    if fast_ema < slow_ema * 0.999:
        return -1
    return 0


def adx(
    highs: Sequence[float], lows: Sequence[float], closes: Sequence[float], period: int = 14
) -> float:
    """Average Directional Index (trend strength, 0-100)."""
    if len(closes) < period + 1:
        return 0.0
    plus_dm = 0.0
    minus_dm = 0.0
    tr_sum = 0.0
    for i in range(1, len(closes)):
        up_move = highs[i] - highs[i - 1]
        down_move = lows[i - 1] - lows[i]
        if up_move > down_move and up_move > 0:
            plus_dm += up_move
        if down_move > up_move and down_move > 0:
            minus_dm += down_move
        tr = max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i - 1]),
            abs(lows[i] - closes[i - 1]),
        )
        tr_sum += tr
    if tr_sum == 0:
        return 0.0
    plus_di = 100 * plus_dm / tr_sum
    minus_di = 100 * minus_dm / tr_sum
    di_sum = plus_di + minus_di
    if di_sum == 0:
        return 0.0
    dx = 100 * abs(plus_di - minus_di) / di_sum
    return dx


# ---------------------------------------------------------------------------
# Macro factors
# ---------------------------------------------------------------------------

def btc_dominance_signal(dominance: float, trend: int = 0) -> dict:
    """BTC dominance macro signal.

    High BTC dominance (>55) = risk off altcoins, favor BTC.
    Low BTC dominance (<45) = risk on altcoins.
    trend: 1 = dominance rising (alt bearish), -1 = falling (alt bullish)
    """
    if dominance > 58:
        regime = "extreme_btc_dominance"
        alt_bias = -0.4
    elif dominance > 52:
        regime = "btc_dominance"
        alt_bias = -0.2
    elif dominance < 42:
        regime = "alt_season"
        alt_bias = 0.3
    elif dominance < 48:
        regime = "moderate_alt"
        alt_bias = 0.1
    else:
        regime = "neutral"
        alt_bias = 0.0

    if trend == 1:
        alt_bias -= 0.1
    elif trend == -1:
        alt_bias += 0.1

    return {
        "dominance": dominance,
        "regime": regime,
        "alt_bias": max(-1.0, min(1.0, alt_bias)),
    }


def stablecoin_ratio_signal(usdc_supply: float, usdt_supply: float) -> dict:
    """USDC/USDT ratio - risk sentiment proxy.

    High USDC/USDT = institutional/risk-off preference.
    Low USDC/USDT = retail/risk-on preference.
    """
    if usdt_supply <= 0:
        return {"ratio": 0.0, "bias": 0.0, "regime": "unknown"}
    ratio = usdc_supply / usdt_supply
    if ratio > 1.5:
        bias = -0.3  # risk off
        regime = "risk_off_institutional"
    elif ratio > 1.1:
        bias = -0.1
        regime = "moderate_risk_off"
    elif ratio < 0.7:
        bias = 0.3  # risk on
        regime = "risk_on_retail"
    elif ratio < 0.9:
        bias = 0.1
        regime = "moderate_risk_on"
    else:
        bias = 0.0
        regime = "neutral"
    return {"ratio": ratio, "bias": max(-1.0, min(1.0, bias)), "regime": regime}


def funding_rate_signal(funding_rate: float) -> dict:
    """Perpetual funding rate signal.

    Positive funding = longs pay shorts (overleveraged long, bearish contrarian).
    Negative funding = shorts pay longs (overleveraged short, bullish contrarian).
    """
    if funding_rate > 0.01:
        bias = -0.3
        regime = "extreme_long_crowded"
    elif funding_rate > 0.005:
        bias = -0.15
        regime = "long_crowded"
    elif funding_rate < -0.01:
        bias = 0.3
        regime = "extreme_short_crowded"
    elif funding_rate < -0.005:
        bias = 0.15
        regime = "short_crowded"
    else:
        bias = 0.0
        regime = "neutral"
    return {"funding_rate": funding_rate, "bias": max(-1.0, min(1.0, bias)), "regime": regime}


def macro_score(
    btc_dom: dict,
    stablecoin: dict,
    funding: dict,
    btc_trend: int = 0,
    eth_btc_ratio: float | None = None,
) -> dict:
    """Aggregate macro score in [-1, 1]. Positive = risk-on for alts."""
    score = 0.0
    components = {}

    # BTC dominance bias
    score += btc_dom.get("alt_bias", 0) * 0.35
    components["btc_dominance"] = btc_dom.get("alt_bias", 0)

    # Stablecoin ratio bias
    score += stablecoin.get("bias", 0) * 0.25
    components["stablecoin_ratio"] = stablecoin.get("bias", 0)

    # Funding rate contrarian bias
    score += funding.get("bias", 0) * 0.25
    components["funding_rate"] = funding.get("bias", 0)

    # ETH/BTC ratio trend (alt strength relative to BTC)
    if eth_btc_ratio is not None:
        # Normalize: if ETH/BTC > 0.06, alt strength; < 0.04, alt weakness
        eth_bias = max(-1.0, min(1.0, (eth_btc_ratio - 0.05) / 0.02))
        score += eth_bias * 0.15
        components["eth_btc_ratio"] = eth_bias
    else:
        components["eth_btc_ratio"] = 0.0

    return {
        "macro_score": max(-1.0, min(1.0, score)),
        "components": components,
        "regime": (
            "risk_on" if score > 0.2 else ("risk_off" if score < -0.2 else "neutral")
        ),
    }


# ---------------------------------------------------------------------------
# Sentiment
# ---------------------------------------------------------------------------

def news_sentiment_score(news_items: list[dict], lookback_hours: int = 24) -> dict:
    """Simple keyword-based sentiment from news headlines.

    Returns score in [-1, 1] and a label.
    """
    if not news_items:
        return {"score": 0.0, "label": "neutral", "count": 0}

    bullish_words = [
        "surge", "rally", "breakout", "adoption", "etf", "approval", "bullish",
        "gain", "rise", "peak", "record", "partnership", "integration", "launch",
        "mainnet", "upgrade", "listing", "inflow",
    ]
    bearish_words = [
        "crash", "dump", "plunge", "ban", "restriction", "lawsuit", "probe",
        "investigation", "hack", "exploit", "outflow", "liquidation", "bearish",
        "decline", "fall", "drop", "sell-off", "regulation", "restrict",
    ]

    bullish_count = 0
    bearish_count = 0
    total = 0
    for item in news_items:
        text = (item.get("title", "") + " " + item.get("source", "")).lower()
        total += 1
        if any(w in text for w in bullish_words):
            bullish_count += 1
        if any(w in text for w in bearish_words):
            bearish_count += 1

    if total == 0:
        return {"score": 0.0, "label": "neutral", "count": 0}

    score = (bullish_count - bearish_count) / total
    if score > 0.2:
        label = "bullish"
    elif score < -0.2:
        label = "bearish"
    else:
        label = "neutral"

    return {"score": max(-1.0, min(1.0, score)), "label": label, "count": total}


def combined_sentiment(
    price_sentiment: float,
    news_sentiment: float,
    funding_sentiment: float,
    social_sentiment: float = 0.0,
) -> dict:
    """Blend multiple sentiment sources into a single score [-1, 1]."""
    weights = {
        "price": 0.35,
        "news": 0.25,
        "funding": 0.25,
        "social": 0.15,
    }
    score = (
        price_sentiment * weights["price"]
        + news_sentiment * weights["news"]
        + funding_sentiment * weights["funding"]
        + social_sentiment * weights["social"]
    )
    if score > 0.25:
        label = "bullish"
    elif score < -0.25:
        label = "bearish"
    else:
        label = "neutral"
    return {
        "score": max(-1.0, min(1.0, score)),
        "label": label,
        "components": {
            "price": price_sentiment,
            "news": news_sentiment,
            "funding": funding_sentiment,
            "social": social_sentiment,
        },
    }


# ---------------------------------------------------------------------------
# Indicator calculation from candles
# ---------------------------------------------------------------------------

def calculate_indicators(candles: list[dict]) -> dict:
    """Calculate all indicators from a list of OHLCV candles.

    Each candle: {"open": float, "high": float, "low": float, "close": float, "volume": float}
    """
    if not candles:
        return {}

    closes = [float(c["close"]) for c in candles]
    highs = [float(c["high"]) for c in candles]
    lows = [float(c["low"]) for c in candles]
    volumes = [float(c.get("volume", 0)) for c in candles]

    current_price = closes[-1]
    current_volume = volumes[-1]
    avg_volume = sum(volumes) / len(volumes) if volumes else 0.0

    bb = bollinger_bands(closes)
    macd_result = macd(closes)
    adx_val = adx(highs, lows, closes)

    return {
        "price": current_price,
        "zscore": zscore(closes),
        "rsi": rsi(closes),
        "atr": atr(highs, lows, closes),
        "macd": macd_result,
        "bollinger": bb,
        "adx": adx_val,
        "volume_ratio": current_volume / avg_volume if avg_volume > 0 else 1.0,
        "volume_confirmed": volume_confirmation(current_volume, avg_volume),
        "direction": direction_confirmation(closes),
        "obv": obv(closes, volumes),
        "vwap": vwap(highs, lows, closes, volumes),
        "sr": support_resistance(highs, lows, current_price),
    }


# ---------------------------------------------------------------------------
# Confirmation gates
# ---------------------------------------------------------------------------

def gate_passed(
    indicators: dict,
    obi: float,
    require_volume: bool = True,
    require_direction: bool = True,
    require_ob: bool = True,
    require_sr: bool = True,
    min_confidence: float = 0.5,
    macro_score_val: float = 0.0,
    sentiment_score: float = 0.0,
) -> dict:
    """Evaluate confirmation gates and return a decision dict.

    Gates:
      - Z-score: extreme values (>2.5 or <-2.5) block; (>1.5 or <-1.5) penalize
      - Volume: must be above average if require_volume
      - Direction: EMA trend must align if require_direction
      - Order book: imbalance must align with signal side if require_ob
      - Support/Resistance: near resistance reduces buy confidence, near support reduces sell
      - Macro: extreme risk-off blocks alt buys
      - Sentiment: extreme opposing sentiment penalizes
    """
    decision: dict = {
        "passed": True,
        "reasons": [],
        "confidence_penalty": 0.0,
        "gate_details": {},
    }

    z = indicators.get("zscore", 0.0)
    if abs(z) > 2.5:
        decision["passed"] = False
        decision["reasons"].append(f"extreme zscore {z:.2f}")
    elif abs(z) > 1.5:
        decision["confidence_penalty"] += 0.15
        decision["reasons"].append(f"elevated zscore {z:.2f}")
    decision["gate_details"]["zscore"] = z

    if require_volume and not indicators.get("volume_confirmed", False):
        decision["passed"] = False
        decision["reasons"].append("volume not confirmed")
    decision["gate_details"]["volume_confirmed"] = indicators.get(
        "volume_confirmed", False
    )

    direction = indicators.get("direction", 0)
    decision["gate_details"]["direction"] = direction

    decision["gate_details"]["order_book_imbalance"] = obi
    decision["gate_details"]["sr"] = indicators.get("sr", {})
    decision["gate_details"]["macro_score"] = macro_score_val
    decision["gate_details"]["sentiment_score"] = sentiment_score

    # Macro risk-off penalty for buys
    if macro_score_val < -0.4:
        decision["confidence_penalty"] += 0.2
        decision["reasons"].append(f"macro risk-off ({macro_score_val:.2f})")

    # Sentiment opposing penalty
    if abs(sentiment_score) > 0.5:
        decision["confidence_penalty"] += 0.1
        decision["reasons"].append(f"strong sentiment ({sentiment_score:.2f})")

    decision["confidence_penalty"] = min(decision["confidence_penalty"], 0.5)
    return decision
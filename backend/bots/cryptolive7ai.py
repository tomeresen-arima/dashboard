"""CryptoLive7AI bot — enhanced with indicators, confirmation gates, ML ensemble,
macro factors, and multi-source sentiment.

Logic:
  1. Require strong directional 24h move confirmed by sentiment
  2. Pass confirmation gates (zscore, volume, direction, order book, S/R, macro, sentiment)
  3. Run ML ensemble for final confidence
  4. Fewer but higher-conviction signals than ArimaSNA22
"""
from __future__ import annotations

from indicators import (
    calculate_indicators,
    gate_passed,
    macro_score,
    btc_dominance_signal,
    stablecoin_ratio_signal,
    funding_rate_signal,
    combined_sentiment,
    order_book_imbalance,
)
from ml_models import Ensemble, LightGBMModel, RiverModel, ONNXModel
from .base import BaseBot, Signal, MarketSnapshot


class CryptoLive7AIBot(BaseBot):
    id = "cryptolive7ai"
    name = "CryptoLive7AI"
    description = (
        "Trend-following bot with technical indicators, macro factors, "
        "multi-source sentiment, confirmation gates, and lightweight ML ensemble. "
        "Requires strong 24h moves confirmed by sentiment."
    )
    symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "DOGE/USDT"]

    strong_move = 2.0
    confirm_threshold = 0.1
    min_strength = 0.35
    min_ml_confidence = 0.65

    def __init__(self) -> None:
        super().__init__()
        self.ensemble = Ensemble(min_confidence=self.min_ml_confidence)
        self._attach_models()

    def _attach_models(self) -> None:
        """Attach ML models if artifact files exist. Degrades gracefully."""
        import os

        model_dir = os.path.join(os.path.dirname(__file__), "models")
        lgb_path = os.path.join(model_dir, "lightgbm.txt")
        onnx_path = os.path.join(model_dir, "model.onnx")

        if os.path.exists(lgb_path):
            self.ensemble.add_model(LightGBMModel(lgb_path))
        if os.path.exists(onnx_path):
            self.ensemble.add_model(ONNXModel(onnx_path))
        self.ensemble.add_model(RiverModel())

    def generate_signal(self, market: MarketSnapshot) -> Signal | None:
        best: Signal | None = None

        for symbol in self.symbols:
            snap = market.get(symbol)
            if not snap:
                continue

            candles = snap.get("candles", [])
            indicators = calculate_indicators(candles) if candles else {}
            snap["indicators"] = indicators

            price = snap.get("price", 0)
            change = snap.get("change_24h", 0)
            price_sentiment = snap.get("sentiment", 0)

            if price <= 0 or abs(change) < self.strong_move:
                continue

            side = "buy" if change > 0 else "sell"

            # --- Macro factors ---
            macro_raw = snap.get("macro", {})
            if isinstance(macro_raw, dict):
                btc_dom = btc_dominance_signal(macro_raw.get("btc_dominance", 50.0))
                stable = stablecoin_ratio_signal(
                    macro_raw.get("stablecoin_usdc", 1.0),
                    macro_raw.get("stablecoin_usdt", 1.0),
                )
                funding = funding_rate_signal(snap.get("funding_rate", 0.0))
                macro = macro_score(
                    btc_dom,
                    stable,
                    funding,
                    btc_trend=indicators.get("direction", 0),
                    eth_btc_ratio=macro_raw.get("eth_btc_ratio", None),
                )
            else:
                macro = {"macro_score": 0.0, "components": {}, "regime": "neutral"}

            # --- Combined sentiment ---
            news_score = snap.get("news_score", 0.0)
            funding_bias = funding_rate_signal(snap.get("funding_rate", 0.0)).get("bias", 0.0)
            social_sentiment = 0.0
            sentiment = combined_sentiment(
                price_sentiment=price_sentiment,
                news_sentiment=news_score,
                funding_sentiment=funding_bias,
                social_sentiment=social_sentiment,
            )

            # Sentiment must confirm (same sign and above threshold)
            confirms = (
                (side == "buy" and sentiment["score"] >= self.confirm_threshold)
                or (side == "sell" and sentiment["score"] <= -self.confirm_threshold)
            )
            if not confirms:
                continue

            # --- Confirmation gates ---
            ob = snap.get("order_book", {}) or {}
            obi = order_book_imbalance(ob.get("bids", 0), ob.get("asks", 0))
            gate = gate_passed(
                indicators,
                obi,
                require_volume=True,
                require_direction=True,
                require_ob=True,
                require_sr=True,
                min_confidence=self.min_ml_confidence,
                macro_score_val=macro["macro_score"],
                sentiment_score=sentiment["score"],
            )
            if not gate["passed"]:
                continue

            strength = min(1.0, abs(change) / 15.0 + abs(sentiment["score"]) * 0.3)

            # Macro regime filter
            macro_adj = 0.0
            if side == "buy" and macro["macro_score"] < -0.3:
                macro_adj = -0.15
                strength *= 0.85
            elif side == "sell" and macro["macro_score"] > 0.3:
                macro_adj = -0.15
                strength *= 0.85

            # --- ML ensemble overlay ---
            features = self.build_features(symbol, snap)
            ml = self.ensemble.predict(
                features,
                macro_score_val=macro["macro_score"],
                sentiment_score=sentiment["score"],
            )

            # Blend rule-based strength with ML confidence.
            # When ML models are untrained (confidence == 0), use rule-based
            # strength directly with a lower threshold instead of blocking.
            if ml.confidence > 0:
                combined_confidence = (strength + ml.confidence) / 2.0
                if ml.side != "hold" and ml.side != side:
                    combined_confidence *= 0.7
                elif ml.side == side:
                    combined_confidence = min(1.0, combined_confidence + 0.1)
                entry_threshold = self.min_ml_confidence
            else:
                combined_confidence = strength  # untrained ML: use rule strength
                entry_threshold = self.min_strength * 0.8

            combined_confidence = max(0.0, min(1.0, combined_confidence + macro_adj))

            if combined_confidence < entry_threshold:
                continue

            final_strength = min(1.0, strength * combined_confidence)

            if best is None or final_strength > best.strength:
                best = Signal(
                    bot=self.id,
                    symbol=symbol,
                    side=side,
                    strength=final_strength,
                    price=price,
                    reason=(
                        f"Strong trend {change:+.2f}% confirmed by sentiment "
                        f"{sentiment['score']:+.2f} on {symbol}"
                    ),
                    confidence=combined_confidence,
                    indicators={
                        "zscore": indicators.get("zscore", 0),
                        "rsi": indicators.get("rsi", 50),
                        "atr": indicators.get("atr", 0),
                        "macd_hist": indicators.get("macd", {}).get("histogram", 0),
                        "bb_percent_b": indicators.get("bollinger", {}).get("percent_b", 0.5),
                        "adx": indicators.get("adx", 0),
                        "volume_confirmed": indicators.get("volume_confirmed", False),
                        "volume_ratio": indicators.get("volume_ratio", 1),
                        "direction": indicators.get("direction", 0),
                        "order_book_imbalance": round(obi, 4),
                        "gate_passed": gate["passed"],
                        "gate_reasons": gate["reasons"],
                        "gate_penalty": gate["confidence_penalty"],
                        "ml_confidence": ml.confidence,
                        "ml_side": ml.side,
                        "macro_score": macro["macro_score"],
                        "macro_regime": macro["regime"],
                        "macro_components": macro["components"],
                        "sentiment_score": sentiment["score"],
                        "sentiment_label": sentiment["label"],
                        "sentiment_components": sentiment["components"],
                        "news_score": news_score,
                        "funding_rate": snap.get("funding_rate", 0),
                        "funding_regime": snap.get("funding_regime", "neutral"),
                        "sr": indicators.get("sr", {}),
                        "obv": indicators.get("obv", 0),
                        "vwap": indicators.get("vwap", 0),
                    },
                )

        return best
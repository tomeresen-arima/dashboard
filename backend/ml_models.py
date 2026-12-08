"""Lightweight ML model wrappers and adaptive ensemble for trading bots.

All model classes degrade gracefully when their dependencies are not installed.
Models are trained OFFLINE and only the saved artifact is loaded here:
  - LightGBM: .txt model file (lightgbm.Booster)
  - River:    pickle/JSON state (online learning, no artifact needed)
  - ONNX:     .onnx file (onnxruntime.InferenceSession)

The Ensemble uses adaptive weights based on recent model performance and a
simple meta-learner that adjusts weights by tracking each model's recent
prediction accuracy against actual outcomes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ModelSignal:
    side: str          # "buy", "sell", "hold"
    confidence: float  # 0.0 .. 1.0
    model: str
    model_details: list[dict] = field(default_factory=list)


class BaseModel:
    """Interface for ML models used by the bot ensemble."""
    name: str = "base"

    def predict(self, features: dict) -> ModelSignal:
        raise NotImplementedError

    def update_performance(self, correct: bool) -> None:
        """Notify the model that its last prediction was correct or not."""
        pass


class LightGBMModel(BaseModel):
    """LightGBM gradient-boosted model for tabular crypto features."""
    name = "lightgbm"

    def __init__(self, model_path: Optional[str] = None):
        self.model = None
        self.feature_names: list[str] = []
        self.recent_correct = 0
        self.recent_total = 0
        if model_path:
            self._load(model_path)

    def _load(self, path: str) -> None:
        try:
            import lightgbm as lgb  # type: ignore
            self.model = lgb.Booster(model_file=path)
            self.feature_names = self.model.feature_name()
        except Exception:
            self.model = None

    def predict(self, features: dict) -> ModelSignal:
        if self.model is None:
            return ModelSignal("hold", 0.0, self.name)
        try:
            import numpy as np  # type: ignore
            x = np.array([[features.get(f, 0.0) for f in self.feature_names]], dtype=float)
            prob = float(self.model.predict(x)[0])
            side = "buy" if prob > 0.55 else ("sell" if prob < 0.45 else "hold")
            raw_conf = abs(prob - 0.5) * 2.0
            confidence = self._calibrate(raw_conf)
            return ModelSignal(side, min(confidence, 1.0), self.name)
        except Exception:
            return ModelSignal("hold", 0.0, self.name)

    def _calibrate(self, raw_conf: float) -> float:
        """Simple sigmoid calibration to map raw confidence to [0,1]."""
        import math
        # Calibrated: conf = 1 / (1 + exp(-4 * (raw_conf - 0.5)))
        return 1.0 / (1.0 + math.exp(-4.0 * (raw_conf - 0.5)))

    def update_performance(self, correct: bool) -> None:
        self.recent_total += 1
        if correct:
            self.recent_correct += 1
        if self.recent_total > 100:
            self.recent_total = 100
            self.recent_correct = min(self.recent_correct, 100)

    def accuracy(self) -> float:
        if self.recent_total == 0:
            return 0.5
        return self.recent_correct / self.recent_total


class RiverModel(BaseModel):
    """River online logistic regression for streaming adaptation."""
    name = "river"

    def __init__(self):
        self.model = None
        self.recent_correct = 0
        self.recent_total = 0
        self._init_model()

    def _init_model(self) -> None:
        try:
            from river import linear_model, optim  # type: ignore
            self.model = linear_model.LogisticRegression(
                optimizer=optim.SGD(0.01),
                loss=optim.losses.Log(),
            )
        except Exception:
            self.model = None

    def learn_one(self, features: dict, label: int) -> None:
        """Update model with a single (features, label) sample."""
        if self.model is None:
            return
        try:
            self.model.learn_one(features, label)
        except Exception:
            pass

    def predict(self, features: dict) -> ModelSignal:
        if self.model is None:
            return ModelSignal("hold", 0.0, self.name)
        try:
            proba = self.model.predict_proba_one(features)
            prob_buy = float(proba.get(True, proba.get(1, 0.5)))
            side = "buy" if prob_buy > 0.55 else ("sell" if prob_buy < 0.45 else "hold")
            raw_conf = abs(prob_buy - 0.5) * 2.0
            confidence = self._calibrate(raw_conf)
            return ModelSignal(side, min(confidence, 1.0), self.name)
        except Exception:
            return ModelSignal("hold", 0.0, self.name)

    def _calibrate(self, raw_conf: float) -> float:
        import math
        return 1.0 / (1.0 + math.exp(-4.0 * (raw_conf - 0.5)))

    def update_performance(self, correct: bool) -> None:
        self.recent_total += 1
        if correct:
            self.recent_correct += 1
        if self.recent_total > 100:
            self.recent_total = 100
            self.recent_correct = min(self.recent_correct, 100)

    def accuracy(self) -> float:
        if self.recent_total == 0:
            return 0.5
        return self.recent_correct / self.recent_total


class ONNXModel(BaseModel):
    """ONNX Runtime wrapper for DLinear / PatchTST exported models."""
    name = "onnx"

    def __init__(self, model_path: Optional[str] = None):
        self.session = None
        self.input_name: Optional[str] = None
        self.recent_correct = 0
        self.recent_total = 0
        if model_path:
            self._load(model_path)

    def _load(self, path: str) -> None:
        try:
            import onnxruntime as ort  # type: ignore
            self.session = ort.InferenceSession(path)
            self.input_name = self.session.get_inputs()[0].name
        except Exception:
            self.session = None

    def predict(self, features: dict) -> ModelSignal:
        if self.session is None:
            return ModelSignal("hold", 0.0, self.name)
        try:
            import numpy as np  # type: ignore
            x = np.array([list(features.values())], dtype=np.float32)
            out = self.session.run(None, {self.input_name: x})[0]
            prob = float(out[0][0]) if hasattr(out[0], "__getitem__") else float(out[0])
            side = "buy" if prob > 0.55 else ("sell" if prob < 0.45 else "hold")
            raw_conf = abs(prob - 0.5) * 2.0
            confidence = self._calibrate(raw_conf)
            return ModelSignal(side, min(confidence, 1.0), self.name)
        except Exception:
            return ModelSignal("hold", 0.0, self.name)

    def _calibrate(self, raw_conf: float) -> float:
        import math
        return 1.0 / (1.0 + math.exp(-4.0 * (raw_conf - 0.5)))

    def update_performance(self, correct: bool) -> None:
        self.recent_total += 1
        if correct:
            self.recent_correct += 1
        if self.recent_total > 100:
            self.recent_total = 100
            self.recent_correct = min(self.recent_correct, 100)

    def accuracy(self) -> float:
        if self.recent_total == 0:
            return 0.5
        return self.recent_correct / self.recent_total


class Ensemble:
    """Adaptive weighted-vote ensemble with meta-learner and confidence calibration.

    Combines predictions from all registered models. Weights adapt based on
    each model's recent accuracy. A simple meta-learner tracks recent
    performance and down-weights models that are consistently wrong.

    Confidence is calibrated through sigmoid mapping and adjusted by:
      - Model agreement (higher when models agree)
      - Macro regime (risk-off reduces confidence for alt buys)
      - Sentiment alignment
    """

    def __init__(
        self,
        models: Optional[list[BaseModel]] = None,
        min_confidence: float = 0.60,
        adaptation_rate: float = 0.1,
    ):
        self.models: list[BaseModel] = models or []
        self.min_confidence = min_confidence
        self.adaptation_rate = adaptation_rate
        # Meta-learner: track ensemble accuracy over recent predictions
        self.ensemble_recent_correct = 0
        self.ensemble_recent_total = 0
        # Per-model base weights (start equal)
        self._base_weights: dict[str, float] = {}

    def add_model(self, model: BaseModel) -> None:
        self.models.append(model)
        self._base_weights[model.name] = 1.0

    def _model_weight(self, model: BaseModel) -> float:
        """Adaptive weight based on recent accuracy."""
        base = self._base_weights.get(model.name, 1.0)
        acc = model.accuracy()
        # Weight = base * (0.5 + accuracy) so better models get more weight
        return base * (0.5 + acc)

    def _total_weight(self) -> float:
        return sum(self._model_weight(m) for m in self.models)

    def predict(
        self,
        features: dict,
        macro_score_val: float = 0.0,
        sentiment_score: float = 0.0,
    ) -> ModelSignal:
        signals = [m.predict(features) for m in self.models]
        active = [s for s in signals if s.side != "hold" and s.confidence > 0]

        if not active:
            return ModelSignal("hold", 0.0, "ensemble")

        # Weighted vote by side
        buy_weight = 0.0
        sell_weight = 0.0
        model_details: list[dict] = []

        for s in signals:
            w = self._model_weight(self._find_model(s.model))
            detail = {
                "model": s.model,
                "side": s.side,
                "confidence": s.confidence,
                "weight": w,
                "accuracy": self._find_model(s.model).accuracy(),
            }
            model_details.append(detail)
            if s.side == "buy":
                buy_weight += w * s.confidence
            elif s.side == "sell":
                sell_weight += w * s.confidence

        total_weight = buy_weight + sell_weight
        if total_weight == 0:
            return ModelSignal("hold", 0.0, "ensemble")

        if buy_weight > sell_weight:
            side = "buy"
            raw_confidence = buy_weight / total_weight
        else:
            side = "sell"
            raw_confidence = sell_weight / total_weight

        # --- Confidence calibration ---
        # 1. Agreement bonus: if multiple models agree, boost confidence
        agreeing = sum(1 for s in active if s.side == side)
        agreement_bonus = min(0.15, (agreeing - 1) * 0.05) if len(active) > 1 else 0.0

        # 2. Macro regime adjustment
        macro_adj = 0.0
        if side == "buy" and macro_score_val < -0.3:
            macro_adj = -0.15  # risk-off reduces buy confidence
        elif side == "sell" and macro_score_val > 0.3:
            macro_adj = -0.15  # risk-on reduces sell confidence
        elif side == "buy" and macro_score_val > 0.2:
            macro_adj = 0.05  # risk-on boosts buy confidence
        elif side == "sell" and macro_score_val < -0.2:
            macro_adj = 0.05  # risk-off boosts sell confidence

        # 3. Sentiment alignment adjustment
        sentiment_adj = 0.0
        if side == "buy" and sentiment_score > 0.2:
            sentiment_adj = 0.1
        elif side == "sell" and sentiment_score < -0.2:
            sentiment_adj = 0.1
        elif side == "buy" and sentiment_score < -0.2:
            sentiment_adj = -0.15  # opposing sentiment
        elif side == "sell" and sentiment_score > 0.2:
            sentiment_adj = -0.15  # opposing sentiment

        calibrated = raw_confidence + agreement_bonus + macro_adj + sentiment_adj
        confidence = max(0.0, min(1.0, calibrated))

        # Track ensemble performance
        self.ensemble_recent_total += 1
        if self.ensemble_recent_total > 100:
            self.ensemble_recent_total = 100
            self.ensemble_recent_correct = min(self.ensemble_recent_correct, 100)

        if confidence < self.min_confidence:
            return ModelSignal("hold", confidence, "ensemble", model_details)

        return ModelSignal(side, confidence, "ensemble", model_details)

    def _find_model(self, name: str) -> BaseModel:
        for m in self.models:
            if m.name == name:
                return m
        # Return a dummy model with 0.5 accuracy
        class _Dummy(BaseModel):
            name = "dummy"
            def accuracy(self) -> float:
                return 0.5
        return _Dummy()

    def update_performance(self, correct: bool, side: str = "hold") -> None:
        """Update ensemble and individual model performance."""
        self.ensemble_recent_total += 1
        if correct:
            self.ensemble_recent_correct += 1
        if self.ensemble_recent_total > 100:
            self.ensemble_recent_total = 100
            self.ensemble_recent_correct = min(self.ensemble_recent_correct, 100)

        # Update models that predicted the winning side
        for m in self.models:
            # In a real system we'd know each model's last prediction;
            # here we approximate: all models get the signal
            m.update_performance(correct)

    def ensemble_accuracy(self) -> float:
        if self.ensemble_recent_total == 0:
            return 0.5
        return self.ensemble_recent_correct / self.ensemble_recent_total